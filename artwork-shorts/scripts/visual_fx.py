#!/usr/bin/env python3
"""V6.0 Pure-Pillow visual effects & Aha! vector reveal engine.

Preserves V5.0/V5.2 theme_preset grain/tint, cached spotlight/vignette masks,
and ambient_blur_bg, while adding V6.0 `aha_vector_reveal` (`outline_trace`
with 2x supersampling LANCZOS + dim/contrast and `pulse_ring`) with exact
ROI/zoom/pan coordinate mapping and automatic subtitle collision avoidance.
"""
from __future__ import annotations

import math
from typing import Any

from PIL import Image, ImageColor, ImageDraw, ImageEnhance, ImageFilter

_SPOTLIGHT_MASK_CACHE: dict[tuple, Image.Image] = {}
_SOFT_SPOTLIGHT_MASK_CACHE: dict[tuple, Image.Image] = {}
_GRAIN_TILE_CACHE: dict[tuple, Image.Image] = {}
_THEME_PRESET_TINTS: dict[str, tuple[tuple[int, int, int], float]] = {
    "parchment_noir": ((248, 236, 210), 0.06),
    "museum_clean": ((255, 255, 255), 0.0),
    "silent_cinema": ((215, 224, 235), 0.08),
    "cinema_noir": ((215, 224, 235), 0.08),
    "silver_halide_bw": ((230, 230, 230), 0.05),
    "vinyl_matte": ((240, 235, 225), 0.04),
    "indigo_night": ((28, 42, 88), 0.07),
    "crimson_engraving": ((120, 24, 24), 0.05),
}


def _smoothstep(value: float) -> float:
    value = max(0.0, min(1.0, float(value)))
    return value * value * (3.0 - 2.0 * value)


def build_spotlight_mask(
    size: tuple[int, int],
    box: list[float] | tuple[float, ...],
    dim: float = 0.55,
    feather_px: int | None = None,
) -> Image.Image:
    """Build and cache a GaussianBlur spotlight darkness mask once per scene."""
    w, h = size
    norm_box = tuple(round(float(v), 4) for v in box)
    dim_val = max(0.0, min(0.95, float(dim)))
    f_px = feather_px if feather_px is not None else max(18, round(min(w, h) * 0.045))
    key = (w, h, norm_box, round(dim_val, 3), f_px)
    cached = _SPOTLIGHT_MASK_CACHE.get(key)
    if cached is not None:
        return cached
    mask = Image.new("L", (w, h), round(255 * dim_val))
    draw = ImageDraw.Draw(mask)
    x1, y1, x2, y2 = norm_box
    draw.ellipse((round(x1 * w), round(y1 * h), round(x2 * w), round(y2 * h)), fill=0)
    blurred = mask.filter(ImageFilter.GaussianBlur(radius=f_px))
    _SPOTLIGHT_MASK_CACHE[key] = blurred
    return blurred


def _get_grain_overlay(size: tuple[int, int], alpha: int = 10) -> Image.Image:
    key = (size, alpha)
    cached = _GRAIN_TILE_CACHE.get(key)
    if cached is not None:
        return cached
    noise = Image.effect_noise(size, 18.0).convert("L")
    overlay = Image.merge("RGBA", (noise, noise, noise, Image.new("L", size, alpha)))
    _GRAIN_TILE_CACHE[key] = overlay
    return overlay


def map_source_point_to_frame(
    pt: tuple[float, float] | list[float],
    crop_rect: list[float] | tuple[float, ...],
    clamp_safe: bool = True,
) -> tuple[float, float]:
    """Map normalized source coordinates [0,1] through current frame's crop/zoom/pan rect."""
    x0, y0, x1, y1 = [float(v) for v in crop_rect]
    rw = max(1e-6, x1 - x0)
    rh = max(1e-6, y1 - y0)
    fx = (float(pt[0]) - x0) / rw
    fy = (float(pt[1]) - y0) / rh
    if clamp_safe:
        fx = max(0.04, min(0.96, fx))
        fy = max(0.04, min(0.96, fy))
    return (fx, fy)


