#!/usr/bin/env python3
"""Deterministic V2 still-art & visual-archive renderer.

Supports:
- Module 1: Multi-ROI (5-7 cuts) sequence crop & optional micro-zoom (100% -> 103%)
- Module 2: 3-Act narrative structure (Hook -> Contrast -> Punchline -> White Archive)
- Module 3: Semantic 2-color ([red]/[blue]) subtitle parser & burned-in renderer
- Module 4: BGM beat-drop (build_up_start_ms / drop_timestamp_ms) synchronization
- Module 5: White Gallery Archive (#FFFFFF) ending with drop shadow & serif plaque
- Module 6: Multi-language (--lang ko|ja|en) localization layer
"""
from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any
import unicodedata

import warnings
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps
warnings.filterwarnings("ignore", category=DeprecationWarning)

from audio_mixer import analyze_music, build_audio_filter_complex, music_settings
from exporters import (
    export_sidecar_texts,
    extract_hook_candidates,
    extract_pinned_comment,
    extract_youtube_description,
    sanitize_youtube_text,
)
from subtitle_engine import (
    CINEMA_LYRIC_DEFAULT_COLORS,
    CaptionLayout,
    FontFace,
    MIN_FONT_AT_1080,
    _layout_caption,
    apply_bg_collision_guard,
    compose_kinetic_caption,
    detect_region_luma,
    find_cinema_lyric_font,
    parse_semantic_chars,
    render_series_badge,
    resolve_font_face,
    strip_semantic_tags,
)
from visual_fx import (
    apply_visual_fx,
    build_spotlight_mask,
    check_aha_subtitle_collision,
    detect_poster_text_collision,
)


class RenderError(RuntimeError):
    """An actionable, non-successful rendering outcome."""


_CLOSE_PUNCTUATION = set(",.!?:;%)]}〉》」』】〕〗〙〛…。，！？、：；")
_SEMANTIC_TAG_RE = re.compile(r"\[(red|blue|gold)\](.*?)\[/\1\]", re.DOTALL)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _media_path(root: Path, value: str, *, allow_absolute: bool = False) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise RenderError("A required media/font path is empty.")
    relative = Path(value).expanduser()
    if relative.is_absolute() and not allow_absolute:
        raise RenderError(f"Media paths must be project-relative: {value}")
    path = (relative if relative.is_absolute() else root / relative).resolve()
    if not allow_absolute and not path.is_relative_to(root.resolve()):
        raise RenderError(f"Media path leaves the project directory: {value}")
    if not path.is_file():
        raise RenderError(f"Required file does not exist: {path}")
    return path


def _check_output_path(path: Path) -> None:
    skill_root = Path(__file__).resolve().parent.parent
    resolved = path.resolve()
    if resolved.is_relative_to(skill_root) and not resolved.is_relative_to(skill_root / "projects"):
        raise RenderError("Write work products to a project directory, not the installed skill root.")


def load_artwork(path: Path | str) -> Image.Image:
    """Load exactly the supplied still, applying EXIF orientation and its ICC profile."""
    try:
        with Image.open(path) as original:
            if getattr(original, "n_frames", 1) != 1:
                raise RenderError("Artwork must be one still image, not an animation.")
            image = ImageOps.exif_transpose(original)
            image.load()
            alpha = image.getchannel("A") if "A" in image.getbands() else None
            if alpha is None and "transparency" in image.info:
                alpha = image.convert("RGBA").getchannel("A")
            profile = image.info.get("icc_profile")
            if profile:
                from PIL import ImageCms
                try:
                    image = ImageCms.profileToProfile(
                        image, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                        ImageCms.createProfile("sRGB"), outputMode="RGB",
                    )
                except (ValueError, OSError, ImageCms.PyCMSError) as exc:
                    raise RenderError(f"Cannot interpret artwork ICC profile: {exc}") from exc
            else:
                image = image.convert("RGB")
            if alpha is not None:
                image.putalpha(alpha)
            return image.copy()
    except RenderError:
        raise
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise RenderError(f"Cannot load artwork {path}: {exc}") from exc


def _font_family(font: Any) -> str:
    names = font["name"].names if "name" in font else []
    for name_id in (16, 1):
        for entry in names:
            if entry.nameID == name_id and entry.platformID == 3:
                try:
                    return entry.toUnicode()
                except UnicodeError:
                    continue
    return "Unnamed font"


def _clusters_tagged(tagged_chars: list[tuple[str, str]]) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    for char, role in tagged_chars:
        if result and unicodedata.combining(char):
            prev_char, prev_role = result[-1]
            result[-1] = (prev_char + char, prev_role)
        else:
            result.append((char, role))
    return result


def _measure(draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont,
             text: str, stroke: int) -> tuple[int, int, int, int]:
    return draw.textbbox((0, 0), text, font=font, stroke_width=stroke)


def _wrap_tagged_paragraph(paragraph: str, draw: ImageDraw.ImageDraw,
                           font: ImageFont.FreeTypeFont, width: int,
                           stroke: int) -> list[list[tuple[str, str]]]:
    tagged = _clusters_tagged(parse_semantic_chars(paragraph.strip()))
    while tagged and tagged[0][0].isspace():
        tagged.pop(0)
    while tagged and tagged[-1][0].isspace():
        tagged.pop()
    lines: list[list[tuple[str, str]]] = []
    remaining = tagged
    while remaining:
        low, high, fit = 1, len(remaining), 0
        while low <= high:
            middle = (low + high) // 2
            candidate_str = "".join(c for c, _ in remaining[:middle])
            bounds = _measure(draw, font, candidate_str, stroke)
            if bounds[2] - bounds[0] <= width:
                fit, low = middle, middle + 1
            else:
                high = middle - 1
        if fit == 0:
            return [remaining] * 3
        end = fit
        if fit < len(remaining):
            breaks = [index for index in range(1, fit + 1)
                      if remaining[index - 1][0].isspace()]
            if breaks:
                end = breaks[-1]
            elif remaining[fit][0][0] in _CLOSE_PUNCTUATION and fit > 1:
                end = fit - 1
        line_tokens = list(remaining[:end])
        while line_tokens and line_tokens[0][0].isspace():
            line_tokens.pop(0)
        while line_tokens and line_tokens[-1][0].isspace():
            line_tokens.pop()
        if line_tokens:
            lines.append(line_tokens)
        remaining = remaining[end:]
        while remaining and remaining[0][0].isspace():
            remaining.pop(0)
        if len(lines) > 2:
            return lines
    return lines


def _group_runs(line_tokens: list[tuple[str, str]]) -> list[tuple[str, str]]:
    runs: list[tuple[str, str]] = []
    for ch, role in line_tokens:
        if runs and runs[-1][1] == role:
            runs[-1] = (runs[-1][0] + ch, role)
        else:
            runs.append((ch, role))
    return runs


def _analyze_scrim_and_collision(artwork_frame: Image.Image, box: tuple[int, int, int, int],
                                 has_red: bool, has_blue: bool,
                                 opacity_range: tuple[float, float] = (0.48, 0.62),
                                 guard_enabled: bool = True) -> tuple[float, bool]:
    """Analyze background luminance, linework edge density, and red/blue color collision inside caption box."""
    left, top, right, bottom = box
    crop = artwork_frame.crop((max(0, left), max(0, top), min(artwork_frame.width, right), min(artwork_frame.height, bottom))).convert("RGB")
    small = crop.resize((48, 24), Image.Resampling.BILINEAR)
    pixels = list(small.getdata())
    if not pixels:
        return opacity_range[0], False
    lumas = [(0.299 * r + 0.587 * g + 0.114 * b) / 255.0 for r, g, b in pixels]
    mean_luma = sum(lumas) / len(lumas)
    edges = crop.convert("L").resize((64, 32), Image.Resampling.BILINEAR).filter(ImageFilter.FIND_EDGES)
    edge_vals = list(edges.getdata())
    edge_density = (sum(edge_vals) / (len(edge_vals) * 255.0)) if edge_vals else 0.0

    red_ratio = sum(1 for r, g, b in pixels if r > 135 and (r - g) > 35 and (r - b) > 35) / len(pixels)
    yellow_ratio = sum(1 for r, g, b in pixels if r > 170 and g > 145 and b < 130) / len(pixels)
    blue_ratio = sum(1 for r, g, b in pixels if b > 125 and (b - r) > 20) / len(pixels)
    collision = bool(guard_enabled and ((has_red and (red_ratio > 0.14 or yellow_ratio > 0.28))
                                        or (has_blue and (blue_ratio > 0.14 or yellow_ratio > 0.35))))
    lo, hi = opacity_range
    factor = min(1.0, max(0.0, (mean_luma - 0.20) * 0.85 + edge_density * 1.35))
    opacity = lo + (hi - lo) * factor
    if collision:
        opacity = max(opacity, max(0.58, hi - 0.02))
    return round(min(0.70, max(lo, opacity)), 3), collision


def _build_adaptive_scrim(size: tuple[int, int], text_y_span: tuple[int, int],
                          box: tuple[int, int, int, int], opacity: float) -> Image.Image:
    """Create a soft horizontal gradient band scrim behind the caption text band."""
    w, h = size
    scale_y = h / 1920.0
    y0, y1 = text_y_span
    if y1 <= y0:
        y0, y1 = box[1], box[3]
    pad_inner = max(8, round(34 * scale_y))
    feather = max(16, round(78 * scale_y))
    core_top = max(0, y0 - pad_inner)
    core_bot = min(h, y1 + pad_inner)
    band_top = max(0, core_top - feather)
    band_bot = min(h, core_bot + feather)
    max_alpha = int(round(255 * max(0.0, min(0.85, opacity))))

    alpha_col = Image.new("L", (1, h), 0)
    for y in range(band_top, band_bot):
        if y < core_top:
            t = (y - band_top) / float(max(1, core_top - band_top))
            a = int(round(max_alpha * (t * t * (3 - 2 * t))))
        elif y > core_bot:
            t = (band_bot - y) / float(max(1, band_bot - core_bot))
            a = int(round(max_alpha * (t * t * (3 - 2 * t))))
        else:
            a = max_alpha
        alpha_col.putpixel((0, y), a)
    alpha_mask = alpha_col.resize((w, h), Image.Resampling.BILINEAR)
    scrim = Image.new("RGBA", (w, h), (10, 10, 14, 0))
    scrim.putalpha(alpha_mask)
    return scrim


def prepare_captions(project: dict, timeline: dict, root: Path,
                     size: tuple[int, int],
                     source: Image.Image | None = None) -> dict[str, CaptionLayout]:
    output = project.get("output", {})
    rp = project.get("readability_policy", {}) if isinstance(project.get("readability_policy"), dict) else {}
    sub_style = rp.get("subtitle_style", {}) if isinstance(rp.get("subtitle_style"), dict) else {}
    narrative_mode = str(project.get("narrative_mode") or timeline.get("narrative_mode") or "").strip().lower()
    active_lang = str(timeline.get("language") or project.get("language") or "ko")
    subtitle_preset = str(
        sub_style.get("preset")
        or output.get("subtitle_preset")
        or ("cinema_lyric" if narrative_mode == "lyrical_cinema" else "impact_54")
    ).strip().lower()
    is_cinema = (subtitle_preset == "cinema_lyric")

    text = "\n".join(str(segment.get("caption", "")) for segment in timeline["segments"])
    raw_font_path = output.get("font_path", "")
    fallback_font_path: Path | None = None
    if raw_font_path:
        try:
            fallback_font_path = _media_path(root, raw_font_path, allow_absolute=True)
        except RenderError:
            fallback_font_path = None
    if is_cinema:
        face = find_cinema_lyric_font(root, fallback_font_path, text or "가나다ABC123", lang=active_lang)
    else:
        font_path = _media_path(root, raw_font_path, allow_absolute=True)
        face = resolve_font_face(font_path, text or "가나다ABC123")

    reference = (int(timeline["width"]), int(timeline["height"]))
    box = output.get("caption_box", [180, 1120, 900, 1460] if is_cinema else [72, 1180, 1008, 1560])
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        raise RenderError("caption_box must contain left, top, right, bottom.")
    requested_size = float(sub_style.get("font_size_px") or output.get("font_size", 48 if is_cinema else 68))
    stroke_ref_px = float(sub_style.get("stroke_width_px", 2.2 if is_cinema else 7))
    default_sem = dict(CINEMA_LYRIC_DEFAULT_COLORS) if is_cinema else {"red": "#FF4D4D", "blue": "#52B0FF", "gold": "#F5D27A"}
    semantic_colors = {**default_sem, **(output.get("semantic_colors") or {})}
    if sub_style.get("semantic_red_hex"):
        semantic_colors["red"] = sub_style["semantic_red_hex"]
    if sub_style.get("semantic_blue_hex"):
        semantic_colors["blue"] = sub_style["semantic_blue_hex"]
    if sub_style.get("semantic_gold_hex"):
        semantic_colors["gold"] = sub_style["semantic_gold_hex"]
    background = output.get("background", "#101014")
    if source is None:
        try:
            source = load_artwork(_media_path(root, project["artwork"]["image"]["path"]))
        except Exception:
            source = None

    try:
        schema_num = float(project.get("schema_version", 0) or 0)
    except (TypeError, ValueError):
        schema_num = 0.0
    is_v6 = (
        (schema_num >= 6.0)
        or str(timeline.get("ending_mode")) in ("stamp_loop", "gallery_linger")
        or str(timeline.get("pacing_mode")) in ("auto_tier", "viral_short", "viral_depth", "story_first")
        or is_cinema
    )
    if is_cinema:
        fixed_font_size: float | None = float(sub_style.get("fixed_font_size") or output.get("font_size") or 48)
        max_text_width_px: float | None = float(sub_style.get("max_text_width_px") or 720)
    else:
        fixed_font_size = float(sub_style.get("fixed_font_size", 66)) if is_v6 else None
        max_text_width_px = float(sub_style.get("max_text_width_px", 760)) if is_v6 else None
    category = str(timeline.get("category") or project.get("category") or "painting")
    if is_v6 and not is_cinema:
        # V6.1 Golden Zone: x 160..920 (760px max width within 800px box), y 58%~62% (center 1160px)
        box = [140, 1030, 940, 1290]
    elif is_cinema:
        # V6.2 cinema_lyric safe box: x 180..900 (720px max width), y <= 1470px
        box = list(output.get("caption_box") or [180, 1120, 900, 1460])

    result: dict[str, CaptionLayout] = {}
    for segment in timeline["segments"]:
        caption = str(segment.get("caption", ""))
        if segment.get("kind") == "white_archive" or not strip_semantic_tags(caption).strip():
            empty_layout = _layout_caption(
                "", face, size, reference, list(box), requested_size,
                semantic_colors, stroke_ref_px, False, highlight_delay_sec=0.0, kinetic_pop_in=False,
                subtitle_preset=subtitle_preset,
            )
            result[str(segment["id"])] = empty_layout
            continue

        sample_art = None
        if source is not None:
            try:
                sample_art = render_artwork(source, segment["start_rect"], reference, background)
            except Exception:
                sample_art = None

        # V6.0: Auto-switch to top_safe if aha_vector_reveal overlaps lower subtitle band (unless subtitle_y_override is locked)
        if segment.get("aha_reveal") and not segment.get("subtitle_pos") and segment.get("subtitle_y_override") is None:
            sub_y_check = (0.56, 0.66) if is_v6 else (0.62, 0.78)
            if check_aha_subtitle_collision(segment.get("aha_reveal"), segment["start_rect"], sub_y_range=sub_y_check):
                segment["subtitle_pos"] = "top_safe"

        # V6.1: Fullshot / avoid_poster_text auto-placement (lower_safe y:70%~73% or top_safe y:27%)
        is_fullshot_or_avoid = (segment.get("cut_type") == "climax_fullshot") or bool(segment.get("avoid_poster_text", False))
        auto_edge_avoid = bool(rp.get("auto_edge_avoid", False))
        if is_v6 and not is_cinema and not segment.get("subtitle_pos") and segment.get("subtitle_y_override") is None:
            if is_fullshot_or_avoid:
                if sample_art is not None:
                    low_collides, low_edge, low_contrast = detect_poster_text_collision(
                        sample_art, category, avoid_poster_text=False, sub_box_ref=(190, 1300, 890, 1460)
                    )
                    segment["poster_text_edge_density"] = low_edge
                    segment["poster_text_contrast"] = low_contrast
                    segment["subtitle_pos"] = "top_safe" if low_collides else "lower_safe"
                else:
                    segment["subtitle_pos"] = "lower_safe"
            elif auto_edge_avoid and sample_art is not None:
                p_collides, p_edge, p_contrast = detect_poster_text_collision(
                    sample_art, category, avoid_poster_text=False
                )
                segment["poster_text_edge_density"] = p_edge
                segment["poster_text_contrast"] = p_contrast
                if p_collides:
                    segment["subtitle_pos"] = "top_safe"

        seg_box = list(box)
        cb_ov = segment.get("caption_box_override")
        sy_ov = segment.get("subtitle_y_override")
        sub_pos = segment.get("subtitle_pos")
        if isinstance(cb_ov, (list, tuple)) and len(cb_ov) == 4:
            seg_box = [int(v) for v in cb_ov]
        elif sub_pos == "lower_safe":
            # V6.1 fullshot lower safe zone: y = 70%~73% (center 1370px, strictly <= 1470px above bottom UI)
            seg_box = [180, 1260, 900, 1470] if is_cinema else [190, 1260, 890, 1470]
        elif sub_pos == "top_safe":
            if is_v6:
                # V6.1 top_safe: y = 27% (520px at 1920h)
                seg_box = [180, 410, 900, 630] if is_cinema else [190, 410, 890, 630]
            else:
                half_h = max(110, (seg_box[3] - seg_box[1]) // 2)
                cy_ov = int(round(0.22 * reference[1]))
                seg_box[1] = max(60, cy_ov - half_h)
                seg_box[3] = min(reference[1] - 60, cy_ov + half_h)
        elif isinstance(sy_ov, (int, float)):
            half_h = max(110, (seg_box[3] - seg_box[1]) // 2)
            cy_ov = int(round(float(sy_ov) * reference[1])) if 0.0 < float(sy_ov) <= 1.0 else int(round(float(sy_ov)))
            max_bot = 1470 if is_v6 else (reference[1] - 60)
            seg_box[1] = max(230 if is_v6 else 60, cy_ov - half_h)
            seg_box[3] = min(max_bot, cy_ov + half_h)
        elif isinstance(sy_ov, (list, tuple)) and len(sy_ov) == 2:
            seg_box[1] = int(sy_ov[0])
            seg_box[3] = int(sy_ov[1])

        collision = False
        stroke_boost = False
        bg_luma: float | None = None
        lock_accent = bool(segment.get("lock_accent_color", False))
        if sample_art is not None:
            try:
                bg_luma = detect_region_luma(sample_art, (seg_box[0], seg_box[1], seg_box[2], seg_box[3]))
                if is_cinema:
                    if not lock_accent:
                        guarded_cap, collision, _ = apply_bg_collision_guard(
                            caption, sample_art, (seg_box[0], seg_box[1], seg_box[2], seg_box[3]),
                            cinema_mode=True,
                        )
                        caption = guarded_cap
                else:
                    guarded_cap, collision, stroke_boost = apply_bg_collision_guard(
                        caption, sample_art, (seg_box[0], seg_box[1], seg_box[2], seg_box[3])
                    )
                    if lock_accent:
                        stroke_boost = True
                    else:
                        caption = guarded_cap
            except Exception:
                pass

        if is_cinema:
            hl_delay = float(segment.get("kinetic_highlight_delay_sec", 0.0))
            pop_in = bool(segment.get("kinetic_pop_in", False))
            seg_stroke_ref = stroke_ref_px
            is_climax_seg = (
                segment.get("cut_type") == "climax_fullshot"
                or segment.get("arc_stage") in ("grace_or_core", "climax")
                or segment.get("kind") == "punchline"
            )
            seg_max_lines = 3 if is_climax_seg else 2
        else:
            hl_delay = float(segment.get("kinetic_highlight_delay_sec", 0.25 if is_v6 else 0.0))
            pop_in = bool(segment.get("kinetic_pop_in", is_v6))
            seg_stroke_ref = max(7.0, stroke_ref_px) if (is_v6 and is_fullshot_or_avoid) else stroke_ref_px
            if is_v6 and is_fullshot_or_avoid:
                stroke_boost = True
            seg_max_lines = 2

        base_layout = _layout_caption(
            caption, face, reference, reference, seg_box, requested_size,
            semantic_colors, seg_stroke_ref, stroke_boost,
            highlight_delay_sec=hl_delay, kinetic_pop_in=pop_in,
            fixed_font_size=fixed_font_size, max_text_width_px=max_text_width_px,
            subtitle_preset=subtitle_preset, max_lines=seg_max_lines, bg_luma=bg_luma,
        )
        segment["scrim_opacity"] = 0.0
        segment["color_collision_guarded"] = collision

        if size != reference:
            sx, sy = size[0] / reference[0], size[1] / reference[1]
            scaled_plain = base_layout.plain_image.resize(size, Image.Resampling.LANCZOS) if base_layout.plain_image is not None else None
            scaled_layout = CaptionLayout(
                base_layout.image.resize(size, Image.Resampling.LANCZOS), list(base_layout.lines),
                max(1, round(base_layout.font_size * min(sx, sy))),
                tuple(round(value * (sx if index % 2 == 0 else sy))
                      for index, value in enumerate(base_layout.box)),
                face,
                (round(base_layout.text_y_span[0] * sy), round(base_layout.text_y_span[1] * sy)),
                base_layout.has_red, base_layout.has_blue, base_layout.stroke_px,
                plain_image=scaled_plain,
                highlight_delay_sec=base_layout.highlight_delay_sec,
                has_semantic_tags=base_layout.has_semantic_tags,
                kinetic_pop_in=base_layout.kinetic_pop_in,
                max_line_width_px=round(base_layout.max_line_width_px * sx),
            )
            result[str(segment["id"])] = scaled_layout
        else:
            result[str(segment["id"])] = base_layout
    return result


def _background(value: str | tuple[int, ...]) -> tuple[int, int, int]:
    color = ImageColor.getrgb(value) if isinstance(value, str) else value
    if len(color) != 3:
        raise RenderError("Output background must be an opaque RGB color.")
    return tuple(int(channel) for channel in color)


_AMBIENT_BLUR_BG_CACHE: dict[tuple, Image.Image] = {}


def _get_ambient_blur_bg(source: Image.Image, size: tuple[int, int], brightness: float = 0.48, blur_radius: float = 28.0) -> Image.Image:
    key = (id(source), size, round(brightness, 2), round(blur_radius, 1))
    cached = _AMBIENT_BLUR_BG_CACHE.get(key)
    if cached is not None:
        return cached
    from PIL import ImageEnhance
    w, h = size
    sw, sh = source.size
    scale = max(w / float(sw), h / float(sh))
    rw, rh = max(w, round(sw * scale)), max(h, round(sh * scale))
    resized = source.convert("RGB").resize((rw, rh), Image.Resampling.LANCZOS)
    x0, y0 = (rw - w) // 2, (rh - h) // 2
    cropped = resized.crop((x0, y0, x0 + w, y0 + h))
    blurred = cropped.filter(ImageFilter.GaussianBlur(radius=blur_radius * (w / 1080.0)))
    darkened = ImageEnhance.Brightness(blurred).enhance(brightness)
    _AMBIENT_BLUR_BG_CACHE[key] = darkened
    return darkened


_AMBIENT_COMPOSITE_CACHE: dict[tuple, Image.Image] = {}


def render_artwork(source: Image.Image, rect: list[float] | tuple[float, ...],
                   size: tuple[int, int], background: str | tuple[int, ...] = "#101014",
                   ambient_blur_bg: bool = True) -> Image.Image:
    """Map a source-pixel-aspect-preserving viewport, using ambient_blur_bg + drop shadow when padded."""
    if len(rect) != 4 or not all(math.isfinite(float(value)) for value in rect):
        raise RenderError("A viewport contains invalid coordinates.")
    x0, y0, x1, y1 = [float(value) for value in rect]
    if x1 <= x0 or y1 <= y0:
        raise RenderError("A viewport has no area.")
    pixel_rect = (x0 * source.width, y0 * source.height,
                  x1 * source.width, y1 * source.height)
    actual_aspect = (pixel_rect[2] - pixel_rect[0]) / (pixel_rect[3] - pixel_rect[1])
    expected_aspect = size[0] / size[1]
    if abs(actual_aspect / expected_aspect - 1) > 0.002:
        raise RenderError("Viewport geometry would distort the artwork's aspect ratio.")
    rgb = _background(background)
    fill = rgb + (255,) if source.mode == "RGBA" else rgb
    if 0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0:
        frame = source.resize(size, resample=Image.Resampling.LANCZOS, box=pixel_rect)
    elif ambient_blur_bg:
        # Full-bleed darkened Gaussian blur background + centered crisp poster with subtle drop shadow (zero black bars)
        ckey = (id(source), size, rgb)
        cached = _AMBIENT_COMPOSITE_CACHE.get(ckey)
        if cached is None:
            w, h = size
            bg = _get_ambient_blur_bg(source, size, brightness=0.48, blur_radius=28.0).convert("RGBA")
            fit_scale = min(w / float(source.width), h / float(source.height))
            pw, ph = max(1, round(source.width * fit_scale)), max(1, round(source.height * fit_scale))
            px, py = (w - pw) // 2, (h - ph) // 2
            shadow = Image.new("RGBA", size, (0, 0, 0, 0))
            ImageDraw.Draw(shadow).rectangle((px, py + 6, px + pw, py + ph + 6), fill=(0, 0, 0, 125))
            shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(6, round(16 * (w / 1080.0)))))
            bg.alpha_composite(shadow)
            poster_resized = source.convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)
            bg.paste(poster_resized, (px, py))
            cached = bg.convert("RGB")
            _AMBIENT_COMPOSITE_CACHE[ckey] = cached
        return cached.copy()
    else:
        # Edge-cropped detail cut exceeding [0, 1] bounds: fill out-of-bounds area with ambient_blur_bg + feathered border (zero solid black cut)
        w, h = size
        bg = _get_ambient_blur_bg(source, size, brightness=0.20, blur_radius=35.0).convert("RGBA")
        cx0, cy0 = max(0.0, x0), max(0.0, y0)
        cx1, cy1 = min(1.0, x1), min(1.0, y1)
        if cx1 > cx0 and cy1 > cy0:
            rw = max(1e-6, x1 - x0)
            rh = max(1e-6, y1 - y0)
            dx0 = round(((cx0 - x0) / rw) * w)
            dy0 = round(((cy0 - y0) / rh) * h)
            dx1 = round(((cx1 - x0) / rw) * w)
            dy1 = round(((cy1 - y0) / rh) * h)
            dw, dh = max(1, dx1 - dx0), max(1, dy1 - dy0)
            src_box = (cx0 * source.width, cy0 * source.height, cx1 * source.width, cy1 * source.height)
            patch = source.convert("RGBA").resize((dw, dh), resample=Image.Resampling.LANCZOS, box=src_box)
            # Feather only the out-of-bounds edges so the card boundary blends smoothly into blurred backdrop
            mask = Image.new("L", (dw, dh), 255)
            feather = max(10, round(18 * (w / 1080.0)))
            mdraw = ImageDraw.Draw(mask)
            if y1 > 1.0:
                for step in range(feather):
                    val = int(round(255 * (step / float(feather))))
                    mdraw.line([(0, dh - 1 - step), (dw - 1, dh - 1 - step)], fill=val)
            if y0 < 0.0:
                for step in range(feather):
                    val = int(round(255 * (step / float(feather))))
                    mdraw.line([(0, step), (dw - 1, step)], fill=val)
            if x0 < 0.0:
                for step in range(feather):
                    val = int(round(255 * (step / float(feather))))
                    mdraw.line([(step, 0), (step, dh - 1)], fill=val)
            if x1 > 1.0:
                for step in range(feather):
                    val = int(round(255 * (step / float(feather))))
                    mdraw.line([(dw - 1 - step, 0), (dw - 1 - step, dh - 1)], fill=val)
            bg.paste(patch, (dx0, dy0), mask)
        return bg.convert("RGB")
    if frame.mode == "RGBA":
        backdrop = Image.new("RGB", size, rgb)
        backdrop.paste(frame, (0, 0), frame)
        return backdrop
    return frame.convert("RGB") if frame.mode != "RGB" else frame


