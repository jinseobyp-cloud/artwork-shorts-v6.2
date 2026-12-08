#!/usr/bin/env python3
"""V6.0 Kinetic Rhythm Subtitle Engine & Minimal Series Badge.

Preserves V5.2 un-scrimmed (`adaptive_scrim: "off"`), crisp outline (`5~6px`),
tight drop shadow (`crisp_tight`), `subtitle_y_lock` (`64%~74%`), `top_safe` (`22%`),
and 4-axis R/G/B/Luma `bg_collision_guard`, while adding:
- 0.12s ease-out pop-in (`scale 0.96 -> 1.00`)
- Delayed semantic color illumination (`kinetic_highlight_delay_sec`, default 0.25s)
- Minimal top series badge (`series_badge`), auto-hidden on white catalog endings
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import re
from typing import Any
import unicodedata

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

MIN_FONT_AT_1080 = 42
_SEMANTIC_TAG_RE = re.compile(r"(\[(?:/?(?:red|blue|gold))\])")
_SEMANTIC_TAG_STRIP_RE = re.compile(r"\[/?(?:red|blue|gold)\]")
_CLOSE_PUNCTUATION = set(".,!?;:)]}\"'”’」』】〉》")

CINEMA_LYRIC_DEFAULT_COLORS: dict[str, str] = {
    "red": "#FF6B63",
    "gold": "#FFC947",
    "blue": "#7EC8FF",
}

_CINEMA_SERIF_CANDIDATES: tuple[str, ...] = (
    "MaruBuri-Bold.ttf",
    "NotoSerifKR-Bold.otf",
    "NotoSerifKR-Black.otf",
    "MaruBuri-SemiBold.ttf",
    "MaruBuri-Regular.ttf",
    "NotoSerifKR-SemiBold.otf",
    "NotoSerifKR-SemiBold.ttf",
    "NotoSerifCJKkr-SemiBold.otf",
    "NotoSerifCJKkr-Regular.otf",
    "NotoSerifKR-Regular.otf",
    "NanumMyeongjoBold.ttf",
    "NanumMyeongjo.ttf",
    "KoPubWorldBatangBold.ttf",
    "AppleMyungjo.ttf",
    "Pretendard-Medium.otf",
    "Pretendard-Medium.ttf",
    "NotoSansKR-Medium.otf",
    "NotoSansCJKkr-Medium.otf",
    "malgun.ttf",
)


def find_cinema_lyric_font(
    root: Path | None,
    fallback_path: Path | None,
    text: str = "가나다ABC123",
    lang: str = "ko",
) -> FontFace:
    """Resolve cinema serif font for cinema_lyric preset (prioritizing skill assets/fonts, never falling back to Batang)."""
    skill_root = Path(__file__).resolve().parent.parent
    search_dirs: list[Path] = []
    if root is not None:
        search_dirs.extend([root / "assets" / "fonts", root / "fonts"])
    search_dirs.extend([
        skill_root / "assets" / "fonts",
        Path.home() / ".local" / "share" / "fonts",
        Path(r"C:\Windows\Fonts"),
        Path("/System/Library/Fonts"),
        Path("/Library/Fonts"),
    ])
    if root is not None:
        search_dirs.append(root)

    lang_l = (lang or "ko").lower()
    if lang_l.startswith("ja"):
        candidates = (
            "NotoSerifCJKjp-SemiBold.otf",
            "NotoSerifJP-SemiBold.otf",
            "NotoSerifCJKjp-Regular.otf",
            "MSMINCHO.TTF",
            "msmincho.ttc",
            "YuMincho.ttc",
            "YuGothM.ttc",
            *_CINEMA_SERIF_CANDIDATES,
        )
    else:
        candidates = _CINEMA_SERIF_CANDIDATES

    probe_text = strip_semantic_tags(text or "").strip() or "가나다ABC123"
    seen: set[Path] = set()
    for fname in candidates:
        for d in search_dirs:
            p = d / fname
            if p in seen or not p.is_file():
                continue
            seen.add(p)
            try:
                return resolve_font_face(p, probe_text)
            except SubtitleError:
                continue

    if fallback_path is not None and fallback_path.is_file():
        return resolve_font_face(fallback_path, probe_text)
    raise SubtitleError("No suitable serif or fallback font found for cinema_lyric preset.")


class SubtitleError(RuntimeError):
    """Raised when caption layout or font resolution fails."""


@dataclass(frozen=True)
class FontFace:
    path: Path
    index: int
    family: str


@dataclass
class CaptionLayout:
    image: Image.Image
    lines: list[str]
    font_size: int
    box: tuple[int, int, int, int]
    font_face: FontFace
    text_y_span: tuple[int, int] = (0, 0)
    has_red: bool = False
    has_blue: bool = False
    stroke_px: int = 4
    plain_image: Image.Image | None = None
    highlight_delay_sec: float = 0.25
    has_semantic_tags: bool = False
    kinetic_pop_in: bool = True
    max_line_width_px: int = 0


def strip_semantic_tags(text: str) -> str:
    return _SEMANTIC_TAG_STRIP_RE.sub("", text or "")


def parse_semantic_chars(text: str) -> list[tuple[str, str]]:
    """Parse [red]...[/red], [blue]...[/blue], [gold]...[/gold] into (char, role) pairs."""
    result: list[tuple[str, str]] = []
    role = "default"
    for part in _SEMANTIC_TAG_RE.split(text or ""):
        if part in ("[red]", "[blue]", "[gold]"):
            role = part[1:-1]
        elif part in ("[/red]", "[/blue]", "[/gold]"):
            role = "default"
        else:
            for ch in part:
                result.append((ch, role))
    return result


def _font_family(font: Any) -> str:
    name_table = font.get("name")
    if name_table is None:
        return "Unknown"
    for name_id in (16, 1):
        for platform_id in (3, 1, 0):
            record = name_table.getName(name_id, platform_id, 1) or name_table.getName(name_id, platform_id, 0)
            if record is not None:
                return str(record)
    return "Unknown"


def resolve_font_face(path: Path, text: str) -> FontFace:
    """Select a matching TTC face and verify every printable caption code point."""
    from fontTools.ttLib import TTCollection, TTFont, TTLibError

    clean_text = strip_semantic_tags(text)
    required = {ord(char) for char in clean_text if char not in "\n\r"}
    prohibited = sorted({
        ord(char) for char in clean_text
        if unicodedata.category(char).startswith("C") and char not in "\n\r"
    })
    if prohibited:
        codes = ", ".join(f"U+{code:04X}" for code in prohibited[:12])
        raise SubtitleError(f"Caption contains unsupported control/format characters: {codes}")
    collection = None
    fonts: list[Any] = []
    try:
        with path.open("rb") as handle:
            is_collection = handle.read(4) == b"ttcf"
        if is_collection:
            collection = TTCollection(str(path), lazy=True)
            fonts = list(collection.fonts)
        else:
            fonts = [TTFont(str(path), lazy=True)]
        candidates = []
        best_missing: set[int] | None = None
        for index, font in enumerate(fonts):
            family = _font_family(font)
            cmap = font.getBestCmap() or {}
            supported = {code for code, glyph in cmap.items() if glyph != ".notdef"}
            missing = required - supported
            if best_missing is None or len(missing) < len(best_missing):
                best_missing = missing
            if not missing:
                korean = bool(re.search(r"(?:\bKR\b|Korean|한국|Batang|Malgun|Gothic|바탕|맑은)", family, re.I))
                candidates.append((0 if korean else 1, index, family))
        if not candidates:
            codes = ", ".join(f"U+{code:04X}" for code in sorted(best_missing or required)[:16])
            raise SubtitleError(f"Font lacks caption glyphs ({codes}): {path}. Supply a complete font.")
        _, index, family = min(candidates)
        return FontFace(path, index, family)
    except SubtitleError:
        raise
    except (OSError, TTLibError) as exc:
        raise SubtitleError(f"Cannot inspect font {path}: {exc}") from exc
    finally:
        if collection is not None:
            collection.close()
        else:
            for font in fonts:
                font.close()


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


def apply_bg_collision_guard(
    text: str,
    artwork_frame: Image.Image | None,
    box: tuple[int, int, int, int],
    *,
    cinema_mode: bool = False,
) -> tuple[str, bool, bool]:
    """4-axis R/G/B/Luma background collision guard.

    Returns (guarded_text, collision_detected, stroke_boost_6px).
    - Blue bg (B > R+18 and B > G+10) -> [blue] becomes [gold]
    - Red bg (R > G+25 and R > B+25) -> [red] becomes [gold] (also active in cinema_lyric)
    - High luma bg (Luma > 200) -> [gold] stroke boost (non-cinema)
    """
    if artwork_frame is None or not any(tag in text for tag in ("[red]", "[blue]", "[gold]")):
        return text, False, False
    left, top, right, bottom = box
    x0 = max(0, min(artwork_frame.width - 1, int(left)))
    y0 = max(0, min(artwork_frame.height - 1, int(top)))
    x1 = max(x0 + 1, min(artwork_frame.width, int(right)))
    y1 = max(y0 + 1, min(artwork_frame.height, int(bottom)))
    crop = artwork_frame.crop((x0, y0, x1, y1)).convert("RGB").resize((32, 16), Image.Resampling.BILINEAR)
    pixels = list(crop.getdata())
    if not pixels:
        return text, False, False
    n = float(len(pixels))
    mean_r = sum(p[0] for p in pixels) / n
    mean_g = sum(p[1] for p in pixels) / n
    mean_b = sum(p[2] for p in pixels) / n
    mean_luma = 0.299 * mean_r + 0.587 * mean_g + 0.114 * mean_b

    out = text
    guarded = False
    if cinema_mode:
        if "[red]" in out and mean_r > mean_g + 25.0 and mean_r > mean_b + 25.0:
            out = out.replace("[red]", "[gold]").replace("[/red]", "[/gold]")
            guarded = True
        return out, guarded, False
    boost_stroke = mean_luma > 175.0
    if "[blue]" in out and mean_b > mean_r + 18.0 and mean_b > mean_g + 10.0:
        out = out.replace("[blue]", "[gold]").replace("[/blue]", "[/gold]")
        guarded = True
    if "[red]" in out and mean_r > mean_g + 25.0 and mean_r > mean_b + 25.0:
        out = out.replace("[red]", "[gold]").replace("[/red]", "[/gold]")
        guarded = True
    if "[gold]" in out and mean_luma > 180.0:
        # Never turn [gold] white or replace it; enforce 6px pure black stroke + deep amber palette in layout_caption
        guarded = True
        boost_stroke = True
    return out, guarded, boost_stroke


def measure_caption_width_px(
    text: str,
    font_path: Path,
    font_size_px: int = 66,
    stroke_px: int | float = 7,
) -> tuple[int, list[int]]:
    """Measure exact rendered pixel width of each visible line at a fixed font size."""
    clean = strip_semantic_tags(text or "").strip()
    if not clean:
        return 0, []
    face = resolve_font_face(font_path, clean)
    font = ImageFont.truetype(str(face.path), int(font_size_px), index=face.index)
    dummy = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)
    s_int = max(0, int(round(float(stroke_px))))
    widths: list[int] = []
    for line in clean.splitlines():
        b = _measure(draw, font, line.strip(), s_int)
        widths.append(int(b[2] - b[0]))
    return (max(widths) if widths else 0), widths


def measure_subtitle_lines(
    text: str,
    font_path: Path | None,
    *,
    font_size_px: int = 48,
    stroke_px: float = 2.2,
    max_width_px: int = 720,
    preset: str = "cinema_lyric",
    root: Path | None = None,
    lang: str = "ko",
) -> dict[str, Any]:
    """Shared physical width measurement helper for pipeline.py and render.py."""
    clean = strip_semantic_tags(text or "").strip()
    if not clean:
        return {"lines": [], "widths": [], "max_width_px": 0, "fits": True, "line_count": 0}
    if preset == "cinema_lyric":
        face = find_cinema_lyric_font(root, font_path, clean, lang=lang)
    else:
        if font_path is None or not font_path.is_file():
            raise SubtitleError(f"Font file not found for measurement: {font_path}")
        face = resolve_font_face(font_path, clean)
    font = ImageFont.truetype(str(face.path), int(font_size_px), index=face.index)
    dummy = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)
    s_int = max(0, int(round(float(stroke_px))))
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    widths: list[int] = []
    for ln in lines:
        b = _measure(draw, font, ln, s_int)
        widths.append(int(b[2] - b[0]))
    max_w = max(widths) if widths else 0
    return {
        "lines": lines,
        "widths": widths,
        "max_width_px": max_w,
        "fits": max_w <= int(max_width_px),
        "line_count": len(lines),
        "font_family": face.family,
    }


def detect_region_luma(
    artwork_frame: Image.Image | None,
    box: tuple[int, int, int, int],
) -> float:
    """Return mean luminance (0..255) of artwork_frame inside box."""
    if artwork_frame is None:
        return 0.0
    left, top, right, bottom = box
    x0 = max(0, min(artwork_frame.width - 1, int(left)))
    y0 = max(0, min(artwork_frame.height - 1, int(top)))
    x1 = max(x0 + 1, min(artwork_frame.width, int(right)))
    y1 = max(y0 + 1, min(artwork_frame.height, int(bottom)))
    crop = artwork_frame.crop((x0, y0, x1, y1)).convert("RGB").resize((32, 16), Image.Resampling.BILINEAR)
    pixels = list(crop.getdata())
    if not pixels:
        return 0.0
    n = float(len(pixels))
    mean_r = sum(p[0] for p in pixels) / n
    mean_g = sum(p[1] for p in pixels) / n
    mean_b = sum(p[2] for p in pixels) / n
    return 0.299 * mean_r + 0.587 * mean_g + 0.114 * mean_b


def _layout_caption(
    text: str,
    face: FontFace,
    size: tuple[int, int],
    reference_size: tuple[int, int],
    box: list[float],
    requested_size: float,
    semantic_colors: dict[str, str] | None = None,
    stroke_ref_px: float = 7,
    collision_boost: bool = False,
    highlight_delay_sec: float = 0.25,
    kinetic_pop_in: bool = True,
    fixed_font_size: float | None = None,
    max_text_width_px: float | None = None,
    subtitle_preset: str = "impact_54",
    max_lines: int = 2,
    bg_luma: float | None = None,
) -> CaptionLayout:
    width, height = size
    sx, sy = width / reference_size[0], height / reference_size[1]
    scaled_box = tuple(int(round(value * (sx if index % 2 == 0 else sy))) for index, value in enumerate(box))
    left, top, right, bottom = scaled_box
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise SubtitleError(f"Caption safe box is outside the output: {scaled_box}")
    scale = min(sx, sy)
    is_cinema = (subtitle_preset == "cinema_lyric")
    minimum_reference = MIN_FONT_AT_1080 * reference_size[0] / 1080
    if fixed_font_size is None and requested_size < minimum_reference:
        raise SubtitleError(f"font_size must be at least {minimum_reference:g}px for legibility.")
    maximum_font = max(1, int(round((fixed_font_size if fixed_font_size is not None else requested_size) * scale)))
    minimum_font = maximum_font if fixed_font_size is not None else max(1, int(math.ceil(minimum_reference * scale)))
    padding_x, padding_y = max(2, round(20 * scale)), max(2, round(16 * scale))
    if max_text_width_px is not None:
        available_width = max(1, int(round(float(max_text_width_px) * sx)))
    else:
        available_width = right - left - 2 * padding_x
    available_height = bottom - top - 2 * padding_y
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    manual_lines = text.strip().splitlines()
    allowed_lines = max(2, int(max_lines))
    if len(manual_lines) > allowed_lines:
        raise SubtitleError(f"A caption contains more than {allowed_lines} manually chosen lines.")
    if not strip_semantic_tags(text).strip():
        return CaptionLayout(image, [], maximum_font, scaled_box, face, (top, bottom), False, False, 0, None, 0.0, False, False, 0)
    if available_width <= 0 or available_height <= 0:
        raise SubtitleError("Caption safe box is too small after padding.")

    if is_cinema:
        sc = {**CINEMA_LYRIC_DEFAULT_COLORS, **(semantic_colors or {})}
        gold_hex = sc["gold"]
        palette = {
            "default": (255, 255, 255, 255),
            "red": ImageColor.getrgb(sc["red"]) + (255,),
            "blue": ImageColor.getrgb(sc["blue"]) + (255,),
            "gold": ImageColor.getrgb(gold_hex) + (255,),
        }
    else:
        gold_hex = "#FF9F0A" if collision_boost else (semantic_colors or {}).get("gold", "#FFC400")
        palette = {
            "default": (255, 255, 255, 255),
            "red": ImageColor.getrgb((semantic_colors or {}).get("red", "#FF4D4D")) + (255,),
            "blue": ImageColor.getrgb((semantic_colors or {}).get("blue", "#52B0FF")) + (255,),
            "gold": ImageColor.getrgb(gold_hex) + (255,),
        }
    has_red = "[red]" in text
    has_blue = "[blue]" in text
    has_semantic = has_red or has_blue or ("[gold]" in text)

    high_luma = (bg_luma is not None and bg_luma > (165.0 if is_cinema else 180.0))
    if is_cinema:
        base_cinema_stroke = float(stroke_ref_px) if stroke_ref_px else 2.2
        effective_stroke_ref = max(2.8, base_cinema_stroke) if (high_luma or collision_boost) else base_cinema_stroke
    else:
        effective_stroke_ref = max(7.0, float(stroke_ref_px)) if collision_boost else float(stroke_ref_px)

    selected = None
    font_candidates = [maximum_font] if fixed_font_size is not None else list(range(maximum_font, minimum_font - 1, -1))
    for font_size in font_candidates:
        font = ImageFont.truetype(str(face.path), font_size, index=face.index)
        stroke = max(1, int(round(effective_stroke_ref * scale)))
        tagged_lines: list[list[tuple[str, str]]] = []
        for paragraph in manual_lines:
            if not strip_semantic_tags(paragraph).strip():
                raise SubtitleError("Caption contains an empty manual line.")
            if fixed_font_size is not None:
                # Never auto-shrink or split a manual line beyond locked width
                tagged_lines.append(_clusters_tagged(parse_semantic_chars(paragraph.strip())))
            else:
                tagged_lines.extend(_wrap_tagged_paragraph(paragraph, draw, font, available_width, stroke))
        if not 1 <= len(tagged_lines) <= allowed_lines:
            continue
        plain_lines = ["".join(c for c, _ in tl) for tl in tagged_lines]
        bounds = [_measure(draw, font, pl, stroke) for pl in plain_lines]
        gap = max(2, round(font_size * (0.34 if is_cinema else 0.26)))
        text_height = sum(bound[3] - bound[1] for bound in bounds) + gap * (len(plain_lines) - 1)
        text_width = max(bound[2] - bound[0] for bound in bounds)
        if text_width <= available_width and text_height <= available_height:
            selected = font_size, font, stroke, tagged_lines, plain_lines, bounds, gap, text_width, text_height
            break
    if selected is None:
        if fixed_font_size is not None:
            hint = "Shorten caption to fit max_text_width_px" if is_cinema else "Shorten caption to <=12 chars/line"
            raise SubtitleError(
                f"Fixed-Font Gate ({subtitle_preset}): caption exceeds max_text_width_px={max_text_width_px} at fixed {fixed_font_size:g}px "
                f"(auto-shrink disabled). {hint}: {text!r}"
            )
        raise SubtitleError(
            f"Caption cannot fit in {allowed_lines} lines at the legible minimum ({minimum_font}px at {width}x{height}). "
            f"Shorten the caption: {text!r}"
        )
    font_size, font, stroke, tagged_lines, plain_lines, bounds, gap, text_width, text_height = selected
    center_x, center_y = (left + right) / 2, (top + bottom) / 2
    y_start = round(center_y - text_height / 2)
    y_end = y_start + text_height

    positions = []
    y = y_start
    for tl, pl, bound in zip(tagged_lines, plain_lines, bounds):
        line_width = bound[2] - bound[0]
        x = round(center_x - line_width / 2) - bound[0]
        position = (x, y - bound[1])
        positions.append((tl, pl, position))
        y += bound[3] - bound[1] + gap

    shadow_layers: list[Image.Image] = []
    if is_cinema:
        # V6.2 enhanced 2-pass soft_cinema_shadow for mobile readability:
        # Pass 1: tight dark shadow offset=(0, 2), blur=4, alpha=210
        # Pass 2: wide soft halo offset=(0, 4), blur=12, alpha=160
        for dy_ref, blur_ref, sh_alpha in ((2, 4.0, 210), (4, 12.0, 160)):
            sh_layer = Image.new("RGBA", size, (0, 0, 0, 0))
            sh_draw = ImageDraw.Draw(sh_layer)
            sh_dy = max(1, round(dy_ref * scale))
            for _, pl, position in positions:
                sh_draw.text(
                    (position[0], position[1] + sh_dy),
                    pl, font=font, fill=(0, 0, 0, sh_alpha),
                    stroke_width=max(1, stroke), stroke_fill=(0, 0, 0, sh_alpha),
                )
            sh_blurred = sh_layer.filter(ImageFilter.GaussianBlur(radius=max(1.0, blur_ref * scale)))
            image.alpha_composite(sh_blurred)
            shadow_layers.append(sh_blurred)
    else:
        shadow = Image.new("RGBA", size, (0, 0, 0, 0))
        shadow_draw = ImageDraw.Draw(shadow)
        shadow_offset = (max(1, round(2 * scale)), max(1, round(3 * scale)))
        for _, pl, position in positions:
            shadow_draw.text(
                (position[0] + shadow_offset[0], position[1] + shadow_offset[1]),
                pl, font=font, fill=(0, 0, 0, 175),
                stroke_width=stroke, stroke_fill=(0, 0, 0, 175),
            )
        shadow_blurred = shadow.filter(ImageFilter.GaussianBlur(radius=max(0.8, 1.5 * scale)))
        image.alpha_composite(shadow_blurred)
        shadow_layers.append(shadow_blurred)

    stroke_rgb = (0, 0, 0, 255) if (collision_boost or high_luma) else ((12, 12, 16, 240) if is_cinema else (11, 11, 15, 255))
    plain_image: Image.Image | None = None
    if has_semantic and highlight_delay_sec > 0.0:
        plain_image = Image.new("RGBA", size, (0, 0, 0, 0))
        for sh_layer in shadow_layers:
            plain_image.alpha_composite(sh_layer)
        p_draw = ImageDraw.Draw(plain_image)
        for _, pl, position in positions:
            p_draw.text(position, pl, font=font, fill=palette["default"],
                        stroke_width=stroke, stroke_fill=stroke_rgb)

    draw = ImageDraw.Draw(image)
    for tl, pl, position in positions:
        runs = _group_runs(tl)
        if len(runs) == 1 and runs[0][1] == "default":
            draw.text(position, pl, font=font, fill=palette["default"],
                      stroke_width=stroke, stroke_fill=stroke_rgb)
        else:
            draw.text(position, pl, font=font, fill=stroke_rgb,
                      stroke_width=stroke, stroke_fill=stroke_rgb)
            prefix = ""
            for chunk, role in runs:
                offset_x = draw.textlength(prefix, font=font) if prefix else 0.0
                draw.text((position[0] + offset_x, position[1]), chunk, font=font,
                          fill=palette.get(role, palette["default"]),
                          stroke_width=0)
                prefix += chunk

    return CaptionLayout(
        image, plain_lines, font_size, scaled_box, face, (y_start, y_end),
        has_red, has_blue, stroke, plain_image=plain_image,
        highlight_delay_sec=float(highlight_delay_sec),
        has_semantic_tags=has_semantic, kinetic_pop_in=kinetic_pop_in,
        max_line_width_px=int(text_width),
    )


def compose_kinetic_caption(
    base_rgb: Image.Image,
    layout: CaptionLayout,
    local_time: float,
    opacity: float = 1.0,
) -> Image.Image:
    """Paste caption with V6.0 0.12s ease-out pop-in (0.96 -> 1.00) and delayed semantic color."""
    if opacity <= 0.01 or not layout.lines:
        return base_rgb
    cap_img = layout.image
    if layout.plain_image is not None and layout.has_semantic_tags and local_time < layout.highlight_delay_sec:
        cap_img = layout.plain_image

    if layout.kinetic_pop_in and 0.0 <= local_time < 0.12:
        t = max(0.0, min(1.0, local_time / 0.12))
        eased = 1.0 - (1.0 - t) ** 3
        scale = 0.96 + 0.04 * eased
        cx = (layout.box[0] + layout.box[2]) * 0.5
        cy = (layout.text_y_span[0] + layout.text_y_span[1]) * 0.5 if layout.text_y_span[1] > layout.text_y_span[0] else (layout.box[1] + layout.box[3]) * 0.5
        inv = 1.0 / scale
        # Affine transform around (cx, cy)
        a, b, c = inv, 0.0, cx * (1.0 - inv)
        d, e, f = 0.0, inv, cy * (1.0 - inv)
        cap_img = cap_img.transform(cap_img.size, Image.Transform.AFFINE, (a, b, c, d, e, f), resample=Image.Resampling.BICUBIC)

    out = base_rgb.copy()
    if opacity >= 0.99:
        out.paste(cap_img, (0, 0), cap_img)
        return out
    scaled_alpha = cap_img.getchannel("A").point(lambda a: int(round(a * opacity)))
    out.paste(cap_img, (0, 0), scaled_alpha)
    return out


_SERIES_BADGE_CACHE: dict[tuple, Image.Image] = {}


def render_series_badge(
    frame_rgb: Image.Image,
    project: dict[str, Any],
    lang: str,
    segment: dict[str, Any],
    font_face: FontFace | None,
    size: tuple[int, int],
) -> Image.Image:
    """Render minimal top series badge on main cuts; auto-hidden on white_archive endings, lyrical_cinema (unless explicitly enabled), or hide_series_badge."""
    if segment.get("kind") == "white_archive" or segment.get("hide_series_badge") is True:
        return frame_rgb
    badge_cfg = project.get("series_badge")
    if not isinstance(badge_cfg, dict) or badge_cfg.get("enabled") is not True:
        return frame_rgb
    text = str(badge_cfg.get(f"text_{lang}") or badge_cfg.get("text") or "").strip()
    if not text or font_face is None:
        return frame_rgb

    w, h = size
    y_px_ref = int(badge_cfg.get("y_px", 235))
    align = str(badge_cfg.get("align", "center")).lower()
    key = (w, h, text, y_px_ref, align, str(font_face.path), font_face.index)
    overlay = _SERIES_BADGE_CACHE.get(key)
    if overlay is None:
        sx, sy = w / 1080.0, h / 1920.0
        scale = min(sx, sy)
        f_size = max(14, round(24 * scale))
        font = ImageFont.truetype(str(font_face.path), f_size, index=font_face.index)
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = max(10, round(22 * scale)), max(6, round(10 * scale))
        pill_w, pill_h = tw + pad_x * 2, th + pad_y * 2
        py = max(16, round(y_px_ref * sy))
        px = max(24, round(56 * sx)) if align == "left" else round((w - pill_w) / 2.0)
        radius = pill_h // 2
        draw.rounded_rectangle(
            (px, py, px + pill_w, py + pill_h),
            radius=radius,
            fill=(10, 10, 16, 166),
            outline=(255, 255, 255, 68),
            width=max(1, round(1.5 * scale)),
        )
        tx = px + pad_x - bbox[0]
        ty = py + pad_y - bbox[1]
        draw.text((tx, ty), text, font=font, fill=(244, 244, 248, 235))
        _SERIES_BADGE_CACHE[key] = overlay

    out = frame_rgb.copy()
    out.paste(overlay, (0, 0), overlay)
    return out