def map_aha_points_to_frame(
    aha_reveal: dict[str, Any],
    crop_rect: list[float] | tuple[float, ...],
) -> list[tuple[float, float]]:
    """Map outline_points, pulse_ring, or soft_spotlight center to normalized frame coordinates."""
    mode = str(aha_reveal.get("mode", "outline_trace"))
    if mode == "macro_proof":
        return []
    if mode in ("pulse_ring", "soft_spotlight"):
        cx = float(aha_reveal.get("x", 0.5))
        cy = float(aha_reveal.get("y", 0.5))
        return [map_source_point_to_frame((cx, cy), crop_rect, clamp_safe=True)]
    pts = aha_reveal.get("outline_points") or []
    return [map_source_point_to_frame((float(p[0]), float(p[1])), crop_rect, clamp_safe=True) for p in pts if len(p) >= 2]


def detect_poster_text_collision(
    frame_rgb: Image.Image,
    category: str,
    avoid_poster_text: bool = False,
    sub_box_ref: tuple[int, int, int, int] = (190, 1080, 890, 1240),
) -> tuple[bool, float, float]:
    """Detect high-frequency poster/cover typography inside the default subtitle zone.

    Returns (collides, edge_density, high_contrast_ratio).
    """
    if avoid_poster_text:
        return True, 1.0, 1.0
    if category not in {"movie_poster", "book_cover", "album_cover"}:
        return False, 0.0, 0.0
    w, h = frame_rgb.size
    sx, sy = w / 1080.0, h / 1920.0
    x0 = max(0, min(w - 1, int(round(sub_box_ref[0] * sx))))
    y0 = max(0, min(h - 1, int(round(sub_box_ref[1] * sy))))
    x1 = max(x0 + 1, min(w, int(round(sub_box_ref[2] * sx))))
    y1 = max(y0 + 1, min(h, int(round(sub_box_ref[3] * sy))))
    crop = frame_rgb.crop((x0, y0, x1, y1)).convert("L").resize((140, 32), Image.Resampling.BILINEAR)
    edges = crop.filter(ImageFilter.FIND_EDGES)
    e_vals = list(edges.getdata())
    c_vals = list(crop.getdata())
    if not e_vals:
        return False, 0.0, 0.0
    strong_edges = sum(1 for v in e_vals if v >= 75) / float(len(e_vals))
    bright_px = sum(1 for v in c_vals if v >= 210) / float(len(c_vals))
    dark_px = sum(1 for v in c_vals if v <= 45) / float(len(c_vals))
    high_contrast = min(bright_px, dark_px) * 2.0
    collides = (strong_edges >= 0.16 and high_contrast >= 0.12) or (strong_edges >= 0.24)
    return collides, round(strong_edges, 4), round(high_contrast, 4)


def compute_pulse_ring_bounds(
    aha_reveal: dict[str, Any],
    crop_rect: list[float] | tuple[float, ...],
    frame_size: tuple[int, int] = (1080, 1920),
) -> tuple[float, float, float, float]:
    """Return (cx_norm, cy_norm, ring_top_y, ring_bottom_y) including max 1.42x pulse expansion."""
    w, h = frame_size
    x0_r, y0_r, x1_r, y1_r = [float(v) for v in crop_rect]
    rw = max(0.10, x1_r - x0_r)
    cx, cy = map_source_point_to_frame(
        (float(aha_reveal.get("x", 0.5)), float(aha_reveal.get("y", 0.5))),
        crop_rect,
        clamp_safe=True,
    )
    r_src = float(aha_reveal.get("r", 0.08))
    base_r_px = max(36.0, (r_src / rw) * w)
    max_r_h = (base_r_px * 1.42) / max(1.0, float(h))
    return cx, cy, cy - max_r_h, cy + max_r_h


def check_aha_subtitle_collision(
    aha_reveal: dict[str, Any] | None,
    crop_rect: list[float] | tuple[float, ...],
    sub_y_range: tuple[float, float] = (0.57, 0.78),
) -> bool:
    """Return True if the mapped Aha! vector bounding box overlaps the subtitle band (y >= 0.57)."""
    if not isinstance(aha_reveal, dict):
        return False
    mode = str(aha_reveal.get("mode", "outline_trace"))
    if mode in ("macro_proof", "soft_spotlight"):
        return False
    if mode == "pulse_ring":
        _, _, y_min, y_max = compute_pulse_ring_bounds(aha_reveal, crop_rect)
    else:
        mapped = map_aha_points_to_frame(aha_reveal, crop_rect)
        if not mapped:
            return False
        ys = [p[1] for p in mapped]
        y_min, y_max = min(ys), max(ys)
    return not (y_max < sub_y_range[0] or y_min > sub_y_range[1])


