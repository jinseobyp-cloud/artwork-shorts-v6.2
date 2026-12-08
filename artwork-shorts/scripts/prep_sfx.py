#!/usr/bin/env python3
"""V6.0 Foley SFX preprocessing, dev placeholder synthesis, and license manifest tool."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import shutil
import struct
import subprocess
import sys
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SFX_DIR = SKILL_ROOT / "assets" / "sfx"
SAMPLE_RATE = 48000
CHANNELS = 2


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _probe_audio(path: Path) -> dict[str, Any]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe is not installed or not on PATH.")
    res = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "stream=sample_rate,channels,codec_name:format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, timeout=30,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {path}: {res.stderr}")
    data = json.loads(res.stdout or "{}")
    stream = (data.get("streams") or [{}])[0]
    dur = float((data.get("format") or {}).get("duration") or 0.0)
    return {
        "sample_rate": int(stream.get("sample_rate") or 0),
        "channels": int(stream.get("channels") or 0),
        "codec_name": stream.get("codec_name"),
        "duration": dur,
    }


def _write_stereo_wav(path: Path, samples: list[tuple[float, float]], sample_rate: int = SAMPLE_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for l_val, r_val in samples:
            l_i = max(-32767, min(32767, int(round(l_val * 32767.0))))
            r_i = max(-32767, min(32767, int(round(r_val * 32767.0))))
            frames.extend(struct.pack("<hh", l_i, r_i))
        wf.writeframes(bytes(frames))


def init_dev_sfx(sfx_dir: Path, force: bool = False) -> list[dict[str, Any]]:
    """Generate clean stdlib placeholder WAVs (hook_hit, whoosh_soft, pencil_trace) if missing."""
    sfx_dir.mkdir(parents=True, exist_ok=True)
    created: list[dict[str, Any]] = []
    rng = random.Random(42)

    specs = {
        "hook_hit.wav": 0.45,
        "whoosh_soft.wav": 0.32,
        "pencil_trace.wav": 0.55,
    }

    for name, dur in specs.items():
        out_path = sfx_dir / name
        if out_path.exists() and not force:
            created.append({"filename": name, "status": "kept_existing", "path": str(out_path)})
            continue
        n_frames = int(round(dur * SAMPLE_RATE))
        samples: list[tuple[float, float]] = []
        if name == "hook_hit.wav":
            # Low-end punch + crisp transient click
            for i in range(n_frames):
                t = i / SAMPLE_RATE
                freq = 140.0 * math.exp(-t * 14.0) + 46.0
                env = math.exp(-t * 9.5) * min(1.0, t / 0.004)
                body = math.sin(2.0 * math.pi * freq * t) * 0.72
                transient = (rng.uniform(-1.0, 1.0) * math.exp(-t * 65.0)) * 0.25
                val = (body + transient) * env * 0.85
                samples.append((val, val))
        elif name == "whoosh_soft.wav":
            # Smooth filtered-noise sweep
            lp_l, lp_r = 0.0, 0.0
            for i in range(n_frames):
                t = i / SAMPLE_RATE
                norm_t = t / dur
                env = math.sin(math.pi * norm_t) ** 1.4
                alpha = 0.06 + 0.22 * math.sin(math.pi * norm_t)
                lp_l = lp_l + alpha * (rng.uniform(-1.0, 1.0) - lp_l)
                lp_r = lp_r + alpha * (rng.uniform(-1.0, 1.0) - lp_r)
                samples.append((lp_l * env * 0.65, lp_r * env * 0.65))
        else:
            # pencil_trace.wav: subtle textured stroke + gentle harmonic shimmer
            lp = 0.0
            for i in range(n_frames):
                t = i / SAMPLE_RATE
                norm_t = t / dur
                env = math.sin(math.pi * norm_t) ** 0.8
                lp = lp + 0.35 * (rng.uniform(-1.0, 1.0) - lp)
                chime = (math.sin(2.0 * math.pi * 1180.0 * t) * 0.14 + math.sin(2.0 * math.pi * 1760.0 * t) * 0.08) * math.exp(-t * 4.5)
                val = (lp * 0.22 + chime) * env
                samples.append((val, val))
        _write_stereo_wav(out_path, samples)
        created.append({"filename": name, "status": "generated_dev_placeholder", "path": str(out_path)})
    return created


def normalize_raw_sfx(raw_dir: Path, out_dir: Path, max_duration: float = 1.5) -> list[dict[str, Any]]:
    """Trim leading silence and normalize MP3/WAV files to 48kHz stereo pcm_s16le WAV."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed or not on PATH.")
    out_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    for src in sorted(raw_dir.iterdir()):
        if src.suffix.lower() not in (".wav", ".mp3", ".ogg", ".flac", ".m4a"):
            continue
        dst = out_dir / (src.stem + ".wav")
        cmd = [
            ffmpeg, "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", str(src),
            "-af", f"silenceremove=start_periods=1:start_threshold=-45dB,atrim=duration={max_duration}",
            "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), "-c:a", "pcm_s16le",
            str(dst),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg normalization failed for {src}: {proc.stderr}")
        meta = _probe_audio(dst)
        results.append({
            "filename": dst.name,
            "source": str(src),
            "path": str(dst),
            "sample_rate": meta["sample_rate"],
            "channels": meta["channels"],
            "duration": round(meta["duration"], 3),
            "duration_ok": meta["duration"] <= max_duration + 0.05,
            "sha256": sha256_file(dst),
        })
    return results


def update_audio_licenses(
    sfx_dir: Path,
    manifest_path: Path,
    default_license: str = "Dev-Synthetic-Temp",
) -> dict[str, Any]:
    """Create or update evidence/audio_licenses.json with SHA-256 hashes for all SFX/BGM files."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, dict[str, Any]] = {}
    if manifest_path.is_file():
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
            for item in raw.get("files", []):
                if isinstance(item, dict) and item.get("filename"):
                    existing[str(item["filename"])] = item
        except (OSError, ValueError):
            pass

    now = datetime.now(timezone.utc).isoformat()
    entries: list[dict[str, Any]] = []
    if sfx_dir.is_dir():
        for wav in sorted(sfx_dir.glob("*.wav")):
            prev = existing.get(wav.name, {})
            entries.append({
                "filename": wav.name,
                "source_url": prev.get("source_url", "local://dev-synthetic-placeholder"),
                "license_type": prev.get("license_type", default_license),
                "verified_at": prev.get("verified_at", now),
                "sha256": sha256_file(wav),
            })
    payload = {"schema_version": "6.0", "updated_at": now, "files": entries}
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="V6.0 Foley SFX normalizer & dev placeholder generator.")
    parser.add_argument("--raw-dir", type=Path, default=None, help="Directory of raw MP3/WAV SFX to normalize")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_SFX_DIR, help="Output assets/sfx directory")
    parser.add_argument("--init-dev-sfx", action="store_true", help="Generate dev placeholder WAVs if missing")
    parser.add_argument("--force", action="store_true", help="Overwrite existing dev SFX when --init-dev-sfx is set")
    parser.add_argument("--licenses-out", type=Path, default=None, help="Optional path to evidence/audio_licenses.json")
    args = parser.parse_args(argv)

    report: dict[str, Any] = {"ok": True}
    if args.init_dev_sfx:
        report["dev_sfx"] = init_dev_sfx(args.out_dir, force=args.force)
    if args.raw_dir is not None:
        report["normalized"] = normalize_raw_sfx(args.raw_dir, args.out_dir)
    if args.licenses_out is not None:
        report["licenses"] = update_audio_licenses(args.out_dir, args.licenses_out)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