_SPOTLIGHT_MASK_CACHE: dict[tuple, Image.Image] = {}
_GRAIN_TILE_CACHE: dict[tuple, Image.Image] = {}
_THEME_PRESET_TINTS: dict[str, tuple[tuple[int, int, int], float]] = {
    "parchment_noir": ((248, 236, 210), 0.06),
    "museum_clean": ((255, 255, 255), 0.0),
    "silent_cinema": ((215, 224, 235), 0.08),
    "indigo_night": ((28, 42, 88), 0.07),
    "crimson_engraving": ((120, 24, 24), 0.05),
}


def _get_grain_overlay(size: tuple[int, int], alpha: int = 10) -> Image.Image:
    key = (size, alpha)
    cached = _GRAIN_TILE_CACHE.get(key)
    if cached is not None:
        return cached
    noise = Image.effect_noise(size, 18.0).convert("L")
    overlay = Image.merge("RGBA", (noise, noise, noise, Image.new("L", size, alpha)))
    _GRAIN_TILE_CACHE[key] = overlay
    return overlay


def _render_meta_caption_bar(frame_rgb: Image.Image, meta_text: str,
                             face: FontFace, size: tuple[int, int]) -> Image.Image:
    """Render a subtle translucent 1-line museum meta caption at the bottom for shorts_loop finale."""
    if not meta_text.strip():
        return frame_rgb
    w, h = size
    scale = w / 1080.0
    font_size = max(14, round(24 * scale))
    font = ImageFont.truetype(str(face.path), font_size, index=face.index)
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.text((w // 2, h - round(110 * scale)), meta_text.strip(), font=font,
              fill=(245, 245, 248, 210), anchor="mm",
              stroke_width=max(1, round(2 * scale)), stroke_fill=(10, 10, 14, 180))
    rgba = frame_rgb.convert("RGBA")
    rgba.alpha_composite(overlay)
    return rgba.convert("RGB")


def _render_gallery_framed_artwork(
    canvas: Image.Image,
    source: Image.Image,
    box: tuple[int, int, int, int],
    *,
    drop_shadow: bool = True,
    blur_radius: int = 24,
    shadow_dy: int = 14,
    settle_scale: float = 1.0,
) -> int:
    """Fit full artwork into box preserving aspect ratio with museum shadow & border; return art_bottom."""
    left, top, right, bottom = box
    max_w = max(100, right - left)
    max_h = max(100, bottom - top)
    base_scale = min(max_w / float(source.width), max_h / float(source.height))
    base_art_w = max(1, int(round(source.width * base_scale)))
    base_art_h = max(1, int(round(source.height * base_scale)))
    base_art_y = top + (max_h - base_art_h) // 2

    art_w = max(1, int(round(base_art_w * settle_scale)))
    art_h = max(1, int(round(base_art_h * settle_scale)))
    art_x = left + (max_w - art_w) // 2
    art_y = top + (max_h - art_h) // 2

    if drop_shadow:
        shadow_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        s_draw = ImageDraw.Draw(shadow_layer)
        sx0, sy0 = art_x + 4, art_y + shadow_dy
        s_draw.rectangle((sx0, sy0, sx0 + art_w, sy0 + art_h), fill=(0, 0, 0, 62))
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=blur_radius))
        canvas.alpha_composite(shadow_layer)

    fitted_art = source.convert("RGB").resize((art_w, art_h), Image.Resampling.LANCZOS)
    canvas.paste(fitted_art, (art_x, art_y))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((art_x - 1, art_y - 1, art_x + art_w, art_y + art_h), outline=(218, 218, 224, 255), width=1)
    return base_art_y + base_art_h


_PLAQUE_RIGHTS_ALL_RE = re.compile(
    r"\s*\((?:Public[\s\-]?Domain|Explicit[\s\-]?License|Fair[\s\-]?Use[^)]*)\)",
    re.I,
)
_PLAQUE_RIGHTS_NO_FAIRUSE_RE = re.compile(
    r"\s*\((?:Public[\s\-]?Domain|Explicit[\s\-]?License)\)",
    re.I,
)


def _strip_plaque_rights(line: str, category: str) -> str:
    """Strip administrative/rights parentheses from gallery_linger plaque lines (Fair Use exception for movie_poster/album_cover)."""
    if not line:
        return ""
    pattern = _PLAQUE_RIGHTS_NO_FAIRUSE_RE if category in ("movie_poster", "album_cover") else _PLAQUE_RIGHTS_ALL_RE
    return pattern.sub("", line).strip()