def _parse_hex_rgba(color_str: str, alpha: int = 255) -> tuple[int, int, int, int]:
    rgb = ImageColor.getrgb(color_str or "#FFFFFF")
    return (int(rgb[0]), int(rgb[1]), int(rgb[2]), max(0, min(255, int(alpha))))


def _render_outline_trace(
    frame_rgb: Image.Image,
    aha_reveal: dict[str, Any],
    crop_rect: list[float] | tuple[float, ...],
    local_time: float,
) -> Image.Image:
    """Render 2x-supersampled progressive outline trace + outside dim + inside contrast boost."""
    delay_sec = float(aha_reveal.get("delay_sec", 0.60))
    draw_sec = max(0.05, float(aha_reveal.get("draw_sec", 0.50)))
    if local_time < delay_sec:
        return frame_rgb

    progress = max(0.0, min(1.0, (local_time - delay_sec) / draw_sec))
    eased = _smoothstep(progress)
    mapped_pts = map_aha_points_to_frame(aha_reveal, crop_rect)
    if len(mapped_pts) < 2:
        return frame_rgb

    w, h = frame_rgb.size
    px_pts = [(p[0] * w, p[1] * h) for p in mapped_pts]

    # 1. Dim outside & boost contrast inside polygon proportionally to eased progress
    dim_alpha = float(aha_reveal.get("dim_alpha", 0.42)) * eased
    inner_contrast = 1.0 + (float(aha_reveal.get("inner_contrast", 1.18)) - 1.0) * eased

    out = frame_rgb
    if len(px_pts) >= 3 and (dim_alpha > 0.005 or abs(inner_contrast - 1.0) > 0.005):
        poly_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(poly_mask).polygon([(round(x), round(y)) for x, y in px_pts], fill=255)
        soft_mask = poly_mask.filter(ImageFilter.GaussianBlur(radius=max(3, round(min(w, h) * 0.006))))

        inner_img = ImageEnhance.Contrast(out).enhance(inner_contrast) if abs(inner_contrast - 1.0) > 0.005 else out
        if dim_alpha > 0.005:
            outer_img = Image.blend(out, Image.new("RGB", (w, h), (6, 6, 10)), min(0.85, dim_alpha))
        else:
            outer_img = out
        out = Image.composite(inner_img, outer_img, soft_mask)

    # 2. Progressive polyline drawing on 2x supersampled canvas for crisp anti-aliasing
    closed = bool(aha_reveal.get("closed", True))
    seg_pts = list(px_pts) + ([px_pts[0]] if closed and len(px_pts) >= 3 else [])
    seg_lengths = [
        math.hypot(seg_pts[i + 1][0] - seg_pts[i][0], seg_pts[i + 1][1] - seg_pts[i][1])
        for i in range(len(seg_pts) - 1)
    ]
    total_len = sum(seg_lengths)
    if total_len <= 1e-3:
        return out

    target_len = total_len * eased
    draw_pts: list[tuple[float, float]] = [(seg_pts[0][0] * 2.0, seg_pts[0][1] * 2.0)]
    acc = 0.0
    for i, slen in enumerate(seg_lengths):
        if slen <= 1e-6:
            continue
        p0, p1 = seg_pts[i], seg_pts[i + 1]
        if acc + slen <= target_len:
            draw_pts.append((p1[0] * 2.0, p1[1] * 2.0))
            acc += slen
        else:
            rem = (target_len - acc) / slen
            ix = p0[0] + (p1[0] - p0[0]) * rem
            iy = p0[1] + (p1[1] - p0[1]) * rem
            draw_pts.append((ix * 2.0, iy * 2.0))
            break

    if len(draw_pts) >= 2:
        stroke_px = max(1, int(round(float(aha_reveal.get("stroke_px", 3)) * (w / 1080.0))))
        stroke_color = _parse_hex_rgba(str(aha_reveal.get("stroke_color", "#FFFFFF")), 242)
        ss_canvas = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        ss_draw = ImageDraw.Draw(ss_canvas)
        # Subtle dark halo behind vector line for guaranteed legibility on bright zones
        ss_draw.line(draw_pts, fill=(10, 10, 14, 140), width=stroke_px * 2 + 4, joint="curve")
        ss_draw.line(draw_pts, fill=stroke_color, width=stroke_px * 2, joint="curve")
        overlay = ss_canvas.resize((w, h), Image.Resampling.LANCZOS)
        rgba = out.convert("RGBA")
        rgba.alpha_composite(overlay)
        out = rgba.convert("RGB")
    return out


