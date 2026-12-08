#!/usr/bin/env python3
"""V6.0 Audio Mixer: 3-Layer kinetic_foley, optional human docent_voice ducking, & LUFS branching.

Uses ONLY system ffmpeg/ffprobe subprocesses (no MoviePy or ffmpeg-python).
Never generates AI TTS.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent


class AudioMixerError(RuntimeError):
    """Raised when audio probing, normalization, or filter graph assembly fails."""


def _executable(name: str) -> str:
    resolved = shutil.which(name)
    if not resolved:
        raise AudioMixerError(f"{name} is not installed or not on PATH.")
    return resolved


def _number(value: float) -> str:
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _probe(path: Path) -> dict[str, Any]:
    command = [_executable("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)
    if result.returncode:
        raise AudioMixerError(f"ffprobe failed for {path}: {result.stderr.strip()}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise AudioMixerError(f"ffprobe returned invalid JSON for {path}.") from exc


def _audio_duration(data: dict[str, Any]) -> float:
    stream = next((item for item in data.get("streams", []) if item.get("codec_type") == "audio"), None)
    if stream is None:
        raise AudioMixerError("Selected music file contains no audio stream.")
    for candidate in (stream.get("duration"), data.get("format", {}).get("duration")):
        try:
            value = float(candidate)
            if math.isfinite(value) and value > 0:
                return value
        except (TypeError, ValueError):
            pass
    raise AudioMixerError("Unable to determine the music file's duration.")


def _detect_leading_silence_end(path: Path, threshold_db: float = -40.0, min_duration: float = 0.1) -> float:
    """Detect initial silence end timestamp (in seconds) so music can start cleanly at 0.00s."""
    command = [
        _executable("ffmpeg"), "-nostdin", "-hide_banner", "-nostats",
        "-t", "15", "-i", str(path), "-vn",
        "-af", f"silencedetect=noise={threshold_db:.1f}dB:d={min_duration:.2f}",
        "-f", "null", "-",
    ]
    try:
        res = subprocess.run(command, capture_output=True, text=True, check=False, timeout=20)
        stderr = res.stderr or ""
        start_m = re.search(r"silence_start:\s*(-?[0-9.]+)", stderr)
        end_m = re.search(r"silence_end:\s*([0-9.]+)", stderr)
        if start_m and end_m:
            s_start = float(start_m.group(1))
            s_end = float(end_m.group(1))
            if s_start <= 0.05 and 0.0 < s_end < 12.0:
                return s_end
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return 0.0


def resolve_asset_path(root: Path, raw_path: str | Path) -> Path | None:
    """Resolve an audio/SFX path relative to project root or skill root."""
    p = Path(str(raw_path))
    if p.is_absolute():
        return p if p.is_file() else None
    cand_proj = (root / p).resolve()
    if cand_proj.is_file():
        return cand_proj
    cand_skill = (SKILL_ROOT / p).resolve()
    if cand_skill.is_file():
        return cand_skill
    return None


def _is_v6_active(project: dict[str, Any], timeline: dict[str, Any], audio_mode: str | None) -> bool:
    if audio_mode is not None:
        return True
    try:
        if float(project.get("schema_version", 0)) >= 6.0:
            return True
    except (TypeError, ValueError):
        pass
    if str(timeline.get("ending_mode", "")) in ("stamp_loop", "gallery_linger") or str(timeline.get("pacing_mode", "")) in ("viral_short", "viral_depth", "story_first"):
        return True
    if str(project.get("narrative_mode", "")) == "lyrical_cinema":
        return True
    audio_cfg = project.get("audio")
    if isinstance(audio_cfg, dict) and any(k in audio_cfg for k in ("audio_mode", "hook_sfx", "transition_sfx", "reveal_sfx", "music_sync_markers")):
        return True
    return False


def _compute_climax_sync_offset(
    audio_cfg: dict[str, Any],
    timeline: dict[str, Any],
) -> float | None:
    """Calculate bgm_start_offset_sec = max(0.0, bgm_climax_sec - target_ts) from music_sync_markers."""
    markers = audio_cfg.get("music_sync_markers")
    if not isinstance(markers, dict):
        return None
    climax_raw = markers.get("bgm_climax_sec")
    target_cut = str(markers.get("target_climax_cut") or "").strip()
    if climax_raw is None or not target_cut:
        return None
    try:
        bgm_climax_sec = float(climax_raw)
    except (TypeError, ValueError):
        return None
    segments = timeline.get("segments") or []
    target_ts: float | None = None
    if target_cut == "ending":
        end_seg = next((s for s in segments if s.get("id") == "ending" or s.get("kind") == "white_archive"), None)
        if end_seg is not None:
            target_ts = float(end_seg.get("start", 0.0))
        elif segments:
            target_ts = float(segments[-1].get("start", 0.0))
    else:
        matched = next(
            (s for s in segments if str(s.get("id", "")) == target_cut
             or str(s.get("point_id", "")) == target_cut
             or str(s.get("detail_tag", "")) == target_cut),
            None,
        )
        if matched is not None:
            target_ts = float(matched.get("start", 0.0))
    if target_ts is None:
        return None
    return max(0.0, bgm_climax_sec - target_ts)


def music_settings(
    project: dict[str, Any],
    timeline: dict[str, Any],
    root: Path,
    audio_mode_override: str | None = None,
    lang: str = "ko",
    is_longform: bool = False,
) -> dict[str, Any]:
    """Build complete audio mixing & loudness settings for V5.2, V6.1, and V6.2 timelines."""
    music = project.get("music") if isinstance(project.get("music"), dict) else {}
    audio_cfg = project.get("audio") if isinstance(project.get("audio"), dict) else {}
    raw_bgm_path = music.get("path") or audio_cfg.get("bgm_path")
    if not raw_bgm_path:
        raise AudioMixerError("Music file path is missing (music.path / audio.bgm_path).")
    path = resolve_asset_path(root, raw_bgm_path)
    if path is None:
        raise AudioMixerError(f"Music file not found: {raw_bgm_path}")
    source_duration = _audio_duration(_probe(path))

    v6_active = _is_v6_active(project, timeline, audio_mode_override)
    narrative_mode = str(project.get("narrative_mode") or timeline.get("narrative_mode") or "").strip().lower()
    default_v6_audio = "pure_score" if narrative_mode == "lyrical_cinema" else "kinetic_foley"
    resolved_audio_mode = str(audio_mode_override or audio_cfg.get("audio_mode") or (default_v6_audio if v6_active else "legacy"))
    is_pure_score = (resolved_audio_mode == "pure_score")

    sync_cfg = music.get("sync", {}) if isinstance(music.get("sync"), dict) else {}
    climax_offset = _compute_climax_sync_offset(audio_cfg, timeline)
    if climax_offset is not None:
        start = climax_offset
    elif sync_cfg.get("enabled"):
        start = float(sync_cfg.get("build_up_start_ms", 0)) / 1000.0
    else:
        start = float(music.get("start_seconds", 0))
    auto_trim = sync_cfg.get("auto_trim_leading_silence", True)
    leading_silence_sec = _detect_leading_silence_end(path) if (auto_trim and climax_offset is None) else 0.0
    if auto_trim and climax_offset is None and start < leading_silence_sec:
        start = leading_silence_sec

    duration = int(timeline["total_frames"]) / float(timeline["fps"])
    loop = music.get("loop", False)
    gain = float(music.get("volume_db", 0))

    # Loudness target branching: pure_score -> -16 LUFS / LRA=12, kinetic_foley -> -16 LUFS / LRA=9, longform/V5.2 -> -18 LUFS / LRA=11
    if is_longform:
        default_target = -18.0
        lra_target = 11.0
    elif is_pure_score:
        default_target = -16.0
        lra_target = float(audio_cfg.get("target_lra", 12.0))
    elif v6_active:
        default_target = -16.0
        lra_target = float(audio_cfg.get("target_lra", 9.0))
    else:
        default_target = -18.0
        lra_target = 11.0

    if "target_lufs" in audio_cfg and audio_cfg["target_lufs"] is not None:
        target = float(audio_cfg["target_lufs"])
    elif "target_lufs" in music and music["target_lufs"] is not None and not v6_active:
        target = float(music["target_lufs"])
    else:
        target = default_target

    try:
        schema_num = float(project.get("schema_version", 3))
    except (TypeError, ValueError):
        schema_num = 3.0
    if is_pure_score:
        fade_in = float(audio_cfg.get("fade_in_sec", music.get("fade_in", 0.5)))
        fade_out = float(audio_cfg.get("fade_out_sec", music.get("fade_out", 2.4)))
    else:
        raw_fade_in = float(music.get("fade_in", 0.0))
        fade_in = 0.0 if schema_num >= 4 and raw_fade_in <= 0.5 else raw_fade_in
        fade_out = float(music.get("fade_out", 0.15 if timeline.get("ending_mode") == "stamp_loop" else 1.5))

    if not all(math.isfinite(value) for value in (start, duration, gain, target, fade_in, fade_out)):
        raise AudioMixerError("Music settings contain a non-finite number.")
    if type(loop) is not bool:
        raise AudioMixerError("music.loop must be an explicit JSON boolean.")
    if not 0 <= start < source_duration:
        raise AudioMixerError("Music start_seconds/build_up_start_ms/climax_offset must lie inside its source duration.")
    if not loop and source_duration - start + 0.001 < duration:
        raise AudioMixerError("Music is shorter than the timeline after its offset. Set music.loop:true or use a longer track.")
    if not -30 <= gain <= 6 or not -24 <= target <= -14:
        raise AudioMixerError("Use modest music settings: volume_db -30..6 and target_lufs -24..-14.")
    if fade_in < 0 or fade_out < 0 or fade_in + fade_out > duration:
        raise AudioMixerError("Music fades must be non-negative and fit inside the timeline.")

    inputs: list[str] = (["-stream_loop", "-1"] if loop else [])
    inputs += ["-ss", _number(start), "-i", str(path)]

    # In pure_score mode keep full BGM presence; in kinetic_foley keep gently balanced underneath 3-Layer SFX
    default_bgm_vol = 1.0 if (is_pure_score or not v6_active) else 0.85
    bgm_vol = float(audio_cfg.get("bgm_volume", default_bgm_vol))
    ambient_spec = None
    amb_cfg = audio_cfg.get("ambient_loop")
    if isinstance(amb_cfg, dict) and amb_cfg.get("file"):
        amb_path = resolve_asset_path(root, str(amb_cfg["file"]))
        if amb_path is not None:
            inputs += ["-stream_loop", "-1", "-i", str(amb_path)]
            ambient_spec = {"vol": float(amb_cfg.get("vol", 0.08))}

    sfx_specs: list[dict[str, Any]] = []
    seen_sfx: set[tuple[str, int]] = set()
    if is_pure_score:
        # V6.2.1 optional subtle_paper_sfx inside pure_score (analog catalog page turn at 1..max_triggers points only)
        paper_cfg = audio_cfg.get("subtle_paper_sfx")
        if isinstance(paper_cfg, dict) and paper_cfg.get("enabled") is True:
            paper_rel = str(paper_cfg.get("sfx_path") or "assets/sfx/paper_turn.wav")
            paper_path = resolve_asset_path(root, paper_rel)
            max_triggers = max(1, int(paper_cfg.get("max_triggers", 3)))
            paper_vol = float(paper_cfg.get("volume", 0.14))
            lowpass_hz = int(paper_cfg.get("lowpass_hz", 4500))
            raw_targets = paper_cfg.get("trigger_targets") or []
            targets = [str(t).strip() for t in raw_targets if str(t).strip()][:max_triggers]
            if paper_path is not None and targets:
                segments = timeline.get("segments") or []
                for target_id in targets:
                    if target_id == "ending":
                        matched = next((s for s in segments if s.get("id") == "ending" or s.get("kind") == "white_archive"), None)
                    else:
                        matched = next(
                            (s for s in segments if str(s.get("id", "")) == target_id
                             or str(s.get("point_id", "")) == target_id
                             or str(s.get("detail_tag", "")) == target_id),
                            None,
                        )
                    if matched is None:
                        continue
                    ms = max(0, int(round(float(matched.get("start", 0.0)) * 1000.0)))
                    if (str(paper_path), ms) not in seen_sfx:
                        inputs += ["-i", str(paper_path)]
                        sfx_specs.append({
                            "ms": ms,
                            "vol": paper_vol,
                            "layer": "subtle_paper_sfx",
                            "target": target_id,
                            "lowpass_hz": lowpass_hz,
                        })
                        seen_sfx.add((str(paper_path), ms))
    else:
        for sfx_item in (audio_cfg.get("sfx") or []):
            if isinstance(sfx_item, dict) and sfx_item.get("file"):
                sfx_path = resolve_asset_path(root, str(sfx_item["file"]))
                if sfx_path is not None:
                    ms = max(0, int(sfx_item.get("ms", 0)))
                    inputs += ["-i", str(sfx_path)]
                    sfx_specs.append({"ms": ms, "vol": float(sfx_item.get("vol", 0.45)), "layer": "explicit"})
                    seen_sfx.add((str(sfx_path), ms))
        for seg in timeline.get("segments", []):
            cut_sfx = seg.get("sfx_path")
            if cut_sfx:
                cut_sfx_path = resolve_asset_path(root, str(cut_sfx))
                if cut_sfx_path is not None:
                    ms = max(0, int(round(float(seg.get("start", 0.0)) * 1000.0)))
                    if (str(cut_sfx_path), ms) not in seen_sfx:
                        inputs += ["-i", str(cut_sfx_path)]
                        sfx_specs.append({"ms": ms, "vol": float(seg.get("sfx_vol", 0.35)), "layer": "cut_sfx"})
                        seen_sfx.add((str(cut_sfx_path), ms))

    if v6_active and resolved_audio_mode in ("kinetic_foley", "docent_voice"):
        # Layer 1: 0.00s Hook SFX
        hook_rel = audio_cfg.get("hook_sfx", "assets/sfx/hook_hit.wav")
        if hook_rel:
            hook_path = resolve_asset_path(root, str(hook_rel))
            if hook_path is not None and (str(hook_path), 0) not in seen_sfx:
                inputs += ["-i", str(hook_path)]
                sfx_specs.append({"ms": 0, "vol": float(audio_cfg.get("hook_sfx_vol", 0.30)), "layer": "hook_sfx"})
                seen_sfx.add((str(hook_path), 0))

        # Layer 2: Cut Transition SFX (skip cut_01 at 0ms and white_archive ending)
        trans_rel = audio_cfg.get("transition_sfx", "assets/sfx/whoosh_soft.wav")
        if trans_rel:
            trans_path = resolve_asset_path(root, str(trans_rel))
            if trans_path is not None:
                for seg in timeline.get("segments", []):
                    if seg.get("kind") == "white_archive":
                        continue
                    ms = int(round(float(seg.get("start", 0.0)) * 1000.0))
                    if ms > 50 and (str(trans_path), ms) not in seen_sfx:
                        inputs += ["-i", str(trans_path)]
                        sfx_specs.append({"ms": ms, "vol": float(audio_cfg.get("transition_sfx_vol", 0.16)), "layer": "transition_sfx"})
                        seen_sfx.add((str(trans_path), ms))

        # Layer 3: Aha! Reveal Trigger SFX
        rev_rel = audio_cfg.get("reveal_sfx", "assets/sfx/pencil_trace.wav")
        if rev_rel:
            rev_path = resolve_asset_path(root, str(rev_rel))
            if rev_path is not None:
                for seg in timeline.get("segments", []):
                    aha = seg.get("aha_reveal")
                    if isinstance(aha, dict):
                        delay_s = float(aha.get("delay_sec", 0.60))
                        ms = max(0, int(round((float(seg.get("start", 0.0)) + delay_s) * 1000.0)))
                        if (str(rev_path), ms) not in seen_sfx:
                            inputs += ["-i", str(rev_path)]
                            sfx_specs.append({"ms": ms, "vol": float(audio_cfg.get("reveal_sfx_vol", 0.28)), "layer": "reveal_sfx"})
                            seen_sfx.add((str(rev_path), ms))

    # Mode 2: Optional human docent_voice (never TTS; only if voice_{lang}.wav exists)
    voice_spec = None
    vt_cfg = audio_cfg.get("voice_track") if isinstance(audio_cfg.get("voice_track"), dict) else {}
    voice_requested = (resolved_audio_mode == "docent_voice") or bool(vt_cfg.get("enabled", False))
    if voice_requested:
        voice_rel = vt_cfg.get(lang) or f"assets/voice_{lang}.wav"
        voice_path = resolve_asset_path(root, str(voice_rel))
        if voice_path is not None:
            duck_db = float(vt_cfg.get("bgm_duck_db", -14.0))
            inputs += ["-i", str(voice_path)]
            voice_spec = {"path": str(voice_path), "duck_db": duck_db, "vol": float(vt_cfg.get("volume", 1.0))}

    loop_tail_fade = 0.0
    if timeline.get("ending_mode") == "stamp_loop":
        loop_tail_fade = min(0.25, max(0.05, float(timeline.get("loop_crossfade_sec", 0.15))))

    return {
        "path": path,
        "source_duration": source_duration,
        "start": start,
        "leading_silence_trimmed_sec": leading_silence_sec,
        "duration": duration,
        "loop": loop,
        "gain": gain,
        "target": target,
        "lra": lra_target,
        "peak": -1.5 - max(0.0, gain),
        "fade_in": fade_in,
        "fade_out": fade_out,
        "loop_tail_fade": loop_tail_fade,
        "bgm_volume": bgm_vol,
        "ambient_spec": ambient_spec,
        "sfx_specs": sfx_specs,
        "voice_spec": voice_spec,
        "audio_mode": resolved_audio_mode,
        "input_argv": inputs,
    }


def _log_tail(path: Path, limit: int = 256 * 1024) -> str:
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        handle.seek(max(0, handle.tell() - limit))
        return handle.read(limit).decode("utf-8", errors="replace")


def analyze_music(settings: dict[str, Any], temporary: Path) -> tuple[dict[str, Any], list[str]]:
    filter_text = (
        f"atrim=duration={_number(settings['duration'])},asetpts=PTS-STARTPTS,"
        f"loudnorm=I={_number(settings['target'])}:TP={_number(settings['peak'])}:"
        f"LRA={_number(settings.get('lra', 11.0))}:print_format=json"
    )
    command = [
        _executable("ffmpeg"), "-nostdin", "-hide_banner", "-nostats",
        "-filter_threads", "2", "-threads", "2", *settings["input_argv"],
        "-map", "0:a:0", "-vn", "-af", filter_text,
        "-t", _number(settings["duration"]), "-f", "null", "-",
    ]
    log_path = temporary / "audio-analysis.log"
    with log_path.open("wb") as log:
        try:
            result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=log,
                                    timeout=max(60, settings["duration"] * 3), check=False)
        except subprocess.TimeoutExpired as exc:
            raise AudioMixerError("Music loudness analysis timed out.") from exc
    tail = _log_tail(log_path)
    if result.returncode:
        raise AudioMixerError(f"Music loudness analysis failed:\n{tail[-4000:]}")
    blocks = re.findall(r"\{[^{}]*\}", tail, flags=re.S)
    statistics = None
    for block in reversed(blocks):
        try:
            candidate = json.loads(block)
        except json.JSONDecodeError:
            continue
        if "input_i" in candidate:
            statistics = candidate
            break
    if statistics is None:
        raise AudioMixerError("FFmpeg did not return loudness measurements.")
    for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
        try:
            value = float(statistics[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise AudioMixerError(f"Invalid loudness measurement: {key}") from exc
        if not math.isfinite(value):
            raise AudioMixerError("Music is silent or cannot be normalized; select an audible BGM file.")
    return statistics, command


def _audio_filter_single(settings: dict[str, Any], statistics: dict[str, Any]) -> str:
    lra = _number(settings.get("lra", 11.0))
    normalize = (
        f"loudnorm=I={_number(settings['target'])}:TP={_number(settings['peak'])}:LRA={lra}:"
        f"measured_I={_number(statistics['input_i'])}:measured_TP={_number(statistics['input_tp'])}:"
        f"measured_LRA={_number(statistics['input_lra'])}:"
        f"measured_thresh={_number(statistics['input_thresh'])}:"
        f"offset={_number(statistics['target_offset'])}:linear=true:print_format=summary"
    )
    filters = [f"atrim=duration={_number(settings['duration'])}", "asetpts=PTS-STARTPTS",
               normalize, f"volume={_number(settings['gain'])}dB"]
    if settings["fade_in"]:
        filters.append(f"afade=t=in:st=0:d={_number(settings['fade_in'])}")
    effective_fade_out = max(float(settings.get("fade_out", 0.0)), float(settings.get("loop_tail_fade", 0.0)))
    if effective_fade_out > 0.0:
        st = max(0.0, float(settings["duration"]) - effective_fade_out)
        curve_opt = ":curve=exp" if settings.get("audio_mode") == "pure_score" else ""
        filters.append(f"afade=t=out:st={_number(st)}:d={_number(effective_fade_out)}{curve_opt}")
    filters += ["aresample=48000", f"atrim=duration={_number(settings['duration'])}"]
    return ",".join(filters)


def build_audio_filter_complex(settings: dict[str, Any], statistics: dict[str, Any]) -> str:
    """Build single-pass audio filter_complex with amix(normalize=0) and optional docent_voice ducking."""
    dur = _number(settings["duration"])
    bgm_vol = float(settings.get("bgm_volume", 1.0))
    sfx_specs = settings.get("sfx_specs") or []
    ambient_spec = settings.get("ambient_spec")
    voice_spec = settings.get("voice_spec")
    lra = _number(settings.get("lra", 11.0))

    if not sfx_specs and not ambient_spec and not voice_spec:
        return f"[1:a:0]{_audio_filter_single(settings, statistics)}[music]"

    bgm_chain = [f"atrim=duration={dur}", "asetpts=PTS-STARTPTS", f"volume={_number(bgm_vol)}"]
    if settings["fade_in"]:
        bgm_chain.append(f"afade=t=in:st=0:d={_number(settings['fade_in'])}")
    if settings["fade_out"] and not settings.get("loop_tail_fade"):
        st = max(0.0, float(settings["duration"]) - float(settings["fade_out"]))
        curve_opt = ":curve=exp" if settings.get("audio_mode") == "pure_score" else ""
        bgm_chain.append(f"afade=t=out:st={_number(st)}:d={_number(settings['fade_out'])}{curve_opt}")
    bgm_chain.append("aresample=48000")
    parts = [f"[1:a:0]{','.join(bgm_chain)}[bgm_raw]"]

    mix_labels: list[str] = []
    next_idx = 2

    if ambient_spec:
        parts.append(
            f"[{next_idx}:a:0]atrim=duration={dur},asetpts=PTS-STARTPTS,"
            f"volume={_number(ambient_spec['vol'])},aresample=48000[amb]"
        )
        mix_labels.append("[amb]")
        next_idx += 1

    for i, sfx in enumerate(sfx_specs):
        ms = int(sfx["ms"])
        lp_hz = sfx.get("lowpass_hz")
        if lp_hz and int(lp_hz) > 0:
            parts.append(
                f"[{next_idx}:a:0]lowpass=f={int(lp_hz)},volume={_number(sfx['vol'])},adelay={ms}|{ms},"
                f"aresample=48000,apad=whole_dur={dur},atrim=duration={dur}[sfx{i}]"
            )
        else:
            parts.append(
                f"[{next_idx}:a:0]adelay={ms}|{ms},volume={_number(sfx['vol'])},"
                f"aresample=48000,apad=whole_dur={dur},atrim=duration={dur}[sfx{i}]"
            )
        mix_labels.append(f"[sfx{i}]")
        next_idx += 1

    if voice_spec:
        parts.append(
            f"[{next_idx}:a:0]atrim=duration={dur},asetpts=PTS-STARTPTS,"
            f"volume={_number(voice_spec['vol'])},aresample=48000,apad=whole_dur={dur},atrim=duration={dur},asplit=2[voice_sc][voice_mix]"
        )
        # Duck BGM via sidechaincompress when human docent_voice is active
        parts.append(
            "[bgm_raw][voice_sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=250[bgm_ducked]"
        )
        mix_labels.insert(0, "[bgm_ducked]")
        mix_labels.append("[voice_mix]")
        next_idx += 1
    else:
        mix_labels.insert(0, "[bgm_raw]")

    # Single-pass loudnorm compensation so low-LRA tracks stay well inside -16.0 +/- 1.0 LU
    eff_target = float(settings["target"]) - 0.85
    post_chain = [
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0",
        f"loudnorm=I={_number(eff_target)}:TP={_number(settings['peak'])}:LRA={lra}",
    ]
    if settings.get("loop_tail_fade", 0.0) > 0.0:
        lf = float(settings["loop_tail_fade"])
        st = max(0.0, float(settings["duration"]) - lf)
        post_chain.append(f"afade=t=out:st={_number(st)}:d={_number(lf)}")
    post_chain.append(f"atrim=duration={dur}")
    parts.append(",".join(post_chain) + "[music]")
    return ";".join(parts)
