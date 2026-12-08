#!/usr/bin/env python3
"""Deterministic V2 project gates, multi-ROI crop planning, 4K grain-preserving
preprocessing, beat-drop reverse timeline sync, white gallery archive ending,
multi-language localization, evidence packaging and media QA.

This program checks recorded evidence and technical invariants. It cannot decide
copyright ownership, classify art, verify an interpretation or approve YouTube use.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import random
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

VERSION = "6.2"
VALID_THEME_PRESETS = {"parchment_noir", "museum_clean", "silent_cinema", "cinema_noir", "silver_halide_bw", "vinyl_matte", "indigo_night", "crimson_engraving"}
VALID_ENDING_MODES = {"gallery_linger", "shorts_loop", "white_catalog", "micro_catalog", "stamp_loop"}
VALID_PACING_MODES = {"story_first", "auto_tier", "viral_short", "viral_depth", "auto", "extended_60s"}
VALID_NARRATIVE_MODES = {"lyrical_cinema", "mystery_hook"}
LYRICAL_DEFAULT_CATEGORIES = {"painting", "historical_photo", "tarot", "tarot_card", "card"}
MYSTERY_DEFAULT_CATEGORIES = {"movie_poster", "album_cover", "stamp"}

CATEGORY_FORBIDDEN_BGM_GENRES: dict[str, set[str]] = {
    "painting": {
        "trap", "hiphop_808", "drill", "edm_drop", "glitch_synth", "cyberpunk", "heavy_percussion",
        "hiphop", "dubstep", "hardstyle",
        "horror", "thriller", "dissonant", "dissonant_drone", "dark_drone", "ominous_drone",
        "siren", "suspense", "tension_strings", "scary", "terror",
    },
    "tarot": {"trap", "hiphop_808", "edm_drop", "pop_upbeat"},
    "tarot_card": {"trap", "hiphop_808", "edm_drop", "pop_upbeat"},
    "card": {"trap", "hiphop_808", "edm_drop", "pop_upbeat"},
    "baseball_card": {"trap", "hiphop_808", "edm_drop", "pop_upbeat"},
    "historical_photo": {"trap", "edm_drop", "glitch_synth", "pop_upbeat"},
    "book_cover": {"trap", "edm_drop", "cyberpunk"},
    "movie_poster": {"pop_upbeat", "lullaby"},
    "stamp": {"trap", "edm_drop", "heavy_percussion"},
}

ANTI_DOCENT_META_BANNED: tuple[str, ...] = (
    "걸작", "명작", "대작", "전설", "위대한", "놀라운", "천재적", "숨겨진 비밀", "충격적인",
)

_PLAQUE_RIGHTS_ALL_RE = re.compile(
    r"\((?:Public[\s\-]?Domain|Explicit[\s\-]?License|Fair[\s\-]?Use[^)]*)\)",
    re.I,
)
_PLAQUE_RIGHTS_NO_FAIRUSE_RE = re.compile(
    r"\((?:Public[\s\-]?Domain|Explicit[\s\-]?License)\)",
    re.I,
)

_ARC_STAGE_BUCKETS: dict[str, set[str]] = {
    "stage1_setup": {"illusion_or_setup", "setup", "illusion", "opening", "intro", "stillness", "glory"},
    "stage2_reversal": {"reversal", "twist", "disruption", "unease", "omen", "evidence"},
    "stage3_contrast": {"contrast", "tragic_contrast", "backstory", "truth", "conflict", "irony", "revelation"},
    "stage4_grace": {"grace_or_core", "grace", "core", "resolution", "ending", "silence", "question", "climax"},
}

_KO_ENDING_PATTERNS: tuple[str, ...] = (
    "입니다", "습니다", "거든요", "잖아요", "네요", "예요", "에요", "세요", "까요", "나요",
    "어요", "아요", "군요", "지요", "했다", "었다", "았다", "였다", "는다", "있다", "없다", "죠", "요",
)


def _extract_ko_ending_pattern(caption: str) -> str:
    """Extract the Korean sentence-ending pattern of the last word in a caption (empty if non-Korean)."""
    plain = RAW_TAG_RE.sub("", str(caption or "")).strip()
    cleaned = re.sub(r"[\s\.\,\?\!\'\"\)\]\u2018\u2019\u201c\u201d\u2026]+$", "", plain)
    if not cleaned:
        return ""
    last_word = cleaned.split()[-1]
    if not ("\uac00" <= last_word[-1] <= "\ud7a3"):
        return ""
    for pat in _KO_ENDING_PATTERNS:
        if last_word.endswith(pat):
            return pat
    if last_word.endswith("다") and len(last_word) >= 2:
        prev_code = ord(last_word[-2]) - 0xAC00
        if 0 <= prev_code <= 11171:
            jongseong = prev_code % 28
            if jongseong == 4:  # ㄴ batchim (e.g., 느낀다, 못한다)
                return "ㄴ다"
            if jongseong == 20:  # ㅆ batchim (e.g., 앉았다, 갔다)
                return "ㅆ다"
        return "다"
    return ""
TIER_SPECS = {
    "tier0": {"min_sec": 20.0, "max_sec": 27.0, "min_cuts": 6, "max_cuts": 7, "stamp_sec": 2.7},
    "tier1": {"min_sec": 30.0, "max_sec": 38.0, "min_cuts": 8, "max_cuts": 10, "stamp_sec": 3.0},
    "tier2": {"min_sec": 40.0, "max_sec": 48.0, "min_cuts": 11, "max_cuts": 13, "stamp_sec": 3.0},
    "tier3": {"min_sec": 50.0, "max_sec": 58.5, "min_cuts": 14, "max_cuts": 16, "stamp_sec": 3.0},
}


def resolve_content_tier(project: dict) -> str:
    """Resolve Tier 0..3 from complexity_profile.content_tier or character_or_symbol_count + narrative_layers."""
    cp = project.get("complexity_profile") if isinstance(project.get("complexity_profile"), dict) else {}
    explicit = str(cp.get("content_tier") or "").strip().lower()
    if explicit in TIER_SPECS:
        return explicit
    cnt = int(cp.get("character_or_symbol_count") or len(project.get("cuts") or (project.get("story") or {}).get("cuts") or []) or 0)
    layers = int(cp.get("narrative_layers") or 2)
    if cnt >= 8 or layers >= 4:
        return "tier3"
    if cnt >= 5 or layers >= 3:
        return "tier2"
    if cnt >= 3 or layers >= 2:
        return "tier1"
    return "tier0"
VALID_HOOK_TYPES = {"hidden_detail", "paradox_fact", "secret_origin"}
VALID_IP_TIERS = {"S", "A", "B"}
SKILL = Path(__file__).resolve().parent.parent
REQUIRED_LANGS = ("ko", "ja", "en")
REQUIRED_NARRATIVE_DIMENSIONS = ("visual_core", "detail_technique", "historical_human_drama", "twist_archival_legacy")
LANG_LIMITS = {
    "ko": {"hook": 12, "body": 22, "fast": 10},
    "ja": {"hook": 14, "body": 26, "fast": 10},
    "zh-TW": {"hook": 12, "body": 22, "fast": 9},
    "en": {"hook": 28, "body": 48, "fast": 20},
}
PINNED_COMMENT_LIMITS = {"ko": 320, "ja": 280, "zh-TW": 240, "en": 480}
PINNED_COMMENT_MIN_PARAGRAPHS = 5
PINNED_COMMENT_CLICHES = {
    "ko": ("최고의 걸작", "영원한 정점", "구독과 좋아요", "여러분은 이 작품 어떻게 생각하시나요"),
    "ja": ("チャンネル登録", "高評価", "皆さんはこの作品をどう感じましたか"),
    "zh-TW": ("訂閱按讚", "大家對這幅作品有什麼看法呢"),
    "en": ("subscribe and like", "what do you think of this piece?"),
}
JARRING_CAPTION_TERMS = {
    "ko": ("공습", "폭격", "전화", "불하", "환수", "소실", "피폭", "징발", "약탈품", "전범"),
    "ja": ("空襲", "爆撃", "戦火", "徴発", "焼失", "被爆"),
    "zh-TW": ("空襲", "轟炸", "戰火", "徵發", "燒毀", "被爆"),
    "en": ("air raid", "firebombing", "bombing raid", "shelling"),
}
RISK_KEYS = ("nudity", "sexualization", "sexualized_minors", "graphic_violence",
             "non_graphic_violence", "disturbing", "hate_symbols", "self_harm")
BASES = {"CC0", "Public-Domain", "CC-BY-4.0", "YouTube-Audio-Library", "Explicit-License"}
VALID_TIERS = {"tier1_concise", "tier2_composite", "tier3_epic"}
VALID_CUT_TYPES = {"detail_roi", "group_shot", "multi_beat_step_in", "static_rhythm_cut", "anchor_half_pullback", "relational_bridge", "climax_fullshot"}
VALID_PACINGS = {"standard", "fast_montage", "hook_standard", "heavy_beat", "climax_hold"}
VALID_SYNC_MODES = {"direct_fit", "loop_extend", "dual_stage_sync"}
_YT_FORBIDDEN_BRACKETS_RE = re.compile(r"[<>＜＞«»《》]")


def sanitize_youtube_text(text: str) -> str:
    """Remove YouTube-forbidden angle brackets (<, >, double angle brackets) from text."""
    if not text:
        return ""
    cleaned_lines = []
    for line in str(text).splitlines():
        no_brackets = _YT_FORBIDDEN_BRACKETS_RE.sub("", line)
        collapsed = re.sub(r"[ \t]{2,}", " ", no_brackets).strip()
        cleaned_lines.append(collapsed)
    result = "\n".join(cleaned_lines)
    return re.sub(r"\n{3,}", "\n\n", result).strip()
CATEGORIES = {
    "painting": "0. 고전 명화·회화",
    "historical_photo": "1. 역사적 사진",
    "album_cover": "2. 명반 앨범 사진",
    "book_cover": "3. 고전 명작 책표지",
    "movie_poster": "4. 명화 영화포스터",
    "stamp": "5. 우표",
    "baseball_card": "6. 야구카드·타로·빈티지 카드",
    "tarot_card": "6. 야구카드·타로·빈티지 카드",
}
SEMANTIC_TAG_RE = re.compile(r"\[(red|blue|gold)\](.*?)\[/\1\]", re.DOTALL)
RAW_TAG_RE = re.compile(r"\[/?(?:red|blue|gold)\]")


def validate_caption_tone(caption: str, lang: str, label: str) -> list[str]:
    plain = RAW_TAG_RE.sub("", str(caption or "")).strip()
    lower = plain.lower()
    terms = JARRING_CAPTION_TERMS.get(lang, ())
    hits = [t for t in terms if (t.lower() in lower if lang == "en" else t in plain)]
    if not hits:
        return []
    return [
        f"V4.4 Modern Tone Gate: {label} contains jarring/archaic term(s) {hits} "
        f"unsuitable for art-appreciation Shorts; replace with modern editorial wording"
    ]


def validate_pinned_comment(text, lang: str, label: str) -> list[str]:
    errs = []
    if not isinstance(text, str) or not text.strip():
        return [f"V4.4 Pinned Comment Gate: {label} missing publish.pinned_comment"]
    cleaned = text.strip()
    if RAW_TAG_RE.search(cleaned):
        errs.append(f"V4.4 Pinned Comment Gate: {label} publish.pinned_comment must not contain [red]/[blue] tags")
    min_chars = PINNED_COMMENT_LIMITS.get(lang, 220)
    if len(cleaned) < min_chars:
        errs.append(
            f"V4.4 Pinned Comment Gate: {label} publish.pinned_comment too short "
            f"({len(cleaned)} chars < {min_chars} min for '{lang}')"
        )
    paragraphs = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", cleaned) if p.strip()]
    if len(paragraphs) < PINNED_COMMENT_MIN_PARAGRAPHS:
        errs.append(
            f"V4.4 Pinned Comment Gate: {label} publish.pinned_comment needs at least "
            f"{PINNED_COMMENT_MIN_PARAGRAPHS} blank-line separated paragraphs (got {len(paragraphs)})"
        )
    cliches = PINNED_COMMENT_CLICHES.get(lang, ())
    lower = cleaned.lower()
    cliche_hits = [c for c in cliches if (c.lower() in lower if lang == "en" else c in cleaned)]
    if cliche_hits:
        errs.append(
            f"V4.4 Literary Copywriter Gate: {label} publish.pinned_comment contains cliché/CTA phrase(s) "
            f"{cliche_hits}; use subtle Show-Don't-Tell literary prose and an aphoristic closing line"
        )
    return errs


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_project(path):
    path = Path(path).resolve()
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Project JSON exceeds 4 MiB")
    value = json.loads(path.read_text(encoding="utf-8"),
                       parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"Invalid number: {x}")))
    if not isinstance(value, dict):
        raise ValueError("Project must be an object")
    return value, path.parent


def local_path(root, name, *, font=False):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Missing local file path")
    root = Path(root).resolve()
    path = Path(name).expanduser()
    if path.is_absolute() and not font:
        raise ValueError("Media/evidence paths must be relative to project.json")
    path = (root / path).resolve() if not path.is_absolute() else path.resolve()
    if not font and not path.is_relative_to(root):
        raise ValueError("File path escapes the project directory")
    return path


def number(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def url(value):
    from urllib.parse import urlsplit
    if not isinstance(value, str):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {"https", "http"} and bool(parsed.hostname) and not parsed.username
    except ValueError:
        return False


def probe(path):
    proc = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                           "-of", "json", str(path)], capture_output=True, text=True, timeout=45)
    if proc.returncode:
        raise ValueError("ffprobe cannot read the media file: " + proc.stderr[-400:])
    return json.loads(proc.stdout)


def strip_semantic_tags(text: str) -> str:
    """Remove [red]...[/red] and [blue]...[/blue] tags and return plain visible text."""
    if not isinstance(text, str):
        return ""
    cleaned = SEMANTIC_TAG_RE.sub(r"\2", text)
    return cleaned


def validate_semantic_tags(text: str) -> list[str]:
    """Verify that [red] and [blue] tags are properly balanced and not nested."""
    if not isinstance(text, str):
        return ["caption must be a string"]
    without_valid = SEMANTIC_TAG_RE.sub(lambda m: m.group(2), text)
    if RAW_TAG_RE.search(without_valid):
        return [f"Unbalanced or nested [red]/[blue] tag in caption: {text!r}"]
    return []


def visible_char_count(text: str) -> int:
    """Count characters including spaces across lines, joining newlines as a single space or raw."""
    plain = strip_semantic_tags(text).strip()
    lines = [line.strip() for line in plain.splitlines() if line.strip()]
    return sum(len(line) for line in lines)


def visible_line_count(text: str) -> int:
    plain = strip_semantic_tags(text).strip()
    lines = [line.strip() for line in plain.splitlines() if line.strip()]
    return max(1, len(lines)) if plain else 0


def roi_center_distance(bbox_a: list[float] | None, bbox_b: list[float] | None) -> float:
    if not bbox_a or not bbox_b or len(bbox_a) != 4 or len(bbox_b) != 4:
        return 0.0
    cxa, cya = (bbox_a[0] + bbox_a[2]) / 2.0, (bbox_a[1] + bbox_a[3]) / 2.0
    cxb, cyb = (bbox_b[0] + bbox_b[2]) / 2.0, (bbox_b[1] + bbox_b[3]) / 2.0
    return round(math.hypot(cxb - cxa, cyb - cya), 4)


def bbox_iou(bbox_a: list[float] | None, bbox_b: list[float] | None) -> float:
    """Compute Intersection over Union (IoU) between two normalized [x0, y0, x1, y1] bounding boxes."""
    if not bbox_a or not bbox_b or len(bbox_a) != 4 or len(bbox_b) != 4:
        return 0.0
    ix0 = max(float(bbox_a[0]), float(bbox_b[0]))
    iy0 = max(float(bbox_a[1]), float(bbox_b[1]))
    ix1 = min(float(bbox_a[2]), float(bbox_b[2]))
    iy1 = min(float(bbox_a[3]), float(bbox_b[3]))
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area_a = max(0.0, (float(bbox_a[2]) - float(bbox_a[0])) * (float(bbox_a[3]) - float(bbox_a[1])))
    area_b = max(0.0, (float(bbox_b[2]) - float(bbox_b[0])) * (float(bbox_b[3]) - float(bbox_b[1])))
    union = area_a + area_b - inter
    return round(inter / union, 4) if union > 1e-8 else 0.0


def compute_v4_min_duration(caption: str, *, is_opening: bool = False, is_punchline: bool = False,
                            pacing: str = "standard", jump_distance: float = 0.0,
                            jump_threshold: float = 0.45, jump_buffer: float = 0.2) -> float:
    """V4 Hard-Floor Pacing Timer: minimum exposure duration (min_duration_sec) by char count, line count, and jump."""
    chars = visible_char_count(caption)
    lines = visible_line_count(caption)
    if is_punchline or pacing == "climax_hold":
        base_min = 3.2
    elif is_opening or pacing == "hook_standard":
        base_min = 2.0
    elif pacing == "fast_montage":
        base_min = 1.3
    elif lines >= 2:
        base_min = 3.0 if chars >= 18 else 2.6
    else:
        base_min = 2.2 if chars >= 11 else 1.3
    if lines >= 2 and jump_distance >= jump_threshold and not is_opening and not is_punchline:
        base_min = round(base_min + jump_buffer, 2)
    return round(base_min, 2)


def compute_dynamic_duration(caption: str, weight: float = 1.0, pacing: str = "standard") -> float:
    """Module 3 (V3/V4): Compute dynamic exposure duration by pacing curve."""
    chars = visible_char_count(caption)
    lines = visible_line_count(caption)
    if pacing == "fast_montage":
        base = 1.3 + max(0, chars - 4) * 0.065 * float(weight)
        return round(min(1.7, max(1.3, base)), 2)
    if pacing == "climax_hold":
        base = 3.2 + max(0, chars - 10) * 0.06 * float(weight)
        return round(min(4.0, max(3.2, base)), 2)
    if pacing == "hook_standard":
        base = 2.1 + max(0, chars - 6) * 0.07 * float(weight)
        return round(min(2.6, max(2.0, base)), 2)
    if lines >= 2:
        floor = 3.0 if chars >= 18 else 2.6
        base = floor + 0.15 + max(0, chars - 14) * 0.05 * float(weight)
        return round(min(3.7, max(floor, base)), 2)
    base = 2.2 + max(0, chars - 9) * 0.08 * float(weight)
    return round(min(2.9, max(2.0, base)), 2)


def preprocess_artwork_4k(project_path, target_long_edge=3840, preserve_grain=True, grain_strength=0.016):
    """Module 1: 4K Super-Resolution Upscaling + Original Paper/Film Grain Preservation Filter."""
    from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps
    project, root = load_project(project_path)
    art = project.get("artwork", {})
    img_info = art.get("image", {})
    src_path = local_path(root, img_info.get("path", ""))
    if not src_path.is_file():
        raise ValueError(f"Artwork image not found: {src_path}")
    orig_sha = sha256(src_path)
    with Image.open(src_path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        orig_w, orig_h = im.size
        long_edge = max(orig_w, orig_h)
        if long_edge < target_long_edge:
            scale = target_long_edge / float(long_edge)
            new_w = int(round(orig_w * scale))
            new_h = int(round(orig_h * scale))
            # Multi-stage high-precision Lanczos + edge micro-contrast restoration
            upscaled = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
            upscaled = upscaled.filter(ImageFilter.UnsharpMask(radius=1.35, percent=115, threshold=2))
            upscaled = ImageEnhance.Contrast(upscaled).enhance(1.02)
        else:
            upscaled = im.copy()
            new_w, new_h = upscaled.size

        if preserve_grain:
            # Deterministic fine paper/film grain tile seeded from original SHA-256
            rng = random.Random(int(orig_sha[:16], 16))
            tile_size = 256
            amp = max(2, min(14, int(round(255 * grain_strength))))
            grain_bytes = bytearray(
                max(0, min(255, 128 + rng.randint(-amp, amp)))
                for _ in range(tile_size * tile_size)
            )
            grain_tile = Image.frombytes("L", (tile_size, tile_size), bytes(grain_bytes))
            grain_tile = grain_tile.filter(ImageFilter.GaussianBlur(radius=0.55))
            grain_layer = Image.new("L", (new_w, new_h))
            for y in range(0, new_h, tile_size):
                for x in range(0, new_w, tile_size):
                    grain_layer.paste(grain_tile, (x, y))
            grain_rgb = Image.merge("RGB", (grain_layer, grain_layer, grain_layer))
            upscaled = ImageChops.overlay(upscaled, grain_rgb)

        out_rel = Path("media/artwork/artwork_4k.png")
        out_abs = (root / out_rel).resolve()
        out_abs.parent.mkdir(parents=True, exist_ok=True)
        upscaled.save(out_abs, format="PNG")

    new_sha = sha256(out_abs)
    preprocess_meta = art.get("preprocess", {})
    if not preprocess_meta.get("original_sha256"):
        preprocess_meta = {
            "upscaled_4k": True,
            "preserve_grain": bool(preserve_grain),
            "target_long_edge": int(target_long_edge),
            "original_path": img_info.get("path"),
            "original_sha256": orig_sha,
            "original_width": orig_w,
            "original_height": orig_h,
        }
    else:
        preprocess_meta["upscaled_4k"] = True
        preprocess_meta["preserve_grain"] = bool(preserve_grain)
        preprocess_meta["target_long_edge"] = int(target_long_edge)

    art["preprocess"] = preprocess_meta
    old_sha = img_info.get("sha256")
    art["image"] = {
        "path": str(out_rel).replace("\\", "/"),
        "sha256": new_sha,
        "width": new_w,
        "height": new_h,
        "encoded_width": new_w,
        "encoded_height": new_h,
        "exif_orientation": 1,
        "format": "PNG",
    }
    policy = project.get("reviews", {}).get("policy", {})
    if isinstance(policy, dict) and policy.get("image_sha256") in {old_sha, orig_sha}:
        policy["image_sha256"] = new_sha
    save_json(project_path, project)
    return {
        "ok": True,
        "command": "preprocess-art",
        "path": str(out_abs),
        "sha256": new_sha,
        "original_size": [orig_w, orig_h],
        "upscaled_size": [new_w, new_h],
        "preserve_grain": bool(preserve_grain),
    }


def _normalize_project(project):
    """Normalize V6.0/V6.1/V6.2 projects into internal structures while preserving 100% V5.2 & V6.1 backward compatibility."""
    if not isinstance(project, dict):
        return project

    raw_sv = project.get("schema_version", 1)
    try:
        sv_num = float(str(raw_sv).strip())
    except (TypeError, ValueError):
        sv_num = 1.0
    is_v62 = (sv_num >= 6.2)

    cat = str(project.get("category") or "painting").strip().lower()
    raw_nm = str(project.get("narrative_mode") or "").strip().lower()
    if sv_num <= 6.1:
        if not raw_nm or raw_nm == "auto":
            project["narrative_mode"] = "mystery_hook"
    else:
        if not raw_nm or raw_nm == "auto":
            project["narrative_mode"] = "lyrical_cinema" if cat in LYRICAL_DEFAULT_CATEGORIES else "mystery_hook"

    narrative_mode = str(project.get("narrative_mode") or "mystery_hook").strip().lower()
    is_lyrical = (narrative_mode == "lyrical_cinema")

    raw_pacing = str(project.get("pacing_mode") or "").strip().lower()
    if is_lyrical and is_v62 and raw_pacing in ("", "auto"):
        project["pacing_mode"] = "story_first"
    elif raw_pacing in ("", "auto"):
        project["pacing_mode"] = "auto_tier"

    ending_cfg = project.get("ending")
    if isinstance(ending_cfg, dict):
        if not project.get("ending_mode") and ending_cfg.get("mode"):
            project["ending_mode"] = ending_cfg["mode"]
        if "loop_crossfade_sec" not in project and "loop_crossfade_sec" in ending_cfg:
            project["loop_crossfade_sec"] = ending_cfg["loop_crossfade_sec"]
    if is_lyrical and is_v62 and not project.get("ending_mode"):
        project["ending_mode"] = "gallery_linger"

    # Sync audio.bgm_path -> music.path when music.path is omitted in V6.2 schema
    audio_cfg = project.get("audio")
    if isinstance(audio_cfg, dict) and audio_cfg.get("bgm_path"):
        music_cfg = project.setdefault("music", {})
        if isinstance(music_cfg, dict) and not music_cfg.get("path"):
            music_cfg["path"] = audio_cfg["bgm_path"]

    v6_cuts = project.get("cuts")
    if isinstance(v6_cuts, list) and v6_cuts:
        out = project.setdefault("output", {})
        if isinstance(out, dict):
            out.setdefault("max_upscale", 3.8 if is_v62 else 1.65)
            out.setdefault("background", "#101014")
        story = project.setdefault("story", {})
        if not story.get("cuts"):
            research = project.setdefault("research", {})
            pts = research.setdefault("points", [])
            existing_ids = {p.get("id") for p in pts if isinstance(p, dict)}
            norm_cuts = []
            for idx, c in enumerate(v6_cuts, 1):
                if not isinstance(c, dict):
                    continue
                cid = str(c.get("id") or f"cut_{idx:02d}")
                roi = c.get("roi")
                if isinstance(roi, (list, tuple)) and len(roi) == 4 and cid not in existing_ids:
                    vnote = str(c.get("visual_note") or c.get("detail_tag") or c.get("subtitle_ko") or c.get("caption") or f"V6 ROI {cid}").strip()
                    pts.append({"id": cid, "bbox": [float(v) for v in roi], "visual_note": vnote, "claim_ids": c.get("claim_ids") or []})
                    existing_ids.add(cid)
                elif isinstance(c.get("viewport_spec"), dict) and cid not in existing_ids:
                    vs = c["viewport_spec"]
                    cx = float(vs.get("cx", vs.get("cx_start", 0.5)))
                    cy = float(vs.get("cy", vs.get("cy_start", 0.5)))
                    vw = max(0.10, min(1.0, float(vs.get("vw", 0.45))))
                    vh = min(1.0, vw * 1.2)
                    bx0 = max(0.0, min(1.0 - vw, cx - vw / 2.0))
                    by0 = max(0.0, min(1.0 - vh, cy - vh / 2.0))
                    vnote = str(c.get("visual_note") or c.get("detail_tag") or c.get("subtitle_ko") or c.get("caption") or f"V6.2 viewport {cid}").strip()
                    pts.append({
                        "id": cid,
                        "bbox": [round(bx0, 4), round(by0, 4), round(bx0 + vw, 4), round(by0 + vh, 4)],
                        "visual_note": vnote,
                        "claim_ids": c.get("claim_ids") or [],
                    })
                    existing_ids.add(cid)
                elif cid not in existing_ids:
                    vnote = str(c.get("visual_note") or c.get("detail_tag") or c.get("subtitle_ko") or c.get("caption") or f"V6.2 fullshot {cid}").strip()
                    pts.append({
                        "id": cid,
                        "bbox": [0.0, 0.0, 1.0, 1.0],
                        "visual_note": vnote,
                        "claim_ids": c.get("claim_ids") or [],
                    })
                    existing_ids.add(cid)
                nc = dict(c)
                nc.setdefault("id", cid)
                nc.setdefault("point_id", cid)
                nc.setdefault("crop_scale", 1.0)
                if "duration" not in nc and "duration_sec" in nc:
                    nc["duration"] = nc["duration_sec"]
                if "caption" not in nc:
                    lang = str(project.get("language", "ko"))
                    if f"subtitle_{lang}" in nc:
                        nc["caption"] = nc[f"subtitle_{lang}"]
                    elif "subtitle_ko" in nc:
                        nc["caption"] = nc["subtitle_ko"]
                    elif "subtitle_en" in nc:
                        nc["caption"] = nc["subtitle_en"]
                    else:
                        nc["caption"] = ""
                norm_cuts.append(nc)
            story["cuts"] = norm_cuts
        if not isinstance(story.get("ending"), dict):
            em_norm = str(project.get("ending_mode") or (ending_cfg.get("mode") if isinstance(ending_cfg, dict) else "") or "")
            if em_norm == "gallery_linger":
                gl_dur = float(ending_cfg.get("duration_sec", 7.5)) if isinstance(ending_cfg, dict) else 7.5
                gl_bg = str(ending_cfg.get("bg_color", "#F7F5F0")) if isinstance(ending_cfg, dict) else "#F7F5F0"
                lang = str(project.get("language", "ko"))
                p_lines = (ending_cfg.get(f"plaque_lines_{lang}") or ending_cfg.get("plaque_lines_ko") or []) if isinstance(ending_cfg, dict) else []
                art_m = project.get("artwork", {}) if isinstance(project.get("artwork"), dict) else {}
                plaque_dict = {
                    "title_year": str(p_lines[0]).strip() if len(p_lines) >= 1 else f"{art_m.get('title', '')} ({art_m.get('date_display', '')})".strip(),
                    "creator": str(p_lines[1]).strip() if len(p_lines) >= 2 else str(art_m.get("artist", "")).strip(),
                    "collection_or_publisher": str(p_lines[2]).strip() if len(p_lines) >= 3 else str(art_m.get("collection_or_publisher", "")).strip(),
                }
                story["ending"] = {
                    "style": "white_archive",
                    "duration": gl_dur,
                    "background": gl_bg,
                    "archive_plaque": plaque_dict,
                    "claim_ids": ending_cfg.get("claim_ids", []) if isinstance(ending_cfg, dict) else [],
                }
            else:
                pm_norm = str(project.get("pacing_mode") or "auto_tier")
                is_short_tier = pm_norm == "viral_short" or (pm_norm == "auto_tier" and resolve_content_tier(project) == "tier0")
                def_stamp = 2.7 if is_short_tier else 3.0
                stamp_dur = float(ending_cfg.get("stamp_duration_sec", def_stamp)) if isinstance(ending_cfg, dict) else def_stamp
                story["ending"] = {"style": "white_archive", "duration": stamp_dur, "archive_plaque": {}}
    return project


_normalize_v6_project = _normalize_project


def geometry_errors(p):
    _normalize_project(p)
    errors = []
    raw_schema = p.get("schema_version", 1)
    if raw_schema not in {1, 2, 3, 4, 5, "5.0", 5.2, "5.2", 6, "6.0", 6.1, "6.1", 6.2, "6.2"}:
        errors.append("schema_version must be 1, 2, 3, 4, 5.0, 5.2, 6.0, 6.1, or 6.2")
        schema_v = 4
    else:
        s_str = str(raw_schema)
        schema_v = 6 if s_str.startswith("6") else (5 if s_str.startswith("5") else int(raw_schema))
    is_lyrical_geom = (str(p.get("narrative_mode") or "").strip().lower() == "lyrical_cinema")
    out = p.get("output", {})
    if not isinstance(out, dict):
        return ["output must be an object"]
    if (out.get("width"), out.get("height")) != (1080, 1920):
        errors.append("Final output must be 1080x1920; render --preview scales internally")
    if out.get("fps") not in {24, 25, 30, 60}:
        errors.append("fps must be 24, 25, 30 or 60")
    if not number(out.get("font_size")) or not 42 <= out.get("font_size", 0) <= 96:
        errors.append("font_size must be between 42 and 96 at 1080 width")
    if 4 <= schema_v < 6 and number(out.get("font_size")) and out.get("font_size", 0) < 64:
        errors.append("V4 mobile-first subtitle policy requires output.font_size >= 64px (64..74px recommended)")
    max_up_cap = 3.8 if schema_v >= 6 else 2.5
    if not number(out.get("max_upscale")) or not 1 <= out.get("max_upscale", 0) <= max_up_cap:
        errors.append(f"max_upscale must be between 1 and {max_up_cap}; run preprocess-art 4K upscaling instead of excessive enlargement")
    box = out.get("caption_box")
    if not isinstance(box, list) or len(box) != 4 or not all(number(n) for n in box):
        errors.append("caption_box must contain four pixel coordinates")
    elif not (40 <= box[0] < box[2] <= 1040 and 180 <= box[1] < box[3] <= 1700):
        errors.append("caption_box exceeds UI margins (x 40..1040, y 180..1700)")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(out.get("background", ""))):
        errors.append("background must be #RRGGBB")
    research = p.get("research", {})
    story = p.get("story", {})
    if not isinstance(research, dict) or not isinstance(story, dict):
        return errors + ["research and story must be objects"]
    points = research.get("points", [])
    cuts = story.get("cuts", [])
    max_points = 20 if schema_v in {3, 4, 5, 6} else (7 if schema_v == 2 else 5)
    max_cuts = 20 if schema_v in {3, 4, 5, 6} else max_points
    if not isinstance(points, list) or not 3 <= len(points) <= max_points:
        errors.append(f"Choose 3 to {max_points} visual points")
        points = points if isinstance(points, list) else []
    ids = []
    point_map = {}
    for i, point in enumerate(points):
        if not isinstance(point, dict):
            errors.append(f"point {i} must be an object")
            continue
        pid = point.get("id")
        if not isinstance(pid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", pid) or pid in {"ending", "punchline"}:
            errors.append(f"point {i} has invalid id")
        ids.append(pid)
        point_map[pid] = point
        bbox = point.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4 or not all(number(n) for n in bbox):
            errors.append(f"{pid}: bbox must be [x0,y0,x1,y1]")
        elif not (0 <= bbox[0] < bbox[2] <= 1 and 0 <= bbox[1] < bbox[3] <= 1):
            errors.append(f"{pid}: bbox must be ordered and within [0,1]")
        if not point.get("visual_note"):
            errors.append(f"{pid}: record a defensible visual observation")
    if len(set(str(x) for x in ids)) != len(ids):
        errors.append("Duplicate point IDs")
    if not isinstance(cuts, list) or not 3 <= len(cuts) <= max_cuts:
        errors.append(f"Story needs 3 to {max_cuts} cuts followed by the reveal")
        cuts = cuts if isinstance(cuts, list) else []

    punchline = story.get("punchline")
    has_punchline = isinstance(punchline, dict) and bool(punchline.get("enabled"))
    if schema_v in {3, 4}:
        ca = p.get("complexity_analysis")
        if not isinstance(ca, dict):
            errors.append(f"V{schema_v} requires top-level complexity_analysis object")
        else:
            vs, ns = ca.get("visual_score"), ca.get("narrative_score")
            if not (isinstance(vs, int) and 1 <= vs <= 5):
                errors.append("complexity_analysis.visual_score must be an integer 1..5")
            if not (isinstance(ns, int) and 1 <= ns <= 5):
                errors.append("complexity_analysis.narrative_score must be an integer 1..5")
            if ca.get("tier") not in VALID_TIERS:
                errors.append(f"complexity_analysis.tier must be one of {sorted(VALID_TIERS)}")
            rec_range = ca.get("recommended_cut_range")
            sel_count = ca.get("selected_cut_count")
            actual_scene_count = len(cuts) + (1 if has_punchline else 0)
            if (not isinstance(rec_range, list) or len(rec_range) != 2
                    or not all(isinstance(x, int) for x in rec_range) or rec_range[0] > rec_range[1]):
                errors.append("complexity_analysis.recommended_cut_range must be [min_cuts, max_cuts]")
            elif not (isinstance(sel_count, int) and rec_range[0] <= sel_count <= rec_range[1]):
                errors.append("complexity_analysis.selected_cut_count must lie within recommended_cut_range")
            if isinstance(sel_count, int) and sel_count not in {len(cuts), actual_scene_count}:
                errors.append(f"complexity_analysis.selected_cut_count ({sel_count}) does not match actual scene count ({actual_scene_count} with punchline or {len(cuts)} detail cuts)")
            if not ca.get("rationale"):
                errors.append("complexity_analysis.rationale is required")
            if schema_v == 4:
                vf = ca.get("visual_factors", {}) if isinstance(ca.get("visual_factors"), dict) else {}
                nf = ca.get("narrative_factors", {}) if isinstance(ca.get("narrative_factors"), dict) else {}
                distinct_subjects = int(vf.get("distinct_subjects", 0) or 0)
                indep_groups = int(vf.get("independent_character_groups", 0) or 0)
                must_claims_cnt = int(nf.get("must_include_claims_count", 0) or 0)
                contrast_axes = int(nf.get("contrast_or_twist_axes", 0) or 0)
                if (distinct_subjects >= 10 or indep_groups >= 3) and vs != 5:
                    errors.append(f"V4.1 Quantitative Auto-Promotion violation: distinct_subjects={distinct_subjects}, independent_character_groups={indep_groups} requires visual_score == 5 (got {vs})")
                elif 7 <= distinct_subjects <= 9 and isinstance(vs, int) and vs < 4:
                    errors.append(f"V4.1 Quantitative Auto-Promotion violation: distinct_subjects={distinct_subjects} requires visual_score >= 4 (got {vs})")
                if (must_claims_cnt >= 11 or contrast_axes >= 3) and ns != 5:
                    errors.append(f"V4.1 Quantitative Auto-Promotion violation: must_include_claims_count={must_claims_cnt}, contrast_or_twist_axes={contrast_axes} requires narrative_score == 5 (got {ns})")
                elif 8 <= must_claims_cnt <= 10 and isinstance(ns, int) and ns < 4:
                    errors.append(f"V4.1 Quantitative Auto-Promotion violation: must_include_claims_count={must_claims_cnt} requires narrative_score >= 4 (got {ns})")
                if isinstance(vs, int) and isinstance(ns, int):
                    score_sum = vs + ns
                    max_score = max(vs, ns)
                    if score_sum >= 9 or max_score == 5:
                        exp_tier, min_c, max_c, min_b = "tier3_epic", 13, 20, 38.0
                    elif score_sum >= 6 or max_score == 4:
                        exp_tier, min_c, max_c, min_b = "tier2_composite", 8, 12, 24.0
                    else:
                        exp_tier, min_c, max_c, min_b = "tier1_concise", 5, 7, 16.0
                    tier = ca.get("tier")
                    if tier != exp_tier:
                        errors.append(f"V4.1 Deterministic Tier violation: visual_score={vs}, narrative_score={ns} (sum={score_sum}, max={max_score}) requires tier={exp_tier!r}, got {tier!r}")
                    if isinstance(sel_count, int) and not (min_c <= sel_count <= max_c):
                        errors.append(f"V4.1 Deterministic Cut Range violation: {exp_tier} requires {min_c}..{max_c} cuts, got selected_cut_count={sel_count}")
                    t_buildup = ca.get("target_buildup_sec", 0)
                    if number(t_buildup) and t_buildup < min_b:
                        errors.append(f"V4.1 Readability/Tier Buildup Gate violation: {exp_tier} target_buildup_sec ({t_buildup}s) cannot be < {min_b}s")
                    if exp_tier == "tier3_epic" and (distinct_subjects >= 10 or indep_groups >= 3):
                        zones = vf.get("covered_spatial_zones", [])
                        if not isinstance(zones, list) or len(zones) < 4:
                            errors.append("V4.1 Ensemble Panorama Gate: tier3_epic ensemble works require visual_factors.covered_spatial_zones covering left, center, and right groups (>=4 zones)")

    rp = p.get("readability_policy", {}) if isinstance(p.get("readability_policy"), dict) else {}
    if schema_v == 4 and not rp:
        errors.append("V4 requires top-level readability_policy object")
    sub_style = rp.get("subtitle_style", {}) if isinstance(rp.get("subtitle_style"), dict) else {}
    if schema_v == 4 and sub_style.get("adaptive_scrim") not in {None, "off", False}:
        errors.append("V4.3 No-Scrim Gate: readability_policy.subtitle_style.adaptive_scrim must be 'off' (background shadow band under subtitles is prohibited)")
    enforce_floor = (schema_v == 4) or bool(rp.get("enforce_duration_floor", False))
    fast_max_chars = int(rp.get("fast_montage_max_chars", 10))
    fast_max_lines = int(rp.get("fast_montage_max_lines", 1))
    max_two_line_ratio = float(rp.get("max_two_line_ratio", 0.50))
    max_consec_two_line = int(rp.get("max_consecutive_two_line", 2))
    jump_thresh = float(rp.get("jump_buffer_threshold", 0.45))
    jump_buf = float(rp.get("jump_buffer_sec", 0.2))
    max_adj_iou = float(rp.get("max_adjacent_iou", 0.55))
    def_trans = rp.get("default_transition", "dissolve" if schema_v == 4 else "cut")
    def_trans_sec = float(rp.get("default_transition_seconds", 0.22 if def_trans == "dissolve" else 0.0))

    enforce_v2_limits = bool(story.get("enforce_v2_limits", schema_v in {2, 3, 4}))
    total = 0.0
    used = []
    allow_multi_beat = (schema_v in {3, 4})
    two_line_count = 0
    consec_two_line = 0
    prev_bbox = None
    prev_scale = None
    for i, cut in enumerate(cuts):
        if not isinstance(cut, dict):
            errors.append(f"cut {i} must be an object")
            continue
        pid = cut.get("point_id")
        used.append(pid)
        if pid not in ids:
            errors.append(f"cut {i}: unknown point")
        curr_bbox = point_map.get(pid, {}).get("bbox")
        curr_scale = float(cut.get("crop_scale", cut.get("zoom_start", 1.0))) if number(cut.get("crop_scale", cut.get("zoom_start", 1.0))) else 1.0
        jump_dist = roi_center_distance(prev_bbox, curr_bbox) if i > 0 else 0.0
        if schema_v == 4 and i > 0 and curr_bbox and prev_bbox:
            adj_iou = bbox_iou(prev_bbox, curr_bbox)
            scale_diff = abs(curr_scale - (prev_scale or 1.0))
            if adj_iou >= max_adj_iou and cut.get("cut_type") not in {"multi_beat_step_in", "static_rhythm_cut", "anchor_half_pullback"} and scale_diff < 0.22:
                errors.append(
                    f"cut {i} ({cut.get('id', pid)}): V4.3 Seamless Transition Gate — adjacent ROI overlaps too closely with previous cut "
                    f"(IoU={adj_iou:.2f} >= {max_adj_iou:.2f}, scale_diff={scale_diff:.2f}), causing an unnatural jump-cut stutter. "
                    "Move to a distinct visual subject/region or use a clear scale change."
                )
        prev_bbox = curr_bbox
        prev_scale = curr_scale
        if cut.get("cut_type") is not None and cut.get("cut_type") not in VALID_CUT_TYPES:
            errors.append(f"cut {i}: invalid cut_type {cut.get('cut_type')!r}")
        pacing = cut.get("pacing", "standard")
        if pacing not in VALID_PACINGS:
            errors.append(f"cut {i}: invalid pacing {pacing!r}")
        caption = cut.get("caption", "")
        is_breathing = is_lyrical_geom and (bool(cut.get("breathing_cut")) or (isinstance(caption, str) and not caption.strip()))
        is_climax_cut = is_lyrical_geom and (
            cut.get("cut_type") == "climax_fullshot" or str(cut.get("arc_stage") or "") in ("grace_or_core", "climax")
        )
        max_cap_lines = 3 if is_climax_cut else 2
        if is_breathing:
            pass
        elif not isinstance(caption, str) or not caption.strip() or len(caption.splitlines()) > max_cap_lines:
            errors.append(f"cut {i}: require a nonempty caption with at most {max_cap_lines} lines")
        else:
            errors.extend(validate_semantic_tags(caption))
            chars = visible_char_count(caption)
            lines = visible_line_count(caption)
            if lines >= 2:
                two_line_count += 1
                consec_two_line += 1
                if enforce_floor and consec_two_line > max_consec_two_line:
                    errors.append(f"cut {i}: V4 readability rhythm violation — more than {max_consec_two_line} consecutive 2-line captions")
            else:
                consec_two_line = 0
            if enforce_v2_limits:
                if i == 0 and (chars > 12 or (schema_v == 4 and lines > 1)):
                    errors.append(f"cut 0 (opening hook): visible length is {chars} chars ({lines} lines); V4 requires 1 line <= 12 chars (including spaces)")
                elif chars > 22:
                    errors.append(f"cut {i}: visible length is {chars} chars; requires <= 22 chars (including spaces)")
            if enforce_floor and pacing == "fast_montage":
                if chars > fast_max_chars or lines > fast_max_lines:
                    errors.append(f"cut {i}: V4 fast_montage violation — caption has {chars} chars and {lines} lines (fast_montage allows max {fast_max_lines} line and <= {fast_max_chars} chars)")

        duration = cut.get("duration")
        if duration == "auto" or (story.get("auto_duration") and duration is None):
            duration = compute_dynamic_duration(caption if isinstance(caption, str) else "", cut.get("weight", 1.0), pacing)
        if not number(duration) or not 1.0 <= duration <= 60:
            errors.append(f"cut {i}: duration must be 1..60 seconds (or 'auto')")
        else:
            if enforce_floor and isinstance(caption, str) and caption.strip():
                min_d = compute_v4_min_duration(caption, is_opening=(i == 0), is_punchline=False,
                                                pacing=pacing, jump_distance=jump_dist,
                                                jump_threshold=jump_thresh, jump_buffer=jump_buf)
                if float(duration) + 1e-4 < min_d:
                    errors.append(f"cut {i} ({cut.get('id', pid)}): V4 Hard-Floor violation — duration {duration}s < min_duration_sec {min_d}s ({visible_char_count(caption)} chars, {visible_line_count(caption)} lines, jump={jump_dist})")
            total += float(duration)

        if "crop_scale" in cut:
            if not number(cut["crop_scale"]) or not 0.7 <= cut["crop_scale"] <= 2.2:
                errors.append(f"cut {i}: crop_scale must be 0.7..2.2")
            if any(key in cut for key in ("zoom_start", "zoom_end")):
                errors.append(f"cut {i}: use crop_scale alone; remove legacy zoom_start/zoom_end")
        else:
            if not number(cut.get("zoom_start")) or not 0.7 <= cut.get("zoom_start", 0) <= 2.2:
                errors.append(f"cut {i}: crop_scale must be 0.7..2.2")
        if "micro_zoom" in cut:
            mz = cut["micro_zoom"]
            if not number(mz) or not 1.0 <= mz <= 1.04:
                errors.append(f"cut {i}: micro_zoom must be between 1.0 and 1.03 (100% to 103%)")
        trans = cut.get("transition", "cut")
        seconds = cut.get("transition_seconds", 0.25 if trans == "dip_to_black" else 0)
        if trans not in {"cut", "hard_cut", "dissolve", "dip_to_black", "crossfade"}:
            errors.append(f"cut {i}: unsupported transition")
        elif not number(seconds) or (trans in {"cut", "hard_cut"} and seconds != 0) or (trans in {"dissolve", "dip_to_black", "crossfade"} and not 0.0 <= seconds <= 0.6):
            errors.append(f"cut {i}: transition duration must be 0 (cut/hard_cut) or 0.15..0.6 (dissolve/dip_to_black)")
        if i == 0 and trans not in {"cut", "hard_cut"}:
            errors.append("The first segment must use a cut/hard_cut transition")
    if allow_multi_beat:
        if set(str(x) for x in used) != set(str(x) for x in ids):
            errors.append("Every research point must be used at least once")
    else:
        if sorted(str(x) for x in used) != sorted(str(x) for x in ids):
            errors.append("Each point must be used exactly once")

    if isinstance(punchline, dict) and punchline.get("enabled"):
        p_dur = punchline.get("duration", 3.2)
        if not number(p_dur) or not 1.5 <= p_dur <= 12:
            errors.append("punchline.duration must be 1.5..12 seconds")
        else:
            if enforce_floor and float(p_dur) + 1e-4 < 3.2:
                errors.append(f"punchline: V4 Hard-Floor violation — duration {p_dur}s < 3.2s minimum climax hold")
            total += float(p_dur)
        p_cap = punchline.get("caption", "")
        if not isinstance(p_cap, str) or not p_cap.strip() or len(p_cap.splitlines()) > 2:
            errors.append("punchline needs a nonempty literary caption with at most two lines")
        else:
            errors.extend(validate_semantic_tags(p_cap))
            p_lines = visible_line_count(p_cap)
            if p_lines >= 2:
                two_line_count += 1
                consec_two_line += 1
                if enforce_floor and consec_two_line > max_consec_two_line:
                    errors.append(f"punchline: V4 readability rhythm violation — more than {max_consec_two_line} consecutive 2-line captions")
            if enforce_v2_limits:
                p_chars = visible_char_count(p_cap)
                max_p_chars = 22 if schema_v in {3, 4} else 28
                if p_chars > max_p_chars:
                    errors.append(f"punchline: visible length is {p_chars} chars; keep punchline concise (<= {max_p_chars} chars)")

    total_main_scenes = len(cuts) + (1 if has_punchline else 0)
    if enforce_floor and total_main_scenes > 0:
        ratio = two_line_count / float(total_main_scenes)
        if ratio > max_two_line_ratio + 1e-6:
            errors.append(f"V4 readability density quota exceeded: 2-line captions are {two_line_count}/{total_main_scenes} ({ratio:.1%}), exceeding max_two_line_ratio ({max_two_line_ratio:.0%})")

    end = story.get("ending", {})
    if not isinstance(end, dict):
        return errors + ["ending must be an object"]
    ending_mode_geom = str(p.get("ending_mode") or (p.get("ending") or {}).get("mode") or "")
    min_end_dur = 2.5 if ending_mode_geom == "stamp_loop" else 2.0
    if not number(end.get("duration")) or not min_end_dur <= end.get("duration", 0) <= 15:
        errors.append(f"Ending duration must be {min_end_dur:g}..15 seconds")
    else:
        total += float(end["duration"])
    end_style = end.get("style", "full")
    if end_style == "white_archive":
        plaque = end.get("archive_plaque", {})
        if not isinstance(plaque, dict) or not plaque.get("title_year") or not plaque.get("creator"):
            errors.append("white_archive ending requires archive_plaque with at least title_year and creator")
    else:
        if not isinstance(end.get("caption"), str) or not end.get("caption", "").strip() or len(end.get("caption", "").splitlines()) > 2:
            errors.append("Ending needs a nonempty caption with at most two lines")
    if total > 180:
        errors.append("Timeline exceeds the current 180-second Shorts limit")
    return errors


def exact_9x16_rect(cx, cy, vw, iw, ih, ow, oh, allow_edge_pad=False):
    """Build a 9:16 viewport from normalized center (cx, cy) and width vw (clamped to [0,1] unless allow_edge_pad)."""
    vw_c = max(0.09, min(1.0, float(vw)))
    vh_c = vw_c * (iw / float(ih)) / (ow / float(oh))
    if vh_c > 1.0:
        vh_c = 1.0
        vw_c = vh_c * (ow / float(oh)) / (iw / float(ih))
    x0 = max(0.0, min(1.0 - vw_c, float(cx) - vw_c / 2.0))
    if allow_edge_pad:
        y0 = float(cy) - vh_c / 2.0
    else:
        y0 = max(0.0, min(1.0 - vh_c, float(cy) - vh_c / 2.0))
    return [x0, y0, x0 + vw_c, y0 + vh_c]


def point_rect(bbox, iw, ih, ow, oh, crop_scale):
    x0, y0, x1, y1 = bbox
    bbox_cx, bbox_cy = (x0 + x1) * iw / 2.0, (y0 + y1) * ih / 2.0
    ratio = ow / float(oh)
    cw = max((x1 - x0) * iw, (y1 - y0) * ih * ratio) * 1.15 / max(0.35, float(crop_scale))
    ch = cw / ratio
    cx = min(max(bbox_cx, cw / 2.0), iw - cw / 2.0) if cw <= iw else iw / 2.0
    if ch <= ih:
        # Strict boundary clamping: detail ROIs must never exceed [0.0, 1.0] (zero out-of-bounds black bars).
        # Shift cy down slightly when possible to give upper-middle headroom above the default subtitle box.
        desired_cy = bbox_cy + 0.08 * ch
        min_cy = ch / 2.0
        max_cy = ih - ch / 2.0
        cy = min(max(desired_cy, min_cy), max_cy)
        if (cy - ch / 2.0) > y0 * ih - 0.02 * ch:
            cy = max(min_cy, min(max_cy, (y0 * ih - 0.02 * ch) + ch / 2.0))
    else:
        cy = ih / 2.0
    return [(cx - cw / 2.0) / iw, (cy - ch / 2.0) / ih,
            (cx + cw / 2.0) / iw, (cy + ch / 2.0) / ih]


def full_rect(iw, ih, ow, oh):
    width = max(float(iw), ih * ow / oh)
    height = width * oh / ow
    return [0.5 - width / iw / 2, 0.5 - height / ih / 2,
            0.5 + width / iw / 2, 0.5 + height / ih / 2]


def compile_timeline(project, root):
    from PIL import Image, ImageOps
    errors = geometry_errors(project)
    if errors:
        raise ValueError("; ".join(errors))
    out = project["output"]
    image_path = local_path(root, project["artwork"]["image"]["path"])
    with Image.open(image_path) as im:
        iw, ih = ImageOps.exif_transpose(im).size
    fps, ow, oh = out["fps"], out["width"], out["height"]
    points = {p["id"]: p for p in project["research"]["points"]}
    story = project["story"]
    music = project.get("music", {})
    sync_cfg = music.get("sync", {}) if isinstance(music.get("sync"), dict) else {}
    sync_enabled = bool(sync_cfg.get("enabled", False))

    # Step 1: Collect raw durations and V4 Hard-Floor min_duration_sec for detail cuts + optional Act 3 punchline
    rp = project.get("readability_policy", {}) if isinstance(project.get("readability_policy"), dict) else {}
    enforce_floor = (project.get("schema_version") == 4) or bool(rp.get("enforce_duration_floor", False))
    jump_thresh = float(rp.get("jump_buffer_threshold", 0.45))
    jump_buf = float(rp.get("jump_buffer_sec", 0.2))
    raw_pre_drop = []
    prev_bbox = None
    for idx, cut in enumerate(story["cuts"]):
        dur = cut.get("duration")
        pacing = cut.get("pacing", "standard")
        pid = cut["point_id"]
        curr_bbox = points.get(pid, {}).get("bbox")
        jump_dist = roi_center_distance(prev_bbox, curr_bbox) if idx > 0 else 0.0
        prev_bbox = curr_bbox
        if dur == "auto" or (story.get("auto_duration") and dur is None):
            dur = compute_dynamic_duration(cut.get("caption", ""), cut.get("weight", 1.0), pacing)
        min_d = compute_v4_min_duration(cut.get("caption", ""), is_opening=(idx == 0), is_punchline=False,
                                        pacing=pacing, jump_distance=jump_dist,
                                        jump_threshold=jump_thresh, jump_buffer=jump_buf)
        raw_pre_drop.append({"kind": "detail", "index": idx, "data": cut, "raw_duration": float(dur),
                             "min_duration": min_d, "jump_distance": jump_dist})

    punchline = story.get("punchline")
    has_punchline = isinstance(punchline, dict) and bool(punchline.get("enabled"))
    sync_target = sync_cfg.get("sync_target", "white_archive_ending")
    if has_punchline and sync_target == "white_archive_ending":
        p_dur = punchline.get("duration", 3.2)
        if p_dur == "auto":
            p_dur = compute_dynamic_duration(punchline.get("caption", ""), 1.0, punchline.get("pacing", "climax_hold"))
        p_min_d = compute_v4_min_duration(punchline.get("caption", ""), is_opening=False, is_punchline=True,
                                          pacing=punchline.get("pacing", "climax_hold"))
        raw_pre_drop.append({"kind": "punchline", "index": len(story["cuts"]), "data": punchline,
                             "raw_duration": float(p_dur), "min_duration": p_min_d, "jump_distance": 0.0})

    min_buildup_floor_sec = round(sum(item["min_duration"] for item in raw_pre_drop), 4)

    # Step 2: Module 4 — V4 Readability-Protected Reverse Timeline Scaling for Beat-Drop Sync
    beat_drop_meta = {"enabled": False, "min_buildup_floor_sec": min_buildup_floor_sec}
    if sync_enabled:
        sync_mode = sync_cfg.get("sync_mode", "direct_fit")
        build_ms = float(sync_cfg.get("build_up_start_ms", 0))
        drop_ms = float(sync_cfg.get("drop_timestamp_ms", 20000))
        sub_drop_ms = sync_cfg.get("sub_drop_ms")
        loop_region = sync_cfg.get("build_up_loop_region_ms")
        target_pre_drop_sec = (drop_ms - build_ms) / 1000.0
        if target_pre_drop_sec <= 3.0:
            raise ValueError("music.sync: drop_timestamp_ms - build_up_start_ms must be > 3000 ms")
        if enforce_floor and target_pre_drop_sec + 1e-4 < min_buildup_floor_sec:
            raise ValueError(
                f"V4 Readability Floor Lock refused BGM compression: BGM buildup window is {target_pre_drop_sec:.2f}s "
                f"({build_ms:.0f}ms -> {drop_ms:.0f}ms), which is shorter than min_buildup_floor_sec ({min_buildup_floor_sec:.2f}s). "
                "Select a later drop_timestamp_ms, use loop_extend, or reduce two-line caption density."
            )
        target_frames = max(len(raw_pre_drop), round(target_pre_drop_sec * fps))
        min_frames_list = [max(1, math.ceil(item["min_duration"] * fps)) if enforce_floor else 1 for item in raw_pre_drop]
        if enforce_floor and sum(min_frames_list) > target_frames:
            raise ValueError("Frame-quantized V4 minimum floors exceed target_frames; increase drop_timestamp_ms by at least 100ms")
        raw_sum = sum(item["raw_duration"] for item in raw_pre_drop)
        scale_factor = (target_frames / fps) / max(0.001, raw_sum)
        allocated_frames = [max(min_f, round(item["raw_duration"] * scale_factor * fps))
                            for item, min_f in zip(raw_pre_drop, min_frames_list)]
        # Distribute any rounding remainder without violating min_frames_list
        diff = target_frames - sum(allocated_frames)
        while diff != 0:
            if diff > 0:
                longest_idx = max(range(len(allocated_frames)), key=lambda idx: allocated_frames[idx])
                allocated_frames[longest_idx] += 1
                diff -= 1
            else:
                candidates = [idx for idx in range(len(allocated_frames)) if allocated_frames[idx] > min_frames_list[idx]]
                if not candidates:
                    break
                best_idx = max(candidates, key=lambda idx: allocated_frames[idx] - min_frames_list[idx])
                allocated_frames[best_idx] -= 1
                diff += 1
        for item, f_count in zip(raw_pre_drop, allocated_frames):
            item["frames"] = f_count
        beat_drop_meta = {
            "enabled": True,
            "sync_mode": sync_mode,
            "build_up_start_ms": build_ms,
            "build_up_loop_region_ms": loop_region,
            "sub_drop_ms": sub_drop_ms,
            "drop_timestamp_ms": drop_ms,
            "sync_target": sync_target,
            "min_buildup_floor_sec": min_buildup_floor_sec,
            "target_drop_seconds": round(target_pre_drop_sec, 4),
            "target_drop_frame": target_frames,
            "actual_drop_frame": sum(allocated_frames),
            "actual_drop_seconds": round(sum(allocated_frames) / fps, 4),
            "sync_error_ms": round(abs(sum(allocated_frames) / fps - target_pre_drop_sec) * 1000.0, 2),
        }
    else:
        for item in raw_pre_drop:
            item["frames"] = max(1, round(item["raw_duration"] * fps))

    # If punchline is AT the beat drop instead of before it:
    post_drop_items = []
    if has_punchline and sync_target == "punchline":
        p_frames = max(1, round(float(punchline.get("duration", 3.2)) * fps))
        post_drop_items.append({"kind": "punchline", "index": len(story["cuts"]), "data": punchline, "frames": p_frames})

    segments, cursor, warnings = [], 0, []
    any_micro_zoom = False
    point_counts = {}
    for item in raw_pre_drop + post_drop_items:
        n = item["frames"]
        if item["kind"] == "detail":
            cut = item["data"]
            pid = cut["point_id"]
            point_counts[pid] = point_counts.get(pid, 0) + 1
            seg_id = cut.get("id") or (pid if point_counts[pid] == 1 else f"{pid}_{point_counts[pid]}")
            scale = float(cut.get("crop_scale", cut.get("zoom_start", 1.0)))
            mz = float(cut.get("micro_zoom", 1.0))
            pan_x = float(cut.get("micro_pan_x", 0.0))
            if cut.get("cut_type") == "climax_fullshot":
                start_r = full_rect(iw, ih, ow, oh)
                end_r = list(start_r)
                motion = "none"
            elif isinstance(cut.get("viewport_spec"), dict):
                vs = cut["viewport_spec"]
                s_vw = float(vs.get("vw", 0.45))
                zoom_to_v = float(vs.get("zoom_to", 1.0)) if vs.get("zoom_to") is not None else 1.0
                eff_zoom = max(1.0, zoom_to_v, mz)
                e_vw = float(vs.get("end_vw", s_vw / eff_zoom))
                s_cx = float(vs.get("cx_start", vs.get("cx", 0.5)))
                e_cx = float(vs.get("cx_end", s_cx + pan_x))
                s_cy = float(vs.get("cy_start", vs.get("cy", 0.5)))
                e_cy = float(vs.get("cy_end", s_cy))
                allow_pad = bool(cut.get("allow_edge_pad", False))
                start_r = exact_9x16_rect(s_cx, s_cy, s_vw, iw, ih, ow, oh, allow_edge_pad=allow_pad)
                end_r = exact_9x16_rect(e_cx, e_cy, e_vw, iw, ih, ow, oh, allow_edge_pad=allow_pad)
                motion = "micro_zoom" if any(abs(a - b) > 1e-4 for a, b in zip(start_r, end_r)) else "none"
            else:
                start_r = point_rect(points[pid]["bbox"], iw, ih, ow, oh, scale)
                end_r = point_rect(points[pid]["bbox"], iw, ih, ow, oh, scale * mz) if mz > 1.0001 else list(start_r)
                if abs(pan_x) > 1e-4:
                    rw = end_r[2] - end_r[0]
                    nx0 = max(0.0, min(1.0 - rw, end_r[0] + pan_x))
                    end_r[0], end_r[2] = nx0, nx0 + rw
                motion = "micro_zoom" if (mz > 1.0001 or abs(pan_x) > 1e-4) else "none"
            if motion != "none":
                any_micro_zoom = True
            is_first_seg = (len(segments) == 0)
            is_lyrical_tl = (str(project.get("narrative_mode") or "").strip().lower() == "lyrical_cinema")
            default_tr = ("hard_cut" if is_lyrical_tl else "cut") if is_first_seg else ("hard_cut" if is_lyrical_tl else rp.get("default_transition", "cut"))
            tr_mode = cut.get("transition", default_tr)
            if is_first_seg:
                tr_mode = "hard_cut" if is_lyrical_tl else "cut"
            default_tr_sec = 0.0 if tr_mode in ("cut", "hard_cut") else (0.25 if tr_mode == "dip_to_black" else float(rp.get("default_transition_seconds", 0.22)))
            tr_sec = 0.0 if tr_mode in ("cut", "hard_cut") else float(cut.get("transition_seconds") or default_tr_sec)
            segments.append({
                "id": seg_id, "point_id": pid, "kind": "detail",
                "cut_type": cut.get("cut_type", "detail_roi"),
                "pacing": cut.get("pacing", "standard"),
                "detail_tag": cut.get("detail_tag"),
                "arc_stage": cut.get("arc_stage"),
                "intentional_callback": bool(cut.get("intentional_callback", False)),
                "breathing_cut": bool(cut.get("breathing_cut", False)),
                "start_frame": cursor,
                "frames": n, "start": cursor / fps, "duration": n / fps,
                "min_duration_sec": item.get("min_duration", 1.3),
                "jump_distance": item.get("jump_distance", 0.0),
                "start_rect": list(start_r), "end_rect": list(end_r),
                "caption": cut["caption"], "plain_caption": strip_semantic_tags(cut["caption"]),
                "visible_chars": visible_char_count(cut["caption"]),
                "visible_lines": visible_line_count(cut["caption"]),
                "crop_scale": scale, "micro_zoom": mz, "camera_motion": motion,
                "allow_edge_pad": bool(cut.get("allow_edge_pad", False)),
                "subtitle_y_override": cut.get("subtitle_y_override"),
                "subtitle_pos": cut.get("subtitle_pos"),
                "hide_series_badge": bool(cut.get("hide_series_badge", False)),
                "lock_accent_color": bool(cut.get("lock_accent_color", False)),
                "avoid_poster_text": bool(cut.get("avoid_poster_text", False)),
                "caption_box_override": cut.get("caption_box_override"),
                "sfx_path": cut.get("sfx_path"),
                "sfx_vol": cut.get("sfx_vol"),
                "focus": cut.get("focus"),
                "aha_reveal": cut.get("aha_reveal"),
                "act": cut.get("act"),
                "hook_type": cut.get("hook_type"),
                "kinetic_highlight_delay_sec": cut.get("kinetic_highlight_delay_sec", 0.0 if is_lyrical_tl else 0.25),
                "show_meta_caption": bool(cut.get("show_meta_caption", False)),
                "claim_ids": cut.get("claim_ids") or cut.get("claim_refs", []),
                "transition": tr_mode,
                "transition_frames": round(tr_sec * fps), "hold_frames": n,
            })
        elif item["kind"] == "punchline":
            p_data = item["data"]
            rect = full_rect(iw, ih, ow, oh)
            p_tr = p_data.get("transition", rp.get("default_transition", "cut"))
            p_tr_sec = 0.0 if p_tr == "cut" else float(p_data.get("transition_seconds") or rp.get("default_transition_seconds", 0.25))
            segments.append({
                "id": "punchline", "point_id": "punchline", "kind": "punchline",
                "cut_type": p_data.get("cut_type", "climax_fullshot"),
                "pacing": p_data.get("pacing", "climax_hold"),
                "start_frame": cursor,
                "frames": n, "start": cursor / fps, "duration": n / fps,
                "min_duration_sec": item.get("min_duration", 3.2),
                "jump_distance": 0.0,
                "start_rect": list(rect), "end_rect": list(rect),
                "caption": p_data["caption"], "plain_caption": strip_semantic_tags(p_data["caption"]),
                "visible_chars": visible_char_count(p_data["caption"]),
                "visible_lines": visible_line_count(p_data["caption"]),
                "focus": p_data.get("focus"),
                "show_meta_caption": bool(p_data.get("show_meta_caption", project.get("ending_mode") == "shorts_loop")),
                "camera_motion": "none", "claim_ids": p_data.get("claim_ids") or p_data.get("claim_refs", []),
                "transition": p_tr, "transition_frames": round(p_tr_sec * fps), "hold_frames": n,
            })
        cursor += n

    ending_mode = str(project.get("ending_mode") or (project.get("ending") or {}).get("mode") or "stamp_loop")
    if ending_mode != "shorts_loop":
        end = story["ending"]
        end_opts = project.get("ending_options") if isinstance(project.get("ending_options"), dict) else {}
        ending_v6 = project.get("ending") if isinstance(project.get("ending"), dict) else {}
        if ending_mode == "gallery_linger":
            raw_end_dur = float(ending_v6.get("duration_sec", end.get("duration", 7.5)))
        elif ending_mode == "stamp_loop":
            pm_tl = str(project.get("pacing_mode") or "auto_tier")
            is_short_tl = pm_tl == "viral_short" or (pm_tl == "auto_tier" and resolve_content_tier(project) == "tier0")
            default_stamp_dur = 2.7 if is_short_tl else 3.0
            raw_end_dur = float(ending_v6.get("stamp_duration_sec", end_opts.get("stamp_duration_sec", default_stamp_dur)))
        elif ending_mode == "micro_catalog":
            raw_end_dur = float(end_opts.get("micro_catalog_sec", end["duration"]))
        else:
            raw_end_dur = float(end["duration"])
        n = round(raw_end_dur * fps)
        rect = full_rect(iw, ih, ow, oh)
        end_style = "white_archive" if ending_mode in ("gallery_linger", "stamp_loop", "micro_catalog", "white_catalog") else end.get("style", "full")
        end_kind = "white_archive" if end_style == "white_archive" else "full"
        end_caption = "" if end_kind == "white_archive" else end.get("caption", "")
        default_end_bg = "#F7F5F0" if ending_mode in ("stamp_loop", "gallery_linger") else ("#FFFFFF" if end_kind == "white_archive" else out.get("background", "#101014"))
        end_bg = str(ending_v6.get("bg_color") or end.get("background") or default_end_bg)
        if ending_mode == "stamp_loop" and end_bg.upper() == "#FFFFFF":
            end_bg = "#F7F5F0"
        segments.append({
            "id": "ending", "kind": end_kind, "style": end_style, "start_frame": cursor, "frames": n,
            "start": cursor / fps, "duration": n / fps,
            "start_rect": list(rect), "end_rect": list(rect), "camera_motion": "none",
            "caption": end_caption, "plain_caption": strip_semantic_tags(end_caption),
            "visible_chars": visible_char_count(end_caption),
            "archive_plaque": end.get("archive_plaque", {}),
            "background": end_bg,
            "drop_shadow": bool(end.get("drop_shadow", True)),
            "claim_ids": end.get("claim_ids", []),
            "transition": "cut", "transition_frames": 0, "hold_frames": n,
        })
        cursor += n

    if cursor / fps > 180:
        raise ValueError("Frame-quantized timeline exceeds 180 seconds")
    for segment in segments:
        for endpoint in ("start", "end"):
            rect = segment[endpoint + "_rect"]
            segment[endpoint + "_crop_px"] = [round(rect[0] * iw, 3), round(rect[1] * ih, 3),
                                               round(rect[2] * iw, 3), round(rect[3] * ih, 3)]
            segment[endpoint + "_upscale"] = ow / ((rect[2] - rect[0]) * iw)

    content = {k: project.get(k) for k in ("schema_version", "category", "language", "complexity_analysis", "readability_policy", "output", "artwork", "music", "research", "story", "locales", "publish")}
    font = local_path(root, out.get("font_path"), font=True)
    content["actual_font_sha256"] = sha256(font) if font.is_file() else None
    if out.get("serif_font_path"):
        sfont = local_path(root, out.get("serif_font_path"), font=True)
        content["actual_serif_font_sha256"] = sha256(sfont) if sfont.is_file() else None
    default_xfade = 0.15 if ending_mode == "stamp_loop" else 0.35
    timeline = {
        "schema_version": project.get("schema_version", 1),
        "narrative_mode": str(project.get("narrative_mode") or "mystery_hook"),
        "ending_mode": ending_mode,
        "pacing_mode": str(project.get("pacing_mode") or "auto_tier"),
        "content_tier": resolve_content_tier(project),
        "loop_crossfade_sec": float(project.get("loop_crossfade_sec", (project.get("ending") or {}).get("loop_crossfade_sec", default_xfade) if isinstance(project.get("ending"), dict) else default_xfade)),
        "theme_preset": project.get("theme_preset"),
        "meta_caption_1line": str((project.get("publish") or {}).get("meta_caption_1line") or ""),
        "category": project.get("category", "painting"),
        "complexity_analysis": project.get("complexity_analysis"),
        "readability_policy": project.get("readability_policy"),
        "width": ow, "height": oh, "fps": fps,
        "source_width": iw, "source_height": ih, "total_frames": cursor,
        "duration": cursor / fps,
        "camera_motion": "micro_zoom" if any_micro_zoom else "none",
        "beat_drop_sync": beat_drop_meta,
        "segments": segments,
        "warnings": warnings,
    }
    timeline["plan_sha256"] = canonical_hash({"content": content, "timeline": timeline})
    return timeline


def _validate_project(project, root, require_storyboard=False):
    errors, warnings = [], []
    root = Path(root).resolve()
    _normalize_project(project)
    if project.get("schema_version") not in {1, 2, 3, 4, 5, "5.0", 5.2, "5.2", 6, "6.0", 6.1, "6.1", 6.2, "6.2"}:
        errors.append("schema_version must be 1, 2, 3, 4, 5.0, 5.2, 6.0, 6.1, or 6.2")
    if project.get("theme_preset") is not None and project.get("theme_preset") not in VALID_THEME_PRESETS:
        errors.append(f"V5.0 Gate: invalid theme_preset {project.get('theme_preset')!r}")
    ending_mode = project.get("ending_mode")
    if ending_mode is not None and ending_mode not in VALID_ENDING_MODES:
        errors.append(f"V5.0 Gate: invalid ending_mode {ending_mode!r}")
    if ending_mode == "shorts_loop":
        pub_obj = project.get("publish") if isinstance(project.get("publish"), dict) else {}
        art_obj = project.get("artwork") if isinstance(project.get("artwork"), dict) else {}
        if not str(pub_obj.get("meta_caption_1line") or art_obj.get("title") or "").strip():
            errors.append("V5.0 Gate 8: ending_mode 'shorts_loop' requires publish.meta_caption_1line or artwork.title")
    for cut_idx, cut_obj in enumerate((project.get("story") or {}).get("cuts") or []):
        focus = cut_obj.get("focus") if isinstance(cut_obj, dict) else None
        if isinstance(focus, dict) and focus.get("mode") == "spotlight":
            fbox = focus.get("box")
            if (not isinstance(fbox, (list, tuple)) or len(fbox) != 4
                    or not all(number(v) for v in fbox)
                    or not (0.0 <= float(fbox[0]) < float(fbox[2]) <= 1.0 and 0.0 <= float(fbox[1]) < float(fbox[3]) <= 1.0)):
                errors.append(f"V5.0 Spotlight Gate: cut {cut_idx} focus.box must be normalized [x1, y1, x2, y2]")
    audio_v5 = project.get("audio")
    if isinstance(audio_v5, dict):
        for s_idx, sfx_item in enumerate(audio_v5.get("sfx") or []):
            if not isinstance(sfx_item, dict) or not sfx_item.get("file"):
                errors.append(f"V5.0 Audio Gate: audio.sfx[{s_idx}] must specify 'file'")
            elif not (root / str(sfx_item["file"])).is_file():
                errors.append(f"V5.0 Audio Gate: missing SFX file {sfx_item['file']}")
    try:
        errors.extend(geometry_errors(project))
    except (TypeError, ValueError, KeyError) as exc:
        errors.append(f"Invalid story structure: {exc}")

    def check_file(name, digest, label, *, font=False):
        try:
            path = local_path(root, name, font=font)
            if not path.is_file() or path.stat().st_size == 0:
                raise ValueError("file is missing or empty")
            if digest is not None and (not isinstance(digest, str) or sha256(path) != digest):
                raise ValueError("SHA-256 mismatch or missing recorded hash")
            return path
        except (ValueError, OSError) as exc:
            errors.append(f"{label}: {exc}")
            return None

    def check_rights(rights, label):
        if not isinstance(rights, dict):
            errors.append(f"{label}: rights must be an object")
            return
        if rights.get("status") != "verified":
            errors.append(f"{label}: rights not verified")
        if rights.get("basis") not in BASES:
            errors.append(f"{label}: license outside the conservative allowlist")
        if label == "artwork" and rights.get("basis") == "YouTube-Audio-Library":
            errors.append("artwork: an audio library license cannot cover the artwork")
        if label == "artwork":
            for key in ("work_rights", "reproduction_rights"):
                if rights.get(key) != "verified":
                    errors.append(f"artwork: {key} not verified separately")
        if not url(rights.get("license_url")):
            errors.append(f"{label}: missing official license URL")
        for key in ("commercial_use", "derivatives"):
            if rights.get(key) is not True:
                errors.append(f"{label}: {key} permission not recorded")
        if rights.get("territory_review") != "verified" or not rights.get("territory_note"):
            errors.append(f"{label}: record territorial/reproduction rights assessment")
        if not isinstance(rights.get("attribution_required"), bool):
            errors.append(f"{label}: attribution_required must be boolean")
        if (rights.get("attribution_required") or rights.get("basis") == "CC-BY-4.0") and not rights.get("attribution", "").strip():
            errors.append(f"{label}: required attribution missing")
        evidence = rights.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"{label}: archive actual license evidence")
        else:
            for i, ev in enumerate(evidence):
                if not isinstance(ev, dict):
                    errors.append(f"{label}: evidence {i} must be an object")
                    continue
                check_file(ev.get("path"), ev.get("sha256", ""), f"{label} evidence {i}")
                if not url(ev.get("url")) or not ev.get("retrieved_at"):
                    errors.append(f"{label}: evidence URL and retrieval date required")

    art = project.get("artwork", {})
    music = project.get("music", {})
    if not isinstance(art, dict) or not isinstance(music, dict):
        return {"ok": False, "errors": errors + ["artwork/music must be objects"], "warnings": warnings}
    for key in ("title", "artist", "date_display"):
        if not isinstance(art.get(key), str) or not art[key].strip():
            errors.append(f"artwork.{key} is missing")
    if not url(art.get("source_url")):
        errors.append("artwork.source_url is missing")
    ai = art.get("image", {})
    if not isinstance(ai, dict):
        ai = {}
    image_path = check_file(ai.get("path"), ai.get("sha256", ""), "art image")
    if image_path:
        try:
            from PIL import Image, ImageOps
            with Image.open(image_path) as im:
                im = ImageOps.exif_transpose(im)
                im.load()
                if list(im.size) != [ai.get("width"), ai.get("height")]:
                    errors.append("Image dimensions do not match EXIF-transposed pixels")
        except Exception as exc:
            errors.append(f"Cannot decode image: {exc}")
    check_rights(art.get("rights"), "artwork")
    check_rights(music.get("rights"), "music")
    mr = music.get("rights", {})
    if not isinstance(mr, dict):
        mr = {}
    for key in ("composition_rights", "recording_rights"):
        if mr.get(key) != "verified":
            errors.append(f"music: {key} not verified")
    if mr.get("sync_allowed") is not True:
        errors.append("music: audiovisual synchronization permission missing")
    cid = mr.get("content_id_status")
    if cid == "active_claim":
        errors.append("Music has an active claim; choose or clear the track before production")
    elif cid not in {"unknown", "no_known_claim", "claim_cleared"}:
        errors.append("music: invalid Content ID status")
    if not mr.get("content_id_note"):
        errors.append("music: record how the Content ID status was assessed")
    if cid == "unknown":
        warnings.append("Content ID status unknown; local checks cannot predict YouTube claims")
    if not music.get("title") or not music.get("creator") or not url(music.get("source_url")):
        errors.append("Record music title, creator and exact source page")
    audio_path = check_file(music.get("path"), music.get("sha256", ""), "music")
    for key, lo, hi in (("start_seconds", 0, 86400), ("volume_db", -30, 6), ("target_lufs", -24, -14), ("fade_in", 0, 5), ("fade_out", 0, 8)):
        value = music.get(key)
        if not number(value) or not lo <= value <= hi:
            errors.append(f"music.{key} must be {lo}..{hi}")
    if not isinstance(music.get("loop"), bool):
        errors.append("music.loop must be boolean; looping requires an explicit editorial choice")
    check_file(project.get("output", {}).get("font_path"), None, "subtitle font", font=True)
    if project.get("story", {}).get("ending", {}).get("style") == "white_archive":
        serif_path = project.get("output", {}).get("serif_font_path") or "C:\\Windows\\Fonts\\batang.ttc"
        check_file(serif_path, None, "white archive serif font", font=True)

    research = project.get("research", {})
    sources, claims = {}, {}
    if not isinstance(research, dict):
        research = {}
    for source in research.get("sources", []):
        if not isinstance(source, dict) or not source.get("id"):
            errors.append("Invalid research source")
            continue
        sid = source["id"]
        if sid in sources:
            errors.append(f"Duplicate source id {sid}")
        sources[sid] = source
        if not url(source.get("url")) or not source.get("title") or not source.get("accessed_at"):
            errors.append(f"{sid}: source title, URL and access date required")
        check_file(source.get("snapshot_path"), None, f"Research source {sid}")
    if not any(s.get("kind") in {"museum", "catalogue", "scholarship"} for s in sources.values()):
        errors.append("At least one authoritative artwork source is required")
    for claim in research.get("claims", []):
        if not isinstance(claim, dict) or not claim.get("id"):
            errors.append("Invalid research claim")
            continue
        cid = claim["id"]
        if cid in claims:
            errors.append(f"Duplicate claim id {cid}")
        claims[cid] = claim
        kind, refs = claim.get("kind"), claim.get("source_ids", [])
        if kind not in {"fact", "source_interpretation", "visual_observation", "creative_question"} or not claim.get("text"):
            errors.append(f"{cid}: invalid claim kind/text")
        if not isinstance(refs, list) or any(s not in sources for s in refs):
            errors.append(f"{cid}: unknown source reference")
        if kind in {"fact", "source_interpretation"} and not refs:
            errors.append(f"{cid}: factual/sourced claim requires sources")
        if kind == "source_interpretation" and not claim.get("qualification"):
            errors.append(f"{cid}: interpretations require an explicit qualification")
        if claim.get("confidence") not in {"high", "medium"}:
            errors.append(f"{cid}: uncertain claims must be resolved or removed")

    story = project.get("story", {})
    claim_holders = list(research.get("points", [])) + list(story.get("cuts", [])) + [story.get("ending", {})]
    if isinstance(story.get("punchline"), dict) and story["punchline"].get("enabled"):
        claim_holders.append(story["punchline"])
    for item in claim_holders:
        if not isinstance(item, dict):
            continue
        refs = item.get("claim_ids") if item.get("claim_ids") is not None else item.get("claim_refs")
        if not isinstance(refs, list) or not refs or any(c not in claims for c in refs):
            errors.append(f"{item.get('id', item.get('point_id', 'ending/punchline'))}: attach valid claim IDs")

    # V3/V4 must_include 100% message coverage gate & V4.3 4D Storyline Completeness Gate
    must_include_ids = {cid for cid, cl in claims.items() if cl.get("must_include") is True}
    if project.get("schema_version") in {3, 4} and not must_include_ids:
        errors.append("V3/V4 requires at least one research.claims item with must_include: true")
    if must_include_ids:
        covered_in_story = set()
        story_items = list(story.get("cuts", [])) + [story.get("ending", {})]
        if isinstance(story.get("punchline"), dict) and story["punchline"].get("enabled"):
            story_items.append(story["punchline"])
        for s_item in story_items:
            if isinstance(s_item, dict):
                s_refs = s_item.get("claim_ids") or s_item.get("claim_refs") or []
                if isinstance(s_refs, list):
                    covered_in_story.update(s_refs)
        missing_must = sorted(must_include_ids - covered_in_story)
        if missing_must:
            errors.append(f"V4.3 Complete Storyline Gate failed: must_include claims missing from story cuts/punchline/ending: {missing_must}")
    if project.get("schema_version") == 4:
        ca_nf = (project.get("complexity_analysis", {}) or {}).get("narrative_factors", {}) or {}
        declared_dims = set(ca_nf.get("covered_narrative_dimensions", []) or [])
        claim_dims = {cl.get("narrative_dimension") for cl in claims.values() if isinstance(cl, dict) and cl.get("narrative_dimension")}
        active_dims = declared_dims | claim_dims
        if active_dims:
            missing_dims = [d for d in REQUIRED_NARRATIVE_DIMENSIONS if d not in active_dims]
            if missing_dims:
                errors.append(f"V4.3 4-Dimensional Complete Storyline Gate: story is missing required narrative dimensions {missing_dims} (must cover all 4: {list(REQUIRED_NARRATIVE_DIMENSIONS)})")

    if story.get("original_commentary") is not True or not story.get("thesis") or not story.get("reasoning"):
        errors.append("Record the original analysis and why each visual point contributes")

    # V4.2/V4.4 Mandatory 3-Language Localization & Pinned Comment Pack Gate (ko, ja, en)
    if project.get("schema_version") == 4:
        base_lang = str(project.get("language", "ko") or "ko")
        base_pub = project.get("publish", {}) if isinstance(project.get("publish"), dict) else {}
        errors.extend(validate_pinned_comment(base_pub.get("pinned_comment", ""), base_lang, "project.json"))
        locales_cfg = project.get("locales", {})
        if not isinstance(locales_cfg, dict) or not locales_cfg:
            errors.append("V4.2 Localization Gate: project.locales cannot be empty; 3 language packs (ko, ja, en) are mandatory")
        else:
            files_map = locales_cfg.get("files", {}) if isinstance(locales_cfg.get("files"), dict) else {}
            project_cut_ids = [str(c.get("id") or c.get("point_id", "")) for c in story.get("cuts", []) if isinstance(c, dict)]
            project_pacing = {str(c.get("id") or c.get("point_id", "")): c.get("pacing", "standard") for c in story.get("cuts", []) if isinstance(c, dict)}
            for lang in REQUIRED_LANGS:
                rel_path = files_map.get(lang) or f"locales/{lang}.json"
                loc_path = (root / rel_path).resolve()
                if not loc_path.is_file():
                    errors.append(f"V4.2 Localization Gate: Missing required locale file for '{lang}' ({rel_path})")
                    continue
                try:
                    loc = json.loads(loc_path.read_text(encoding="utf-8"))
                except Exception as exc:
                    errors.append(f"V4.2 Localization Gate: Cannot parse {rel_path}: {exc}")
                    continue
                if not isinstance(loc, dict):
                    errors.append(f"V4.2 Localization Gate: {rel_path} must be a JSON object")
                    continue
                if loc.get("lang") and loc.get("lang") != lang:
                    errors.append(f"V4.2 Localization Gate: {rel_path} lang={loc.get('lang')!r} != {lang!r}")
                if loc.get("project_id") and loc.get("project_id") != project.get("project_id"):
                    errors.append(f"V4.2 Localization Gate: {rel_path} project_id={loc.get('project_id')!r} != {project.get('project_id')!r}")

                raw_cuts = loc.get("cuts")
                limits = LANG_LIMITS[lang]
                loc_two_line = 0
                if isinstance(raw_cuts, list):
                    loc_cut_ids = [str(c.get("cut_id", "")) for c in raw_cuts if isinstance(c, dict)]
                    if loc_cut_ids != project_cut_ids:
                        errors.append(f"V4.2 Localization Gate: Cut ID mismatch in {rel_path} (got {loc_cut_ids}, expected {project_cut_ids})")
                    for idx, c in enumerate(raw_cuts):
                        if not isinstance(c, dict):
                            continue
                        cid = str(c.get("cut_id", f"cut_{idx}"))
                        cap = str(c.get("caption", ""))
                        errors.extend(f"{lang}:{cid}: {e}" for e in validate_semantic_tags(cap))
                        errors.extend(validate_caption_tone(cap, lang, f"{lang}:{cid}"))
                        l_cnt = visible_line_count(cap)
                        c_cnt = visible_char_count(cap)
                        if l_cnt > 2:
                            errors.append(f"V4.2 Localization Gate: {lang}:{cid} exceeds 2 lines ({l_cnt} lines)")
                        if idx == 0:
                            if l_cnt != 1 or c_cnt > limits["hook"]:
                                errors.append(f"V4.2 Localization Gate: {lang}:{cid} hook limit exceeded ({c_cnt} chars, {l_cnt} lines; max 1 line <= {limits['hook']} chars)")
                        else:
                            if c_cnt > limits["body"]:
                                errors.append(f"V4.2 Localization Gate: {lang}:{cid} body limit exceeded ({c_cnt} chars > {limits['body']})")
                        if project_pacing.get(cid) == "fast_montage":
                            if l_cnt != 1 or c_cnt > limits["fast"]:
                                errors.append(f"V4.2 Localization Gate: {lang}:{cid} fast_montage violation ({c_cnt} chars, {l_cnt} lines; max 1 line <= {limits['fast']} chars)")
                        if l_cnt >= 2:
                            loc_two_line += 1
                else:
                    errors.append(f"V4.2 Localization Gate: {rel_path} cuts must be a V4.2 standard array of cut objects")

                raw_punch = loc.get("punchline")
                p_cap = raw_punch.get("caption", "") if isinstance(raw_punch, dict) else (raw_punch if isinstance(raw_punch, str) else "")
                if not p_cap.strip():
                    errors.append(f"V4.2 Localization Gate: {rel_path} missing punchline.caption")
                else:
                    errors.extend(f"{lang}:punchline: {e}" for e in validate_semantic_tags(p_cap))
                    errors.extend(validate_caption_tone(p_cap, lang, f"{lang}:punchline"))
                    pl_cnt = visible_line_count(p_cap)
                    pc_cnt = visible_char_count(p_cap)
                    if pl_cnt > 2 or pc_cnt > limits["body"]:
                        errors.append(f"V4.2 Localization Gate: {lang}:punchline exceeds limit ({pc_cnt} chars, {pl_cnt} lines; max 2 lines <= {limits['body']} chars)")
                    if pl_cnt >= 2:
                        loc_two_line += 1

                if isinstance(raw_cuts, list) and raw_cuts:
                    total_loc_scenes = len(raw_cuts) + 1
                    if (loc_two_line / float(total_loc_scenes)) > 0.50 + 1e-6:
                        errors.append(f"V4.2 Localization Gate: {lang} two-line ratio {loc_two_line}/{total_loc_scenes} exceeds 50%")

                plaque = loc.get("archive_plaque", {}) if isinstance(loc.get("archive_plaque"), dict) else {}
                for pk in ("title_year", "creator", "spec_or_rarity", "collection_or_publisher"):
                    if not str(plaque.get(pk, "")).strip():
                        errors.append(f"V4.2 Localization Gate: {lang} missing archive_plaque.{pk}")
                pub = loc.get("publish", {}) if isinstance(loc.get("publish"), dict) else {}
                if not str(pub.get("title", "")).strip():
                    errors.append(f"V4.2 Localization Gate: {lang} missing publish.title")
                errors.extend(validate_pinned_comment(pub.get("pinned_comment", ""), lang, f"locales/{lang}.json"))
                ig_meta = pub.get("instagram")
                if isinstance(ig_meta, dict):
                    hashtags = ig_meta.get("hashtags")
                    if hashtags is not None and (not isinstance(hashtags, list) or not all(isinstance(h, str) and h.strip() for h in hashtags)):
                        errors.append(f"V4.5 Carousel Gate: locales/{lang}.json publish.instagram.hashtags must be a non-empty list of strings")
                    cover_ov = ig_meta.get("cover_hook_override")
                    if isinstance(cover_ov, str) and cover_ov.strip():
                        errors.extend(f"{lang}:cover_hook_override: {e}" for e in validate_semantic_tags(cover_ov))
                        if visible_line_count(cover_ov) > 2 or visible_char_count(cover_ov) > limits["body"]:
                            errors.append(f"V4.5 Carousel Gate: locales/{lang}.json publish.instagram.cover_hook_override exceeds limit")

    reviews = project.get("reviews", {})
    if not isinstance(reviews, dict):
        reviews = {}
    policy = reviews.get("policy", {})
    if not isinstance(policy, dict):
        policy = {}
    if policy.get("status") != "pass" or policy.get("full_image_reviewed") is not True:
        errors.append("Actual full-image content review is pending")
    if policy.get("image_sha256") != ai.get("sha256") or not policy.get("image_sha256"):
        errors.append("Policy review is not bound to the current image")
    if not policy.get("reviewer") or not policy.get("notes"):
        errors.append("Record content reviewer and findings")
    try:
        checked = datetime.fromisoformat(policy.get("checked_at", "").replace("Z", "+00:00"))
        checked = checked.replace(tzinfo=timezone.utc) if checked.tzinfo is None else checked
        age = (datetime.now(timezone.utc) - checked).days
        if age < -1 or age > 30:
            errors.append("Refresh the actual policy review (date invalid or older than 30 days)")
    except (ValueError, TypeError):
        errors.append("policy.checked_at must be a real ISO date")
    policies = policy.get("official_urls", [])
    from urllib.parse import urlsplit
    if not isinstance(policies, list) or len(policies) < 3 or not all(url(s) and urlsplit(s).hostname == "support.google.com" and urlsplit(s).path.startswith("/youtube/") for s in policies):
        errors.append("Record current official YouTube policy URLs for sexual/violent/monetization review")
    risks = policy.get("risks", {})
    for key in RISK_KEYS:
        if not isinstance(risks, dict) or risks.get(key) != "none":
            errors.append(f"Conservative content gate unresolved/excluded: {key}")
    editorial = reviews.get("editorial", {})
    if not isinstance(editorial, dict):
        editorial = {}
    if editorial.get("status") != "pass":
        errors.append("Editorial review pending")
    for key in ("claims_verified", "visual_points_verified", "original_analysis"):
        if editorial.get(key) is not True:
            errors.append(f"editorial.{key} not verified")
    if not editorial.get("notes"):
        errors.append("Record editorial review findings")

    timeline = None
    if image_path and not geometry_errors(project):
        try:
            timeline = compile_timeline(project, root)
            warnings.extend(timeline.get("warnings", []))
            rp_cfg = project.get("readability_policy", {}) if isinstance(project.get("readability_policy"), dict) else {}
            cut1_max_up = float(rp_cfg.get("cut1_max_upscale", 1.65))
            max_adj_iou = float(rp_cfg.get("max_adjacent_iou", 0.55))
            points_by_id = {p["id"]: p for p in project.get("research", {}).get("points", []) if isinstance(p, dict) and p.get("id")}
            prev_compiled_rect = None
            prev_compiled_kind = None
            for s_idx, seg in enumerate(timeline["segments"]):
                for rect in (seg["start_rect"], seg["end_rect"]):
                    upscale = timeline["width"] / ((rect[2] - rect[0]) * timeline["source_width"])
                    if upscale > project["output"]["max_upscale"] + 1e-6:
                        errors.append(f"{seg['id']}: {upscale:.2f}x enlargement exceeds max_upscale; run preprocess-art (4K upscale + grain preservation) or use a larger crop")
                        break
                    if s_idx == 0 and project.get("schema_version") == 4 and upscale > cut1_max_up + 1e-6:
                        errors.append(
                            f"{seg['id']} (Cut 1 Hero Frame Gate): {upscale:.2f}x enlargement exceeds cut1_max_upscale ({cut1_max_up:.2f}x). "
                            "The opening shot is the face of the Short and must have a complete, ultra-sharp hero composition of the main subject."
                        )
                        break
                # V4.5 Compiled Viewport Separation & Subtitle Non-Occlusion Gate
                if project.get("schema_version") == 4 and seg.get("kind") == "detail":
                    curr_rect = seg["start_rect"]
                    cut_type = seg.get("cut_type", "detail_roi")
                    if (prev_compiled_rect is not None and prev_compiled_kind == "detail"
                            and cut_type not in {"multi_beat_step_in", "static_rhythm_cut", "anchor_half_pullback"}):
                        comp_iou = bbox_iou(prev_compiled_rect, curr_rect)
                        if comp_iou >= max_adj_iou:
                            errors.append(
                                f"{seg['id']} (V4.5 Compiled Viewport Separation Gate): actual rendered viewport overlaps too closely with previous cut "
                                f"(compiled IoU={comp_iou:.2f} >= {max_adj_iou:.2f}). On vertical/portrait sources (like tarot cards), wide ROI boxes clamp to the full card; "
                                "tighten bbox width/height and zoom into the specific detail so adjacent shots do not repeat the same full-card view."
                            )
                    pid = seg.get("point_id")
                    pt_bbox = points_by_id.get(pid, {}).get("bbox")
                    if (isinstance(pt_bbox, list) and len(pt_bbox) == 4
                            and cut_type not in {"anchor_half_pullback", "group_shot"}
                            and seg.get("subtitle_y_override") is None
                            and seg.get("caption_box_override") is None
                            and (pt_bbox[3] - pt_bbox[1]) <= 0.45):
                        if seg.get("subtitle_pos") == "top_safe":
                            if float(pt_bbox[1]) < 0.88 and float(pt_bbox[3]) < 0.90:
                                errors.append(f"{seg['id']}: subtitle_pos='top_safe' is only allowed for bottom-10% edge subjects (y >= 0.88).")
                        else:
                            subj_cy = (float(pt_bbox[1]) + float(pt_bbox[3])) / 2.0
                            frame_y = (subj_cy - curr_rect[1]) / max(1e-6, curr_rect[3] - curr_rect[1])
                            if 0.63 <= frame_y <= 0.83:
                                errors.append(
                                    f"{seg['id']} (V4.5 Subtitle Occlusion Gate): focal subject '{pid}' lands at vertical frame position {frame_y:.2f} "
                                    "(inside the bottom subtitle zone 0.62..0.82), which will cover the subject with caption text. "
                                    "Use subtitle_y_override (e.g. 920), subtitle_pos='top_safe' (bottom-10% edge), or a tighter detail bbox."
                                )
                    prev_compiled_rect = curr_rect if cut_type != "anchor_half_pullback" else None
                    prev_compiled_kind = seg.get("kind")
            # V4.5 Hard Gate 7: Carousel Integrity Gate (4:5 aspect ratio, slide cap <= 20, Cut 1 upscale <= 1.65x, IG caption <= 2200 chars)
            carousel_raw = project.get("carousel")
            if isinstance(carousel_raw, dict) and carousel_raw.get("enabled", True):
                try:
                    from render import build_carousel_slide_plan, build_instagram_caption, resolve_carousel_config
                    c_cfg = resolve_carousel_config(project)
                    if c_cfg["aspect_ratio"] not in {"4:5", "3:4"}:
                        errors.append("V4.5 Carousel Gate: carousel.aspect_ratio must be '4:5' or '3:4'")
                    if int(c_cfg["max_slides"]) > 20:
                        errors.append(f"V4.5 Carousel Gate: carousel.max_slides ({c_cfg['max_slides']}) cannot exceed Instagram's 20-slide limit")
                    c_slides = build_carousel_slide_plan(project, timeline, c_cfg)
                    if len(c_slides) > 20:
                        errors.append(f"V4.5 Carousel Gate: compiled carousel has {len(c_slides)} slides, exceeding Instagram's 20-slide maximum")
                    if c_slides:
                        cover_up = float(c_slides[0].get("upscale", 1.0))
                        if cover_up > cut1_max_up + 1e-6:
                            errors.append(
                                f"V4.5 Carousel Gate (Slide 1 Cover): {cover_up:.2f}x enlargement at {c_cfg['canvas_size'][0]}x{c_cfg['canvas_size'][1]} "
                                f"exceeds cut1_max_upscale ({cut1_max_up:.2f}x)"
                            )
                    end_lay = c_cfg.get("ending_layout", {})
                    art_b = end_lay.get("art_box", [72, 72, 1008, 990])
                    plq_b = end_lay.get("plaque_box", [440, 1030, 1008, 1280])
                    if len(art_b) == 4 and len(plq_b) == 4 and art_b[3] > plq_b[1]:
                        errors.append(
                            f"V4.5 Carousel Gate: ending_layout.art_box bottom ({art_b[3]}) overlaps plaque_box top ({plq_b[1]})"
                        )
                    ig_cap = build_instagram_caption(project, str(project.get("language", "ko") or "ko"))
                    if len(ig_cap) > 2200:
                        errors.append(f"V4.5 Carousel Gate: generated Instagram caption length ({len(ig_cap)}) exceeds 2,200-char limit")
                except Exception as exc:
                    errors.append(f"V4.5 Carousel Gate failed: {exc}")
            if timeline["duration"] > 60:
                warnings.append("Over 60 seconds: an active copyright claim can block this Short globally")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            errors.append(f"Cannot compile timeline: {exc}")
    if audio_path and timeline and shutil.which("ffprobe"):
        try:
            ap = probe(audio_path)
            if not any(s.get("codec_type") == "audio" for s in ap.get("streams", [])):
                errors.append("Music file has no audio stream")
            duration = float(ap.get("format", {}).get("duration", 0))
            sync_cfg = music.get("sync", {}) if isinstance(music.get("sync"), dict) else {}
            if sync_cfg.get("enabled"):
                offset = float(sync_cfg.get("build_up_start_ms", 0)) / 1000.0
            else:
                offset = music.get("start_seconds", 0)
            if number(offset) and offset >= duration:
                errors.append("Music offset is outside the recording")
            if number(offset) and duration - offset + 0.05 < timeline["duration"] and music.get("loop") is not True:
                errors.append("Music is too short; select a longer recording or explicitly plan a permitted loop")
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"Cannot probe music: {exc}")
    elif not shutil.which("ffprobe"):
        errors.append("ffprobe is required; install FFmpeg through the platform's standard package manager")
    if require_storyboard:
        review = reviews.get("storyboard", {})
        if not isinstance(review, dict):
            review = {}
        if review.get("status") != "pass":
            errors.append("Actual storyboard review is pending")
        if not timeline or review.get("plan_sha256") != timeline["plan_sha256"]:
            errors.append("Storyboard review is stale; re-plan and inspect the current images")
        for key in ("crops_reviewed", "subtitles_reviewed", "thumbnail_reviewed"):
            if review.get(key) is not True:
                errors.append(f"storyboard.{key} not verified")
        if not review.get("notes"):
            errors.append("Record actual storyboard findings")
    # V6.0/V6.1/V6.2 Dual Narrative Gates (lyrical_cinema vs mystery_hook; V5.2 auto+micro_catalog remains 100% compatible)
    pacing_mode = str(project.get("pacing_mode") or "auto")
    pacing_submode = str(project.get("pacing_submode") or "").strip().lower()
    is_ensemble = (pacing_submode == "ensemble_montage")
    ending_mode_val = str(project.get("ending_mode") or (project.get("ending") or {}).get("mode") or "white_catalog")
    narrative_mode = str(project.get("narrative_mode") or "mystery_hook").strip().lower()
    is_lyrical = (narrative_mode == "lyrical_cinema")
    category_val = str(project.get("category") or "painting").strip().lower()
    audio_cfg = project.get("audio") if isinstance(project.get("audio"), dict) else {}
    resolved_audio_mode = str(audio_cfg.get("audio_mode") or ("pure_score" if is_lyrical else "kinetic_foley")).strip().lower()
    try:
        schema_num_val = float(project.get("schema_version", 0) or 0)
        is_v6_schema = schema_num_val >= 6.0
        is_v62_schema = schema_num_val >= 6.2
    except (TypeError, ValueError):
        schema_num_val = 0.0
        is_v6_schema = False
        is_v62_schema = False
    from audio_mixer import resolve_asset_path
    from visual_fx import check_aha_subtitle_collision

    # Gate 2: BGM Mood Guard (forbidden genres per category) & pure_score fade_in check
    if is_v62_schema or is_lyrical or isinstance(audio_cfg.get("bgm_genre_tags"), list):
        forbidden_genres = CATEGORY_FORBIDDEN_BGM_GENRES.get(category_val, set())
        raw_genre_tags = audio_cfg.get("bgm_genre_tags") or []
        norm_tags = [str(t).strip().lower() for t in raw_genre_tags if str(t).strip()]
        bgm_fname = Path(str(music.get("path") or audio_cfg.get("bgm_path") or "")).name.lower()
        hit_tags = [t for t in norm_tags if t in forbidden_genres]
        hit_fname = [kw for kw in sorted(forbidden_genres) if kw in bgm_fname]
        if hit_tags or hit_fname:
            errors.append(
                f"Gate 2 (bgm_mood_guard): category '{category_val}' forbids BGM genre/keyword "
                f"(tags={hit_tags}, filename_hits={hit_fname})"
            )
        if resolved_audio_mode == "pure_score":
            fi_sec = float(audio_cfg.get("fade_in_sec", music.get("fade_in", 0.5)) or 0.0)
            if fi_sec > 1.0 + 1e-6:
                errors.append(f"Gate 2 (pure_score): audio.fade_in_sec ({fi_sec:.2f}s) exceeds 1.0s limit")
            paper_cfg = audio_cfg.get("subtle_paper_sfx")
            if isinstance(paper_cfg, dict) and paper_cfg.get("enabled") is True:
                paper_rel = str(paper_cfg.get("sfx_path") or "assets/sfx/paper_turn.wav")
                if resolve_asset_path(root, paper_rel) is None:
                    errors.append(f"Gate 2 (pure_score): subtle_paper_sfx.sfx_path not found ({paper_rel})")
                paper_vol = float(paper_cfg.get("volume", 0.14))
                if paper_vol > 0.40 + 1e-6:
                    errors.append(f"Gate 2 (pure_score): subtle_paper_sfx.volume ({paper_vol:.2f}) exceeds 0.40 limit")
                paper_targets = paper_cfg.get("trigger_targets") or []
                if len(paper_targets) > 3:
                    errors.append(f"Gate 2 (pure_score): subtle_paper_sfx.trigger_targets count ({len(paper_targets)}) exceeds 3")
        elif category_val != "painting" and resolved_audio_mode in ("kinetic_foley", "docent_voice"):
            # V6.2.1: non-painting categories freely combine lyrical_cinema with kinetic_foley/custom SFX
            for sfx_key in ("hook_sfx", "transition_sfx", "reveal_sfx"):
                sfx_rel = audio_cfg.get(sfx_key)
                if sfx_rel and resolve_asset_path(root, str(sfx_rel)) is None:
                    errors.append(f"Gate 2 ({resolved_audio_mode}): audio.{sfx_key} file missing ({sfx_rel})")

    # Gate 9 (V6.2 lyrical_cinema): story_bible.must_include_details 100% coverage (Tier Cap disabled)
    if is_lyrical and timeline:
        sb = project.get("story_bible")
        if not isinstance(sb, dict):
            errors.append("Gate 9 (story_bible): lyrical_cinema requires top-level story_bible object")
        else:
            must_details = sb.get("must_include_details")
            if not isinstance(must_details, list) or not must_details:
                errors.append("Gate 9 (story_bible): story_bible.must_include_details must be a non-empty list")
            else:
                present_tags = {
                    str(s.get("detail_tag") or "").strip()
                    for s in timeline.get("segments", [])
                    if s.get("kind") != "white_archive" and str(s.get("detail_tag") or "").strip()
                }
                missing_details = [str(d) for d in must_details if str(d).strip() not in present_tags]
                if missing_details:
                    errors.append(
                        f"Gate 9 (story_bible): missing required detail_tag(s) in cuts: {missing_details}"
                    )

    # Gate 13 & 14: Branch between lyrical_cinema and mystery_hook
    if is_lyrical and timeline:
        main_segs = [s for s in timeline.get("segments", []) if s.get("kind") != "white_archive"]
        if not main_segs:
            errors.append("Gate 13: lyrical_cinema requires at least 1 main cut")
        else:
            c1 = main_segs[0]
            c1_dur = float(c1.get("duration", 0.0))
            c1_lo, c1_hi = (2.4, 4.0) if is_ensemble else (3.0, 5.0)
            if not (c1_lo - 1e-3 <= c1_dur <= c1_hi + 1e-3):
                errors.append(
                    f"Gate 13 (lyrical_cinema{'/ensemble_montage' if is_ensemble else ''}): cut_01 duration ({c1_dur:.2f}s) must be in [{c1_lo:.1f}, {c1_hi:.1f}]s"
                )
        # Gate 14 (V6.2.1 lyrical_cinema): painting allows macro_proof/soft_spotlight (vector warns unless allow_vector_on_painting);
        # non-painting categories unlock all 4 modes (macro_proof, soft_spotlight, pulse_ring, outline_trace) 100%.
        valid_aha_modes = {"macro_proof", "soft_spotlight", "pulse_ring", "outline_trace"}
        aha_segs_lc = [s for s in main_segs if isinstance(s.get("aha_reveal"), dict)]
        if not aha_segs_lc:
            errors.append("Gate 14 (lyrical_cinema): requires at least 1 cut with aha_reveal")
        for seg in aha_segs_lc:
            aha = seg["aha_reveal"]
            mode = str(aha.get("mode", "macro_proof")).strip().lower()
            if mode not in valid_aha_modes:
                errors.append(f"Gate 14 (lyrical_cinema): {seg['id']} invalid aha_reveal.mode {mode!r}")
                continue
            if category_val == "painting" and mode in ("pulse_ring", "outline_trace"):
                if not bool(aha.get("allow_vector_on_painting", False)):
                    warnings.append(
                        f"Gate 14 (lyrical_cinema/painting): {seg['id']} uses vector mode {mode!r} "
                        f"(macro_proof/soft_spotlight recommended; set allow_vector_on_painting: true to silence)"
                    )
            sr = seg.get("start_rect") or [0.0, 0.0, 1.0, 1.0]
            if mode in ("soft_spotlight", "pulse_ring"):
                px, py = float(aha.get("x", 0.5)), float(aha.get("y", 0.5))
                pr = float(aha.get("r", 0.08))
                if not (0.0 <= px <= 1.0 and 0.0 <= py <= 1.0):
                    errors.append(f"Gate 14: {seg['id']} aha_reveal ({mode}) coordinate [{px}, {py}] out of [0.0, 1.0]")
                if not (0.0 < pr <= 1.0):
                    errors.append(f"Gate 14: {seg['id']} aha_reveal ({mode}) radius r={pr} must be in (0.0, 1.0]")
            elif mode == "outline_trace":
                pts = aha.get("outline_points") or []
                if len(pts) < 2:
                    errors.append(f"Gate 14: {seg['id']} aha_reveal.outline_points requires >= 2 points")
                for pt in pts:
                    if len(pt) < 2 or not (0.0 <= float(pt[0]) <= 1.0 and 0.0 <= float(pt[1]) <= 1.0):
                        errors.append(f"Gate 14: {seg['id']} aha_reveal coordinate {pt} out of [0.0, 1.0]")
            if check_aha_subtitle_collision(aha, sr) and seg.get("subtitle_pos") != "top_safe" and seg.get("subtitle_y_override") is None:
                seg["subtitle_pos"] = "top_safe"
        # Gate 15 (story_first): only total_duration <= 59.5s is HARD FAIL; 30..55s is soft guide
        if pacing_mode == "story_first":
            tdur_sf = float(timeline.get("duration", 0.0))
            if tdur_sf > 59.5 + 1e-3:
                errors.append(f"Gate 15 (story_first): total duration ({tdur_sf:.2f}s) exceeds YouTube Shorts 59.5s hard limit")
            elif not (30.0 <= tdur_sf <= 55.0):
                warnings.append(f"Gate 15 (story_first): total duration ({tdur_sf:.2f}s) is outside recommended [30.0, 55.0]s soft guide")
    elif pacing_mode in ("auto_tier", "viral_short", "viral_depth") and timeline:
        main_segs = [s for s in timeline.get("segments", []) if s.get("kind") != "white_archive"]
        resolved_tier = resolve_content_tier(project)
        if pacing_mode == "viral_depth" and not (7 <= len(main_segs) <= 9):
            errors.append(f"Gate 15: viral_depth requires 7..9 main cuts (got {len(main_segs)})")
        elif pacing_mode == "auto_tier":
            tspec = TIER_SPECS[resolved_tier]
            if not (tspec["min_cuts"] <= len(main_segs) <= tspec["max_cuts"]):
                errors.append(
                    f"Gate 15: {resolved_tier} requires {tspec['min_cuts']}..{tspec['max_cuts']} main cuts (got {len(main_segs)})"
                )
        # Gate 13 & Density Gates: Cut 1 <= 2.3s (2.2s for viral_short/depth), Cut 2+ in 2.8..3.9s, Tier 2/3 rehook
        if not main_segs:
            errors.append(f"Gate 13: {pacing_mode} requires at least 1 main cut")
        else:
            c1 = main_segs[0]
            c1_limit = 2.3 if pacing_mode == "auto_tier" else 2.2
            if float(c1.get("duration", 99.0)) > c1_limit + 1e-3:
                errors.append(f"Gate 13: cut_01 duration ({c1.get('duration'):.2f}s) exceeds {c1_limit:.1f}s hook limit")
            if c1.get("act") != "hook":
                errors.append(f"Gate 13: cut_01.act must be 'hook' in {pacing_mode} mode")
            if c1.get("hook_type") not in VALID_HOOK_TYPES:
                errors.append(f"Gate 13: cut_01.hook_type must be one of {sorted(VALID_HOOK_TYPES)}")
            r1 = c1.get("start_rect") or [0, 0, 1, 1]
            r1_area = max(0.0, (float(r1[2]) - float(r1[0])) * (float(r1[3]) - float(r1[1])))
            if c1.get("cut_type") == "climax_fullshot" or r1_area >= 0.90:
                errors.append(f"Gate 13: cut_01 cannot be a full shot in {pacing_mode} mode")
            for seg_d in main_segs[1:]:
                sd = float(seg_d.get("duration", 0.0))
                if not (2.8 - 1e-3 <= sd <= 3.9 + 1e-3):
                    errors.append(f"Density Gate: {seg_d['id']} duration ({sd:.2f}s) must be in [2.8, 3.9]s")
            if pacing_mode == "auto_tier":
                if resolved_tier == "tier2":
                    mid_cuts = main_segs[4:7]
                    if not any(c.get("act") == "rehook" or isinstance(c.get("aha_reveal"), dict) for c in mid_cuts):
                        errors.append("Density Gate: tier2 requires at least 1 rehook/aha_reveal in Cut 5..7")
                elif resolved_tier == "tier3":
                    n_m = len(main_segs)
                    q1, q2 = main_segs[max(1, n_m // 3 - 1): n_m // 3 + 2], main_segs[max(1, (2 * n_m) // 3 - 1): (2 * n_m) // 3 + 2]
                    has_r1 = any(c.get("act") == "rehook" or isinstance(c.get("aha_reveal"), dict) for c in q1)
                    has_r2 = any(c.get("act") == "rehook" or isinstance(c.get("aha_reveal"), dict) for c in q2)
                    if not (has_r1 and has_r2):
                        errors.append("Density Gate: tier3 requires 2 rehooks (at 1/3 and 2/3 positions)")
        if resolved_audio_mode != "pure_score":
            hook_sfx_rel = audio_cfg.get("hook_sfx", "assets/sfx/hook_hit.wav")
            if not hook_sfx_rel or resolve_asset_path(root, str(hook_sfx_rel)) is None:
                errors.append(f"Gate 13: 0.00s hook_sfx file missing ({hook_sfx_rel})")

        # Gate 14: aha_vector_reveal Integrity Gate
        aha_segs = [s for s in main_segs if isinstance(s.get("aha_reveal"), dict)]
        if not aha_segs:
            errors.append(f"Gate 14: {pacing_mode} requires at least 1 cut with aha_reveal")
        for seg in aha_segs:
            aha = seg["aha_reveal"]
            mode = str(aha.get("mode", "outline_trace"))
            if mode == "macro_proof":
                continue
            if mode in ("pulse_ring", "soft_spotlight"):
                pts = [[float(aha.get("x", 0.5)), float(aha.get("y", 0.5))]]
                pr = float(aha.get("r", 0.08))
                if not (0.0 < pr <= 1.0):
                    errors.append(f"Gate 14: {seg['id']} aha_reveal ({mode}) radius r={pr} must be in (0.0, 1.0]")
            else:
                pts = aha.get("outline_points") or []
                if len(pts) < 2:
                    errors.append(f"Gate 14: {seg['id']} aha_reveal.outline_points requires >= 2 points")
            sr = seg.get("start_rect") or [0.0, 0.0, 1.0, 1.0]
            for pt in pts:
                if len(pt) < 2 or not (0.0 <= float(pt[0]) <= 1.0 and 0.0 <= float(pt[1]) <= 1.0):
                    errors.append(f"Gate 14: {seg['id']} aha_reveal coordinate {pt} out of [0.0, 1.0]")
                elif not (float(sr[0]) - 0.05 <= float(pt[0]) <= float(sr[2]) + 0.05 and float(sr[1]) - 0.05 <= float(pt[1]) <= float(sr[3]) + 0.05):
                    warnings.append(f"Gate 14: {seg['id']} aha_reveal coordinate {pt} lies outside ROI {sr}")
            if check_aha_subtitle_collision(aha, sr) and seg.get("subtitle_pos") != "top_safe" and seg.get("subtitle_y_override") is None:
                seg["subtitle_pos"] = "top_safe"

    # Gate 8: gallery_linger ending duration [6.0, 10.0] & plaque rights parentheses check
    if ending_mode_val == "gallery_linger" and timeline:
        end_seg = next((s for s in timeline.get("segments", []) if s.get("kind") == "white_archive"), None)
        if end_seg is None:
            errors.append("Gate 8 (gallery_linger): requires a white_archive ending segment")
        else:
            gdur = float(end_seg.get("duration", 0.0))
            if not (6.0 - 0.05 <= gdur <= 10.0 + 0.05):
                errors.append(f"Gate 8 (gallery_linger): ending duration ({gdur:.2f}s) must be in [6.0, 10.0]s")
        ending_v6_obj = project.get("ending") if isinstance(project.get("ending"), dict) else {}
        plaque_check_lines: list[tuple[str, str]] = []
        for k, v in ending_v6_obj.items():
            if k.startswith("plaque_lines_") and isinstance(v, list):
                for ln in v:
                    plaque_check_lines.append((k, str(ln)))
        if end_seg is not None and isinstance(end_seg.get("archive_plaque"), dict):
            for pk, pv in end_seg["archive_plaque"].items():
                if str(pv or "").strip():
                    plaque_check_lines.append((f"archive_plaque.{pk}", str(pv)))
        rights_re = _PLAQUE_RIGHTS_NO_FAIRUSE_RE if category_val in ("movie_poster", "album_cover") else _PLAQUE_RIGHTS_ALL_RE
        for src_k, line_txt in plaque_check_lines:
            if rights_re.search(line_txt):
                errors.append(
                    f"Gate 8 (gallery_linger): administrative/rights parenthetical forbidden in {src_k}: {line_txt!r}"
                )

    if ending_mode_val == "stamp_loop" and timeline:
        # Gate 15: stamp_loop Retention, 3-Line Plaque, IP Tier & Audio License Gate
        end_seg = next((s for s in timeline.get("segments", []) if s.get("kind") == "white_archive"), None)
        if end_seg is None:
            errors.append("Gate 15: stamp_loop requires a white_archive ending segment")
        else:
            sdur = float(end_seg.get("duration", 0.0))
            if not (2.5 - 0.05 <= sdur <= 3.1 + 0.05):
                errors.append(f"Gate 15: stamp_duration_sec ({sdur:.2f}s) must be in [2.5, 3.1]")
            plaque_obj = end_seg.get("archive_plaque") if isinstance(end_seg.get("archive_plaque"), dict) else {}
            nonempty_plaque_fields = [
                k for k in ("title_year", "creator", "summary_1line", "medium_dimensions", "spec_or_rarity", "collection_or_publisher")
                if str(plaque_obj.get(k) or "").strip()
            ]
            if len(nonempty_plaque_fields) > 3:
                errors.append(
                    f"Gate 15: stamp_loop archive_plaque must have at most 3 lines "
                    f"(found {len(nonempty_plaque_fields)} fields: {', '.join(nonempty_plaque_fields)})"
                )
        tdur = float(timeline.get("duration", 0.0))
        if pacing_mode == "auto_tier":
            tspec = TIER_SPECS[resolve_content_tier(project)]
            if not (tspec["min_sec"] <= tdur <= tspec["max_sec"]):
                errors.append(
                    f"Gate 15: {resolve_content_tier(project)} total duration ({tdur:.2f}s) must be in [{tspec['min_sec']}, {tspec['max_sec']}]s"
                )
        elif pacing_mode == "viral_depth":
            if not (26.0 <= tdur <= 33.0):
                errors.append(f"Gate 15: viral_depth total duration ({tdur:.2f}s) must be in [26.0, 33.0]s")
        elif pacing_mode != "story_first" and not (20.0 <= tdur <= 27.0):
            warnings.append(f"Gate 15: total duration ({tdur:.2f}s) is outside viral_short target [20.0, 27.0]s")
        ip_tier = project.get("ip_tier")
        if is_v6_schema and ip_tier not in VALID_IP_TIERS:
            errors.append(f"Gate 15: ip_tier must be one of {sorted(VALID_IP_TIERS)}")
        lic_candidates = [root / "evidence" / "audio_licenses.json", SKILL / "assets" / "sfx" / "audio_licenses.json"]
        if resolved_audio_mode != "pure_score" and not any(p.is_file() for p in lic_candidates):
            errors.append("Gate 15: evidence/audio_licenses.json missing for SFX license verification")

    # Gate 5: Subtitle Safe Box & Dual Typography Gate (cinema_lyric vs impact_54)
    if is_lyrical and timeline:
        from subtitle_engine import measure_subtitle_lines
        out_cfg = project.get("output", {}) if isinstance(project.get("output"), dict) else {}
        rp_cfg = project.get("readability_policy", {}) if isinstance(project.get("readability_policy"), dict) else {}
        ss_cfg = rp_cfg.get("subtitle_style", {}) if isinstance(rp_cfg.get("subtitle_style"), dict) else {}
        fixed_sz = int(ss_cfg.get("fixed_font_size") or out_cfg.get("font_size") or 48)
        max_w_px = int(ss_cfg.get("max_text_width_px") or 720)
        stroke_px = float(ss_cfg.get("stroke_width_px") or 2.2)
        lang_code = str(project.get("language", "ko")).lower()
        font_p = local_path(root, out_cfg.get("font_path", ""), font=True) if out_cfg.get("font_path") else None
        cap_box = out_cfg.get("caption_box")
        if isinstance(cap_box, list) and len(cap_box) == 4 and float(cap_box[3]) > 1470:
            errors.append(f"Gate 5 (cinema_lyric): output.caption_box bottom ({cap_box[3]}px) exceeds 1470px safe limit")
        for seg in timeline.get("segments", []):
            if seg.get("kind") == "white_archive":
                continue
            raw_cap = str(seg.get("caption", "")).strip()
            plain_cap = strip_semantic_tags(raw_cap).strip()
            seg_dur = float(seg.get("duration", 0.0))
            if not plain_cap:
                if seg_dur + 1e-3 < 1.8:
                    errors.append(f"Gate 5 (cinema_lyric): breathing_cut {seg['id']} duration ({seg_dur:.2f}s) < 1.8s minimum")
                continue
            is_climax_seg = (
                seg.get("cut_type") == "climax_fullshot"
                or str(seg.get("arc_stage") or "") in ("grace_or_core", "climax")
            )
            max_lines_allowed = 3 if is_climax_seg else 2
            lines = [ln.strip() for ln in plain_cap.splitlines() if ln.strip()]
            if len(lines) > max_lines_allowed:
                errors.append(f"Gate 5 (cinema_lyric): {seg['id']} has {len(lines)} lines (max {max_lines_allowed})")
            # Check Y bottom <= 1470px if subtitle_y_override set
            sy_ov = seg.get("subtitle_y_override")
            if isinstance(sy_ov, (int, float)):
                cy_px = float(sy_ov) * 1920.0 if 0.0 < float(sy_ov) <= 1.0 else float(sy_ov)
                est_bot = cy_px + (len(lines) * fixed_sz * 0.7)
                if est_bot > 1470.0:
                    errors.append(f"Gate 5 (cinema_lyric): {seg['id']} subtitle bottom (~{est_bot:.0f}px) exceeds 1470px")
            # Measure physical width <= 720px (no 12-char limit!)
            try:
                m_res = measure_subtitle_lines(
                    raw_cap, font_p, font_size_px=fixed_sz, stroke_px=stroke_px,
                    max_width_px=max_w_px, preset="cinema_lyric", root=root, lang=lang_code,
                )
                if not m_res["fits"]:
                    errors.append(
                        f"Gate 5 (cinema_lyric): {seg['id']} rendered width {m_res['max_width_px']}px at {fixed_sz}px exceeds {max_w_px}px"
                    )
            except Exception as exc:
                errors.append(f"Gate 5 (cinema_lyric): failed to measure {seg['id']}: {exc}")
            # Reading breath duration check (V6.2.2 ensemble_montage vs lyrical_cinema default)
            char_cnt = visible_char_count(raw_cap)
            if is_ensemble:
                non_ws_cnt = len(re.sub(r"\s+", "", plain_cap))
                char_rate = 0.05 if lang_code.startswith("en") else 0.08
                min_breath = max(2.1, non_ws_cnt * char_rate + 0.6)
            else:
                char_rate = 0.07 if lang_code.startswith("en") else 0.14
                min_breath = max(2.4, char_cnt * char_rate + 0.8)
            if seg_dur + 1e-3 < min_breath:
                errors.append(
                    f"Gate 5 (cinema_lyric): {seg['id']} duration ({seg_dur:.2f}s) < reading breath floor {min_breath:.2f}s ({char_cnt} chars)"
                )
        # Gate 6 (V6.2.2 cinema_lyric): Minimum semantic accent cuts >= 2 (unless allow_monochrome_subtitles: true)
        if not bool(project.get("allow_monochrome_subtitles", False)):
            accent_cuts = sum(
                1 for s in timeline.get("segments", [])
                if s.get("kind") != "white_archive"
                and any(tag in str(s.get("caption", "")) for tag in ("[gold]", "[red]", "[blue]"))
            )
            if accent_cuts < 2:
                errors.append(
                    f"Gate 6 (cinema_lyric): min_accent_cuts requires >= 2 cuts with [gold]/[red]/[blue] tags "
                    f"(found {accent_cuts}; set allow_monochrome_subtitles: true to override)"
                )
            elif accent_cuts > 7:
                warnings.append(
                    f"Gate 6 (cinema_lyric): {accent_cuts} cuts use semantic accent tags (recommended <= 7 cuts for restraint)"
                )
    elif (is_v6_schema or pacing_mode in ("auto_tier", "viral_short", "viral_depth")) and timeline:
        from subtitle_engine import measure_caption_width_px
        out_cfg = project.get("output", {}) if isinstance(project.get("output"), dict) else {}
        rp_cfg = project.get("readability_policy", {}) if isinstance(project.get("readability_policy"), dict) else {}
        ss_cfg = rp_cfg.get("subtitle_style", {}) if isinstance(rp_cfg.get("subtitle_style"), dict) else {}
        fixed_sz = int(ss_cfg.get("fixed_font_size", 66))
        max_w_px = int(ss_cfg.get("max_text_width_px", 760))
        stroke_px = int(ss_cfg.get("stroke_width_px", 7))
        lang_code = str(project.get("language", "ko")).lower()
        max_line_chars = 24 if lang_code.startswith("en") else 12
        font_p = local_path(root, out_cfg.get("font_path", ""), font=True) if out_cfg.get("font_path") else None
        for seg in timeline.get("segments", []):
            if seg.get("kind") == "white_archive":
                continue
            raw_cap = str(seg.get("caption", "")).strip()
            plain_cap = strip_semantic_tags(raw_cap).strip()
            if not plain_cap:
                continue
            lines = [ln.strip() for ln in plain_cap.splitlines() if ln.strip()]
            if len(lines) > 2:
                errors.append(f"V6.1 Line Gate: {seg['id']} has {len(lines)} lines (max 2)")
            for l_idx, ln in enumerate(lines, 1):
                if len(ln) > max_line_chars:
                    errors.append(
                        f"V6.1 Char Gate: {seg['id']} line {l_idx} has {len(ln)} chars ({ln!r}) > {max_line_chars} chars limit"
                    )
            if font_p and font_p.is_file():
                try:
                    w_px, _ = measure_caption_width_px(raw_cap, font_p, font_size_px=fixed_sz, stroke_px=stroke_px)
                    if w_px > max_w_px:
                        errors.append(
                            f"V6.1 Width Gate: {seg['id']} rendered width {w_px}px at {fixed_sz}px exceeds {max_w_px}px (shorten text; auto-shrink disabled)"
                        )
                except Exception as exc:
                    errors.append(f"V6.1 Width Gate: failed to measure {seg['id']}: {exc}")

    # Gate 4 (V6.2 lyrical_cinema): Duplicate framing IoU > 0.78 (unless intentional_callback) & crossfade block
    if is_lyrical and timeline:
        main_segs_g4 = [s for s in timeline.get("segments", []) if s.get("kind") != "white_archive"]
        for seg in main_segs_g4:
            tr_v = str(seg.get("transition") or "hard_cut").lower()
            if tr_v in ("crossfade", "dissolve"):
                errors.append(
                    f"Gate 4 (lyrical_cinema): {seg['id']} uses '{tr_v}' transition; only 'hard_cut' or 'dip_to_black' is allowed"
                )
        for i in range(len(main_segs_g4)):
            for j in range(i + 1, len(main_segs_g4)):
                if main_segs_g4[i].get("intentional_callback") or main_segs_g4[j].get("intentional_callback"):
                    continue
                ri = main_segs_g4[i].get("start_rect")
                rj = main_segs_g4[j].get("start_rect")
                if ri and rj:
                    pair_iou = bbox_iou(ri, rj)
                    if pair_iou > 0.78:
                        errors.append(
                            f"Gate 4 (lyrical_cinema): {main_segs_g4[i]['id']} vs {main_segs_g4[j]['id']} ROI IoU={pair_iou:.3f} > 0.78 (duplicate framing blocked; set intentional_callback: true if deliberate)"
                        )

    # Gate 16: V6.2 Literary Quality & Anti-Docent Gate (lyrical_cinema / V6.2) OR V6.1 Legacy Gate 16 (mystery_hook)
    if (is_v62_schema or is_lyrical) and timeline:
        main_segs_g16 = [s for s in timeline.get("segments", []) if s.get("kind") != "white_archive"]
        # 16a. Block 2 consecutive identical Korean ending patterns (excluding empty breathing cuts)
        non_empty_endings: list[tuple[str, str]] = []
        for seg in main_segs_g16:
            plain_cap = strip_semantic_tags(str(seg.get("caption", ""))).strip()
            if not plain_cap:
                continue
            pat = _extract_ko_ending_pattern(plain_cap)
            non_empty_endings.append((seg["id"], pat))
        for k in range(len(non_empty_endings) - 1):
            p1, p2 = non_empty_endings[k][1], non_empty_endings[k + 1][1]
            if p1 and p1 == p2:
                errors.append(
                    f"Gate 16 (Anti-Docent): 2 consecutive cuts ({non_empty_endings[k][0]}, {non_empty_endings[k + 1][0]}) "
                    f"repeat identical Korean ending pattern '~{p1}'"
                )
        # 16b. Block empty meta-evaluation words in main cut subtitles
        for seg in main_segs_g16:
            plain_cap = strip_semantic_tags(str(seg.get("caption", ""))).strip()
            if not plain_cap:
                continue
            meta_hits = [w for w in ANTI_DOCENT_META_BANNED if w in plain_cap]
            if meta_hits:
                errors.append(
                    f"Gate 16 (Anti-Docent): {seg['id']} contains banned meta-evaluation word(s) {meta_hits}"
                )
        # 16c. Verify 4-stage emotional arc presence in lyrical_cinema
        if is_lyrical:
            covered_buckets: set[str] = set()
            for seg in main_segs_g16:
                st = str(seg.get("arc_stage") or "").strip().lower()
                for b_name, b_vals in _ARC_STAGE_BUCKETS.items():
                    if st in b_vals:
                        covered_buckets.add(b_name)
            missing_stages = [b for b in ("stage1_setup", "stage2_reversal", "stage3_contrast", "stage4_grace") if b not in covered_buckets]
            if missing_stages:
                errors.append(
                    f"Gate 16 (lyrical_cinema): cuts[].arc_stage is missing required 4-stage emotional arc phase(s): {missing_stages}"
                )
    elif (is_v6_schema or pacing_mode in ("auto_tier", "viral_short", "viral_depth")) and timeline:
        from visual_fx import compute_pulse_ring_bounds
        main_segs_g16 = [s for s in timeline.get("segments", []) if s.get("kind") != "white_archive"]
        # 16a. All-pairs ROI IoU <= 0.65 (prevents both adjacent and non-adjacent framing repeats like Cut 1 vs Cut 5)
        for i in range(len(main_segs_g16)):
            for j in range(i + 1, len(main_segs_g16)):
                ri = main_segs_g16[i].get("start_rect")
                rj = main_segs_g16[j].get("start_rect")
                if ri and rj:
                    pair_iou = bbox_iou(ri, rj)
                    if pair_iou > 0.65:
                        errors.append(
                            f"Gate 16: {main_segs_g16[i]['id']} vs {main_segs_g16[j]['id']} ROI IoU={pair_iou:.3f} > 0.65 (duplicate framing blocked)"
                        )
        # 16b. Block 3 consecutive identical Korean sentence-ending syllables (e.g., 죠/요/다)
        endings_seq = []
        for seg in main_segs_g16:
            plain_cap = strip_semantic_tags(str(seg.get("caption", ""))).strip()
            cleaned = re.sub(r"[\s\.\,\?\!\'\"\)\]]+$", "", plain_cap)
            end_ch = cleaned[-1] if cleaned else ""
            endings_seq.append((seg["id"], end_ch))
        for k in range(len(endings_seq) - 2):
            e1, e2, e3 = endings_seq[k][1], endings_seq[k + 1][1], endings_seq[k + 2][1]
            if e1 and e1 == e2 == e3 and ("\uac00" <= e1 <= "\ud7a3"):
                errors.append(
                    f"Gate 16: 3 consecutive cuts ({endings_seq[k][0]}, {endings_seq[k+1][0]}, {endings_seq[k+2][0]}) "
                    f"end with identical syllable '{e1}'"
                )
        # 16c. pulse_ring bottom y <= 0.56 guard when subtitle sits at y >= 0.57
        for seg in main_segs_g16:
            aha = seg.get("aha_reveal")
            if isinstance(aha, dict) and str(aha.get("mode", "outline_trace")) == "pulse_ring":
                sub_y = float(seg.get("subtitle_y_override") if seg.get("subtitle_y_override") is not None else 0.65)
                if sub_y >= 0.57 and seg.get("subtitle_pos") != "top_safe":
                    _, _, _, ring_bottom_y = compute_pulse_ring_bounds(aha, seg.get("start_rect") or [0, 0, 1, 1])
                    if ring_bottom_y > 0.55:
                        errors.append(
                            f"Gate 16: {seg['id']} pulse_ring bottom_y={ring_bottom_y:.3f} > 0.55 collides with subtitle at y={sub_y:.2f}"
                        )

    # Gate 17: HookForge Anti-Boring Gate (mystery_hook only; skipped in lyrical_cinema)
    if (not is_lyrical) and (is_v6_schema or pacing_mode in ("auto_tier", "viral_short", "viral_depth")) and timeline:
        import difflib
        pub_g17 = project.get("publish", {}) if isinstance(project.get("publish"), dict) else {}
        raw_title = str(pub_g17.get("hook_title") or pub_g17.get("title") or "").strip()
        title_front = raw_title.split("|", 1)[0].strip() if raw_title else ""
        lang_g17 = str(project.get("language") or project.get("lang") or "ko").lower()
        if lang_g17.startswith("ko") and title_front:
            if re.match(r"^(?:\d{3,4}년|영화\s*포스터|명화|타로|책\s*표지|앨범\s*커버|장\s*노블레|프랜시스\s*쿠갓)", title_front):
                errors.append(f"Gate 17: Title cannot start with year, category label, or unfamiliar proper noun ({title_front!r})")
            for banned_end in ("알아봅니다", "해부합니다", "소개합니다", "살펴봅니다", "보여줍니다"):
                if banned_end in raw_title:
                    errors.append(f"Gate 17: Boring curator phrase '{banned_end}' forbidden in title")
        main_g17 = [s for s in timeline.get("segments", []) if s.get("kind") != "white_archive"]
        if main_g17:
            c1_raw = str(main_g17[0].get("caption", "")).strip()
            c1_plain = strip_semantic_tags(c1_raw).strip()
            if "[red]" not in c1_raw and "[gold]" not in c1_raw:
                errors.append("Gate 17: Cut 1 must contain [red] or [gold] emphasis tag")
            if lang_g17.startswith("ko"):
                c1_clean_end = re.sub(r"[\s\.\,\?\!\'\"\)\]]+$", "", c1_plain)
                for passive_end in ("보세요", "보입니다", "있습니다"):
                    if c1_clean_end.endswith(passive_end):
                        errors.append(f"Gate 17: Cut 1 cannot end with passive guide '{passive_end}'")
            if title_front and c1_plain:
                norm_t = re.sub(r"[\s\W_]+", "", title_front)
                norm_c1 = re.sub(r"[\s\W_]+", "", c1_plain)
                if norm_t and norm_c1:
                    sim = difflib.SequenceMatcher(None, norm_t, norm_c1).ratio()
                    if sim >= 0.70:
                        errors.append(f"Gate 17: Title front and Cut 1 similarity {sim:.0%} >= 70% (1-2 punch violated)")
        pc_txt = str(pub_g17.get("pinned_comment", "")).strip()
        if pc_txt and lang_g17.startswith("ko"):
            first_para = pc_txt.splitlines()[0].strip()
            if not any(m in first_para for m in ("?", "까요", "나요", "아닙니다", "아니라", "비밀", "진짜", "왜")):
                errors.append("Gate 17: Pinned comment opening must start with a question or twist hook")

    return {"ok": not errors, "errors": list(dict.fromkeys(errors)), "warnings": list(dict.fromkeys(warnings))}


def validate_project(project, root, require_storyboard=False):
    """Fail closed with a bounded diagnostic for malformed user-edited JSON."""
    try:
        return _validate_project(project, root, require_storyboard)
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError) as exc:
        return {"ok": False, "errors": [f"Malformed project; fix its structure before proceeding: {exc}"], "warnings": []}


def make_inspection(image_path, out_path, project_path=None):
    from PIL import Image, ImageDraw, ImageOps
    points = []
    if project_path and Path(project_path).is_file():
        try:
            proj, _ = load_project(project_path)
            points = proj.get("research", {}).get("points", [])
        except Exception:
            points = []
    with Image.open(image_path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1800, 1800))
        d = ImageDraw.Draw(im)
        w, h = im.size
        for n in range(1, 10):
            x, y = round(w * n / 10), round(h * n / 10)
            d.line((x, 0, x, h), fill="#00e0e0", width=1)
            d.line((0, y, w, y), fill="#00e0e0", width=1)
            d.text((x + 3, 3), f"{n/10:.1f}", fill="white", stroke_width=2, stroke_fill="black")
            d.text((3, y + 3), f"{n/10:.1f}", fill="white", stroke_width=2, stroke_fill="black")
        for idx, pt in enumerate(points, 1):
            bbox = pt.get("bbox")
            if isinstance(bbox, list) and len(bbox) == 4:
                bx0, by0, bx1, by1 = round(bbox[0] * w), round(bbox[1] * h), round(bbox[2] * w), round(bbox[3] * h)
                d.rectangle((bx0, by0, bx1, by1), outline="#FF3B30", width=3)
                d.text((bx0 + 6, by0 + 6), f"ROI #{idx}: {pt.get('id', '')}", fill="#FFCC00", stroke_width=2, stroke_fill="black")
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        im.save(out_path)
    return {"inspection_grid": str(out_path), "roi_boxes_drawn": len(points),
            "note": "Inspect the unmarked original as well; this is a coordinate aid, not a classifier"}


def verify_final_thumbnail(record, directory):
    """Verify the adjacent rendered thumbnail, never fall back to a plan image."""
    from PIL import Image
    path = Path(directory) / "thumbnail.jpg"
    thumbnail = record.get("thumbnail", {}) if isinstance(record, dict) else {}
    issues = []
    if not isinstance(thumbnail, dict):
        thumbnail = {}
    if thumbnail.get("filename") != "thumbnail.jpg":
        issues.append("Render provenance must identify final thumbnail.jpg")
    if (thumbnail.get("width"), thumbnail.get("height")) != (1080, 1920):
        issues.append("Render thumbnail dimensions must be 1080x1920")
    if thumbnail.get("frame") != 0:
        issues.append("Render thumbnail must represent the opening composed frame")
    result = {"filename": "thumbnail.jpg", "sha256": None, "width": None, "height": None}
    try:
        digest = sha256(path)
        result["sha256"] = digest
        if thumbnail.get("sha256") != digest:
            issues.append("Final thumbnail SHA-256 differs from render provenance")
        with Image.open(path) as im:
            im.load()
            result.update(width=im.width, height=im.height)
            if im.format != "JPEG" or im.size != (1080, 1920):
                issues.append("Final thumbnail must be a decodable 1080x1920 JPEG")
    except (OSError, ValueError) as exc:
        issues.append(f"Missing or invalid final thumbnail.jpg: {exc}")
    return result, issues


def generate_safezone_debug_grid(video, timeline, out_path):
    """Extract Cut 1, Aha! reveal, and final fullshot frames and overlay mobile Shorts UI forbidden zones."""
    from PIL import Image, ImageDraw
    import tempfile

    segs = [s for s in timeline.get("segments", []) if s.get("kind") != "white_archive"]
    if not segs:
        return None
    c1 = segs[0]
    aha_seg = next((s for s in segs if isinstance(s.get("aha_reveal"), dict)), segs[min(1, len(segs) - 1)])
    last_seg = segs[-1]

    picks = [
        ("Cut 1 (Hook)", float(c1["start"]) + min(float(c1["duration"]) * 0.55, 1.1)),
        ("Aha! Reveal", float(aha_seg["start"]) + min(float(aha_seg["duration"]) * 0.65, 1.8)),
    ]
    if len(segs) >= 7:
        penult = segs[-2]
        picks.append((f"{penult['id']} (Pre-Twist)", float(penult["start"]) + float(penult["duration"]) * 0.50))
    picks.append(("Final Fullshot", float(last_seg["start"]) + float(last_seg["duration"]) * 0.50))
    frames = []
    with tempfile.TemporaryDirectory(prefix=".safezone-") as tmpdir:
        for idx, (label, ts) in enumerate(picks):
            fp = Path(tmpdir) / f"f{idx}.png"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
                 "-ss", f"{max(0.0, ts):.3f}", "-i", str(video), "-frames:v", "1", str(fp)],
                capture_output=True, text=True, timeout=30,
            )
            if not fp.is_file():
                continue
            with Image.open(fp) as im:
                base = im.convert("RGBA")
            w, h = base.size
            sx, sy = w / 1080.0, h / 1920.0
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            dr = ImageDraw.Draw(overlay)
            # Forbidden zones in translucent red
            is_lyrical_grid = (str(timeline.get("narrative_mode") or "").lower() == "lyrical_cinema")
            right_x0 = 900 if is_lyrical_grid else 925
            zones = [
                ("TOP UI (0-220)", (0, 0, 1080, 220)),
                (f"RIGHT UI ({right_x0}-1080)", (right_x0, 880, 1080, 1560)),
                ("BOTTOM UI (1480-1920)", (0, 1480, 1080, 1920)),
            ]
            for z_label, (x0, y0, x1, y1) in zones:
                rx0, ry0, rx1, ry1 = round(x0 * sx), round(y0 * sy), round(x1 * sx), round(y1 * sy)
                dr.rectangle((rx0, ry0, rx1, ry1), fill=(255, 40, 40, 92), outline=(255, 80, 80, 220), width=3)
                dr.text((rx0 + 14, ry0 + 12), z_label, fill=(255, 255, 255, 240))
            # Safe text width vertical guide lines: 720px (x=180..900) for lyrical_cinema, 760px (x=160..920) for mystery_hook
            guide_xs = (180, 900) if is_lyrical_grid else (160, 920)
            for gx in guide_xs:
                px = round(gx * sx)
                dr.line([(px, round(220 * sy)), (px, round(1480 * sy))], fill=(80, 255, 140, 180), width=2)
            # Header tag
            dr.rectangle((14, round(225 * sy), 280, round(268 * sy)), fill=(0, 0, 0, 180))
            dr.text((24, round(235 * sy)), f"{label} @ {ts:.2f}s", fill=(255, 230, 120, 255))
            comp = Image.alpha_composite(base, overlay).convert("RGB")
            frames.append(comp.resize((540, 960), Image.Resampling.LANCZOS))
    if not frames:
        return None
    grid = Image.new("RGB", (540 * len(frames), 960), (16, 16, 20))
    for i, fr in enumerate(frames):
        grid.paste(fr, (i * 540, 0))
    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    grid.save(out_p, format="JPEG", quality=92)
    return str(out_p)


def technical_qa(project, root, video, report_path):
    tl = compile_timeline(project, root)
    data = probe(video)
    issues, warnings = [], []
    record_path = Path(video).resolve().parent / "render.json"
    record = {}
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            raise ValueError("Render provenance is not an object")
        if record.get("plan_sha256") != tl["plan_sha256"] or record.get("video_sha256") != sha256(video) or record.get("mode") != "final":
            issues.append("Render provenance is stale or is not the final render")
    except (OSError, ValueError):
        issues.append("Missing render.json provenance beside the video")
    thumbnail, thumbnail_issues = verify_final_thumbnail(record, Path(video).resolve().parent)
    issues.extend(thumbnail_issues)
    vs = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    aus = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    for key, expected in (("codec_name", "h264"), ("width", 1080), ("height", 1920), ("pix_fmt", "yuv420p")):
        if vs.get(key) != expected:
            issues.append(f"video {key}: expected {expected}, found {vs.get(key)}")
    if aus.get("codec_name") != "aac" or int(aus.get("sample_rate", 0)) != 48000:
        issues.append("Require an AAC 48kHz audio stream")
    duration = float(data.get("format", {}).get("duration", 0))
    if abs(duration - tl["duration"]) > max(0.15, 2 / tl["fps"]):
        issues.append("Encoded duration differs from planned duration")
    rate = vs.get("avg_frame_rate", "0/1").split("/")
    actual_fps = float(rate[0]) / max(1, float(rate[-1]))
    if abs(actual_fps - tl["fps"]) > 0.001:
        issues.append("Encoded frame rate differs from plan")
    if vs.get("nb_frames") and int(vs["nb_frames"]) != tl["total_frames"]:
        issues.append("Encoded frame count differs from plan")
    check = subprocess.run(["ffmpeg", "-v", "error", "-threads", "2", "-i", str(video),
                            "-f", "null", "-"], capture_output=True, text=True, timeout=240)
    if check.returncode or check.stderr.strip():
        issues.append("Decode errors: " + check.stderr[-500:])
    is_lyrical_qa = (str(tl.get("narrative_mode") or project.get("narrative_mode") or "").lower() == "lyrical_cinema")
    audio_cfg_qa = project.get("audio") if isinstance(project.get("audio"), dict) else {}
    is_pure_score_qa = (str(audio_cfg_qa.get("audio_mode") or ("pure_score" if is_lyrical_qa else "")).lower() == "pure_score")
    v6_loudness = (
        is_lyrical_qa
        or is_pure_score_qa
        or str(tl.get("ending_mode", "")) in ("stamp_loop", "gallery_linger")
        or str(tl.get("pacing_mode", "")) in ("auto_tier", "viral_short", "viral_depth", "story_first")
        or str(tl.get("schema_version", "")).startswith("6")
    )
    target_lufs = -16.0 if v6_loudness else -18.0
    target_lra = 12 if (is_lyrical_qa or is_pure_score_qa) else (9 if v6_loudness else 11)
    lufs_tolerance = 1.5 if (is_lyrical_qa or is_pure_score_qa) else 1.0
    measure = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-threads", "2", "-i", str(video),
                              "-vn", "-af", f"loudnorm=I={int(target_lufs)}:TP=-1.5:LRA={target_lra}:print_format=json",
                              "-f", "null", "-"], capture_output=True, text=True, timeout=240)
    loudness = None
    match = re.search(r'\{\s*"input_i".*?\}', measure.stderr, re.S)
    if match:
        loudness = json.loads(match.group())
        measured_i = float(loudness.get("input_i", "-inf"))
        if float(loudness.get("input_tp", "0")) > -0.5:
            issues.append("Audio true peak exceeds -0.5 dBTP")
        if measured_i < -40:
            issues.append("Audio is effectively silent or too quiet")
        elif v6_loudness and abs(measured_i - target_lufs) > lufs_tolerance:
            issues.append(f"Gate 15: Shorts loudness {measured_i:.2f} LUFS is outside {target_lufs:.1f} ± {lufs_tolerance:.1f} LU")
    else:
        issues.append("Could not measure encoded audio loudness")
    # V4.3 Zero-Delay Audio Start QA: verify there is no leading silence delay > 0.15s at video start (0.00s)
    # In pure_score mode, natural fade_in_sec (<= 1.0s) is permitted.
    max_lead_silence = (float(audio_cfg_qa.get("fade_in_sec", 0.5)) + 0.25) if is_pure_score_qa else 0.18
    lead_check = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-threads", "2", "-t", "3.0", "-i", str(video),
         "-vn", "-af", "silencedetect=noise=-40dB:d=0.15", "-f", "null", "-"],
        capture_output=True, text=True, timeout=30
    )
    s_start_m = re.search(r"silence_start:\s*(-?[0-9.]+)", lead_check.stderr or "")
    s_end_m = re.search(r"silence_end:\s*([0-9.]+)", lead_check.stderr or "")
    if s_start_m and s_end_m:
        s_st = float(s_start_m.group(1))
        s_en = float(s_end_m.group(1))
        if s_st <= 0.05 and s_en > max_lead_silence:
            issues.append(f"V4.3 Zero-Delay Audio QA failed: detected {s_en:.2f}s of leading silence at video start (0.00s). Music must start immediately at 0.00s.")
    safezone_grid_path = generate_safezone_debug_grid(video, tl, Path(video).resolve().parent / "debug_safezone_grid.jpg")
    report = {"ok": not issues, "errors": issues, "warnings": warnings,
              "schema_version": tl.get("schema_version", 1),
              "video_sha256": sha256(video), "plan_sha256": tl["plan_sha256"],
              "beat_drop_sync": tl.get("beat_drop_sync"),
              "thumbnail": thumbnail,
              "debug_safezone_grid": safezone_grid_path,
              "duration": duration, "fps": actual_fps, "dimensions": [vs.get("width"), vs.get("height")],
              "loudness": loudness, "checked_at": datetime.now(timezone.utc).isoformat(),
              "limitations": "Technical QA only; requires actual full playback, audio, policy and editorial review"}
    save_json(report_path, report)
    return report


def package_project(project_path, video, qa_path, destination):
    project, root = load_project(project_path)
    gate = validate_project(project, root, require_storyboard=True)
    if not gate["ok"]:
        raise ValueError("; ".join(gate["errors"]))
    digest = sha256(video)
    final = project.get("reviews", {}).get("final", {})
    if final.get("status") != "pass" or final.get("video_sha256") != digest or final.get("watched_full") is not True or final.get("audio_checked") is not True or not final.get("notes"):
        raise ValueError("Release requires an actual complete video/audio review bound to this file hash")
    qa = json.loads(Path(qa_path).read_text(encoding="utf-8"))
    plan = compile_timeline(project, root)
    if qa.get("ok") is not True or qa.get("video_sha256") != digest or qa.get("plan_sha256") != plan["plan_sha256"]:
        raise ValueError("Technical QA is missing, failed or stale")
    output_directory = Path(video).resolve().parent
    record_path = output_directory / "render.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("mode") != "final" or record.get("plan_sha256") != plan["plan_sha256"] or record.get("video_sha256") != digest:
        raise ValueError("Final render provenance is missing or stale")
    thumbnail, thumbnail_issues = verify_final_thumbnail(record, output_directory)
    if thumbnail_issues or qa.get("thumbnail") != thumbnail:
        raise ValueError("Final thumbnail is missing, changed since QA, or invalid: " + "; ".join(thumbnail_issues))
    destination = Path(destination).resolve()
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Release destination must be new or empty")
    destination.mkdir(parents=True, exist_ok=True)
    paths = {Path(project_path).resolve(), Path(video).resolve(), Path(qa_path).resolve(),
             record_path, output_directory / "thumbnail.jpg"}
    for name in ("artwork", "music"):
        item = project[name]
        paths.add(local_path(root, item["image"]["path"] if name == "artwork" else item["path"]))
        for ev in item["rights"]["evidence"]:
            paths.add(local_path(root, ev["path"]))
    for source in project["research"]["sources"]:
        paths.add(local_path(root, source["snapshot_path"]))
    for name in ("captions.srt", "storyboard.jpg", "timeline.json",
                 "carousel_contact_sheet_ko.jpg", "carousel_contact_sheet_ja.jpg",
                 "carousel_contact_sheet_en.jpg"):
        for directory in (Path(video).resolve().parent, root / "plan", root / "output"):
            f = directory / name
            if f.is_file():
                paths.add(f)
                break
    locales_dir = root / "locales"
    if locales_dir.is_dir():
        for lf in locales_dir.glob("*.json"):
            paths.add(lf)
    for lg in REQUIRED_LANGS:
        lg_dir = root / "output" / lg
        if lg_dir.is_dir():
            for fn in ("final.mp4", "captions.srt", "thumbnail.jpg", "render.json", "pinned_comment.txt", "description.txt", "title.txt"):
                if (lg_dir / fn).is_file():
                    paths.add(lg_dir / fn)
        lg_flat = root / "output" / f"final_{lg}.mp4"
        if lg_flat.is_file():
            paths.add(lg_flat)
        for sidecar in (f"pinned_comment_{lg}.txt", f"description_{lg}.txt", f"title_{lg}.txt"):
            sc_path = root / "output" / sidecar
            if sc_path.is_file():
                paths.add(sc_path)
        carousel_lg_dir = root / "output" / f"carousel_{lg}"
        if carousel_lg_dir.is_dir():
            for cf in carousel_lg_dir.iterdir():
                if cf.is_file():
                    paths.add(cf)
    archive = []
    for source in sorted(paths):
        rel = source.relative_to(root) if source.is_relative_to(root) else Path("output") / source.name
        target = destination / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if source != target:
            shutil.copy2(source, target)
        archive.append({"path": str(rel), "sha256": sha256(target)})
    art, music = project["artwork"], project["music"]
    text = [project["publish"].get("description", "").strip(),
            f"작품: {art['artist']} — {art['title']} ({art['date_display']})", art["source_url"],
            f"이미지 이용 근거: {art['rights']['basis']} — {art['rights']['license_url']}",
            "편집(V2): 4K 질감 보존 전처리, 멀티 ROI 시퀀스 크롭, 시맨틱 2색([red]/[blue]) 자막, 비트-드롭 동기화, 화이트 갤러리 도록 엔딩.",
            f"음악: {music['title']} — {music['creator']}", music["source_url"],
            f"음원 이용 근거: {music['rights']['basis']} — {music['rights']['license_url']}",
            "음원 편집: 비트-드롭 구간 동기화, 음량 조정(-18 LUFS), 페이드" + (", 반복." if music.get("loop") else ".")]
    for item in (art, music):
        if item["rights"].get("attribution"):
            text.append(item["rights"]["attribution"])
    text += ["해설 참고자료:"] + [f"{s['title']}: {s['url']}" for s in project["research"]["sources"]]
    try:
        from render import _apply_locale, _extract_youtube_description, _build_hooking_title
    except Exception:
        _apply_locale = None
        _extract_youtube_description = None
        _build_hooking_title = None
    base_desc_clean = sanitize_youtube_text("\n\n".join(t for t in text if t))
    (destination / "description.txt").write_text(base_desc_clean + "\n", encoding="utf-8")
    base_pc = sanitize_youtube_text(str(project.get("publish", {}).get("pinned_comment", "")).strip())
    if base_pc:
        (destination / "pinned_comment.txt").write_text(base_pc + "\n", encoding="utf-8")
    base_lang = str(project.get("language", "ko") or "ko")
    if _build_hooking_title:
        base_title = _build_hooking_title(project, plan, base_desc_clean, base_pc, base_lang)
    else:
        base_title = sanitize_youtube_text(project["publish"].get("title", art["title"]))
    (destination / "title.txt").write_text(base_title + "\n", encoding="utf-8")
    pinned_sections = []
    desc_sections = []
    title_sections = []
    files_map = project.get("locales", {}).get("files", {}) if isinstance(project.get("locales"), dict) else {}
    for lg in REQUIRED_LANGS:
        rel_path = files_map.get(lg) or f"locales/{lg}.json"
        lp = (root / rel_path).resolve()
        if lp.is_file():
            try:
                ldata = json.loads(lp.read_text(encoding="utf-8"))
                lpc = sanitize_youtube_text(str(ldata.get("publish", {}).get("pinned_comment", "")).strip())
                if lpc:
                    (destination / f"pinned_comment_{lg}.txt").write_text(lpc + "\n", encoding="utf-8")
                    pinned_sections.append(f"## [{lg}]\n\n{lpc}")
                ldesc = ""
                if _apply_locale and _extract_youtube_description:
                    loc_proj, _ = _apply_locale(project, plan, root, lg)
                    ldesc = sanitize_youtube_text(_extract_youtube_description(loc_proj, lg))
                    if ldesc:
                        (destination / f"description_{lg}.txt").write_text(ldesc + "\n", encoding="utf-8")
                        desc_sections.append(f"## [{lg}]\n\n{ldesc}")
                    if _build_hooking_title:
                        ltitle = _build_hooking_title(loc_proj, plan, ldesc, lpc, lg)
                    else:
                        ltitle = sanitize_youtube_text(str((loc_proj.get("publish") or {}).get("title", "")).strip())
                    if ltitle:
                        (destination / f"title_{lg}.txt").write_text(ltitle + "\n", encoding="utf-8")
                        title_sections.append(f"## [{lg}]\n\n{ltitle}")
            except Exception:
                pass
    if pinned_sections:
        (destination / "pinned_comments_all.md").write_text(
            f"# Pinned Comments — {sanitize_youtube_text(art['title'])}\n\n" + "\n\n---\n\n".join(pinned_sections) + "\n",
            encoding="utf-8",
        )
    if desc_sections:
        (destination / "descriptions_all.md").write_text(
            f"# YouTube Descriptions — {sanitize_youtube_text(art['title'])}\n\n" + "\n\n---\n\n".join(desc_sections) + "\n",
            encoding="utf-8",
        )
    if title_sections:
        (destination / "titles_all.md").write_text(
            f"# YouTube Hooking Titles — {sanitize_youtube_text(art['title'])}\n\n" + "\n\n---\n\n".join(title_sections) + "\n",
            encoding="utf-8",
        )
    ig_sections = []
    try:
        from render import _apply_locale, build_instagram_caption
        for lg in REQUIRED_LANGS:
            loc_proj, _ = _apply_locale(project, plan, root, lg)
            ig_text = build_instagram_caption(loc_proj, lg)
            if ig_text:
                (destination / f"instagram_caption_{lg}.txt").write_text(ig_text + "\n", encoding="utf-8")
                ig_sections.append(f"## [{lg}]\n\n{ig_text}")
    except Exception:
        pass
    if ig_sections:
        (destination / "instagram_captions_all.md").write_text(
            f"# Instagram Carousel Captions — {art['title']}\n\n" + "\n\n---\n\n".join(ig_sections) + "\n",
            encoding="utf-8",
        )
    save_json(destination / "release.json", {"status": "locally_reviewed", "schema_version": project.get("schema_version", 2),
                                             "video_sha256": digest, "beat_drop_sync": plan.get("beat_drop_sync"),
                                             "files": archive, "warnings": gate["warnings"],
                                             "platform_approval": "not_assessed", "uploaded": False})
    return {"release_directory": str(destination), "status": "locally_reviewed", "uploaded": False,
            "note": "Save durable deliverables with Library or the user's established destination; no platform approval is implied"}


def import_art(project_path, asset_path, replace=False):
    project, root = load_project(project_path)
    asset_path = Path(asset_path).resolve()
    if not asset_path.is_relative_to(root):
        raise ValueError("Download the artwork bundle inside this project's directory first")
    candidate = json.loads(asset_path.read_text(encoding="utf-8"))
    if project.get("artwork", {}).get("image", {}).get("sha256") and not replace:
        raise ValueError("A linked artwork exists. Use --replace only when intentionally replacing it; prior project is backed up")
    linked = {k: copy.deepcopy(candidate[k]) for k in ("title", "artist", "date_display", "source_url", "image", "rights")}
    image_path = local_path(asset_path.parent, linked["image"]["path"])
    if sha256(image_path) != linked["image"].get("sha256"):
        raise ValueError("Downloaded image hash changed before import")
    linked["image"]["path"] = str(image_path.relative_to(root)).replace("\\", "/")
    for evidence in linked["rights"].get("evidence", []):
        ep = local_path(asset_path.parent, evidence["path"])
        if sha256(ep) != evidence.get("sha256"):
            raise ValueError("Downloaded metadata evidence changed before import")
        evidence["path"] = str(ep.relative_to(root)).replace("\\", "/")
    linked["rights"]["status"] = "pending"
    linked["rights"]["work_rights"] = "pending"
    linked["rights"]["reproduction_rights"] = "pending"
    template = json.loads((SKILL / "assets/project.template.json").read_text(encoding="utf-8"))
    backup = root / "backups" / ("project-before-art-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    save_json(backup, project)
    project["artwork"] = linked
    project["research"] = template["research"]
    project["story"] = template["story"]
    project["reviews"] = template["reviews"]
    save_json(project_path, project)
    return {"project": str(Path(project_path).resolve()), "backup": str(backup),
            "artwork": linked["title"], "status": "pending_research_and_reviews",
            "note": "Paths rebased; old artwork research, story and reviews reset; music preserved"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    init = commands.add_parser("init")
    init.add_argument("--project-dir", required=True)
    init.add_argument("--id", default="archive-short-v2")
    init.add_argument("--category", default="painting", choices=list(CATEGORIES.keys()))
    art = commands.add_parser("import-art")
    art.add_argument("--project", required=True)
    art.add_argument("--asset", required=True)
    art.add_argument("--replace", action="store_true")
    prep = commands.add_parser("preprocess-art", help="Module 1: 4K super-resolution upscaling + paper/film grain preservation")
    prep.add_argument("--project", required=True)
    prep.add_argument("--target-long-edge", type=int, default=3840)
    prep.add_argument("--preserve-grain", action="store_true", default=True)
    prep.add_argument("--no-grain", dest="preserve_grain", action="store_false")
    prep.add_argument("--grain-strength", type=float, default=0.016)
    inspect = commands.add_parser("inspect-image")
    inspect.add_argument("--image", required=True)
    inspect.add_argument("--out", required=True)
    inspect.add_argument("--project", default=None, help="Optional project.json to overlay numbered ROI boxes")
    pre = commands.add_parser("preflight")
    pre.add_argument("--project", required=True)
    pre.add_argument("--require-storyboard", action="store_true")
    pre.add_argument("--out")
    plan = commands.add_parser("plan")
    plan.add_argument("--project", required=True)
    plan.add_argument("--out-dir", required=True)
    plan.add_argument("--draft", action="store_true", help="Create review materials before rights/music gates; never render a final")
    qa = commands.add_parser("qa")
    qa.add_argument("--project", required=True)
    qa.add_argument("--video", required=True)
    qa.add_argument("--out", required=True)
    pack = commands.add_parser("package")
    pack.add_argument("--project", required=True)
    pack.add_argument("--video", required=True)
    pack.add_argument("--qa", required=True)
    pack.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    if args.command == "doctor":
        import importlib.util
        result = {"version": VERSION, "python": sys.version.split()[0], "ffmpeg": shutil.which("ffmpeg"), "ffprobe": shutil.which("ffprobe"),
                  "Pillow": importlib.util.find_spec("PIL") is not None, "fontTools": importlib.util.find_spec("fontTools") is not None,
                  "categories": list(CATEGORIES.keys())}
        result["ok"] = all(result[k] for k in ("ffmpeg", "ffprobe", "Pillow", "fontTools")) and sys.version_info >= (3, 10)
    elif args.command == "init":
        dest = Path(args.project_dir).resolve()
        path = dest / "project.json"
        if path.exists():
            raise ValueError("Existing project.json preserved; use a fresh project directory")
        dest.mkdir(parents=True, exist_ok=True)
        data = json.loads((SKILL / "assets/project.template.json").read_text(encoding="utf-8"))
        data["project_id"] = args.id
        data["category"] = args.category
        save_json(path, data)
        for directory in ("media", "evidence", "research", "plan", "output", "locales"):
            (dest / directory).mkdir(exist_ok=True)
        result = {"project": str(path), "category": args.category, "status": "pending_research_and_reviews"}
    elif args.command == "preprocess-art":
        result = preprocess_artwork_4k(args.project, args.target_long_edge, args.preserve_grain, args.grain_strength)
    elif args.command == "inspect-image":
        result = make_inspection(args.image, args.out, args.project)
    elif args.command == "import-art":
        result = import_art(args.project, args.asset, args.replace)
    else:
        data, root = load_project(args.project)
        if args.command == "preflight":
            result = validate_project(data, root, args.require_storyboard)
            if args.out:
                save_json(args.out, result)
        elif args.command == "plan":
            gate = validate_project(data, root)
            if not gate["ok"] and not args.draft:
                raise ValueError("; ".join(gate["errors"]))
            timeline = compile_timeline(data, root)
            destination = Path(args.out_dir).resolve()
            destination.mkdir(parents=True, exist_ok=True)
            save_json(destination / "timeline.json", timeline)
            from render import make_storyboard
            images = make_storyboard(data, timeline, root, destination / "storyboard.jpg")
            if args.draft:
                from PIL import Image, ImageDraw
                for key in ("storyboard", "thumbnail"):
                    path = Path(images[key])
                    with Image.open(path) as im:
                        im = im.convert("RGB")
                        draw = ImageDraw.Draw(im)
                        draw.rectangle((0, 0, im.width, 32), fill="darkred")
                        draw.text((10, 10), "DRAFT - NOT CLEARED FOR RENDER / UPLOAD", fill="white")
                        im.save(path)
            result = {"plan_sha256": timeline["plan_sha256"], "duration": timeline["duration"],
                      "beat_drop_sync": timeline.get("beat_drop_sync"),
                      "timeline": str(destination / "timeline.json"), **images,
                      "status": "draft" if args.draft else "awaiting_visual_review", "preflight": gate}
            save_json(destination / "plan-status.json", result)
        elif args.command == "qa":
            result = technical_qa(data, root, args.video, args.out)
        elif args.command == "package":
            result = package_project(args.project, args.video, args.qa, args.out_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok", True) else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