def _render_pulse_ring(
    frame_rgb: Image.Image,
    aha_reveal: dict[str, Any],
    crop_rect: list[float] | tuple[float, ...],
    local_time: float,
) -> Image.Image:
    """Render persistent spotlight ring + rhythmic expanding double rings around a clue."""
    delay_sec = float(aha_reveal.get("delay_sec", 0.50))
    draw_sec = max(0.30, float(aha_reveal.get("draw_sec", 0.90)))
    if local_time < delay_sec:
        return frame_rgb

    w, h = frame_rgb.size
    x0_r, y0_r, x1_r, y1_r = [float(v) for v in crop_rect]
    rw = max(0.10, x1_r - x0_r)
    cx_norm, cy_norm = map_source_point_to_frame(
        (float(aha_reveal.get("x", 0.5)), float(aha_reveal.get("y", 0.5))),
        crop_rect,
        clamp_safe=True,
    )
    # Map normalized source radius accurately onto the current cropped frame
    r_src = float(aha_reveal.get("r", 0.055))
    base_r = max(36.0, (r_src / rw) * w)
    stroke_px = max(2, int(round(float(aha_reveal.get("stroke_px", 5)) * (w / 1080.0))))
    color_hex = str(aha_reveal.get("stroke_color", "#FF3B30"))

    elapsed = local_time - delay_sec
    fade_in = _smoothstep(min(1.0, elapsed / 0.25))

    out = frame_rgb
    inner_contrast = float(aha_reveal.get("inner_contrast", 1.25))
    dim_alpha = float(aha_reveal.get("dim_alpha", 0.45))
    if abs(inner_contrast - 1.0) > 0.01 or dim_alpha > 0.005:
        eff_c = 1.0 + (inner_contrast - 1.0) * fade_in
        eff_dim = min(0.85, dim_alpha * fade_in)
        spot_mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(spot_mask).ellipse(
            (round(cx_norm * w - base_r * 1.15), round(cy_norm * h - base_r * 1.15),
             round(cx_norm * w + base_r * 1.15), round(cy_norm * h + base_r * 1.15)),
            fill=255,
        )
        spot_mask = spot_mask.filter(ImageFilter.GaussianBlur(radius=max(10, round(base_r * 0.28))))
        inner_img = ImageEnhance.Contrast(out).enhance(eff_c) if abs(eff_c - 1.0) > 0.01 else out
        outer_img = Image.blend(out, Image.new("RGB", (w, h), (6, 6, 10)), eff_dim) if eff_dim > 0.005 else out
        out = Image.composite(inner_img, outer_img, spot_mask)

    ss_canvas = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    ss_draw = ImageDraw.Draw(ss_canvas)

    # 1. Persistent crisp core ring + soft outer glow throughout the remainder of the cut
    core_alpha = int(round(235 * fade_in))
    glow_alpha = int(round(95 * fade_in))
    for r_mul, w_mul, alp in ((1.0, 2.2, glow_alpha), (1.0, 1.0, core_alpha)):
        rr = base_r * r_mul
        col = _parse_hex_rgba(color_hex, alp)
        ss_draw.ellipse(
            ((cx_norm * w - rr) * 2.0, (cy_norm * h - rr) * 2.0,
             (cx_norm * w + rr) * 2.0, (cy_norm * h + rr) * 2.0),
            outline=col,
            width=max(2, int(round(stroke_px * 2 * w_mul))),
        )

    # 2. Rhythmic expanding outer double pulse ring (loops smoothly so it's always alive)
    cycle = max(0.80, draw_sec)
    for pulse_idx in range(2):
        phase = ((elapsed + pulse_idx * (cycle * 0.45)) % cycle) / cycle
        r_curr = base_r * (1.0 + 0.42 * _smoothstep(phase))
        alpha = int(round(215 * (1.0 - phase) * fade_in))
        if alpha > 10:
            col = _parse_hex_rgba(color_hex, alpha)
            ss_draw.ellipse(
                ((cx_norm * w - r_curr) * 2.0, (cy_norm * h - r_curr) * 2.0,
                 (cx_norm * w + r_curr) * 2.0, (cy_norm * h + r_curr) * 2.0),
                outline=col,
                width=max(2, int(round(stroke_px * 1.5))),
            )

    overlay = ss_canvas.resize((w, h), Image.Resampling.LANCZOS)
    rgba = out.convert("RGBA")
    rgba.alpha_composite(overlay)
    return rgba.convert("RGB")