def _draw_centered_archive_plaque(
    canvas: Image.Image,
    project: dict,
    plaque: dict,
    root: Path,
    *,
    center_x: int,
    start_y: int,
    max_text_w: int,
    specs: list[tuple[int, tuple[int, int, int, int], int, int]],
    max_lines: int = 4,
    strip_rights: bool = False,
    lang: str | None = None,
    use_cinema_serif: bool = False,
) -> None:
    """Typeset a bottom-centered serif exhibition plaque below the framed artwork."""
    art_meta = project.get("artwork", {})
    ending_cfg = project.get("ending") if isinstance(project.get("ending"), dict) else {}
    active_lang = lang or str(project.get("language") or "ko")
    explicit_lines = ending_cfg.get(f"plaque_lines_{active_lang}") or ending_cfg.get("plaque_lines_ko")
    if isinstance(explicit_lines, list) and any(str(x).strip() for x in explicit_lines):
        lines = [str(x).strip() for x in explicit_lines[:max_lines]]
    elif max_lines <= 3:
        lines = [
            str(plaque.get("title_year") or f"{art_meta.get('title', '')} ({art_meta.get('date_display', '')})").strip(),
            str(plaque.get("creator") or plaque.get("summary_1line") or art_meta.get("artist", "")).strip(),
            str(plaque.get("collection_or_publisher") or art_meta.get("collection_or_publisher", "")).strip(),
        ]
    else:
        lines = [
            str(plaque.get("title_year") or f"{art_meta.get('title', '')} ({art_meta.get('date_display', '')})").strip(),
            str(plaque.get("creator") or art_meta.get("artist", "")).strip(),
            str(plaque.get("spec_or_rarity") or plaque.get("medium_dimensions") or art_meta.get("spec_or_rarity", "")).strip(),
            str(plaque.get("collection_or_publisher") or art_meta.get("collection_or_publisher", "")).strip(),
        ]
    if strip_rights:
        cat = str(project.get("category") or "painting").strip().lower()
        lines = [_strip_plaque_rights(ln, cat) for ln in lines]
    plaque_text = "\n".join(x for x in lines if x)

    output_cfg = project.get("output", {})
    serif_path_str = output_cfg.get("serif_font_path") or "C:\\Windows\\Fonts\\batang.ttc"
    serif_face: FontFace | None = None
    if use_cinema_serif:
        try:
            fallback_p = _media_path(root, output_cfg.get("font_path", ""), allow_absolute=True) if output_cfg.get("font_path") else None
        except RenderError:
            fallback_p = None
        try:
            serif_face = find_cinema_lyric_font(root, fallback_p, plaque_text or "가나다ABC123", lang=active_lang)
        except Exception:
            serif_face = None
    if serif_face is None:
        try:
            serif_path = _media_path(root, serif_path_str, allow_absolute=True)
            serif_face = resolve_font_face(serif_path, plaque_text or "가나다ABC123")
        except RenderError:
            fallback_path = _media_path(root, output_cfg.get("font_path", ""), allow_absolute=True)
            serif_face = resolve_font_face(fallback_path, plaque_text or "가나다ABC123")

    draw = ImageDraw.Draw(canvas)
    prepared = []
    max_rendered_w = 0
    for text_line, (base_size, color, stroke_w, gap_after) in zip(lines, specs):
        if not text_line:
            continue
        chosen_font = ImageFont.truetype(str(serif_face.path), base_size, index=serif_face.index)
        for cand_size in range(base_size, 16, -1):
            cand_font = ImageFont.truetype(str(serif_face.path), cand_size, index=serif_face.index)
            bbox = draw.textbbox((0, 0), text_line, font=cand_font, stroke_width=stroke_w)
            if (bbox[2] - bbox[0]) <= max_text_w:
                chosen_font = cand_font
                break
        bbox = draw.textbbox((0, 0), text_line, font=chosen_font, stroke_width=stroke_w)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        max_rendered_w = max(max_rendered_w, tw)
        prepared.append((text_line, chosen_font, bbox, tw, th, color, stroke_w, gap_after))

    if not prepared:
        return

    cursor_y = start_y
    rule_w = max(240, min(max_text_w, max_rendered_w))
    draw.line((center_x - rule_w // 2, cursor_y, center_x + rule_w // 2, cursor_y), fill=(175, 175, 184, 255), width=2)
    cursor_y += 22

    for text_line, font, bbox, tw, th, color, stroke_w, gap_after in prepared:
        tx = center_x - tw // 2 - bbox[0]
        ty = cursor_y - bbox[1]
        draw.text((tx, ty), text_line, font=font, fill=color, stroke_width=stroke_w, stroke_fill=color)
        cursor_y += th + gap_after


def render_white_archive_ending(project: dict, segment: dict, root: Path,
                                source: Image.Image, size: tuple[int, int],
                                settle_scale: float = 1.0,
                                plaque_alpha: float = 1.0,
                                lang: str | None = None) -> Image.Image:
    """Module 5: Render the White/Warm-White Gallery Archive ending with drop shadow & bottom-centered serif plaque."""
    ref_w, ref_h = 1080, 1920
    ending_cfg = project.get("ending") if isinstance(project.get("ending"), dict) else {}
    ending_mode_val = str(project.get("ending_mode") or ending_cfg.get("mode") or "")
    is_stamp = (ending_mode_val == "stamp_loop")
    is_gallery_linger = (ending_mode_val == "gallery_linger")
    raw_bg = str(segment.get("background") or ending_cfg.get("bg_color") or "").strip()
    if (is_stamp or is_gallery_linger) and not raw_bg:
        raw_bg = "#F7F5F0"
    elif is_stamp and raw_bg.upper() == "#FFFFFF":
        raw_bg = "#F7F5F0"
    elif not raw_bg:
        raw_bg = "#FFFFFF"
    canvas_rgb = _background(raw_bg)
    canvas = Image.new("RGBA", (ref_w, ref_h), canvas_rgb + (255,))

    art_bottom = _render_gallery_framed_artwork(
        canvas, source, (96, 100, 984, 1400),
        drop_shadow=bool(segment.get("drop_shadow", True)),
        blur_radius=26 if (is_stamp or is_gallery_linger) else 24,
        shadow_dy=12 if (is_stamp or is_gallery_linger) else 14,
        settle_scale=settle_scale,
    )
    if is_gallery_linger:
        plaque_specs = [
            (34, (26, 26, 26, 255), 0, 14),    # #1A1A1A Title & Year
            (28, (85, 85, 85, 255), 0, 10),    # #555555 Artist
            (25, (119, 119, 119, 255), 0, 0),  # #777777 Collection
        ]
    elif is_stamp:
        plaque_specs = [
            (34, (30, 29, 27, 255), 1, 13),   # #1E1D1B Deep Charcoal
            (29, (85, 82, 76, 255), 0, 10),   # #55524C Warm Charcoal
            (26, (85, 82, 76, 255), 0, 0),    # #55524C Warm Charcoal
        ]
    else:
        plaque_specs = [
            (34, (12, 12, 16, 255), 1, 13),
            (29, (24, 24, 28, 255), 0, 10),
            (26, (40, 40, 46, 255), 0, 9),
            (26, (45, 45, 52, 255), 0, 0),
        ]
    plaque_max_lines = 3 if (is_stamp or is_gallery_linger) else 4
    strip_rights = bool(ending_cfg.get("strip_rights_parentheses", True)) if is_gallery_linger else bool(ending_cfg.get("strip_rights_parentheses", False))
    if plaque_alpha >= 0.99:
        _draw_centered_archive_plaque(
            canvas, project, segment.get("archive_plaque") or {}, root,
            center_x=ref_w // 2, start_y=art_bottom + 52, max_text_w=720, specs=plaque_specs,
            max_lines=plaque_max_lines, strip_rights=strip_rights, lang=lang, use_cinema_serif=is_gallery_linger,
        )
    elif plaque_alpha > 0.01:
        plaque_layer = Image.new("RGBA", (ref_w, ref_h), (0, 0, 0, 0))
        _draw_centered_archive_plaque(
            plaque_layer, project, segment.get("archive_plaque") or {}, root,
            center_x=ref_w // 2, start_y=art_bottom + 52, max_text_w=720, specs=plaque_specs,
            max_lines=plaque_max_lines, strip_rights=strip_rights, lang=lang, use_cinema_serif=is_gallery_linger,
        )
        scaled_a = plaque_layer.getchannel("A").point(lambda a: int(round(a * plaque_alpha)))
        plaque_layer.putalpha(scaled_a)
        canvas.alpha_composite(plaque_layer)

    final_rgb = canvas.convert("RGB")
    if size != (ref_w, ref_h):
        return final_rgb.resize(size, Image.Resampling.LANCZOS)
    return final_rgb


def _smoothstep(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


def _paste_caption_with_opacity(base_rgb: Image.Image, caption_rgba: Image.Image, opacity: float) -> Image.Image:
    """Paste an RGBA caption onto an RGB frame with a scalar opacity in [0.0, 1.0]."""
    if opacity <= 0.01:
        return base_rgb
    out = base_rgb.copy()
    if opacity >= 0.99:
        out.paste(caption_rgba, (0, 0), caption_rgba)
        return out
    scaled_alpha = caption_rgba.getchannel("A").point(lambda a: int(round(a * opacity)))
    out.paste(caption_rgba, (0, 0), scaled_alpha)
    return out


def _compose_dissolve_frame(prev_art: Image.Image, prev_cap: Image.Image | None,
                            curr_art: Image.Image, curr_cap: Image.Image | None,
                            alpha: float) -> Image.Image:
    """Blend background artwork smoothly while keeping previous and next subtitles strictly separated (zero text overlap)."""
    blended_bg = Image.blend(prev_art, curr_art, alpha)
    if alpha < 0.34 and prev_cap is not None:
        prev_op = _smoothstep(1.0 - (alpha / 0.34))
        return _paste_caption_with_opacity(blended_bg, prev_cap, prev_op)
    if alpha > 0.62 and curr_cap is not None:
        curr_op = _smoothstep((alpha - 0.62) / 0.38)
        return _paste_caption_with_opacity(blended_bg, curr_cap, curr_op)
    return blended_bg


def segment_rect(segment: dict, local_frame: int) -> list[float]:
    """Return the crop viewport for a frame, supporting static shots and V2 100%->103% micro_zoom."""
    frames = int(segment["frames"])
    if frames <= 0:
        raise RenderError("Invalid segment frame count.")
    start, end = segment["start_rect"], segment["end_rect"]
    if (len(start) != 4 or len(end) != 4
            or not all(math.isfinite(float(value)) for value in (*start, *end))):
        raise RenderError("A viewport must contain four finite coordinates.")
    if segment.get("camera_motion") == "micro_zoom" and frames > 1:
        t = max(0.0, min(1.0, local_frame / float(frames - 1)))
        return [float(a) + (float(b) - float(a)) * t for a, b in zip(start, end)]
    return [float(value) for value in start]


def frame_at(project: dict, timeline: dict, root: Path, source: Image.Image,
             captions: dict[str, CaptionLayout], frame_idx: int,
             size: tuple[int, int]) -> Image.Image:
    if not 0 <= int(frame_idx) < int(timeline["total_frames"]):
        raise RenderError("Requested frame lies outside the compiled timeline.")
    segments = timeline["segments"]
    for index, segment in enumerate(segments):
        local_frame = int(frame_idx) - int(segment["start_frame"])
        if 0 <= local_frame < int(segment["frames"]):
            break
    else:
        raise RenderError("Compiled timeline has a frame gap.")

    if segment.get("kind") == "white_archive":
        lang_end = str(timeline.get("language") or project.get("language") or "ko")
        return render_white_archive_ending(project, segment, root, source, size, lang=lang_end)

    background = project.get("output", {}).get("background", "#101014")
    fps = float(timeline.get("fps", 30))
    theme_preset = timeline.get("theme_preset") or project.get("theme_preset")
    curr_rect = segment_rect(segment, local_frame)
    artwork_frame = apply_visual_fx(
        render_artwork(source, curr_rect, size, background),
        segment, local_frame, fps, theme_preset, crop_rect=curr_rect,
    )
    cap_layout = captions[str(segment["id"])]
    caption = cap_layout.image
    if caption.size != size:
        raise RenderError("Cached caption dimensions do not match the frame.")
    lang_val = str(timeline.get("language") or project.get("language") or "ko")
    local_time = float(local_frame) / max(1.0, fps)

    transition_frames = int(segment.get("transition_frames", 0))
    seg_trans = str(segment.get("transition") or "cut")
    if index and seg_trans == "dissolve" and local_frame < transition_frames:
        prev_seg = segments[index - 1]
        if prev_seg.get("kind") == "white_archive":
            prev_art = render_white_archive_ending(project, prev_seg, root, source, size, lang=lang_val)
            prev_cap = None
        else:
            prev_local = int(prev_seg["frames"]) - 1
            prev_rect = segment_rect(prev_seg, prev_local)
            prev_art = apply_visual_fx(
                render_artwork(source, prev_rect, size, background),
                prev_seg, prev_local, fps, theme_preset, crop_rect=prev_rect,
            )
            prev_cap = captions[str(prev_seg["id"])].image
        alpha = 1.0 if transition_frames <= 1 else _smoothstep((local_frame + 1) / float(transition_frames + 1))
        composed = _compose_dissolve_frame(prev_art, prev_cap, artwork_frame, caption, alpha)
    else:
        composed = compose_kinetic_caption(artwork_frame, cap_layout, local_time)
    composed = render_series_badge(composed, project, lang_val, segment, cap_layout.font_face, size)
    if segment.get("show_meta_caption"):
        meta_text = str(timeline.get("meta_caption_1line") or (project.get("publish") or {}).get("meta_caption_1line") or "")
        composed = _render_meta_caption_bar(composed, meta_text, cap_layout.font_face, size)
    # V6.2 dip_to_black: 0.12s fade-out at end of preceding cut, 0.13s fade-in at start of dip_to_black cut
    dip_in_frames = max(1, round(0.13 * fps))
    dip_out_frames = max(1, round(0.12 * fps))
    if index and seg_trans == "dip_to_black" and local_frame < dip_in_frames:
        t_in = _smoothstep((local_frame + 1) / float(dip_in_frames + 1))
        composed = Image.blend(Image.new("RGB", size, (0, 0, 0)), composed, t_in)
    elif index + 1 < len(segments) and str(segments[index + 1].get("transition") or "") == "dip_to_black":
        rem_tail = int(segment["frames"]) - 1 - local_frame
        if 0 <= rem_tail < dip_out_frames:
            t_out = _smoothstep((rem_tail + 1) / float(dip_out_frames + 1))
            composed = Image.blend(Image.new("RGB", size, (0, 0, 0)), composed, t_out)
    return composed


def _atomic_image(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    if suffix not in (".png", ".jpg", ".jpeg"):
        raise RenderError("Storyboard/thumbnail output must be PNG or JPEG.")
    descriptor, temporary = tempfile.mkstemp(prefix=".image-", suffix=suffix, dir=path.parent)
    os.close(descriptor)
    try:
        kwargs = {"quality": 92, "subsampling": 0} if suffix != ".png" else {}
        image.save(temporary, **kwargs)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def make_storyboard(project: dict, timeline: dict, root: Path,
                    out_path: Path | str) -> dict:
    """Render review images before storyboard approval; this sets no review flags."""
    root, out_path = Path(root).resolve(), Path(out_path).resolve()
    _check_output_path(out_path)
    source = load_artwork(_media_path(root, project["artwork"]["image"]["path"]))
    if source.size != (int(timeline["source_width"]), int(timeline["source_height"])):
        raise RenderError("Source dimensions disagree with the compiled timeline.")
    size = (270, 480)
    captions = prepare_captions(project, timeline, root, size)
    face = next(iter(captions.values())).font_face
    label_font = ImageFont.truetype(str(face.path), 13, index=face.index)
    header_font = ImageFont.truetype(str(face.path), 17, index=face.index)
    margin, label_height, header_height = 12, 32, 42
    rows = len(timeline["segments"])
    sheet = Image.new("RGB", (margin + 3 * (size[0] + margin),
                              header_height + rows * (size[1] + label_height + margin)),
                      (24, 27, 35))
    draw = ImageDraw.Draw(sheet)
    bds = timeline.get("beat_drop_sync", {})
    sv = timeline.get("schema_version", 3)
    header_title = f"STORYBOARD V{sv} / START - MIDDLE - END"
    if bds.get("enabled"):
        header_title += f" | BEAT DROP @ {bds.get('actual_drop_seconds', 0):.2f}s"
    ca = timeline.get("complexity_analysis")
    if isinstance(ca, dict) and ca.get("tier"):
        header_title += f" | {ca.get('tier').upper()} ({len(timeline['segments']) - 1} SCENES + ARCHIVE)"
    draw.text((margin, 10), header_title, font=header_font, fill="white")
    fps = float(timeline["fps"])
    for row, segment in enumerate(timeline["segments"]):
        start, frames = int(segment["start_frame"]), int(segment["frames"])
        indices = [start, start + (frames - 1) // 2, start + frames - 1]
        for column, (label, frame_idx) in enumerate(zip(("START", "MID", "END"), indices)):
            x = margin + column * (size[0] + margin)
            y = header_height + row * (size[1] + label_height + margin)
            shot = frame_at(project, timeline, root, source, captions, frame_idx, size)
            sheet.paste(shot, (x, y))
            text = f"{row + 1} {segment['kind'].upper()} {label} | {frame_idx / fps:.2f}s | f{frame_idx}"
            draw.text((x, y + size[1] + 7), text, font=label_font, fill=(224, 228, 237))
    _atomic_image(sheet, out_path)
    thumbnail_size = (1080, 1920)
    thumbnail_captions = prepare_captions(project, timeline, root, thumbnail_size)
    thumbnail = frame_at(project, timeline, root, source, thumbnail_captions, 0, thumbnail_size)
    thumbnail_path = out_path.parent / "thumbnail.jpg"
    _atomic_image(thumbnail, thumbnail_path)
    res_info: dict[str, Any] = {
        "storyboard": str(out_path),
        "thumbnail": str(thumbnail_path),
        "keyframes": rows * 3,
        "plan_sha256": timeline.get("plan_sha256"),
    }
    carousel_cfg = resolve_carousel_config(project)
    if carousel_cfg.get("enabled", True):
        base_lang = str(project.get("language", "ko") or "ko")
        cs_path = out_path.parent / f"carousel_contact_sheet_{base_lang}.jpg"
        try:
            cs_info = make_carousel_contact_sheet(project, timeline, root, cs_path, lang=base_lang)
            res_info.update(cs_info)
        except Exception:
            pass
    return res_info


def _timestamp(frame: int, fps: float) -> str:
    milliseconds = int(round(frame * 1000 / fps))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def captions_srt(timeline: dict, captions: dict[str, CaptionLayout]) -> str:
    entries = []
    for segment in timeline["segments"]:
        lines = captions[str(segment["id"])].lines
        if not lines:
            continue
        start = int(segment["start_frame"])
        end = start + int(segment["frames"])
        entries.append(f"{len(entries) + 1}\n{_timestamp(start, timeline['fps'])} --> "
                       f"{_timestamp(end, timeline['fps'])}\n" + "\n".join(lines))
    return "\n\n".join(entries) + ("\n" if entries else "")


def _executable(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RenderError(f"Required executable is unavailable: {name}")
    return path


def _probe(path: Path) -> dict:
    command = [_executable("ffprobe"), "-v", "error", "-show_streams", "-show_format",
               "-of", "json", str(path)]
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                check=True, timeout=30, text=True)
        return json.loads(result.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise RenderError(f"FFprobe failed for {path}: {detail[:2000]}") from exc


def _audio_duration(probe: dict) -> float:
    streams = [stream for stream in probe.get("streams", []) if stream.get("codec_type") == "audio"]
    if not streams:
        raise RenderError("Music file contains no audio stream.")
    for candidate in (streams[0].get("duration"), probe.get("format", {}).get("duration")):
        try:
            duration = float(candidate)
            if math.isfinite(duration) and duration > 0:
                return duration
        except (TypeError, ValueError):
            pass
    raise RenderError("Cannot determine music duration.")


def _number(value: float) -> str:
    return format(float(value), ".10g")


def _detect_leading_silence_end(path: Path, threshold_db: float = -38.0, max_scan_sec: float = 12.0) -> float:
    """V4.3 Zero-Delay Audio: Detect leading silence at the beginning of an audio file and return first audible timestamp (sec)."""
    command = [
        _executable("ffmpeg"), "-nostdin", "-hide_banner", "-nostats",
        "-t", _number(max_scan_sec), "-i", str(path),
        "-af", f"silencedetect=noise={threshold_db}dB:d=0.05",
        "-f", "null", "-"
    ]
    try:
        res = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                             timeout=20, text=True, check=False)
        stderr = res.stderr or ""
        # Check if silence starts right at the beginning (~0.0s)
        start_match = re.search(r"silence_start:\s*(-?[0-9.]+)", stderr)
        end_match = re.search(r"silence_end:\s*([0-9.]+)", stderr)
        if start_match and end_match:
            s_start = float(start_match.group(1))
            s_end = float(end_match.group(1))
            if s_start <= 0.08 and 0.05 < s_end < max_scan_sec:
                return round(max(0.0, s_end + 0.02), 3)
    except Exception:
        pass
    return 0.0


def _music_settings(project: dict, timeline: dict, root: Path) -> dict:
    music = project["music"]
    path = _media_path(root, music["path"])
    source_duration = _audio_duration(_probe(path))
    sync_cfg = music.get("sync", {}) if isinstance(music.get("sync"), dict) else {}
    if sync_cfg.get("enabled"):
        start = float(sync_cfg.get("build_up_start_ms", 0)) / 1000.0
    else:
        start = float(music.get("start_seconds", 0))
    # V4.3 Zero-Delay Audio Start: auto-trim leading silence if start is within initial silent region
    auto_trim = sync_cfg.get("auto_trim_leading_silence", True)
    leading_silence_sec = _detect_leading_silence_end(path) if auto_trim else 0.0
    if auto_trim and start < leading_silence_sec:
        start = leading_silence_sec
    duration = int(timeline["total_frames"]) / float(timeline["fps"])
    loop = music.get("loop", False)
    gain = float(music.get("volume_db", 0))
    target = float(music.get("target_lufs", -18))
    # V4.3: Default fade_in is 0.0s so music plays immediately at frame 0 (0.00s) with zero delay
    raw_fade_in = float(music.get("fade_in", 0.0))
    fade_in = 0.0 if float(project.get("schema_version", 3)) >= 4 and raw_fade_in <= 0.5 else raw_fade_in
    fade_out = float(music.get("fade_out", 1.5))
    if not all(math.isfinite(value) for value in (start, duration, gain, target, fade_in, fade_out)):
        raise RenderError("Music settings contain a non-finite number.")
    if type(loop) is not bool:
        raise RenderError("music.loop must be an explicit JSON boolean.")
    if not 0 <= start < source_duration:
        raise RenderError("Music start_seconds/build_up_start_ms must lie inside its source duration.")
    if not loop and source_duration - start + 0.001 < duration:
        raise RenderError("Music is shorter than the timeline after its offset. Choose a longer file or explicitly set music.loop:true.")
    if not -30 <= gain <= 6 or not -24 <= target <= -14:
        raise RenderError("Use modest music settings: volume_db -30..6 and target_lufs -24..-14.")
    if fade_in < 0 or fade_out < 0 or fade_in + fade_out > duration:
        raise RenderError("Music fades must be non-negative and fit inside the timeline.")
    inputs = (["-stream_loop", "-1"] if loop else [])
    inputs += ["-ss", _number(start), "-i", str(path)]
    audio_v5 = project.get("audio") if isinstance(project.get("audio"), dict) else {}
    bgm_vol = float(audio_v5.get("bgm_volume", 1.0))
    ambient_spec = None
    amb_cfg = audio_v5.get("ambient_loop")
    if isinstance(amb_cfg, dict) and amb_cfg.get("file"):
        amb_path = _media_path(root, str(amb_cfg["file"]))
        inputs += ["-stream_loop", "-1", "-i", str(amb_path)]
        ambient_spec = {"vol": float(amb_cfg.get("vol", 0.08))}
    sfx_specs = []
    for sfx_item in (audio_v5.get("sfx") or []):
        if isinstance(sfx_item, dict) and sfx_item.get("file"):
            sfx_path = _media_path(root, str(sfx_item["file"]))
            inputs += ["-i", str(sfx_path)]
            sfx_specs.append({"ms": max(0, int(sfx_item.get("ms", 0))), "vol": float(sfx_item.get("vol", 0.45))})
    return {"path": path, "source_duration": source_duration, "start": start,
            "leading_silence_trimmed_sec": leading_silence_sec,
            "duration": duration, "loop": loop, "gain": gain, "target": target,
            "peak": -1.5 - max(0.0, gain), "fade_in": fade_in, "fade_out": fade_out,
            "bgm_volume": bgm_vol, "ambient_spec": ambient_spec, "sfx_specs": sfx_specs,
            "input_argv": inputs}


def _log_tail(path: Path, limit: int = 256 * 1024) -> str:
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        handle.seek(max(0, handle.tell() - limit))
        return handle.read(limit).decode("utf-8", errors="replace")


def _analyze_music(settings: dict, temporary: Path) -> tuple[dict, list[str]]:
    filter_text = (f"atrim=duration={_number(settings['duration'])},asetpts=PTS-STARTPTS,"
                   f"loudnorm=I={_number(settings['target'])}:TP={_number(settings['peak'])}:"
                   "LRA=11:print_format=json")
    command = [_executable("ffmpeg"), "-nostdin", "-hide_banner", "-nostats",
               "-filter_threads", "2", "-threads", "2", *settings["input_argv"],
               "-map", "0:a:0", "-vn", "-af", filter_text,
               "-t", _number(settings["duration"]), "-f", "null", "-"]
    log_path = temporary / "audio-analysis.log"
    with log_path.open("wb") as log:
        try:
            result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=log,
                                    timeout=max(60, settings["duration"] * 3), check=False)
        except subprocess.TimeoutExpired as exc:
            raise RenderError("Music loudness analysis timed out.") from exc
    tail = _log_tail(log_path)
    if result.returncode:
        raise RenderError(f"Music loudness analysis failed:\n{tail[-4000:]}")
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
        raise RenderError("FFmpeg did not return loudness measurements.")
    for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
        try:
            value = float(statistics[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise RenderError(f"Invalid loudness measurement: {key}") from exc
        if not math.isfinite(value):
            raise RenderError("Music is silent or cannot be normalized; select an audible BGM file.")
    return statistics, command


def _audio_filter(settings: dict, statistics: dict) -> str:
    normalize = (
        f"loudnorm=I={_number(settings['target'])}:TP={_number(settings['peak'])}:LRA=11:"
        f"measured_I={_number(statistics['input_i'])}:measured_TP={_number(statistics['input_tp'])}:"
        f"measured_LRA={_number(statistics['input_lra'])}:"
        f"measured_thresh={_number(statistics['input_thresh'])}:"
        f"offset={_number(statistics['target_offset'])}:linear=true:print_format=summary"
    )
    filters = [f"atrim=duration={_number(settings['duration'])}", "asetpts=PTS-STARTPTS",
               normalize, f"volume={_number(settings['gain'])}dB"]
    if settings["fade_in"]:
        filters.append(f"afade=t=in:st=0:d={_number(settings['fade_in'])}")
    if settings["fade_out"]:
        filters.append(f"afade=t=out:st={_number(settings['duration'] - settings['fade_out'])}:"
                       f"d={_number(settings['fade_out'])}")
    filters += ["aresample=48000", f"atrim=duration={_number(settings['duration'])}"]
    return ",".join(filters)


def _audio_filter_complex(settings: dict, statistics: dict) -> str:
    """Build single-pass audio filter_complex with amix(normalize=0) when SFX/ambient are present."""
    dur = _number(settings["duration"])
    bgm_vol = float(settings.get("bgm_volume", 1.0))
    sfx_specs = settings.get("sfx_specs") or []
    ambient_spec = settings.get("ambient_spec")
    if not sfx_specs and not ambient_spec:
        return f"[1:a:0]{_audio_filter(settings, statistics)}[music]"

    bgm_chain = [f"atrim=duration={dur}", "asetpts=PTS-STARTPTS", f"volume={_number(bgm_vol)}"]
    if settings["fade_in"]:
        bgm_chain.append(f"afade=t=in:st=0:d={_number(settings['fade_in'])}")
    if settings["fade_out"]:
        bgm_chain.append(f"afade=t=out:st={_number(settings['duration'] - settings['fade_out'])}:d={_number(settings['fade_out'])}")
    bgm_chain.append("aresample=48000")
    parts = [f"[1:a:0]{','.join(bgm_chain)}[bgm]"]
    mix_labels = ["[bgm]"]
    next_idx = 2
    if ambient_spec:
        parts.append(f"[{next_idx}:a:0]atrim=duration={dur},asetpts=PTS-STARTPTS,volume={_number(ambient_spec['vol'])},aresample=48000[amb]")
        mix_labels.append("[amb]")
        next_idx += 1
    for i, sfx in enumerate(sfx_specs):
        ms = int(sfx["ms"])
        parts.append(f"[{next_idx}:a:0]adelay={ms}|{ms},volume={_number(sfx['vol'])},aresample=48000,apad=whole_dur={dur},atrim=duration={dur}[sfx{i}]")
        mix_labels.append(f"[sfx{i}]")
        next_idx += 1
    parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        f"loudnorm=I={_number(settings['target'])}:TP={_number(settings['peak'])}:LRA=11[music]"
    )
    return ";".join(parts)


def _encode_stream(project: dict, timeline: dict, root: Path, source: Image.Image,
                   captions: dict[str, CaptionLayout], size: tuple[int, int],
                   temporary: Path, output_path: Path, preview: bool,
                   audio_mode: str | None = None, lang: str = "ko") -> dict:
    """Internal encode primitive. Production callers must pass the CLI gates first."""
    settings = music_settings(project, timeline, root, audio_mode_override=audio_mode, lang=lang)
    statistics, analysis_command = analyze_music(settings, temporary)
    filter_text = build_audio_filter_complex(settings, statistics)
    command = [_executable("ffmpeg"), "-y", "-nostdin", "-hide_banner", "-nostats",
               "-filter_threads", "2", "-filter_complex_threads", "2",
               "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{size[0]}x{size[1]}",
               "-framerate", _number(timeline["fps"]), "-i", "pipe:0", *settings["input_argv"],
               "-filter_complex", filter_text, "-map", "0:v:0", "-map", "[music]",
               "-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact",
               "-c:v", "libx264", "-preset", "fast" if preview else "veryfast",
               "-crf", "23" if preview else "18", "-threads:v", "1", "-x264-params", "rc-lookahead=5:bframes=0", "-flags:v", "+bitexact",
               "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
               "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-colorspace", "bt709", "-frames:v", str(int(timeline["total_frames"])),
               "-r", _number(timeline["fps"]), "-c:a", "aac", "-b:a", "192k",
               "-threads:a", "2", "-flags:a", "+bitexact", "-ar", "48000", "-ac", "2",
               "-t", _number(settings["duration"]), "-movflags", "+faststart", str(output_path)]
    log_path = temporary / "ffmpeg.log"
    background = project.get("output", {}).get("background", "#101014")
    with log_path.open("wb") as log:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                   stderr=log, bufsize=4 * 1024 * 1024)
        try:
            previous_art_endpoint = None
            previous_cap_endpoint = None
            fps_val = float(timeline.get("fps", 30))
            theme_preset = timeline.get("theme_preset") or project.get("theme_preset")
            ending_mode = timeline.get("ending_mode") or project.get("ending_mode", "white_catalog")
            total_frames_int = int(timeline["total_frames"])
            default_xfade = 0.0 if ending_mode == "stamp_loop" else 0.35
            loop_xfade_frames = (
                min(total_frames_int // 4, max(0, round(float(timeline.get("loop_crossfade_sec", default_xfade)) * fps_val)))
                if ending_mode == "shorts_loop" else 0
            )
            first_frame_rgb: Image.Image | None = None
            global_frame_idx = 0
            meta_text = str(timeline.get("meta_caption_1line") or (project.get("publish") or {}).get("meta_caption_1line") or "")

            def _emit_frame(frame_img: Image.Image, cached_bytes: bytes | None = None) -> None:
                nonlocal first_frame_rgb, global_frame_idx
                if loop_xfade_frames > 0 and first_frame_rgb is None:
                    first_frame_rgb = frame_img.copy()
                if loop_xfade_frames > 0 and global_frame_idx >= total_frames_int - loop_xfade_frames:
                    rem = global_frame_idx - (total_frames_int - loop_xfade_frames)
                    alpha_loop = _smoothstep((rem + 1) / float(loop_xfade_frames + 1))
                    out_img = Image.blend(frame_img, first_frame_rgb, alpha_loop)
                    process.stdin.write(out_img.tobytes())
                else:
                    process.stdin.write(cached_bytes if cached_bytes is not None else frame_img.tobytes())
                global_frame_idx += 1

            black_frame_rgb = Image.new("RGB", size, (0, 0, 0))
            dip_out_frames = max(1, round(0.12 * fps_val))
            dip_in_frames = max(1, round(0.13 * fps_val))
            all_segments = timeline["segments"]

            def _apply_dip_to_black(frame_img: Image.Image, local_f: int, total_f: int,
                                    has_dip_in: bool, has_dip_out: bool) -> Image.Image:
                if has_dip_in and local_f < dip_in_frames:
                    t_in = _smoothstep((local_f + 1) / float(dip_in_frames + 1))
                    return Image.blend(black_frame_rgb, frame_img, t_in)
                if has_dip_out:
                    rem_tail = total_f - 1 - local_f
                    if 0 <= rem_tail < dip_out_frames:
                        t_out = _smoothstep((rem_tail + 1) / float(dip_out_frames + 1))
                        return Image.blend(black_frame_rgb, frame_img, t_out)
                return frame_img

            for seg_idx, segment in enumerate(all_segments):
                cap_layout = captions[str(segment["id"])]
                caption = cap_layout.image
                if caption.size != size:
                    raise RenderError("Cached caption dimensions do not match the frame.")
                seg_trans = str(segment.get("transition") or "cut")
                next_trans = str(all_segments[seg_idx + 1].get("transition") or "cut") if seg_idx + 1 < len(all_segments) else "cut"
                has_dip_in = (seg_idx > 0 and seg_trans == "dip_to_black")
                has_dip_out = (next_trans == "dip_to_black")
                transition_frames = int(segment.get("transition_frames", 0))
                is_white_archive = segment.get("kind") == "white_archive"
                has_focus_anim = isinstance(segment.get("focus"), dict) and segment["focus"].get("mode") == "spotlight"
                has_aha = isinstance(segment.get("aha_reveal"), dict)
                has_kinetic_sub = bool(cap_layout.kinetic_pop_in or (cap_layout.plain_image is not None and cap_layout.has_semantic_tags))
                is_micro_zoom = (segment.get("camera_motion") == "micro_zoom" or has_focus_anim or has_aha or has_kinetic_sub) and not is_white_archive
                show_meta = bool(segment.get("show_meta_caption"))

                if is_white_archive:
                    frames_count = int(segment["frames"])
                    if ending_mode in ("micro_catalog", "stamp_loop", "gallery_linger"):
                        end_opts = project.get("ending_options") if isinstance(project.get("ending_options"), dict) else {}
                        ending_v6 = project.get("ending") if isinstance(project.get("ending"), dict) else {}
                        if ending_mode == "gallery_linger":
                            s0 = float(ending_v6.get("zoom_from", 1.02))
                            s1 = float(ending_v6.get("zoom_to", 1.00))
                            fade_sec = float(ending_v6.get("plaque_fade_sec", 0.40))
                            fade_frames = max(1, round(fade_sec * fps_val))
                            settle_frames = max(1, frames_count - 1)
                        elif ending_mode == "stamp_loop":
                            s_range = end_opts.get("stamp_zoom_range") or [1.03, 1.00]
                            s0, s1 = float(s_range[0]), float(s_range[1])
                            fade_sec = 0.15
                            fade_frames = max(1, round(fade_sec * fps_val))
                            settle_frames = max(1, frames_count - 1)
                        else:
                            s_range = end_opts.get("micro_catalog_settle_scale") or [1.02, 1.00]
                            s0, s1 = float(s_range[0]), float(s_range[1])
                            fade_sec = float(end_opts.get("micro_catalog_plaque_fade_sec", 0.25))
                            fade_frames = max(1, round(fade_sec * fps_val))
                            settle_frames = max(1, frames_count - 1)
                        last_composed = None
                        for local_frame in range(frames_count):
                            t_norm = min(1.0, local_frame / float(settle_frames))
                            if ending_mode == "gallery_linger":
                                eased = 1.0 - (1.0 - t_norm) ** 3  # cubic ease-out
                            elif ending_mode == "stamp_loop":
                                eased = 1.0 - (1.0 - t_norm) ** 2
                            else:
                                eased = _smoothstep(t_norm)
                            settle_scale = s0 + (s1 - s0) * eased
                            plaque_alpha = min(1.0, (local_frame + 1) / float(fade_frames))
                            composed = render_white_archive_ending(
                                project, segment, root, source, size,
                                settle_scale=settle_scale, plaque_alpha=plaque_alpha, lang=lang,
                            )
                            if has_dip_in or has_dip_out:
                                composed = _apply_dip_to_black(composed, local_frame, frames_count, has_dip_in, has_dip_out)
                            last_composed = composed
                            _emit_frame(composed)
                        previous_art_endpoint = last_composed
                    else:
                        composed = render_white_archive_ending(project, segment, root, source, size, lang=lang)
                        for local_frame in range(frames_count):
                            out_c = _apply_dip_to_black(composed, local_frame, frames_count, has_dip_in, has_dip_out) if (has_dip_in or has_dip_out) else composed
                            _emit_frame(out_c)
                        previous_art_endpoint = composed
                    previous_cap_endpoint = None
                elif is_micro_zoom:
                    frames_count = int(segment["frames"])
                    last_art = None
                    for local_frame in range(frames_count):
                        curr_rect = segment_rect(segment, local_frame)
                        artwork_frame = apply_visual_fx(
                            render_artwork(source, curr_rect, size, background, ambient_blur_bg=(segment.get("cut_type") == "climax_fullshot") or (not bool(segment.get("allow_edge_pad", False)))),
                            segment, local_frame, fps_val, theme_preset, crop_rect=curr_rect,
                        )
                        last_art = artwork_frame
                        local_time = float(local_frame) / max(1.0, fps_val)
                        if (previous_art_endpoint is not None and seg_trans == "dissolve"
                                and local_frame < transition_frames):
                            alpha = (1.0 if transition_frames <= 1 else
                                     _smoothstep((local_frame + 1) / float(transition_frames + 1)))
                            frame = _compose_dissolve_frame(previous_art_endpoint, previous_cap_endpoint,
                                                            artwork_frame, caption, alpha)
                        else:
                            frame = compose_kinetic_caption(artwork_frame, cap_layout, local_time)
                        frame = render_series_badge(frame, project, lang, segment, cap_layout.font_face, size)
                        if show_meta:
                            frame = _render_meta_caption_bar(frame, meta_text, cap_layout.font_face, size)
                        if has_dip_in or has_dip_out:
                            frame = _apply_dip_to_black(frame, local_frame, frames_count, has_dip_in, has_dip_out)
                        _emit_frame(frame)
                    previous_art_endpoint = last_art
                    previous_cap_endpoint = caption
                else:
                    frames_count = int(segment["frames"])
                    curr_rect = segment_rect(segment, 0)
                    artwork_frame = apply_visual_fx(
                        render_artwork(source, curr_rect, size, background, ambient_blur_bg=(segment.get("cut_type") == "climax_fullshot") or (not bool(segment.get("allow_edge_pad", False)))),
                        segment, 0, fps_val, theme_preset, crop_rect=curr_rect,
                    )
                    composed = compose_kinetic_caption(artwork_frame, cap_layout, 10.0)
                    composed = render_series_badge(composed, project, lang, segment, cap_layout.font_face, size)
                    if show_meta:
                        composed = _render_meta_caption_bar(composed, meta_text, cap_layout.font_face, size)
                    composed_bytes = composed.tobytes()
                    for local_frame in range(frames_count):
                        if (previous_art_endpoint is not None and seg_trans == "dissolve"
                                and local_frame < transition_frames):
                            alpha = (1.0 if transition_frames <= 1 else
                                     _smoothstep((local_frame + 1) / float(transition_frames + 1)))
                            frame = _compose_dissolve_frame(previous_art_endpoint, previous_cap_endpoint,
                                                            artwork_frame, caption, alpha)
                            frame = render_series_badge(frame, project, lang, segment, cap_layout.font_face, size)
                            if show_meta:
                                frame = _render_meta_caption_bar(frame, meta_text, cap_layout.font_face, size)
                            _emit_frame(frame)
                        elif (has_dip_in and local_frame < dip_in_frames) or (has_dip_out and (frames_count - 1 - local_frame) < dip_out_frames):
                            frame = _apply_dip_to_black(composed, local_frame, frames_count, has_dip_in, has_dip_out)
                            _emit_frame(frame)
                        else:
                            _emit_frame(composed, composed_bytes)
                    del composed_bytes
                    previous_art_endpoint = artwork_frame
                    previous_cap_endpoint = caption
            process.stdin.close()
            returncode = process.wait(timeout=90)
        except BaseException as exc:
            if process.stdin and not process.stdin.closed:
                try:
                    process.stdin.close()
                except BrokenPipeError:
                    pass
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
            if isinstance(exc, (BrokenPipeError, subprocess.TimeoutExpired)):
                raise RenderError(f"FFmpeg encoding failed:\n{_log_tail(log_path)[-5000:]}") from exc
            raise
    if returncode != 0:
        raise RenderError(f"FFmpeg returned {returncode}:\n{_log_tail(log_path)[-5000:]}")
    probe = _probe(output_path)
    video = next((stream for stream in probe.get("streams", []) if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in probe.get("streams", []) if stream.get("codec_type") == "audio"), None)
    if not video or not audio:
        raise RenderError("Encoded MP4 is missing video or audio.")
    if (video.get("width"), video.get("height"), video.get("pix_fmt")) != (*size, "yuv420p"):
        raise RenderError("Encoded video dimensions or pixel format are incorrect.")
    if video.get("codec_name") != "h264" or audio.get("codec_name") != "aac" or audio.get("sample_rate") != "48000":
        raise RenderError("Encoded streams do not satisfy H.264/AAC 48 kHz output requirements.")
    if "nb_frames" in video and int(video["nb_frames"]) != int(timeline["total_frames"]):
        raise RenderError("Encoded frame count differs from the compiled timeline.")
    actual_duration = float(probe["format"]["duration"])
    duration_tolerance = max(0.05, 1 / float(timeline["fps"]))
    if abs(actual_duration - settings["duration"]) > duration_tolerance:
        raise RenderError("Encoded duration differs from the compiled timeline.")
    try:
        actual_audio_duration = float(audio["duration"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RenderError("Cannot verify the encoded audio duration.") from exc
    if abs(actual_audio_duration - settings["duration"]) > duration_tolerance:
        raise RenderError("Encoded BGM ends before/after the compiled timeline.")
    return {"encoding_argv": command, "audio_analysis_argv": analysis_command,
            "audio_analysis": statistics, "probed_duration": actual_duration,
            "notes": ["V2 Engine: RGB24 frames streamed from Pillow; no intermediate frame sequence.",
                      "Multi-ROI sequence crops, semantic 2-color ([red]/[blue]) burned-in subtitles.",
                      "BGM beat-drop synchronization and White Gallery Archive (#FFFFFF) ending.",
                      "Two-pass loudnorm precedes gain and fades; H.264 yuv420p, AAC 48 kHz, MP4 faststart."]}


DEFAULT_LOCALE_FONTS: dict[str, tuple[list[str], list[str]]] = {
    "ko": (
        [
            str(Path.home() / ".local/share/fonts/NotoSansCJKkr-Bold.otf"),
            r"C:\Windows\Fonts\malgunbd.ttf",
            r"C:\Windows\Fonts\malgun.ttf",
        ],
        [
            str(Path.home() / ".local/share/fonts/NotoSerifCJKkr-Regular.otf"),
            r"C:\Windows\Fonts\batang.ttc",
            r"C:\Windows\Fonts\malgun.ttf",
        ],
    ),
    "ja": (
        [
            str(Path.home() / ".local/share/fonts/NotoSansCJKjp-Bold.otf"),
            r"C:\Windows\Fonts\YuGothB.ttc",
            r"C:\Windows\Fonts\meiryob.ttc",
            r"C:\Windows\Fonts\msgothic.ttc",
        ],
        [
            str(Path.home() / ".local/share/fonts/NotoSerifCJKjp-Regular.otf"),
            r"C:\Windows\Fonts\MSMINCHO.TTF",
            r"C:\Windows\Fonts\msmincho.ttc",
            r"C:\Windows\Fonts\YuGothM.ttc",
        ],
    ),
    "en": (
        [
            str(Path.home() / ".local/share/fonts/NotoSansCJKkr-Bold.otf"),
            r"C:\Windows\Fonts\malgunbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ],
        [
            str(Path.home() / ".local/share/fonts/NotoSerifCJKkr-Regular.otf"),
            r"C:\Windows\Fonts\batang.ttc",
            r"C:\Windows\Fonts\times.ttf",
            r"C:\Windows\Fonts\arial.ttf",
        ],
    ),
}


def _pick_existing_font(candidates: list[str], fallback: str) -> str:
    for cand in candidates:
        if Path(cand).is_file():
            return cand
    return fallback


def _apply_locale(project: dict, timeline: dict, root: Path, lang: str | None) -> tuple[dict, dict]:
    if not lang:
        return project, timeline
    proj = copy.deepcopy(project)
    tl = copy.deepcopy(timeline)
    locales_obj = proj.get("locales", {}) if isinstance(proj.get("locales"), dict) else {}
    locale_data = locales_obj.get(lang) if isinstance(locales_obj.get(lang), dict) else None
    if not locale_data:
        files_map = locales_obj.get("files", {}) if isinstance(locales_obj.get("files"), dict) else {}
        rel_path = files_map.get(lang) or f"locales/{lang}.json"
        locale_file = (root / rel_path).resolve()
        if locale_file.is_file():
            locale_data = json.loads(locale_file.read_text(encoding="utf-8"))
    if not isinstance(locale_data, dict):
        if lang == project.get("language", "ko"):
            return project, timeline
        raise RenderError(f"Locale data for '{lang}' not found in project.locales or locales/{lang}.json")

    gothic_cands, serif_cands = DEFAULT_LOCALE_FONTS.get(lang, ([], []))
    req_font = locale_data.get("font_path") or proj["output"].get("font_path", "")
    req_serif = locale_data.get("serif_font_path") or proj["output"].get("serif_font_path", "")
    # Auto-switch from default Korean font when rendering ja or en unless explicitly overridden
    if lang in ("ja", "en") and not locale_data.get("font_path"):
        req_font = _pick_existing_font(gothic_cands, req_font)
    if lang in ("ja", "en") and not locale_data.get("serif_font_path"):
        req_serif = _pick_existing_font(serif_cands, req_serif)
    if req_font:
        proj["output"]["font_path"] = req_font
    if req_serif:
        proj["output"]["serif_font_path"] = req_serif
    typo = locale_data.get("typography", {})
    if isinstance(typo, dict) and isinstance(typo.get("font_size_px"), (int, float)):
        proj["output"]["font_size"] = int(typo["font_size_px"])
        if isinstance(proj.get("readability_policy"), dict) and isinstance(proj["readability_policy"].get("subtitle_style"), dict):
            proj["readability_policy"]["subtitle_style"]["font_size_px"] = int(typo["font_size_px"])

    raw_cuts = locale_data.get("cuts", {})
    if isinstance(raw_cuts, list):
        cut_captions = {str(item.get("cut_id", "")): str(item.get("caption", "")) for item in raw_cuts if isinstance(item, dict) and item.get("cut_id")}
    elif isinstance(raw_cuts, dict):
        cut_captions = raw_cuts
    else:
        cut_captions = {}

    raw_punch = locale_data.get("punchline")
    punch_caption = raw_punch.get("caption", "") if isinstance(raw_punch, dict) else (raw_punch if isinstance(raw_punch, str) else "")

    for seg in tl["segments"]:
        sid = seg["id"]
        pid = seg.get("point_id", sid)
        if sid in cut_captions:
            seg["caption"] = cut_captions[sid]
            seg["plain_caption"] = strip_semantic_tags(cut_captions[sid])
        elif pid in cut_captions:
            seg["caption"] = cut_captions[pid]
            seg["plain_caption"] = strip_semantic_tags(cut_captions[pid])
        elif sid == "punchline" and punch_caption:
            seg["caption"] = punch_caption
            seg["plain_caption"] = strip_semantic_tags(punch_caption)
        elif sid == "ending" and isinstance(locale_data.get("archive_plaque"), dict):
            seg["archive_plaque"] = locale_data["archive_plaque"]
    if isinstance(locale_data.get("archive_plaque"), dict):
        proj.setdefault("story", {}).setdefault("ending", {})["archive_plaque"] = locale_data["archive_plaque"]
    if isinstance(locale_data.get("publish"), dict):
        proj["publish"] = locale_data["publish"]
    proj["language"] = lang
    tl["language"] = lang
    return proj, tl


_YT_FORBIDDEN_BRACKETS_RE = re.compile(r"[<>＜＞«»《》]")
_SEMANTIC_TAG_STRIP_RE = re.compile(r"\[/?(?:red|blue|gold)\]", re.IGNORECASE)


_DESCRIPTION_LABELS: dict[str, tuple[str, str]] = {
    "ko": ("작품", "음악"),
    "ja": ("作品", "音楽"),
    "en": ("Artwork", "Music"),
}


def _extract_youtube_description(active_project: dict, lang: str = "ko") -> str:
    """Build a copy-ready YouTube description with summary, artwork/music credits, and hashtags."""
    pub = active_project.get("publish", {}) if isinstance(active_project.get("publish"), dict) else {}
    base_desc = str(pub.get("description", "")).strip()
    art = active_project.get("artwork", {}) if isinstance(active_project.get("artwork"), dict) else {}
    music = active_project.get("music", {}) if isinstance(active_project.get("music"), dict) else {}
    plaque = ((active_project.get("story") or {}).get("ending") or {}).get("archive_plaque") or {}
    art_label, music_label = _DESCRIPTION_LABELS.get(lang, _DESCRIPTION_LABELS["en"])

    parts: list[str] = [base_desc] if base_desc else []
    credit_lines: list[str] = []
    if f"{art_label}:" not in base_desc:
        title_year = str(plaque.get("title_year") or f"{art.get('title', '')} ({art.get('date_display', '')})").strip()
        creator = str(plaque.get("creator") or art.get("artist", "")).strip()
        collection = str(plaque.get("collection_or_publisher") or art.get("collection_or_publisher", "")).strip()
        art_basis = str((art.get("rights") or {}).get("basis", "")).strip()
        art_items = [x for x in (creator, title_year, collection) if x]
        if art_items:
            joined = ", ".join(art_items)
            suffix = f" ({art_basis})" if (art_basis and art_basis.lower() not in joined.lower()) else ""
            credit_lines.append(f"{art_label}: " + joined + suffix)
    if f"{music_label}:" not in base_desc:
        m_title = str(music.get("title", "")).strip()
        m_creator = str(music.get("creator", "")).strip()
        m_basis = str((music.get("rights") or {}).get("basis", "")).strip()
        if m_title:
            m_info = f"{m_title}" + (f" — {m_creator}" if m_creator else "")
            if m_basis and m_basis.replace("-", " ").lower() not in m_info.replace("-", " ").lower():
                m_info += f" ({m_basis})"
            credit_lines.append(f"{music_label}: {m_info}")
    if credit_lines:
        parts.append("\n".join(credit_lines))

    tags = pub.get("tags", [])
    if isinstance(tags, list):
        clean_tags = [("#" + str(t).strip().lstrip("#")) for t in tags if str(t).strip()]
        if clean_tags and not any(t in base_desc for t in clean_tags):
            parts.append(" ".join(clean_tags))
    return sanitize_youtube_text("\n\n".join(p for p in parts if p).strip())


def _clean_caption_line(raw: str) -> str:
    """Strip semantic color tags and normalize whitespace for title analysis."""
    text = _SEMANTIC_TAG_STRIP_RE.sub("", str(raw or ""))
    text = sanitize_youtube_text(text.replace("\n", " "))
    return re.sub(r"\s+", " ", text).strip()


def _hooking_score(candidate: str) -> int:
    """Score how eye-catching and hooking a title candidate is."""
    if not candidate:
        return 0
    score = 0
    if any(p in candidate for p in ("?", "？")):
        score += 3
    if any(p in candidate for p in ("!", "！")):
        score += 2
    hook_kw = (
        "왜", "누구", "진짜", "사실", "숨겨진", "비밀", "충격", "반전", "결국", "하지만", "끝내", "금지", "사라진",
        "なぜ", "本当", "実は", "隠された", "秘密", "衝撃", "結末", "しかし", "消えた",
        "why", "who", "secret", "hidden", "truth", "never", "nobody", "actually", "but", "twist",
    )
    low = candidate.lower()
    score += sum(2 for kw in hook_kw if kw in low)
    if "#" in candidate:
        score += 1
    if 18 <= len(candidate) <= 85:
        score += 2
    return score


def _build_hooking_title(
    active_project: dict,
    active_timeline: dict | None,
    desc_text: str,
    pinned_text: str,
    lang: str = "ko",
) -> str:
    """Analyze MP4 captions/story, description, and pinned comment to craft the strongest hooking title."""
    pub = active_project.get("publish", {}) if isinstance(active_project.get("publish"), dict) else {}
    explicit_hook = sanitize_youtube_text(str(pub.get("hook_title", "")).strip())
    if explicit_hook:
        return explicit_hook[:100].strip()

    art = active_project.get("artwork", {}) if isinstance(active_project.get("artwork"), dict) else {}
    plaque = ((active_project.get("story") or {}).get("ending") or {}).get("archive_plaque") or {}
    art_title = sanitize_youtube_text(str(plaque.get("title_year") or art.get("title", "")).strip())
    existing_title = sanitize_youtube_text(str(pub.get("title", "")).strip())

    # 1. Extract MP4 narrative signals (Cut 1 hook & final punchline)
    story = active_project.get("story", {}) if isinstance(active_project.get("story"), dict) else {}
    segments = (active_timeline or {}).get("segments", []) if isinstance(active_timeline, dict) else []
    cut_captions: list[str] = []
    punchline_cap = ""
    if segments:
        for seg in segments:
            if not isinstance(seg, dict):
                continue
            kind = str(seg.get("kind", ""))
            cap = _clean_caption_line(seg.get("caption", ""))
            if not cap:
                continue
            if kind == "punchline":
                punchline_cap = cap
            elif kind != "catalog":
                cut_captions.append(cap)
    else:
        for cut in story.get("cuts", []) or []:
            if isinstance(cut, dict) and cut.get("caption"):
                cut_captions.append(_clean_caption_line(cut["caption"]))
        raw_p = story.get("punchline")
        if isinstance(raw_p, dict):
            punchline_cap = _clean_caption_line(raw_p.get("caption", ""))
        elif isinstance(raw_p, str):
            punchline_cap = _clean_caption_line(raw_p)

    hook_cap = cut_captions[0] if cut_captions else ""

    # 2. Extract Pinned Comment paradox / pivot sentence
    pinned_pivot = ""
    if pinned_text:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+|\n+", pinned_text) if s.strip()]
        pivot_markers = ("하지만", "그러나", "결국", "그런데", "사실", "しかし", "結局", "実は", "But", "Yet", "However", "In the end")
        for s in sentences:
            if any(m in s for m in pivot_markers) and 12 <= len(s) <= 65:
                pinned_pivot = s.rstrip(".。")
                break

    # 3. Extract up to 2 hashtags from description
    hashtags = re.findall(r"#[^\s#]+", desc_text or "")
    if not hashtags:
        tags = pub.get("tags", [])
        if isinstance(tags, list):
            hashtags = ["#" + sanitize_youtube_text(str(t)).strip().lstrip("#") for t in tags if str(t).strip()]
    tag_suffix = " ".join(hashtags[:2])

    # If existing_title already has strong hooking power (not just plain artwork title), enhance with tags if missing
    if existing_title and existing_title != art_title and _hooking_score(existing_title) >= 4:
        if tag_suffix and "#" not in existing_title and len(existing_title) + len(tag_suffix) + 1 <= 100:
            return sanitize_youtube_text(f"{existing_title} {tag_suffix}")
        return existing_title[:100].strip()

    # Otherwise synthesize the strongest hooking title from the 3 outputs
    core_hook = ""
    if hook_cap and punchline_cap and hook_cap != punchline_cap:
        core_hook = f"{hook_cap.rstrip('.。')}, {punchline_cap}"
    elif punchline_cap:
        core_hook = punchline_cap
    elif hook_cap:
        core_hook = hook_cap
    elif pinned_pivot:
        core_hook = pinned_pivot
    else:
        core_hook = existing_title or art_title

    subject = art_title if (art_title and art_title not in core_hook and len(core_hook) < 42) else ""
    parts = [p for p in (core_hook, subject, tag_suffix) if p]
    if subject and core_hook:
        title_str = f"{core_hook} | {subject}" + (f" {tag_suffix}" if tag_suffix else "")
    else:
        title_str = " ".join(parts)

    title_str = sanitize_youtube_text(title_str)
    if len(title_str) > 100:
        # Prefer core_hook + tag_suffix without truncating mid-word
        short_cand = f"{core_hook} {tag_suffix}".strip() if tag_suffix else core_hook
        if len(short_cand) <= 100:
            title_str = short_cand
        else:
            max_base = 100 - (len(tag_suffix) + 1 if tag_suffix else 0)
            trimmed = core_hook[:max_base].rsplit(" ", 1)[0].rstrip(",.| ") if " " in core_hook[:max_base] else core_hook[:max_base].rstrip()
            title_str = f"{trimmed} {tag_suffix}".strip() if (max_base > 20 and tag_suffix) else title_str[:100].rstrip()
    return title_str.strip()


DEFAULT_INSTAGRAM_META: dict[str, dict[str, Any]] = {
    "ko": {
        "save_cta": "나중에 다시 꺼내 보려면 저장해 두세요.",
        "archive_prefix": "작품 정보",
        "bgm_note_prefix": "추천 인스타 BGM",
        "hashtags": ["#명화해설", "#미술사", "#서양미술사", "#미술도슨트", "#예술아카이브"],
    },
    "ja": {
        "save_cta": "あとでゆっくり見返すために保存しておいてください。",
        "archive_prefix": "作品情報",
        "bgm_note_prefix": "推奨BGM",
        "hashtags": ["#名画解説", "#美術史", "#西洋美術", "#アート鑑賞", "#美術館巡り"],
    },
    "zh-TW": {
        "save_cta": "先收藏起來，隨時細細重溫這幅作品。",
        "archive_prefix": "作品資訊",
        "bgm_note_prefix": "推薦配樂",
        "hashtags": ["#名畫賞析", "#藝術史", "#西洋美術", "#看畫", "#藝術典藏"],
    },
    "en": {
        "save_cta": "Save this post to revisit the details anytime.",
        "archive_prefix": "Artwork Credit",
        "bgm_note_prefix": "Suggested Audio",
        "hashtags": ["#ArtHistory", "#FineArt", "#ArtExplained", "#MuseumArchive", "#VisualStorytelling"],
    },
}


def resolve_carousel_config(project: dict,
                            aspect_override: str | None = None,
                            mode_override: str | None = None) -> dict[str, Any]:
    """Return normalized V4.5 carousel configuration with backward-compatible defaults."""
    raw = project.get("carousel") if isinstance(project.get("carousel"), dict) else {}
    aspect = str(aspect_override or raw.get("aspect_ratio") or "4:5").strip()
    if aspect == "3:4":
        default_canvas = [1080, 1440]
        default_cap_box = [72, 1020, 1008, 1320]
        default_art_box = [72, 72, 1008, 1060]
        default_plaque_box = [440, 1100, 1008, 1365]
    else:
        aspect = "4:5"
        default_canvas = [1080, 1350]
        default_cap_box = [72, 950, 1008, 1240]
        default_art_box = [72, 72, 1008, 990]
        default_plaque_box = [440, 1030, 1008, 1280]

    canvas_raw = raw.get("canvas_size")
    if (not aspect_override and isinstance(canvas_raw, (list, tuple)) and len(canvas_raw) == 2
            and all(isinstance(x, (int, float)) for x in canvas_raw)):
        canvas_size = (int(canvas_raw[0]), int(canvas_raw[1]))
    else:
        canvas_size = (default_canvas[0], default_canvas[1])

    slide_mode = str(mode_override or raw.get("slide_mode") or "compact").strip().lower()
    if slide_mode not in ("full", "compact"):
        slide_mode = "compact"

    cover_opts = raw.get("cover_options") if isinstance(raw.get("cover_options"), dict) else {}
    overlay_ui = raw.get("overlay_ui") if isinstance(raw.get("overlay_ui"), dict) else {}
    sub_ov = raw.get("subtitle_style_override") if isinstance(raw.get("subtitle_style_override"), dict) else {}
    end_lay = raw.get("ending_layout") if isinstance(raw.get("ending_layout"), dict) else {}

    cap_box = sub_ov.get("caption_box")
    if not (isinstance(cap_box, (list, tuple)) and len(cap_box) == 4) or aspect_override:
        cap_box = list(default_cap_box)
    art_box = end_lay.get("art_box")
    if not (isinstance(art_box, (list, tuple)) and len(art_box) == 4) or aspect_override:
        art_box = list(default_art_box)
    plaque_box = end_lay.get("plaque_box")
    if not (isinstance(plaque_box, (list, tuple)) and len(plaque_box) == 4) or aspect_override:
        plaque_box = list(default_plaque_box)

    return {
        "enabled": bool(raw.get("enabled", True)),
        "aspect_ratio": aspect,
        "canvas_size": canvas_size,
        "slide_mode": slide_mode,
        "max_slides": min(20, max(3, int(raw.get("max_slides", 20)))),
        "compact_target_slides": min(20, max(4, int(raw.get("compact_target_slides", 10)))),
        "image_format": str(raw.get("image_format", "jpg")).lower(),
        "jpeg_quality": min(100, max(80, int(raw.get("jpeg_quality", 95)))),
        "cover_options": {
            "override_caption": cover_opts.get("override_caption"),
            "show_swipe_cue": bool(cover_opts.get("show_swipe_cue", True)),
            "grid_safe_margin_top": int(cover_opts.get("grid_safe_margin_top", 120)),
        },
        "overlay_ui": {
            "show_page_number": bool(overlay_ui.get("show_page_number", True)),
            "page_number_position": str(overlay_ui.get("page_number_position", "top_right")),
            "brand_logo_path": overlay_ui.get("brand_logo_path"),
            "brand_logo_position": str(overlay_ui.get("brand_logo_position", "top_left")),
            "brand_logo_opacity": float(overlay_ui.get("brand_logo_opacity", 0.85)),
        },
        "subtitle_style_override": {
            "font_size_px": int(sub_ov.get("font_size_px", 58)),
            "en_font_size_px": int(sub_ov.get("en_font_size_px", 52)),
            "stroke_width_px": int(sub_ov.get("stroke_width_px", 5)),
            "caption_box": [int(v) for v in cap_box],
            "adaptive_scrim": "off",
            "text_shadow": str(sub_ov.get("text_shadow", "crisp_tight")),
        },
        "ending_layout": {
            "art_box": [int(v) for v in art_box],
            "plaque_box": [int(v) for v in plaque_box],
        },
    }


def adapt_bbox_to_aspect(bbox: list[float] | tuple[float, ...],
                         iw: int, ih: int,
                         cw: int, ch: int,
                         crop_scale: float = 1.0,
                         *,
                         is_cover: bool = False,
                         is_fullshot: bool = False,
                         max_upscale: float = 2.0,
                         cut1_max_upscale: float = 1.65) -> list[float]:
    """Re-compute a 4:5 (or 3:4) viewport directly from the 4K master image and normalized ROI bbox."""
    ratio = cw / float(ch)
    if is_fullshot:
        width = max(float(iw), ih * ratio)
        height = width / ratio
        return [
            0.5 - width / iw / 2.0,
            0.5 - height / ih / 2.0,
            0.5 + width / iw / 2.0,
            0.5 + height / ih / 2.0,
        ]

    x0, y0, x1, y1 = [float(v) for v in bbox]
    bbox_cx = (x0 + x1) * iw / 2.0
    bbox_cy = (y0 + y1) * ih / 2.0
    box_w = max((x1 - x0) * iw, (y1 - y0) * ih * ratio) * 1.18 / max(0.35, float(crop_scale))

    # Enforce upscale limit (<= 1.65x for cover / Cut 1, <= max_upscale for body cuts)
    limit_up = cut1_max_upscale if is_cover else max_upscale
    min_box_w = cw / max(0.5, float(limit_up))
    if box_w < min_box_w:
        box_w = min_box_w
    box_h = box_w / ratio

    # Position the ROI subject in the upper-middle frame while clamping strictly to [box_h/2, ih - box_h/2] (zero bottom black bar)
    if box_w <= iw:
        cx = min(max(bbox_cx, box_w / 2.0), iw - box_w / 2.0)
    else:
        cx = iw / 2.0
    if box_h <= ih:
        desired_cy = bbox_cy + 0.08 * box_h
        min_cy = box_h / 2.0
        max_cy = ih - box_h / 2.0
        cy = min(max(desired_cy, min_cy), max_cy)
        if (cy - box_h / 2.0) > y0 * ih - 0.02 * box_h:
            cy = max(min_cy, min(max_cy, (y0 * ih - 0.02 * box_h) + box_h / 2.0))
    else:
        cy = ih / 2.0

    return [
        (cx - box_w / 2.0) / iw,
        (cy - box_h / 2.0) / ih,
        (cx + box_w / 2.0) / iw,
        (cy + box_h / 2.0) / ih,
    ]


def build_carousel_slide_plan(active_project: dict, active_timeline: dict,
                              carousel_cfg: dict) -> list[dict[str, Any]]:
    """Build the ordered list of carousel slides from story.cuts + punchline + ending."""
    cw, ch = carousel_cfg["canvas_size"]
    iw = int(active_timeline["source_width"])
    ih = int(active_timeline["source_height"])
    mode = carousel_cfg["slide_mode"]
    max_slides = int(carousel_cfg["max_slides"])
    compact_target = int(carousel_cfg["compact_target_slides"])
    points = {p["id"]: p for p in active_project.get("research", {}).get("points", []) if isinstance(p, dict) and p.get("id")}
    rp = active_project.get("readability_policy", {}) if isinstance(active_project.get("readability_policy"), dict) else {}
    cut1_max_up = float(rp.get("cut1_max_upscale", 1.65))
    max_up = float(active_project.get("output", {}).get("max_upscale", 2.0))

    pub_ig = (active_project.get("publish", {}) or {}).get("instagram", {}) or {}
    cover_override = (
        pub_ig.get("cover_hook_override")
        or carousel_cfg["cover_options"].get("override_caption")
    )

    detail_items: list[dict[str, Any]] = []
    punchline_item: dict[str, Any] | None = None
    ending_item: dict[str, Any] | None = None

    for idx, seg in enumerate(active_timeline["segments"]):
        kind = seg.get("kind")
        if kind == "detail":
            pid = seg.get("point_id", seg["id"])
            bbox = points.get(pid, {}).get("bbox", [0.1, 0.1, 0.9, 0.9])
            scale = float(seg.get("crop_scale", 1.0))
            is_cover = (len(detail_items) == 0)
            caption = str(seg.get("caption", "")).strip()
            if is_cover and isinstance(cover_override, str) and cover_override.strip():
                caption = cover_override.strip()
            detail_items.append({
                "id": str(seg["id"]),
                "point_id": pid,
                "role": "cover" if is_cover else "cut",
                "kind": "detail",
                "cut_type": seg.get("cut_type", "detail_roi"),
                "pacing": seg.get("pacing", "standard"),
                "bbox": list(bbox),
                "crop_scale": scale,
                "subtitle_y_override": seg.get("subtitle_y_override"),
                "caption_box_override": seg.get("caption_box_override"),
                "caption": caption,
                "claim_ids": list(seg.get("claim_ids", [])),
            })
        elif kind == "punchline":
            punchline_item = {
                "id": "punchline",
                "point_id": "punchline",
                "role": "punchline",
                "kind": "punchline",
                "cut_type": seg.get("cut_type", "climax_fullshot"),
                "pacing": seg.get("pacing", "climax_hold"),
                "bbox": [0.0, 0.0, 1.0, 1.0],
                "crop_scale": 1.0,
                "caption": str(seg.get("caption", "")).strip(),
                "claim_ids": list(seg.get("claim_ids", [])),
            }
        elif kind in ("white_archive", "full") or seg.get("id") == "ending":
            ending_item = {
                "id": "ending",
                "point_id": "ending",
                "role": "ending",
                "kind": "white_archive" if seg.get("kind") == "white_archive" else "ending",
                "archive_plaque": copy.deepcopy(seg.get("archive_plaque", {})),
                "background": seg.get("background", "#FFFFFF"),
                "drop_shadow": bool(seg.get("drop_shadow", True)),
                "caption": str(seg.get("caption", "")).strip(),
                "claim_ids": list(seg.get("claim_ids", [])),
            }

    reserved = (1 if punchline_item else 0) + (1 if ending_item else 0)
    target_limit = min(max_slides, compact_target) if mode == "compact" else max_slides
    max_detail_count = max(1, target_limit - reserved)

    working_details = list(detail_items)
    if mode == "compact" or len(working_details) > max_detail_count:
        # Step 1: Drop mid-video spatial reset cuts (anchor_half_pullback) when trimming or in compact mode
        filtered = []
        for idx, item in enumerate(working_details):
            if idx > 0 and item.get("cut_type") == "anchor_half_pullback" and (mode == "compact" or len(working_details) > max_detail_count):
                continue
            filtered.append(item)
        working_details = filtered

    if mode == "compact" and len(working_details) > max_detail_count:
        # Step 2: Merge adjacent 1-line fast_montage/short cuts into a single 2-line slide
        merged: list[dict[str, Any]] = [working_details[0]]
        i = 1
        while i < len(working_details):
            curr = working_details[i]
            cur_lines = len(strip_semantic_tags(curr["caption"]).strip().splitlines())
            if (len(merged) + (len(working_details) - i) > max_detail_count
                    and i + 1 < len(working_details)):
                nxt = working_details[i + 1]
                nxt_lines = len(strip_semantic_tags(nxt["caption"]).strip().splitlines())
                if cur_lines == 1 and nxt_lines == 1 and (curr.get("pacing") == "fast_montage" or nxt.get("pacing") == "fast_montage" or len(working_details) > max_detail_count):
                    comb = copy.deepcopy(curr)
                    comb["id"] = f"{curr['id']}_{nxt['id']}"
                    comb["caption"] = f"{curr['caption'].strip()}\n{nxt['caption'].strip()}"
                    comb["claim_ids"] = list(dict.fromkeys(curr.get("claim_ids", []) + nxt.get("claim_ids", [])))
                    merged.append(comb)
                    i += 2
                    continue
            merged.append(curr)
            i += 1
        working_details = merged

    if len(working_details) > max_detail_count:
        # Step 3: Always preserve cover (index 0) and last detail climax cut, sample interior evenly
        if max_detail_count == 1:
            working_details = [working_details[0]]
        else:
            interior = working_details[1:-1]
            keep_interior = max_detail_count - 2
            if keep_interior <= 0:
                working_details = [working_details[0], working_details[-1]]
            else:
                picked = [interior[int(round(k * (len(interior) - 1) / max(1, keep_interior - 1)))]
                          for k in range(keep_interior)] if keep_interior > 1 else [interior[len(interior) // 2]]
                working_details = [working_details[0]] + picked + [working_details[-1]]

    # Anti-reuse channel-separated compact carousel variation:
    # Slightly vary 4:5 crop scale/center vs 9:16 MP4 and reorder interior slides per language (en/ja)
    lang_key = str(active_timeline.get("language") or active_project.get("language") or "ko").lower()
    variant_enabled = bool(carousel_cfg.get("variant_shift", mode == "compact"))
    if variant_enabled and len(working_details) >= 4:
        interior_slides = working_details[1:-1]
        if lang_key.startswith("en"):
            # Rotate interior slides by +1 for English channel separation
            interior_slides = interior_slides[1:] + interior_slides[:1]
        elif lang_key.startswith("ja"):
            # Reverse interior slides for Japanese channel separation
            interior_slides = list(reversed(interior_slides))
        working_details = [working_details[0]] + interior_slides + [working_details[-1]]

    _lang_crop_variants = {
        "ko": (1.05, 0.014, -0.012),
        "en": (1.09, -0.020, 0.014),
        "ja": (0.96, 0.018, 0.015),
    }
    scale_mult, dx_shift, dy_shift = _lang_crop_variants.get(lang_key[:2], (1.04, 0.012, -0.010)) if variant_enabled else (1.0, 0.0, 0.0)

    final_slides: list[dict[str, Any]] = []
    for idx, item in enumerate(working_details):
        is_cover = (idx == 0)
        is_full_cut = (item.get("cut_type") == "climax_fullshot")
        item = copy.deepcopy(item)
        item["role"] = "cover" if is_cover else "cut"
        eff_bbox = list(item["bbox"])
        eff_scale = float(item["crop_scale"])
        if variant_enabled and not is_full_cut and len(eff_bbox) == 4:
            bx0, by0, bx1, by1 = [float(v) for v in eff_bbox]
            bw, bh = bx1 - bx0, by1 - by0
            sign = 1.0 if (idx % 2 == 0) else -1.0
            nx0 = max(0.0, min(1.0 - bw, bx0 + dx_shift * sign))
            ny0 = max(0.0, min(1.0 - bh, by0 + dy_shift * sign))
            eff_bbox = [nx0, ny0, nx0 + bw, ny0 + bh]
            eff_scale = max(0.85, min(2.0, eff_scale * scale_mult))
        rect = adapt_bbox_to_aspect(
            eff_bbox, iw, ih, cw, ch, eff_scale,
            is_cover=is_cover, is_fullshot=is_full_cut,
            max_upscale=max_up, cut1_max_upscale=cut1_max_up,
        )
        item["rect"] = rect
        item["upscale"] = round(cw / max(1.0, (rect[2] - rect[0]) * iw), 4)
        final_slides.append(item)

    if punchline_item:
        p_slide = copy.deepcopy(punchline_item)
        rect = adapt_bbox_to_aspect(
            [0.0, 0.0, 1.0, 1.0], iw, ih, cw, ch, 1.0,
            is_cover=False, is_fullshot=True,
            max_upscale=max_up, cut1_max_upscale=cut1_max_up,
        )
        p_slide["rect"] = rect
        p_slide["upscale"] = round(cw / max(1.0, (rect[2] - rect[0]) * iw), 4)
        final_slides.append(p_slide)

    if ending_item:
        e_slide = copy.deepcopy(ending_item)
        e_slide["rect"] = [0.0, 0.0, 1.0, 1.0]
        e_slide["upscale"] = 1.0
        final_slides.append(e_slide)

    total = len(final_slides)
    for idx, slide in enumerate(final_slides, 1):
        slide["slide_number"] = idx
        slide["total_slides"] = total
        role = slide["role"]
        if role == "cover":
            slide["filename"] = f"{idx:02d}_cover.jpg"
        elif role == "punchline":
            slide["filename"] = f"{idx:02d}_punchline.jpg"
        elif role == "ending":
            slide["filename"] = f"{idx:02d}_ending.jpg"
        else:
            slide["filename"] = f"{idx:02d}_cut.jpg"
    return final_slides


def _draw_carousel_overlay_ui(canvas: Image.Image, slide: dict[str, Any],
                              carousel_cfg: dict[str, Any], face: FontFace,
                              root: Path) -> Image.Image:
    """Draw optional minimal page counter (01 / 10), brand logo, and cover swipe cue (->)."""
    if slide.get("role") == "ending":
        return canvas
    overlay_cfg = carousel_cfg.get("overlay_ui", {})
    cover_cfg = carousel_cfg.get("cover_options", {})
    w, h = canvas.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # 1. Optional brand logo
    logo_rel = overlay_cfg.get("brand_logo_path")
    if isinstance(logo_rel, str) and logo_rel.strip():
        try:
            logo_path = _media_path(root, logo_rel, allow_absolute=True)
            with Image.open(logo_path) as logo_im:
                logo_rgba = logo_im.convert("RGBA")
                max_lw, max_lh = 140, 48
                l_scale = min(max_lw / float(logo_rgba.width), max_lh / float(logo_rgba.height), 1.0)
                lw = max(1, int(round(logo_rgba.width * l_scale)))
                lh = max(1, int(round(logo_rgba.height * l_scale)))
                logo_rgba = logo_rgba.resize((lw, lh), Image.Resampling.LANCZOS)
                opacity = max(0.1, min(1.0, float(overlay_cfg.get("brand_logo_opacity", 0.85))))
                if opacity < 0.999:
                    alpha_ch = logo_rgba.getchannel("A").point(lambda p: int(round(p * opacity)))
                    logo_rgba.putalpha(alpha_ch)
                pos = overlay_cfg.get("brand_logo_position", "top_left")
                lx = w - 48 - lw if pos == "top_right" else 48
                ly = 44
                layer.alpha_composite(logo_rgba, (lx, ly))
        except Exception:
            pass

    # 2. Optional page number pill (e.g. "01 / 11")
    if overlay_cfg.get("show_page_number", True):
        s_num = int(slide.get("slide_number", 1))
        s_tot = int(slide.get("total_slides", 1))
        badge_text = f"{s_num:02d} / {s_tot:02d}"
        badge_font = ImageFont.truetype(str(face.path), 22, index=face.index)
        tb = draw.textbbox((0, 0), badge_text, font=badge_font, stroke_width=2)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        pad_x, pad_y = 16, 9
        pw, ph = tw + pad_x * 2, th + pad_y * 2
        pos = overlay_cfg.get("page_number_position", "top_right")
        px = 44 if pos == "top_left" else (w - 44 - pw)
        py = 42
        draw.rounded_rectangle((px, py, px + pw, py + ph), radius=ph // 2,
                               fill=(12, 12, 16, 128), outline=(255, 255, 255, 58), width=1)
        tx = px + pad_x - tb[0]
        ty = py + pad_y - tb[1]
        draw.text((tx, ty), badge_text, font=badge_font, fill=(245, 247, 252, 235),
                  stroke_width=1, stroke_fill=(0, 0, 0, 180))

    # 3. Optional subtle swipe cue on slide 1 (cover)
    if slide.get("role") == "cover" and cover_cfg.get("show_swipe_cue", True) and int(slide.get("total_slides", 1)) > 1:
        cue_text = "→"
        cue_font = ImageFont.truetype(str(face.path), 28, index=face.index)
        cb = draw.textbbox((0, 0), cue_text, font=cue_font, stroke_width=2)
        cw_t, ch_t = cb[2] - cb[0], cb[3] - cb[1]
        r = 24
        cx, cy = w - 64, h - 64
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(12, 12, 16, 138), outline=(255, 255, 255, 82), width=1)
        draw.text((cx - cw_t / 2.0 - cb[0], cy - ch_t / 2.0 - cb[1]), cue_text,
                  font=cue_font, fill=(255, 255, 255, 240), stroke_width=1, stroke_fill=(0, 0, 0, 180))

    composed = canvas.convert("RGBA")
    composed.alpha_composite(layer)
    return composed.convert("RGB")


def render_carousel_ending(active_project: dict, slide: dict[str, Any], root: Path,
                           source: Image.Image, carousel_cfg: dict[str, Any]) -> Image.Image:
    """Render the 4:5 (or 3:4) White Gallery Archive (#FFFFFF) ending card with non-overlapping art_box and centered plaque."""
    cw, ch = carousel_cfg["canvas_size"]
    canvas_rgb = _background(slide.get("background", "#FFFFFF"))
    canvas = Image.new("RGBA", (cw, ch), canvas_rgb + (255,))

    end_layout = carousel_cfg["ending_layout"]
    art_left, art_top, art_right, art_bottom = end_layout["art_box"]
    _plaque_left, plaque_top, _plaque_right, _plaque_bottom = end_layout["plaque_box"]

    # Ensure vertical separation between artwork box and bottom serif plaque
    if art_bottom > plaque_top - 24:
        art_bottom = max(art_top + 200, plaque_top - 28)

    actual_art_bottom = _render_gallery_framed_artwork(
        canvas, source, (art_left, art_top, art_right, art_bottom),
        drop_shadow=bool(slide.get("drop_shadow", True)), blur_radius=20, shadow_dy=12,
    )
    _draw_centered_archive_plaque(
        canvas, active_project, slide.get("archive_plaque") or {}, root,
        center_x=cw // 2,
        start_y=max(plaque_top, actual_art_bottom + 36),
        max_text_w=max(320, cw - 144),
        specs=[
            (31, (12, 12, 16, 255), 1, 11),
            (26, (24, 24, 28, 255), 0, 8),
            (23, (40, 40, 46, 255), 0, 8),
            (23, (45, 45, 52, 255), 0, 0),
        ],
    )

    return canvas.convert("RGB")


def render_carousel_slide(active_project: dict, slide: dict[str, Any], root: Path,
                          source: Image.Image, carousel_cfg: dict[str, Any],
                          face: FontFace, lang: str) -> tuple[Image.Image, CaptionLayout | None]:
    """Render a single 4:5 (or 3:4) carousel card directly from the 4K master image."""
    if slide.get("role") == "ending" or slide.get("kind") == "white_archive":
        img = render_carousel_ending(active_project, slide, root, source, carousel_cfg)
        return img, None

    cw, ch = carousel_cfg["canvas_size"]
    output_cfg = active_project.get("output", {})
    rp = active_project.get("readability_policy", {}) if isinstance(active_project.get("readability_policy"), dict) else {}
    sub_style = rp.get("subtitle_style", {}) if isinstance(rp.get("subtitle_style"), dict) else {}
    sub_ov = carousel_cfg["subtitle_style_override"]

    background = output_cfg.get("background", "#101014")
    artwork_frame = render_artwork(source, slide["rect"], (cw, ch), background)

    requested_font = float(sub_ov["en_font_size_px"] if lang == "en" else sub_ov["font_size_px"])
    stroke_px = int(sub_ov.get("stroke_width_px", 5))
    cap_box = list(sub_ov["caption_box"])
    sy_ov = slide.get("subtitle_y_override")
    if isinstance(sy_ov, (int, float)):
        # Support both normalized (0.0..1.0) and 1920-based pixel Y overrides for 4:5 carousel canvas
        sy_val = float(sy_ov)
        scaled_cy = int(round(sy_val * ch)) if 0.0 < sy_val <= 1.0 else int(round(sy_val * (ch / 1920.0)))
        half_h = max(110, (cap_box[3] - cap_box[1]) // 2)
        cap_box[1] = max(60, scaled_cy - half_h)
        cap_box[3] = min(ch - 60, scaled_cy + half_h)

    semantic_colors = dict(output_cfg.get("semantic_colors", {"red": "#FF4D4D", "blue": "#52B0FF", "gold": "#FFC400"}))
    if sub_style.get("semantic_red_hex"):
        semantic_colors["red"] = sub_style["semantic_red_hex"]
    if sub_style.get("semantic_blue_hex"):
        semantic_colors["blue"] = sub_style["semantic_blue_hex"]
    if sub_style.get("semantic_gold_hex"):
        semantic_colors["gold"] = sub_style["semantic_gold_hex"]

    caption_text = str(slide.get("caption", "")).strip()
    layout = _layout_caption(
        caption_text, face, (cw, ch), (cw, ch), cap_box,
        requested_font, semantic_colors, stroke_px, False
    )
    composed = artwork_frame.copy()
    composed.paste(layout.image, (0, 0), layout.image)
    composed = _draw_carousel_overlay_ui(composed, slide, carousel_cfg, face, root)
    return composed, layout


def build_instagram_caption(active_project: dict, lang: str) -> str:
    """Convert the V4.4 7-act literary pinned_comment into an Instagram caption with archive credit, save CTA, and hashtags."""
    pub = active_project.get("publish", {}) if isinstance(active_project.get("publish"), dict) else {}
    ig = pub.get("instagram", {}) if isinstance(pub.get("instagram"), dict) else {}
    defaults = DEFAULT_INSTAGRAM_META.get(lang, DEFAULT_INSTAGRAM_META["ko"])

    pinned = str(pub.get("pinned_comment", "")).strip()
    if not pinned:
        pinned = str(pub.get("description", "")).strip()

    # Build archive credit line from publish.instagram.archive_credit_line or archive_plaque / artwork metadata
    credit_line = str(ig.get("archive_credit_line") or "").strip()
    if not credit_line:
        plaque = (active_project.get("story", {}) or {}).get("ending", {}).get("archive_plaque", {}) or {}
        art = active_project.get("artwork", {}) or {}
        title_year = str(plaque.get("title_year") or f"{art.get('title', '')} ({art.get('date_display', '')})").strip()
        creator = str(plaque.get("creator") or art.get("artist", "")).strip()
        collection = str(plaque.get("collection_or_publisher") or art.get("collection_or_publisher", "")).strip()
        parts = [p for p in (creator, title_year, collection) if p]
        if parts:
            credit_line = f"{defaults['archive_prefix']}: " + " · ".join(parts)

    save_cta = str(ig.get("save_cta") or defaults["save_cta"]).strip()
    raw_tags = ig.get("hashtags")
    if isinstance(raw_tags, list) and raw_tags:
        hashtags = [str(t).strip() if str(t).strip().startswith("#") else f"#{str(t).strip()}"
                    for t in raw_tags if str(t).strip()]
    else:
        base_tags = pub.get("tags", [])
        if isinstance(base_tags, list) and base_tags:
            hashtags = [str(t).strip() if str(t).strip().startswith("#") else f"#{str(t).strip()}"
                        for t in base_tags if str(t).strip()]
            for dt in defaults["hashtags"]:
                if dt not in hashtags and len(hashtags) < 8:
                    hashtags.append(dt)
        else:
            hashtags = list(defaults["hashtags"])

    music = active_project.get("music", {}) if isinstance(active_project.get("music"), dict) else {}
    m_title = str(music.get("title", "")).strip()
    m_creator = str(music.get("creator", "")).strip()
    bgm_line = ""
    if m_title:
        bgm_line = f"🎵 {defaults['bgm_note_prefix']}: {m_title}" + (f" — {m_creator}" if m_creator else "")

    blocks: list[str] = []
    if pinned:
        blocks.append(pinned)
    footer_lines = [line for line in (credit_line, bgm_line, save_cta) if line]
    if footer_lines:
        blocks.append("\n".join(footer_lines))
    if hashtags:
        blocks.append(" ".join(hashtags[:12]))

    full_caption = "\n\n".join(blocks).strip()
    if len(full_caption) > 2200 and pinned:
        # Guard Instagram's 2,200-character limit while keeping footer intact
        suffix = "\n\n" + "\n\n".join(blocks[1:]) if len(blocks) > 1 else ""
        budget = max(300, 2190 - len(suffix))
        trimmed_pinned = pinned[:budget].rsplit(" ", 1)[0].rstrip() + "…"
        full_caption = (trimmed_pinned + suffix).strip()
    return full_caption


def make_carousel_contact_sheet(project: dict, timeline: dict, root: Path,
                                out_path: Path | str, lang: str = "ko",
                                aspect_override: str | None = None,
                                mode_override: str | None = None) -> dict[str, Any]:
    """Render a 5-column visual inspection sheet of all 4:5 (or 3:4) carousel slides for plan review."""
    root, out_path = Path(root).resolve(), Path(out_path).resolve()
    _check_output_path(out_path)
    active_project, active_timeline = _apply_locale(project, timeline, root, lang)
    carousel_cfg = resolve_carousel_config(active_project, aspect_override, mode_override)
    cw, ch = carousel_cfg["canvas_size"]
    slides = build_carousel_slide_plan(active_project, active_timeline, carousel_cfg)

    source = load_artwork(_media_path(root, active_project["artwork"]["image"]["path"]))
    font_path = _media_path(root, active_project.get("output", {}).get("font_path", ""), allow_absolute=True)
    all_text = "\n".join(str(s.get("caption", "")) for s in slides) + "\n0123456789/→"
    face = resolve_font_face(font_path, all_text or "가나다ABC123")

    thumb_w = 270
    thumb_h = int(round(thumb_w * ch / float(cw)))
    cols = min(5, max(1, len(slides)))
    rows = math.ceil(len(slides) / float(cols))
    margin, label_h, header_h = 14, 34, 48

    sheet_w = margin + cols * (thumb_w + margin)
    sheet_h = header_h + rows * (thumb_h + label_h + margin)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 27, 35))
    draw = ImageDraw.Draw(sheet)
    header_font = ImageFont.truetype(str(face.path), 17, index=face.index)
    label_font = ImageFont.truetype(str(face.path), 13, index=face.index)

    header = (
        f"CAROUSEL V4.5 CONTACT SHEET [{lang.upper()}] | {carousel_cfg['aspect_ratio']} ({cw}x{ch}) | "
        f"MODE: {carousel_cfg['slide_mode'].upper()} | {len(slides)} SLIDES"
    )
    draw.text((margin, 14), header, font=header_font, fill=(255, 255, 255))

    for idx, slide in enumerate(slides):
        r_idx = idx // cols
        c_idx = idx % cols
        x = margin + c_idx * (thumb_w + margin)
        y = header_h + r_idx * (thumb_h + label_h + margin)
        card_img, _ = render_carousel_slide(active_project, slide, root, source, carousel_cfg, face, lang)
        thumb = card_img.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x, y))
        label = f"#{slide['slide_number']:02d} {slide['role'].upper()} | {slide.get('upscale', 1.0):.2f}x"
        draw.text((x, y + thumb_h + 7), label, font=label_font, fill=(224, 228, 237))

    _atomic_image(sheet, out_path)
    return {
        "carousel_contact_sheet": str(out_path),
        "carousel_slides": len(slides),
        "carousel_aspect": carousel_cfg["aspect_ratio"],
        "carousel_canvas": list(carousel_cfg["canvas_size"]),
        "carousel_mode": carousel_cfg["slide_mode"],
    }


def render_carousel_project(project_path: Path | str, out_dir: Path | str,
                            lang: str | None = None,
                            aspect_override: str | None = None,
                            mode_override: str | None = None,
                            require_storyboard: bool = False) -> dict[str, Any]:
    """Module 8 (V4.5): Render 4:5 (or 3:4) Instagram carousel JPG card pack + instagram_caption_{lang}.txt directly from 4K master."""
    from pipeline import compile_timeline, validate_project

    project_path, out_dir = Path(project_path).resolve(), Path(out_dir).resolve()
    _check_output_path(out_dir)
    root = project_path.parent
    with project_path.open("r", encoding="utf-8") as handle:
        project = json.load(handle)
    if not isinstance(project, dict):
        raise RenderError("Project JSON must be an object.")
    validation = validate_project(project, root, require_storyboard=require_storyboard)
    if not validation.get("ok"):
        raise RenderError("Project validation refused carousel rendering:\n" + "\n".join(validation.get("errors", [])))

    timeline = compile_timeline(project, root)
    effective_lang = lang or str(project.get("language", "ko") or "ko")
    active_project, active_timeline = _apply_locale(project, timeline, root, effective_lang)
    carousel_cfg = resolve_carousel_config(active_project, aspect_override, mode_override)
    cw, ch = carousel_cfg["canvas_size"]
    slides = build_carousel_slide_plan(active_project, active_timeline, carousel_cfg)

    source = load_artwork(_media_path(root, active_project["artwork"]["image"]["path"]))
    font_path = _media_path(root, active_project.get("output", {}).get("font_path", ""), allow_absolute=True)
    all_text = "\n".join(str(s.get("caption", "")) for s in slides) + "\n0123456789/→"
    face = resolve_font_face(font_path, all_text or "가나다ABC123")

    out_dir.mkdir(parents=True, exist_ok=True)
    quality = int(carousel_cfg["jpeg_quality"])
    img_ext = ".png" if carousel_cfg["image_format"] == "png" else ".jpg"

    slide_records: list[dict[str, Any]] = []
    for slide in slides:
        card_img, layout = render_carousel_slide(active_project, slide, root, source, carousel_cfg, face, effective_lang)
        filename = Path(slide["filename"]).with_suffix(img_ext).name
        card_path = out_dir / filename
        descriptor, temp_path = tempfile.mkstemp(prefix=".card-", suffix=img_ext, dir=out_dir)
        os.close(descriptor)
        try:
            if img_ext == ".png":
                card_img.save(temp_path, format="PNG")
            else:
                card_img.save(temp_path, format="JPEG", quality=quality, subsampling=0)
            os.replace(temp_path, card_path)
        finally:
            Path(temp_path).unlink(missing_ok=True)
        slide_records.append({
            "slide_number": slide["slide_number"],
            "role": slide["role"],
            "id": slide["id"],
            "filename": filename,
            "path": str(card_path),
            "sha256": sha256_file(card_path),
            "width": cw,
            "height": ch,
            "upscale": slide.get("upscale", 1.0),
            "lines": layout.lines if layout else [],
            "font_size": layout.font_size if layout else None,
        })

    ig_caption = build_instagram_caption(active_project, effective_lang)
    caption_filename = f"instagram_caption_{effective_lang}.txt"
    caption_path = out_dir / caption_filename
    caption_path.write_text(ig_caption + "\n", encoding="utf-8")
    (out_dir / "instagram_caption.txt").write_text(ig_caption + "\n", encoding="utf-8")

    manifest = {
        "schema_version": active_project.get("schema_version", 4),
        "ok": True,
        "language": effective_lang,
        "aspect_ratio": carousel_cfg["aspect_ratio"],
        "canvas_size": [cw, ch],
        "slide_mode": carousel_cfg["slide_mode"],
        "slide_count": len(slide_records),
        "slides": slide_records,
        "instagram_caption_path": str(caption_path),
        "instagram_caption_chars": len(ig_caption),
        "plan_sha256": timeline["plan_sha256"],
    }
    manifest_path = out_dir / "carousel.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Copy to structured export hub: E:\유튜브 쇼츠\완성본\{project_name}\{lang}\carousel\
    proj_root = project_path.parent
    carousel_hub = _resolve_export_hub(proj_root, effective_lang, carousel=True)
    carousel_hub.mkdir(parents=True, exist_ok=True)
    for rec in slide_records:
        shutil.copy2(rec["path"], carousel_hub / rec["filename"])
    hub_caption_path = carousel_hub / f"{proj_root.name}_{effective_lang}_인스타캡션.txt"
    shutil.copy2(caption_path, hub_caption_path)
    shutil.copy2(manifest_path, carousel_hub / "carousel.json")

    return {
        "ok": True,
        "language": effective_lang,
        "carousel_dir": str(out_dir),
        "hub_carousel_dir": str(carousel_hub),
        "aspect_ratio": carousel_cfg["aspect_ratio"],
        "canvas_size": [cw, ch],
        "slide_mode": carousel_cfg["slide_mode"],
        "slide_count": len(slide_records),
        "slides": [r["path"] for r in slide_records],
        "instagram_caption": str(caption_path),
        "hub_instagram_caption": str(hub_caption_path),
        "manifest": str(manifest_path),
    }


def render_project(project_path: Path | str, out_dir: Path | str,
                   preview: bool = False, force: bool = False,
                   lang: str | None = None,
                   ending_mode: str | None = None,
                   pacing_mode: str | None = None,
                   audio_mode: str | None = None,
                   category: str | None = None,
                   narrative_mode: str | None = None) -> dict:
    from pipeline import compile_timeline, validate_project

    project_path, out_dir = Path(project_path).resolve(), Path(out_dir).resolve()
    _check_output_path(out_dir)
    root = project_path.parent
    if project_path.stat().st_size > 4 * 1024 * 1024:
        raise RenderError("Project JSON exceeds 4 MiB.")
    with project_path.open("r", encoding="utf-8") as handle:
        project = json.load(handle)
    if not isinstance(project, dict):
        raise RenderError("Project JSON must be an object.")
    if category:
        project["category"] = category
    if narrative_mode in ("lyrical_cinema", "mystery_hook"):
        project["narrative_mode"] = narrative_mode
    if ending_mode in ("gallery_linger", "shorts_loop", "white_catalog", "micro_catalog", "stamp_loop"):
        project["ending_mode"] = ending_mode
    if pacing_mode in ("story_first", "auto_tier", "viral_short", "viral_depth", "auto", "extended_60s"):
        project["pacing_mode"] = pacing_mode
    if audio_mode in ("pure_score", "kinetic_foley", "docent_voice"):
        project.setdefault("audio", {})["audio_mode"] = audio_mode
    validation = validate_project(project, root, require_storyboard=True)
    if not validation.get("ok"):
        raise RenderError("Project validation refused rendering:\n" + "\n".join(validation.get("errors", [])))
    timeline = compile_timeline(project, root)
    if narrative_mode is None and ending_mode is None and pacing_mode is None and project.get("reviews", {}).get("storyboard", {}).get("plan_sha256") != timeline["plan_sha256"]:
        raise RenderError("The compiled plan changed after validation; inspect a fresh storyboard.")

    active_project, active_timeline = _apply_locale(project, timeline, root, lang)
    active_lang = lang or active_project.get("language", "ko")
    active_timeline["language"] = active_lang
    size = (360, 640) if preview else (1080, 1920)
    video_path = out_dir / ("preview.mp4" if preview else "final.mp4")
    thumbnail_path = out_dir / ("preview-thumbnail.jpg" if preview else "thumbnail.jpg")
    if video_path.exists() and not force:
        raise RenderError(f"Output already exists; use --force to replace it: {video_path}")
    source = load_artwork(_media_path(root, active_project["artwork"]["image"]["path"]))
    if source.size != (int(active_timeline["source_width"]), int(active_timeline["source_height"])):
        raise RenderError("Source dimensions disagree with the compiled timeline.")
    captions = prepare_captions(active_project, active_timeline, root, size, source=source)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".render-", dir=out_dir) as working:
        temporary = Path(working)
        encoded = temporary / video_path.name
        try:
            encoding = _encode_stream(active_project, active_timeline, root, source, captions, size,
                                      temporary, encoded, preview, audio_mode=audio_mode, lang=active_lang)
        except BaseException:
            logs = [path for path in (temporary / "audio-analysis.log", temporary / "ffmpeg.log") if path.exists()]
            if logs:
                (out_dir / "render-error.log").write_text(
                    "\n\n".join(f"=== {path.name} ===\n{_log_tail(path)}" for path in logs), encoding="utf-8")
            raise
        (temporary / "captions.srt").write_text(captions_srt(active_timeline, captions), encoding="utf-8")
        pinned_text = extract_pinned_comment(active_project, active_lang)
        pinned_file_written = False
        if not preview and pinned_text:
            (temporary / "pinned_comment.txt").write_text(pinned_text + "\n", encoding="utf-8")
            pinned_file_written = True
        desc_text = extract_youtube_description(active_project, active_lang)
        desc_file_written = False
        if not preview and desc_text:
            (temporary / "description.txt").write_text(desc_text + "\n", encoding="utf-8")
            desc_file_written = True
        title_text = _build_hooking_title(
            active_project,
            active_timeline,
            desc_text,
            pinned_text,
            active_lang,
        )
        title_file_written = False
        if not preview and title_text:
            (temporary / "title.txt").write_text(title_text + "\n", encoding="utf-8")
            title_file_written = True
        hook_cand_text = extract_hook_candidates(active_project, active_lang)
        hook_cand_written = False
        if not preview and hook_cand_text:
            (temporary / "hook_candidates.txt").write_text(hook_cand_text + "\n", encoding="utf-8")
            hook_cand_written = True
        thumbnail = frame_at(active_project, active_timeline, root, source, captions, 0, size)
        _atomic_image(thumbnail, temporary / thumbnail_path.name)
        face = next(iter(captions.values())).font_face
        report = {
            "schema_version": active_project.get("schema_version", 2), "ok": True,
            "mode": "preview" if preview else "final",
            "language": lang or active_project.get("language", "ko"),
            "video_path": str(video_path), "video_sha256": sha256_file(encoded),
            "plan_sha256": timeline["plan_sha256"], "width": size[0], "height": size[1],
            "fps": active_timeline["fps"], "total_frames": active_timeline["total_frames"],
            "duration": int(active_timeline["total_frames"]) / float(active_timeline["fps"]),
            "camera_motion": active_timeline.get("camera_motion", "none"),
            "beat_drop_sync": active_timeline.get("beat_drop_sync"),
            "caption_style": {"burned_in": True, "fill": "#ffffff",
                              "semantic_colors": active_project.get("output", {}).get("semantic_colors", {"red": "#FF3B30", "blue": "#3898FF"}),
                              "outline": "#000000", "outline_px_at_1080": 4,
                              "shadow_offset_at_1080": [3, 5], "shadow_blur_px_at_1080": 4,
                              "background_plate": False},
            "thumbnail": {"filename": thumbnail_path.name, "path": str(thumbnail_path),
                          "sha256": sha256_file(temporary / thumbnail_path.name),
                          "width": size[0], "height": size[1], "frame": 0,
                          "segment": active_timeline["segments"][0]["id"]},
            "font": {"path": str(face.path), "index": face.index, "family": face.family,
                     "sha256": sha256_file(face.path)},
            "captions": [{"segment": segment["id"], "kind": segment["kind"],
                          "lines": captions[str(segment["id"])].lines,
                          "font_size": captions[str(segment["id"])].font_size,
                          "max_line_width_px": captions[str(segment["id"])].max_line_width_px,
                          "text_y_span": list(captions[str(segment["id"])].text_y_span),
                          "subtitle_pos": segment.get("subtitle_pos") or "golden_y_lock",
                          "safe_box": list(captions[str(segment["id"])].box)}
                         for segment in active_timeline["segments"]],
            "warnings": validation.get("warnings", []), "ffmpeg": encoding,
            "review_status": "pending_actual_playback_review",
        }
        (temporary / "render.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        out_files = ["captions.srt", thumbnail_path.name, "render.json"]
        if pinned_file_written:
            out_files.append("pinned_comment.txt")
        if desc_file_written:
            out_files.append("description.txt")
        if title_file_written:
            out_files.append("title.txt")
        if hook_cand_written:
            out_files.append("hook_candidates.txt")
        def _safe_replace(src_p: Path, dst_p: Path) -> None:
            import time
            for attempt in range(4):
                try:
                    os.replace(src_p, dst_p)
                    return
                except PermissionError:
                    if attempt == 3:
                        shutil.copy2(src_p, dst_p)
                        return
                    time.sleep(0.35)

        for name in out_files:
            _safe_replace(temporary / name, out_dir / name)
        _safe_replace(encoded, video_path)
        (out_dir / "render-error.log").unlink(missing_ok=True)
    res_payload = {"ok": True, "video": str(video_path), "captions": str(out_dir / "captions.srt"),
                   "thumbnail": str(thumbnail_path), "thumbnail_sha256": report["thumbnail"]["sha256"],
                   "report": str(out_dir / "render.json"), "video_sha256": report["video_sha256"],
                   "plan_sha256": timeline["plan_sha256"], "duration": report["duration"],
                   "beat_drop_sync": active_timeline.get("beat_drop_sync"),
                   "width": size[0], "height": size[1], "review_status": report["review_status"]}
    if pinned_file_written:
        res_payload["pinned_comment"] = str(out_dir / "pinned_comment.txt")
    if desc_file_written:
        res_payload["description"] = str(out_dir / "description.txt")
    if title_file_written:
        res_payload["title"] = str(out_dir / "title.txt")
    if hook_cand_written:
        res_payload["hook_candidates"] = str(out_dir / "hook_candidates.txt")
    return res_payload


def _format_chapter_ts(seconds: float) -> str:
    total_sec = max(0, int(round(seconds)))
    hours, rem = divmod(total_sec, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d}" if hours > 0 else f"{mins:02d}:{secs:02d}"


def _build_longform_right_panel(active_project: dict, root: Path, source: Image.Image,
                                right_size: tuple[int, int]) -> Image.Image:
    """Render the right-side (45%) white gallery catalog panel for 16:9 4K longform documentary."""
    rw, rh = right_size
    panel = Image.new("RGB", right_size, (255, 255, 255))
    scale = rw / 1728.0
    art_box = (round(140 * scale), round(90 * scale), rw - round(140 * scale), round(rh * 0.48))
    _render_gallery_framed_artwork(panel, source, art_box, drop_shadow=True)

    output = active_project.get("output", {})
    serif_raw = output.get("serif_font_path") or output.get("font_path", "")
    serif_face = resolve_font_face(_media_path(root, serif_raw, allow_absolute=True), "가나다ABC123")
    ending = (active_project.get("story") or {}).get("ending") or {}
    plaque = ending.get("archive_plaque") or {}
    plaque_lines = [str(plaque.get(k) or "").strip() for k in ("title_year", "creator", "spec_or_rarity", "collection_or_publisher") if str(plaque.get(k) or "").strip()]

    draw = ImageDraw.Draw(panel)
    y_cursor = art_box[3] + round(56 * scale)
    draw.line([(round(180 * scale), y_cursor), (rw - round(180 * scale), y_cursor)], fill=(210, 210, 216), width=max(1, round(2 * scale)))
    y_cursor += round(44 * scale)
    for idx, line in enumerate(plaque_lines[:4]):
        fsize = max(18, round((42 if idx == 0 else 32) * scale))
        font = ImageFont.truetype(str(serif_face.path), fsize, index=serif_face.index)
        color = (22, 22, 26) if idx == 0 else (78, 78, 86)
        draw.text((rw // 2, y_cursor), line, font=font, fill=color, anchor="ma")
        y_cursor += round(fsize * 1.45)

    commentary = str((active_project.get("publish") or {}).get("pinned_comment") or (active_project.get("story") or {}).get("thesis") or "").strip()
    if commentary:
        body_face = resolve_font_face(_media_path(root, output.get("font_path", ""), allow_absolute=True), commentary)
        b_size = max(16, round(28 * scale))
        b_font = ImageFont.truetype(str(body_face.path), b_size, index=body_face.index)
        max_w = rw - round(240 * scale)
        y_cursor += round(36 * scale)
        for para in commentary.split("\n\n")[:3]:
            words = list(para.replace("\n", " ")) if any(ord(c) > 0x3000 for c in para) else para.replace("\n", " ").split(" ")
            sep = "" if any(ord(c) > 0x3000 for c in para) else " "
            cur = ""
            for tok in words:
                cand = f"{cur}{sep}{tok}".strip() if sep else f"{cur}{tok}"
                if draw.textlength(cand, font=b_font) <= max_w:
                    cur = cand
                else:
                    if y_cursor + b_size > rh - round(80 * scale):
                        break
                    draw.text((round(120 * scale), y_cursor), cur, font=b_font, fill=(45, 45, 52), anchor="la")
                    y_cursor += round(b_size * 1.48)
                    cur = tok
            if cur and y_cursor + b_size <= rh - round(80 * scale):
                draw.text((round(120 * scale), y_cursor), cur, font=b_font, fill=(45, 45, 52), anchor="la")
                y_cursor += round(b_size * 1.75)
    return panel


def render_longform_deck(deck_dir: Path | str, out_dir: Path | str,
                         lang: str = "ko", preview: bool = False,
                         force: bool = True) -> dict:
    """V5.0 Module 9: Render 16:9 4K deck compilation documentary with FFmpeg concat + chapters."""
    from pipeline import compile_timeline

    deck_dir, out_dir = Path(deck_dir).resolve(), Path(out_dir).resolve()
    _check_output_path(out_dir)
    if not deck_dir.is_dir():
        raise RenderError(f"Deck directory does not exist: {deck_dir}")
    card_projects = sorted(
        (p for p in deck_dir.glob("*/project.json") if p.is_file()),
        key=lambda p: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.parent.name)],
    )
    if not card_projects:
        raise RenderError(f"No card project.json files found under {deck_dir}")

    size = (1280, 720) if preview else (3840, 2160)
    left_w = round(size[0] * 0.55)
    right_w = size[0] - left_w
    left_size = (left_w, size[1])
    right_size = (right_w, size[1])

    out_dir.mkdir(parents=True, exist_ok=True)
    deck_id = deck_dir.name
    final_mp4 = out_dir / f"{deck_id}_{lang}_longform_{'preview' if preview else '4k'}.mp4"
    chapters_path = out_dir / f"chapters_{lang}.txt"
    if final_mp4.exists() and not force:
        raise RenderError(f"Longform output already exists: {final_mp4}")

    chapters: list[str] = []
    elapsed_sec = 0.0
    segment_files: list[Path] = []
    with tempfile.TemporaryDirectory(prefix=".longform-", dir=out_dir) as working:
        tmp_dir = Path(working)
        for idx, proj_path in enumerate(card_projects, 1):
            root = proj_path.parent
            project = json.loads(proj_path.read_text(encoding="utf-8"))
            project["ending_mode"] = "shorts_loop"
            timeline = compile_timeline(project, root)
            active_project, active_timeline = _apply_locale(project, timeline, root, lang)
            source = load_artwork(_media_path(root, active_project["artwork"]["image"]["path"]))
            captions = prepare_captions(active_project, active_timeline, root, left_size, source)
            right_panel = _build_longform_right_panel(active_project, root, source, right_size)

            title = str((active_project.get("publish") or {}).get("title") or (active_project.get("artwork") or {}).get("title") or root.name)
            chapters.append(f"{_format_chapter_ts(elapsed_sec)} {title}")

            seg_mp4 = tmp_dir / f"card_{idx:03d}.mp4"
            settings = _music_settings(active_project, active_timeline, root)
            statistics, _ = _analyze_music(settings, tmp_dir)
            filter_text = _audio_filter_complex(settings, statistics)
            cmd = [
                _executable("ffmpeg"), "-y", "-nostdin", "-hide_banner", "-nostats",
                "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{size[0]}x{size[1]}",
                "-framerate", _number(active_timeline["fps"]), "-i", "pipe:0", *settings["input_argv"],
                "-filter_complex", filter_text, "-map", "0:v:0", "-map", "[music]",
                "-c:v", "libx264", "-preset", "fast" if preview else "medium", "-crf", "23" if preview else "18",
                "-pix_fmt", "yuv420p", "-frames:v", str(int(active_timeline["total_frames"])),
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-t", _number(settings["duration"]), "-movflags", "+faststart", str(seg_mp4),
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                for f_idx in range(int(active_timeline["total_frames"])):
                    left_img = frame_at(active_project, active_timeline, root, source, captions, f_idx, left_size)
                    canvas = Image.new("RGB", size, (16, 16, 20))
                    canvas.paste(left_img, (0, 0))
                    canvas.paste(right_panel, (left_w, 0))
                    proc.stdin.write(canvas.tobytes())
                proc.stdin.close()
                rc = proc.wait(timeout=180)
                if rc != 0:
                    raise RenderError(f"Longform segment {idx} failed: {proc.stderr.read().decode('utf-8', 'replace')[-2000:]}")
            finally:
                if proc.poll() is None:
                    proc.kill()
            segment_files.append(seg_mp4)
            elapsed_sec += float(active_timeline["duration"])

        concat_list = tmp_dir / "concat.txt"
        concat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in segment_files) + "\n", encoding="utf-8")
        encoded_final = tmp_dir / final_mp4.name
        concat_cmd = [_executable("ffmpeg"), "-y", "-nostdin", "-f", "concat", "-safe", "0",
                      "-i", str(concat_list), "-c", "copy", "-movflags", "+faststart", str(encoded_final)]
        res = subprocess.run(concat_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if res.returncode != 0:
            raise RenderError(f"FFmpeg concat failed: {res.stderr.decode('utf-8', 'replace')[-2000:]}")
        os.replace(encoded_final, final_mp4)

    chapters_path.write_text("\n".join(chapters) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "format": "longform_deck",
        "language": lang,
        "deck_dir": str(deck_dir),
        "cards_rendered": len(segment_files),
        "duration": round(elapsed_sec, 2),
        "dimensions": list(size),
        "video": str(final_mp4),
        "chapters": str(chapters_path),
    }


DEFAULT_EXPORT_HUB = Path(r"E:\유튜브 쇼츠\완성본")


def _resolve_export_hub(proj_root: Path, lang: str | None = None, *, carousel: bool = False) -> Path:
    """Return structured export directory: E:\\유튜브 쇼츠\\완성본\\{project}\\{lang}[\\carousel]."""
    if DEFAULT_EXPORT_HUB.anchor and Path(DEFAULT_EXPORT_HUB.anchor).exists():
        base = DEFAULT_EXPORT_HUB
    else:
        base = proj_root.parent / "완성본_MP4_모음"
    target = base / proj_root.name
    if lang:
        target = target / lang
    if carousel:
        target = target / "carousel"
    target.mkdir(parents=True, exist_ok=True)
    return target


def _export_sidecar_texts(res: dict[str, Any], main_out: Path, export_hub: Path, proj_name: str, lg: str) -> None:
    """Copy per-language pinned_comment, description, and title text files to output/ and hub directory."""
    specs = (
        ("pinned_comment", f"pinned_comment_{lg}.txt", f"{proj_name}_{lg}_고정댓글.txt",
         "convenience_pinned_comment", "hub_pinned_comment"),
        ("description", f"description_{lg}.txt", f"{proj_name}_{lg}_설명란.txt",
         "convenience_description", "hub_description"),
        ("title", f"title_{lg}.txt", f"{proj_name}_{lg}_제목.txt",
         "convenience_title", "hub_title"),
        ("hook_candidates", f"hook_candidates_{lg}.txt", f"{proj_name}_{lg}_후킹후보.txt",
         "convenience_hook_candidates", "hub_hook_candidates"),
    )
    for key, flat_name, hub_name, conv_key, hub_key in specs:
        src = res.get(key)
        if src and Path(src).is_file():
            flat_dst = main_out / flat_name
            if Path(src).resolve() != flat_dst.resolve():
                shutil.copy2(src, flat_dst)
            hub_dst = export_hub / hub_name
            shutil.copy2(src, hub_dst)
            res[conv_key] = str(flat_dst)
            res[hub_key] = str(hub_dst)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render V6.2 Essence-First Dual Narrative Shorts, 4:5 Instagram Carousels, and 16:9 4K Collection Longform.")
    parser.add_argument("--project", type=Path, default=None, help="Path to project.json or project directory")
    parser.add_argument("--deck-dir", type=Path, default=None, help="Deck directory containing card subprojects for --format longform_deck / longform_collection")
    parser.add_argument("--collection-dir", type=Path, default=None, help="Alias for --deck-dir")
    parser.add_argument("--format", choices=["shorts", "longform_deck", "longform_collection"], default="shorts", help="Output format: shorts (9:16) or longform_collection / longform_deck (16:9 4K)")
    parser.add_argument("--category", default=None, help="Override archive category (tarot, painting, historical_photo, movie_poster, album_cover, book_cover, stamp, card)")
    parser.add_argument("--narrative-mode", choices=["lyrical_cinema", "mystery_hook", "auto"], default=None, help="Dual narrative engine mode (lyrical_cinema | mystery_hook | auto)")
    parser.add_argument("--pacing-mode", choices=["story_first", "auto_tier", "viral_short", "viral_depth", "auto", "extended_60s"], default=None, help="Pacing mode (default: resolved from project.json / narrative_mode)")
    parser.add_argument("--ending-mode", choices=["gallery_linger", "stamp_loop", "micro_catalog", "white_catalog", "shorts_loop"], default=None, help="Ending mode (default: resolved from project.json / narrative_mode)")
    parser.add_argument("--audio-mode", choices=["pure_score", "kinetic_foley", "docent_voice"], default=None, help="Audio mixing mode (pure_score | kinetic_foley | docent_voice)")
    parser.add_argument("--out", type=Path, default=None, help="Output directory (optional; auto-resolved to output or output-<lang> if omitted)")
    parser.add_argument("--preview", action="store_true", help="360x640, same timing and review gates")
    parser.add_argument("--force", action="store_true", default=True, help="Atomically replace an existing video after a successful render (default: True)")
    parser.add_argument("--lang", default=None, help="Language code: ko, ja, en, comma-separated (e.g. ja,en), or 'all'")
    parser.add_argument("--all-langs", action="store_true", help="Render all 3 required languages (ko, ja, en) in one click")
    parser.add_argument("--carousel", action="store_true", help="Simultaneously render 4:5 (1080x1350) Instagram carousel card set + instagram_caption_{lang}.txt")
    parser.add_argument("--carousel-only", action="store_true", help="Skip MP4 video encoding and only render the 4:5 Instagram carousel card set + caption")
    parser.add_argument("--carousel-aspect", choices=["4:5", "3:4"], default=None, help="Override carousel aspect ratio: 4:5 (1080x1350) or 3:4 (1080x1440)")
    parser.add_argument("--carousel-mode", choices=["full", "compact"], default=None, help="Override slide mapping mode: full (<=20 slides) or compact (<=10 slides)")
    args = parser.parse_args(argv)
    if getattr(args, "all_langs", False):
        args.lang = "all"
    try:
        if args.format in ("longform_deck", "longform_collection"):
            deck_target = args.deck_dir or args.collection_dir
            if deck_target is None:
                raise RenderError("--deck-dir or --collection-dir is required for longform rendering.")
            lg = args.lang.strip() if isinstance(args.lang, str) and args.lang.strip() else "ko"
            out_lf = args.out if args.out is not None else (deck_target.resolve() / "output_longform")
            result = render_longform_deck(deck_target, out_lf, lang=lg, preview=args.preview, force=args.force)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.project is None:
            raise RenderError("--project is required for shorts and carousel rendering.")
        proj_arg = args.project.resolve()
        project_path = (proj_arg / "project.json") if proj_arg.is_dir() else proj_arg
        proj_root = project_path.parent
        with project_path.open("r", encoding="utf-8") as handle:
            proj_meta = json.load(handle)
        carousel_enabled_in_json = bool((proj_meta.get("carousel") or {}).get("enabled", False)) if isinstance(proj_meta, dict) else False
        do_carousel = bool(args.carousel or args.carousel_only or (carousel_enabled_in_json and not args.preview))

        if args.lang and (args.lang.strip().lower() == "all" or "," in args.lang):
            if args.lang.strip().lower() == "all":
                locales_dir = proj_root / "locales"
                langs = [p.stem for p in sorted(locales_dir.glob("*.json")) if p.stem != "zh-TW"] if locales_dir.is_dir() else ["ko"]
            else:
                langs = [x.strip() for x in args.lang.split(",") if x.strip()]
            results = []
            export_hub = _resolve_export_hub(proj_root)
            if not args.carousel_only:
                export_hub.mkdir(parents=True, exist_ok=True)
            for idx, lg in enumerate(langs, 1):
                main_out = proj_root / "output"
                main_out.mkdir(parents=True, exist_ok=True)
                if args.carousel_only:
                    print(f"🖼️ [{idx}/{len(langs)}] '{lg}' 언어 인스타그램 캐러셀 카드 렌더링 중...", flush=True)
                    carousel_dir = main_out / f"carousel_{lg}"
                    c_res = render_carousel_project(
                        project_path, carousel_dir, lang=lg,
                        aspect_override=args.carousel_aspect,
                        mode_override=args.carousel_mode,
                        require_storyboard=False,
                    )
                    print(f"   ✅ [{idx}/{len(langs)}] 캐러셀 완료 ({c_res['slide_count']}장): {c_res['hub_carousel_dir']}", flush=True)
                    results.append(c_res)
                    continue

                print(f"⏳ [{idx}/{len(langs)}] '{lg}' 언어 MP4 렌더링 중... (약 35~45초 소요)", flush=True)
                if lg == "ko":
                    target_out = main_out
                else:
                    target_out = main_out / lg
                res = render_project(project_path, target_out, args.preview, args.force, lg, ending_mode=args.ending_mode, pacing_mode=args.pacing_mode, audio_mode=args.audio_mode, category=args.category, narrative_mode=args.narrative_mode)
                if not args.preview:
                    if lg == "ko":
                        ko_sub = main_out / "ko"
                        ko_sub.mkdir(parents=True, exist_ok=True)
                        for fn in ("final.mp4", "captions.srt", "thumbnail.jpg", "render.json", "pinned_comment.txt", "description.txt", "title.txt"):
                            if (main_out / fn).is_file():
                                shutil.copy2(main_out / fn, ko_sub / fn)
                    lang_mp4 = main_out / f"final_{lg}.mp4"
                    shutil.copy2(res["video"], lang_mp4)
                    lang_export_hub = _resolve_export_hub(proj_root, lg)
                    hub_mp4 = lang_export_hub / f"{proj_root.name}_{lg}.mp4"
                    shutil.copy2(res["video"], hub_mp4)
                    res["convenience_mp4"] = str(lang_mp4)
                    res["hub_mp4"] = str(hub_mp4)
                    _export_sidecar_texts(res, main_out, lang_export_hub, proj_root.name, lg)
                    if do_carousel:
                        carousel_dir = main_out / f"carousel_{lg}"
                        c_res = render_carousel_project(
                            project_path, carousel_dir, lang=lg,
                            aspect_override=args.carousel_aspect,
                            mode_override=args.carousel_mode,
                            require_storyboard=True,
                        )
                        res["carousel"] = c_res
                    print(f"   ✅ [{idx}/{len(langs)}] 완료: {hub_mp4}", flush=True)
                results.append(res)
            print(json.dumps({"ok": True, "rendered_languages": langs, "results": results}, ensure_ascii=False))
            return 0

        lg = args.lang.strip() if isinstance(args.lang, str) and args.lang.strip() else (proj_meta.get("language", "ko") if isinstance(proj_meta, dict) else "ko")
        main_out = proj_root / "output"
        if args.carousel_only:
            print(f"🖼️ '{lg}' 언어 인스타그램 캐러셀 카드 렌더링 중...", flush=True)
            carousel_dir = (args.out if args.out is not None else (main_out / f"carousel_{lg}"))
            result = render_carousel_project(
                project_path, carousel_dir, lang=lg,
                aspect_override=args.carousel_aspect,
                mode_override=args.carousel_mode,
                require_storyboard=False,
            )
            print(json.dumps(result, ensure_ascii=False))
            return 0

        print(f"⏳ '{lg}' 언어 MP4 렌더링 중... (약 35~45초 소요)", flush=True)
        if args.out is not None:
            target_out = args.out
        else:
            if args.preview:
                target_out = proj_root / (f"preview-{lg}" if lg and lg != "ko" else "preview")
            else:
                target_out = proj_root / (f"output-{lg}" if lg and lg != "ko" else "output")
        result = render_project(project_path, target_out, args.preview, args.force, lg, ending_mode=args.ending_mode, pacing_mode=args.pacing_mode, audio_mode=args.audio_mode, category=args.category, narrative_mode=args.narrative_mode)
        if not args.preview:
            main_out.mkdir(parents=True, exist_ok=True)
            lang_mp4 = main_out / f"final_{lg}.mp4"
            if Path(result["video"]).resolve() != lang_mp4.resolve():
                shutil.copy2(result["video"], lang_mp4)
            export_hub = _resolve_export_hub(proj_root, lg)
            hub_mp4 = export_hub / f"{proj_root.name}_{lg}.mp4"
            shutil.copy2(result["video"], hub_mp4)
            result["convenience_mp4"] = str(lang_mp4)
            result["hub_mp4"] = str(hub_mp4)
            _export_sidecar_texts(result, main_out, export_hub, proj_root.name, lg)
            if do_carousel:
                carousel_dir = main_out / f"carousel_{lg}"
                result["carousel"] = render_carousel_project(
                    project_path, carousel_dir, lang=lg,
                    aspect_override=args.carousel_aspect,
                    mode_override=args.carousel_mode,
                    require_storyboard=True,
                )
    except (RenderError, OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(json.dumps({"ok": False, "error": "Rendering interrupted."}), file=sys.stderr)
        return 130
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
