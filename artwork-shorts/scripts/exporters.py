#!/usr/bin/env python3
"""V6.0 YouTube & Instagram sidecar exporters.

Preserves V5.2 `sanitize_youtube_text`, 7-stage literary pinned comments,
YouTube descriptions, hooking titles, and adds V6.0 `hybrid_literary_cta`
pinned comment mode appending an intellectual viewing question CTA.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

_YT_FORBIDDEN_BRACKETS_RE = re.compile(r"[<>＜＞«»《》]")
_SEMANTIC_TAG_STRIP_RE = re.compile(r"\[/?(?:red|blue|gold)\]")
_RIGHTS_PAREN_RE = re.compile(
    r"\s*\((?:Public[\s\-]?Domain|Explicit[\s\-]?License|Fair[\s\-]?Use[^)]*|CC0|CC-BY-4\.0)\)",
    re.I,
)

_DESCRIPTION_LABELS: dict[str, tuple[str, str]] = {
    "ko": ("작품", "음악"),
    "ja": ("作品", "音楽"),
    "en": ("Artwork", "Music"),
}


def sanitize_youtube_text(text: str) -> str:
    """Remove YouTube-forbidden angle brackets (<, >, double angle brackets) from text."""
    if not text:
        return ""
    cleaned_lines: list[str] = []
    for line in str(text).splitlines():
        no_brackets = _YT_FORBIDDEN_BRACKETS_RE.sub("", line)
        collapsed = re.sub(r"[ \t]{2,}", " ", no_brackets).strip()
        cleaned_lines.append(collapsed)
    result = "\n".join(cleaned_lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def extract_pinned_comment(active_project: dict[str, Any], lang: str = "ko") -> str:
    """Extract 7-stage literary pinned comment, appending hybrid CTA question when configured."""
    pub = active_project.get("publish", {}) if isinstance(active_project.get("publish"), dict) else {}
    base = sanitize_youtube_text(str(pub.get("pinned_comment", "")).strip())
    mode = str(pub.get("pinned_comment_mode", "")).strip()
    if mode == "hybrid_literary_cta" and base:
        cta = str(
            pub.get(f"pinned_comment_cta_{lang}")
            or pub.get("pinned_comment_cta")
            or ""
        ).strip()
        cta_clean = sanitize_youtube_text(cta)
        if cta_clean and cta_clean not in base:
            return f"{base}\n\n{cta_clean}"
    return base


def extract_youtube_description(active_project: dict[str, Any], lang: str = "ko") -> str:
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
        ending_v6 = active_project.get("ending") if isinstance(active_project.get("ending"), dict) else {}
        plaque_lines = ending_v6.get(f"plaque_lines_{lang}") or ending_v6.get("plaque_lines_ko") or []
        p_line0 = str(plaque_lines[0]).strip() if isinstance(plaque_lines, list) and len(plaque_lines) >= 1 else ""
        p_line1 = str(plaque_lines[1]).strip() if isinstance(plaque_lines, list) and len(plaque_lines) >= 2 else ""
        p_line2 = str(plaque_lines[2]).strip() if isinstance(plaque_lines, list) and len(plaque_lines) >= 3 else ""

        art_title = str(art.get("title", "")).strip()
        art_date = str(art.get("date_display", "")).strip()
        default_title_year = f"{art_title} ({art_date})" if (art_title and art_date) else art_title
        raw_title_year = str(plaque.get("title_year") or p_line0 or default_title_year).strip()
        raw_creator = str(plaque.get("creator") or p_line1 or art.get("artist", "")).strip()
        raw_collection = str(
            plaque.get("collection_or_publisher")
            or p_line2
            or art.get("collection_or_publisher")
            or art.get("collection")
            or ""
        ).strip()

        title_year = _RIGHTS_PAREN_RE.sub("", raw_title_year).strip()
        creator = _RIGHTS_PAREN_RE.sub("", raw_creator).strip()
        collection = _RIGHTS_PAREN_RE.sub("", raw_collection).strip()

        art_basis = str((art.get("rights") or {}).get("basis", "")).strip()
        if not art_basis and str(active_project.get("rights_tier", "")).strip().lower() == "public_domain":
            art_basis = "Public Domain"
        display_basis = "Public Domain" if art_basis.replace("-", " ").lower() == "public domain" else art_basis

        art_items = [x for x in (creator, title_year, collection) if x]
        if art_items:
            joined = ", ".join(art_items)
            norm_joined = joined.replace("-", " ").lower()
            norm_basis = display_basis.replace("-", " ").lower()
            has_rights_tag = ("fair use" in norm_joined) or ("public domain" in norm_joined) or (bool(norm_basis) and norm_basis in norm_joined)
            suffix = f" ({display_basis})" if (display_basis and not has_rights_tag) else ""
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


def extract_hook_candidates(active_project: dict[str, Any], lang: str = "ko") -> str:
    """Format top HookForge title + Cut 1 thumbnail copy candidates for A/B testing."""
    pub = active_project.get("publish", {}) if isinstance(active_project.get("publish"), dict) else {}
    cands = pub.get("hook_candidates")
    cuts = active_project.get("cuts") or ((active_project.get("story") or {}).get("cuts") or [])
    cut1_txt = ""
    if isinstance(cuts, list) and cuts and isinstance(cuts[0], dict):
        cut1_txt = str(cuts[0].get(f"subtitle_{lang}") or cuts[0].get("caption") or "").strip()
    adopted_title = str(pub.get("hook_title") or pub.get("title") or "").strip()
    lines = ["=== HookForge Top 3 바이럴 후킹 후보 (A/B 테스트용) ===", ""]
    if isinstance(cands, list) and cands:
        for idx, item in enumerate(cands[:3], 1):
            if not isinstance(item, dict):
                continue
            tag = " [최종 채택 1등안]" if idx == 1 else f" [대안 {idx}등안]"
            htype = str(item.get("type", "바이럴 훅")).strip()
            htitle = sanitize_youtube_text(str(item.get("title", "")).strip())
            hcut1 = sanitize_youtube_text(str(item.get("cut1", "")).strip()).replace("\n", " / ")
            note = sanitize_youtube_text(str(item.get("score_note", "")).strip())
            lines.append(f"{idx}. {htype}{tag}")
            lines.append(f"   - 제목: {htitle}")
            lines.append(f"   - Cut 1 썸네일 카피: {hcut1}")
            if note:
                lines.append(f"   - 채점 근거: {note}")
            lines.append("")
    elif adopted_title or cut1_txt:
        lines.append("1. [최종 채택 1등안]")
        lines.append(f"   - 제목: {sanitize_youtube_text(adopted_title)}")
        lines.append(f"   - Cut 1 썸네일 카피: {sanitize_youtube_text(cut1_txt).replace(chr(10), ' / ')}")
        lines.append("")
    return sanitize_youtube_text("\n".join(lines).strip())


def export_sidecar_texts(res: dict[str, Any], main_out: Path, export_hub: Path, proj_name: str, lg: str) -> None:
    """Copy per-language pinned_comment, description, title, and hook_candidates text files to output/ and hub."""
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