def _render_macro_proof(
    frame_rgb: Image.Image,
    aha_reveal: dict[str, Any],
) -> Image.Image:
    """V6.2 pure macro_proof: zero rings, polygons, or dark masks — 100% pure artwork detail.

    Allows only optional subtle sharpness (clamped <= 1.04) or very mild optical vignette (dim <= 0.14).
    """
    out = frame_rgb
    raw_sharp = aha_reveal.get("sharpness")
    if raw_sharp is not None:
        sharp_val = max(1.0, min(1.04, float(raw_sharp)))
        if sharp_val > 1.001:
            out = ImageEnhance.Sharpness(out).enhance(sharp_val)
    raw_vig = aha_reveal.get("subtle_vignette")
    if raw_vig:
        vig_dim = max(0.0, min(0.14, float(raw_vig) if isinstance(raw_vig, (int, float)) and not isinstance(raw_vig, bool) else 0.10))
        if vig_dim > 0.005:
            mask = build_spotlight_mask(out.size, [0.06, 0.06, 0.94, 0.94], vig_dim)
            out = Image.composite(Image.new("RGB", out.size, (8, 8, 12)), out, mask)
    return out


def _get_soft_spotlight_mask(
    size: tuple[int, int],
    cx_px: int,
    cy_px: int,
    r_px: int,
    blur_radius: int,
) -> Image.Image:
    """Build and cache a borderless Gaussian-feathered radial light mask once per scene."""
    key = (size, cx_px, cy_px, r_px, blur_radius)
    cached = _SOFT_SPOTLIGHT_MASK_CACHE.get(key)
    if cached is not None:
        return cached
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).ellipse(
        (cx_px - r_px, cy_px - r_px, cx_px + r_px, cy_px + r_px),
        fill=255,
    )
    blurred = mask.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    mx = blurred.getextrema()[1]
    if 0 < mx < 255:
        scale_m = 255.0 / float(mx)
        blurred = blurred.point(lambda v: min(255, int(round(v * scale_m))))
    _SOFT_SPOTLIGHT_MASK_CACHE[key] = blurred
    return blurred


def _render_soft_spotlight(
    frame_rgb: Image.Image,
    aha_reveal: dict[str, Any],
    crop_rect: list[float] | tuple[float, ...],
    local_time: float,
) -> Image.Image:
    """V6.2.1 borderless museum pin-light spotlight: zero strokes/rings, feathered radial glow."""
    delay_sec = float(aha_reveal.get("delay_sec", 0.45))
    if local_time < delay_sec:
        return frame_rgb

    fade_in_sec = max(0.05, float(aha_reveal.get("fade_in_sec", 0.55)))
    feather_ratio = max(0.10, float(aha_reveal.get("feather_ratio", 0.65)))
    dim_alpha = max(0.0, min(0.72, float(aha_reveal.get("dim_alpha", 0.42))))
    inner_brightness = max(1.0, min(1.35, float(aha_reveal.get("inner_brightness", 1.08))))
    inner_contrast = max(1.0, min(1.25, float(aha_reveal.get("inner_contrast", 1.10))))

    t_norm = max(0.0, min(1.0, (local_time - delay_sec) / fade_in_sec))
    p = 1.0 - (1.0 - t_norm) ** 3  # cubic ease-out

    w, h = frame_rgb.size
    x0_r, y0_r, x1_r, y1_r = [float(v) for v in crop_rect]
    rw = max(0.10, x1_r - x0_r)
    cx_norm, cy_norm = map_source_point_to_frame(
        (float(aha_reveal.get("x", 0.5)), float(aha_reveal.get("y", 0.5))),
        crop_rect,
        clamp_safe=True,
    )
    r_src = float(aha_reveal.get("r", 0.08))
    base_r = max(24.0, (r_src / rw) * w)
    cx_px = int(round(cx_norm * w))
    cy_px = int(round(cy_norm * h))
    r_px = int(round(base_r))
    blur_radius = max(18, int(round(base_r * feather_ratio)))

    soft_mask = _get_soft_spotlight_mask((w, h), cx_px, cy_px, r_px, blur_radius)

    eff_dim = dim_alpha * p
    outer_img = (
        Image.blend(frame_rgb, Image.new("RGB", (w, h), (6, 6, 10)), eff_dim)
        if eff_dim > 0.002 else frame_rgb
    )
    eff_b = 1.0 + (inner_brightness - 1.0) * p
    eff_c = 1.0 + (inner_contrast - 1.0) * p
    inner_img = frame_rgb
    if eff_b > 1.001:
        inner_img = ImageEnhance.Brightness(inner_img).enhance(eff_b)
    if eff_c > 1.001:
        inner_img = ImageEnhance.Contrast(inner_img).enhance(eff_c)
    return Image.composite(inner_img, outer_img, soft_mask)


def apply_aha_vector_reveal(
    frame_rgb: Image.Image,
    segment: dict[str, Any],
    crop_rect: list[float] | tuple[float, ...],
    local_frame: int,
    fps: float,
) -> Image.Image:
    """Apply V6.0/V6.2/V6.2.1 pure-Pillow Aha! reveal (macro_proof, soft_spotlight, outline_trace, pulse_ring)."""
    aha = segment.get("aha_reveal")
    if not isinstance(aha, dict):
        return frame_rgb
    mode = str(aha.get("mode", "outline_trace"))
    if mode == "macro_proof":
        return _render_macro_proof(frame_rgb, aha)
    local_time = float(local_frame) / max(1.0, float(fps))
    if mode == "soft_spotlight":
        return _render_soft_spotlight(frame_rgb, aha, crop_rect, local_time)
    if mode == "pulse_ring":
        return _render_pulse_ring(frame_rgb, aha, crop_rect, local_time)
    return _render_outline_trace(frame_rgb, aha, crop_rect, local_time)


def apply_visual_fx(
    frame_rgb: Image.Image,
    segment: dict[str, Any],
    local_frame: int,
    fps: float,
    theme_preset: str | None = None,
    crop_rect: list[float] | tuple[float, ...] | None = None,
) -> Image.Image:
    """Apply theme_preset grain/tint, spotlight/vignette focus, and V6.0 aha_vector_reveal."""
    out = frame_rgb
    if theme_preset in _THEME_PRESET_TINTS:
        tint_rgb, tint_alpha = _THEME_PRESET_TINTS[theme_preset]
        if tint_alpha > 0.0:
            out = Image.blend(out, Image.new("RGB", out.size, tint_rgb), tint_alpha)
        rgba = out.convert("RGBA")
        rgba.alpha_composite(_get_grain_overlay(out.size, 10))
        out = rgba.convert("RGB")
    focus = segment.get("focus")
    if isinstance(focus, dict):
        mode = focus.get("mode")
        if mode == "spotlight" and isinstance(focus.get("box"), (list, tuple)) and len(focus["box"]) == 4:
            dim = float(focus.get("dim", 0.55))
            fade_sec = float(focus.get("fade_in_sec", 0.35))
            fade_frames = max(1, round(fade_sec * fps))
            factor = 1.0 if local_frame >= fade_frames else _smoothstep((local_frame + 1) / float(fade_frames + 1))
            mask = build_spotlight_mask(out.size, focus["box"], dim)
            if factor < 0.999:
                mask = mask.point(lambda a: int(round(a * factor)))
            out = Image.composite(Image.new("RGB", out.size, (8, 8, 12)), out, mask)
        elif mode == "vignette":
            dim = float(focus.get("dim", 0.22))
            mask = build_spotlight_mask(out.size, [0.06, 0.06, 0.94, 0.94], dim)
            out = Image.composite(Image.new("RGB", out.size, (8, 8, 12)), out, mask)
    if crop_rect is not None and isinstance(segment.get("aha_reveal"), dict):
        out = apply_aha_vector_reveal(out, segment, crop_rect, local_frame, fps)
    return out
