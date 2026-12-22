#!/usr/bin/env python3
"""Parameterized Xiaohongshu card rendering engine (1080x1440, dynamic page count).

Generates compliant 1080x1440 PNG cards via Playwright Chrome tall-viewport clip capture
and writes real DOM-measured metrics to xiaohongshu-card-check.json.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import xhs_plan

from ocr_check import find_redirect_terms

DEFAULT_NODE_PATH = (
    PROJECT_ROOT / ".agents" / "skills" / "guizang-social-card-skill" / "node_modules"
)

THEMES: dict[str, dict[str, str]] = {
    "shiwai-teal": {
        "label": "食外深松青绿 × 珊瑚粉（品牌主推）",
        "bg": "#f4f3ee",
        "bg_glow_1": "rgba(6, 132, 114, 0.08)",
        "bg_glow_2": "rgba(239, 95, 109, 0.07)",
        "surface": "#ffffff",
        "surface_alt": "#edf8f6",
        "border": "#cbe7e2",
        "accent": "#068472",
        "accent_text": "#ffffff",
        "accent_soft": "rgba(6, 132, 114, 0.10)",
        "accent_2": "#ef5f6d",
        "text": "#0f172a",
        "muted": "#475569",
        "danger": "#ef5f6d",
        "danger_dark": "#d64253",
        "danger_soft": "#fff5f6",
        "ok": "#068472",
        "ok_soft": "#edf8f6",
        "grid_line": "rgba(6, 132, 114, 0.035)",
    },
    "slate-paper": {
        "label": "晴空松青纸",
        "bg": "#f7f9fb",
        "bg_glow_1": "rgba(15, 118, 110, 0.07)",
        "bg_glow_2": "rgba(30, 58, 95, 0.07)",
        "surface": "#ffffff",
        "surface_alt": "#eef5f4",
        "border": "#d5e2e6",
        "accent": "#0f766e",
        "accent_text": "#ffffff",
        "accent_soft": "rgba(15, 118, 110, 0.10)",
        "accent_2": "#1e3a5f",
        "text": "#0f172a",
        "muted": "#475569",
        "danger": "#dc2626",
        "danger_soft": "rgba(220, 38, 38, 0.09)",
        "ok": "#15803d",
        "ok_soft": "rgba(21, 128, 61, 0.10)",
        "grid_line": "rgba(15, 23, 42, 0.035)",
    },
    "midnight-bio": {
        "label": "深空微光",
        "bg": "#0d131a",
        "bg_glow_1": "rgba(56, 189, 248, 0.16)",
        "bg_glow_2": "rgba(99, 102, 241, 0.12)",
        "surface": "#141e29",
        "surface_alt": "#1a2736",
        "border": "#27394d",
        "accent": "#38bdf8",
        "accent_text": "#082032",
        "accent_soft": "rgba(56, 189, 248, 0.14)",
        "accent_2": "#fbbf24",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "danger": "#f87171",
        "danger_soft": "rgba(248, 113, 113, 0.14)",
        "ok": "#34d399",
        "ok_soft": "rgba(52, 211, 153, 0.14)",
        "grid_line": "rgba(148, 163, 184, 0.06)",
    },
    "forest-ink": {
        "label": "翡翠纸质",
        "bg": "#f4f6f0",
        "bg_glow_1": "rgba(27, 73, 49, 0.08)",
        "bg_glow_2": "rgba(200, 138, 53, 0.10)",
        "surface": "#ffffff",
        "surface_alt": "#eaf0e5",
        "border": "#d2ddd0",
        "accent": "#1b4931",
        "accent_text": "#ffffff",
        "accent_soft": "rgba(27, 73, 49, 0.10)",
        "accent_2": "#c88a35",
        "text": "#16211b",
        "muted": "#4b5a52",
        "danger": "#b91c1c",
        "danger_soft": "rgba(185, 28, 28, 0.09)",
        "ok": "#15803d",
        "ok_soft": "rgba(21, 128, 61, 0.10)",
        "grid_line": "rgba(27, 73, 49, 0.045)",
    },
    "graphite-kinetic": {
        "label": "石墨能量",
        "bg": "#161819",
        "bg_glow_1": "rgba(249, 115, 22, 0.15)",
        "bg_glow_2": "rgba(132, 204, 22, 0.10)",
        "surface": "#202325",
        "surface_alt": "#282c2f",
        "border": "#363b3f",
        "accent": "#f97316",
        "accent_text": "#161819",
        "accent_soft": "rgba(249, 115, 22, 0.15)",
        "accent_2": "#84cc16",
        "text": "#ffffff",
        "muted": "#a1a1aa",
        "danger": "#f87171",
        "danger_soft": "rgba(248, 113, 113, 0.14)",
        "ok": "#84cc16",
        "ok_soft": "rgba(132, 204, 22, 0.14)",
        "grid_line": "rgba(255, 255, 255, 0.04)",
    },
    "warm-academic": {
        "label": "暖杏学术",
        "bg": "#faf7f2",
        "bg_glow_1": "rgba(153, 27, 27, 0.07)",
        "bg_glow_2": "rgba(30, 58, 95, 0.08)",
        "surface": "#ffffff",
        "surface_alt": "#f2ebe0",
        "border": "#dfd5c5",
        "accent": "#991b1b",
        "accent_text": "#ffffff",
        "accent_soft": "rgba(153, 27, 27, 0.09)",
        "accent_2": "#1e3a5f",
        "text": "#1c1917",
        "muted": "#57534e",
        "danger": "#b91c1c",
        "danger_soft": "rgba(185, 28, 28, 0.09)",
        "ok": "#166534",
        "ok_soft": "rgba(22, 101, 52, 0.10)",
        "grid_line": "rgba(28, 25, 23, 0.04)",
    },
}

SUPPORTED_LAYOUTS = (
    "cover",
    "cover-poster",
    "cover-sticker",
    "cover-split",
    "cover-anatomy",
    "contrast",
    "timeline",
    "matrix",
    "checklist",
    "action",
    "recap",
    "data-dashboard",
    "photo-params",
)

EXAMPLE_SPEC: dict[str, Any] = {
    "theme": "shiwai-teal",
    "brand": "食外",
    "pages": [
        {"layout": "cover-sticker", "surface": "light", "image": "配图1.png",
         "title": "工位护颈", "subtitle": "坐着练，先看顺序"},
        {"layout": "action", "title": "练习前", "image": "配图1.png",
         "detail": "这里说明适用范围和注意事项。"},
        {"layout": "action", "title": "活动肩颈", "image": "配图2.png",
         "detail": "按字幕写热身方法和次数。"},
        {"layout": "action", "title": "侧颈拉伸", "image": "配图3.png",
         "detail": "按字幕写方向、换边和时间。"},
        {"layout": "action", "title": "收下巴", "image": "配图4.png",
         "detail": "按字幕写动作和易错点。"},
        {"layout": "recap", "title": "顺序速查", "items": [
            {"heading": "活动肩颈", "detail": "热身次数"},
            {"heading": "侧颈拉伸", "detail": "每侧时间"},
            {"heading": "收下巴", "detail": "动作要领"}],
         "note": "在这里保留原示范的注意事项。"},
    ],
}


def _collect_strings(obj: Any) -> list[str]:
    strings: list[str] = []
    if isinstance(obj, str):
        strings.append(obj)
    elif isinstance(obj, dict):
        for key, value in obj.items():
            if key in {
                "src",
                "image",
                "left_image",
                "right_image",
                "top_image",
                "bottom_image",
                "theme",
                "layout",
                "surface",
                "bg_color",
                "left_bg",
                "right_bg",
                "sticker_side",
                "color",
                "accent",
                "object_position",
                "left_position",
                "right_position",
                "fill_pct",
            }:
                continue
            strings.extend(_collect_strings(value))
    elif isinstance(obj, list):
        for item in obj:
            strings.extend(_collect_strings(item))
    return strings


def _resolve_image_uri(src: str, search_dirs: list[Path], *, allow_missing: bool = False) -> str:
    if src.startswith(("http://", "https://", "data:", "file://")):
        return src
    raw = Path(src)
    if raw.is_absolute():
        if raw.is_file():
            return raw.resolve().as_uri()
        if allow_missing:
            return raw.as_uri()
        raise FileNotFoundError(f"找不到卡片引用的图片：{raw}")
    for base in search_dirs:
        candidate = (base / src).resolve()
        if candidate.is_file():
            return candidate.as_uri()
    if allow_missing:
        return src
    raise FileNotFoundError(
        f"找不到卡片引用的图片：{src}（已搜索：{', '.join(str(d) for d in search_dirs)}）"
    )


def validate_spec(
    spec: dict[str, Any],
    *,
    search_dirs: list[Path] | None = None,
    allow_missing_images: bool = False,
) -> list[str]:
    """Validate card spec structure, theme, P1 image rule, and zero-redirect compliance."""
    errors: list[str] = []
    if not isinstance(spec, dict):
        return ["spec 顶层必须是 JSON 对象"]

    theme = spec.get("theme", "shiwai-teal")
    if theme not in THEMES:
        errors.append(f"不支持的主题色系：{theme}（可选：{', '.join(THEMES)}）")

    pages = spec.get("pages")
    if not isinstance(pages, list) or not pages:
        errors.append("spec.pages 必须为非空数组")
        return errors

    # Check zero-redirect terms across every copy string
    redirect_hits = find_redirect_terms(_collect_strings(spec))
    if redirect_hits:
        errors.append(
            "卡片文案命中红线引流/主页词（严禁引导主页或跨平台）：" + "、".join(redirect_hits)
        )

    dirs = search_dirs or []
    for idx, page in enumerate(pages, start=1):
        if not isinstance(page, dict):
            errors.append(f"第 {idx} 页配置必须是对象")
            continue
        layout = page.get("layout")
        if layout not in SUPPORTED_LAYOUTS:
            errors.append(f"第 {idx} 页不支持的版式：{layout}（可选：{', '.join(SUPPORTED_LAYOUTS)}）")
        if not str(page.get("title", "")).strip():
            errors.append(f"第 {idx} 页缺少 title")

        # P1 mandatory image rule
        raw_images = _extract_page_images(page)
        if layout == "action" and (len(raw_images) != 1 or not str(page.get("detail", "")).strip()):
            errors.append(f"第 {idx} 页 action 需要一张示范图和 detail")
        if layout == "recap":
            rows = page.get("items")
            if not isinstance(rows, list) or not 2 <= len(rows) <= xhs_plan.MAX_PAGES - 2 or any(
                not isinstance(row, dict) or not row.get("heading") or not row.get("detail") for row in rows
            ):
                errors.append(f"第 {idx} 页 recap 需要 2–7 行 heading 和 detail")
        if layout == "checklist" and len(page.get("items", [])) > 4:
            errors.append(f"第 {idx} 页清单超过 4 项，请用 recap 或拆页")
        if idx == 1 and not raw_images:
            errors.append("第 1 页（首图）必须包含至少 1 张真实配图（image 或 images），严禁纯文字封面")
        for img_entry in raw_images:
            src = img_entry.get("src", "").strip()
            if not src:
                errors.append(f"第 {idx} 页存在空图片路径")
                continue
            try:
                _resolve_image_uri(src, dirs, allow_missing=allow_missing_images)
            except FileNotFoundError as exc:
                errors.append(str(exc))

    return errors


def _extract_page_images(page: dict[str, Any]) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    if isinstance(page.get("image"), str) and page["image"].strip():
        result.append({"src": page["image"].strip(), "caption": str(page.get("image_caption", "")).strip()})
    elif isinstance(page.get("image"), dict) and page["image"].get("src"):
        result.append(
            {
                "src": str(page["image"]["src"]).strip(),
                "caption": str(page["image"].get("caption", "")).strip(),
            }
        )
    if isinstance(page.get("images"), list):
        for entry in page["images"]:
            if isinstance(entry, str) and entry.strip():
                result.append({"src": entry.strip(), "caption": ""})
            elif isinstance(entry, dict) and entry.get("src"):
                result.append(
                    {
                        "src": str(entry["src"]).strip(),
                        "caption": str(entry.get("caption", "")).strip(),
                    }
                )
    for k in ("top_image", "bottom_image", "left_image", "right_image"):
        val = page.get(k)
        if isinstance(val, str) and val.strip():
            result.append({"src": val.strip(), "caption": ""})
    return result


def _esc(value: Any) -> str:
    return html.escape(str(value or "").strip())


def _render_cover_body(page: dict[str, Any], search_dirs: list[Path], allow_missing: bool) -> str:
    images = _extract_page_images(page)
    subtitle = _esc(page.get("subtitle", ""))
    badges = [str(b).strip() for b in page.get("badges", []) if str(b).strip()]

    img_cards: list[str] = []
    count = len(images)
    grid_class = "cover-media-1" if count == 1 else ("cover-media-2" if count == 2 else "cover-media-3")
    for img in images[:3]:
        uri = _resolve_image_uri(img["src"], search_dirs, allow_missing=allow_missing)
        cap = _esc(img.get("caption", ""))
        cap_html = f'<div class="media-caption">{cap}</div>' if cap else ""
        img_cards.append(
            f'<figure class="media-frame"><img src="{_esc(uri)}" alt="{cap or "配图"}" />{cap_html}</figure>'
        )

    badges_html = ""
    if badges:
        pills = "".join(f'<span class="badge-pill">{_esc(b)}</span>' for b in badges[:4])
        badges_html = f'<div class="badge-row">{pills}</div>'

    sub_html = f'<p class="cover-subtitle">{subtitle}</p>' if subtitle else ""
    return (
        f'<div class="cover-top">{sub_html}{badges_html}</div>'
        f'<div class="cover-media {grid_class}">{"".join(img_cards)}</div>'
    )


def _render_contrast_body(page: dict[str, Any], search_dirs: list[Path], allow_missing: bool) -> str:
    lead = _esc(page.get("lead", ""))
    lead_html = f'<p class="section-lead">{lead}</p>' if lead else ""
    images = _extract_page_images(page)
    img_html = ""
    if images:
        uri = _resolve_image_uri(images[0]["src"], search_dirs, allow_missing=allow_missing)
        img_html = f'<div class="banner-media"><img src="{_esc(uri)}" alt="对照图示" /></div>'

    rows: list[str] = []
    for pair in page.get("pairs", [])[:3]:
        myth_label = _esc(pair.get("myth_label", "常见误区"))
        truth_label = _esc(pair.get("truth_label", "科学真相"))
        myth = _esc(pair.get("myth", ""))
        truth = _esc(pair.get("truth", ""))
        rows.append(
            '<div class="contrast-pair">'
            f'  <div class="contrast-box myth-box"><div class="box-tag danger-tag">✕ {myth_label}</div><p class="box-text">{myth}</p></div>'
            f'  <div class="contrast-box truth-box"><div class="box-tag ok-tag">✓ {truth_label}</div><p class="box-text">{truth}</p></div>'
            "</div>"
        )
    callout = _esc(page.get("callout", ""))
    callout_html = f'<div class="callout-bar">{callout}</div>' if callout else ""
    return f'{lead_html}{img_html}<div class="contrast-stack">{"".join(rows)}</div>{callout_html}'


def _render_timeline_body(page: dict[str, Any]) -> str:
    lead = _esc(page.get("lead", ""))
    lead_html = f'<p class="section-lead">{lead}</p>' if lead else ""
    rows: list[str] = []
    for item in page.get("steps", [])[:4]:
        time_lbl = _esc(item.get("time", ""))
        heading = _esc(item.get("heading", ""))
        detail = _esc(item.get("detail", ""))
        rows.append(
            '<div class="timeline-row">'
            f'  <div class="timeline-time">{time_lbl}</div>'
            '  <div class="timeline-card">'
            f'    <h3 class="item-heading">{heading}</h3>'
            f'    <p class="item-detail">{detail}</p>'
            "  </div>"
            "</div>"
        )
    callout = _esc(page.get("callout", ""))
    callout_html = f'<div class="callout-bar">{callout}</div>' if callout else ""
    return f'{lead_html}<div class="timeline-list">{"".join(rows)}</div>{callout_html}'


def _render_matrix_body(page: dict[str, Any], search_dirs: list[Path], allow_missing: bool) -> str:
    lead = _esc(page.get("lead", ""))
    lead_html = f'<p class="section-lead">{lead}</p>' if lead else ""
    images = _extract_page_images(page)
    img_html = ""
    if images:
        uri = _resolve_image_uri(images[0]["src"], search_dirs, allow_missing=allow_missing)
        img_html = f'<div class="banner-media"><img src="{_esc(uri)}" alt="机理图解" /></div>'

    cards = page.get("cards", [])[:4]
    cols_cls = "matrix-grid-2" if len(cards) in (2, 4) else "matrix-grid-1"
    blocks: list[str] = []
    for card in cards:
        tag = _esc(card.get("tag", ""))
        heading = _esc(card.get("heading", ""))
        body = _esc(card.get("body", ""))
        tone = str(card.get("tone", "accent"))
        tone_cls = f"tone-{tone}" if tone in {"accent", "ok", "danger", "neutral"} else "tone-accent"
        tag_html = f'<div class="matrix-tag {tone_cls}">{tag}</div>' if tag else ""
        blocks.append(
            '<div class="matrix-card">'
            f"  {tag_html}"
            f'  <h3 class="item-heading">{heading}</h3>'
            f'  <p class="item-detail">{body}</p>'
            "</div>"
        )
    callout = _esc(page.get("callout", ""))
    callout_html = f'<div class="callout-bar">{callout}</div>' if callout else ""
    return f'{lead_html}{img_html}<div class="matrix-grid {cols_cls}">{"".join(blocks)}</div>{callout_html}'


def _render_checklist_body(page: dict[str, Any]) -> str:
    lead = _esc(page.get("lead", ""))
    lead_html = f'<p class="section-lead">{lead}</p>' if lead else ""
    rows: list[str] = []
    for idx, item in enumerate(page.get("items", [])[:4], start=1):
        step = _esc(item.get("step", f"{idx:02d}"))
        heading = _esc(item.get("heading", ""))
        detail = _esc(item.get("detail", ""))
        rows.append(
            '<div class="check-card">'
            f'  <div class="check-num">{step}</div>'
            '  <div class="check-copy">'
            f'    <h3 class="item-heading">{heading}</h3>'
            f'    <p class="item-detail">{detail}</p>'
            "  </div>"
            "</div>"
        )
    prompt = _esc(page.get("closing_prompt", ""))
    prompt_html = (
        f'<div class="prompt-card"><div class="prompt-label">互动自查</div><p class="prompt-text">{prompt}</p></div>'
        if prompt
        else ""
    )
    return f'{lead_html}<div class="checklist-group">{"".join(rows)}</div>{prompt_html}'


def _render_data_dashboard_body(page: dict[str, Any], t: dict[str, str]) -> str:
    """V2 Visual data dashboard with giant dual KPIs + proportional color bars + bottom proof card."""
    kpis = page.get("kpis", [])[:2]
    bars = page.get("bars", [])[:5]
    proof_title = _esc(page.get("proof_title", ""))
    proof_body = _esc(page.get("proof_body", ""))
    chart_title = _esc(page.get("chart_title", "核心实测变化对比"))

    kpi_html = "".join(
        '<div class="dd-kpi">'
        f'  <div class="dd-kpi-lbl">{_esc(k.get("label", ""))}</div>'
        f'  <div class="dd-kpi-val" style="color:{_esc(k.get("color", t["accent"]))};">{_esc(k.get("value", ""))}<span>{_esc(k.get("unit", ""))}</span></div>'
        f'  <div class="dd-kpi-note">{_esc(k.get("note", ""))}</div>'
        "</div>"
        for k in kpis
    )
    bar_html = "".join(
        '<div class="dd-bar-item">'
        f'  <div class="dd-bar-top"><span>{_esc(b.get("label", ""))}</span><span style="color:{_esc(b.get("color", t["accent"]))};">{_esc(b.get("value", ""))}</span></div>'
        f'  <div class="dd-bar-bg"><div class="dd-bar-in" style="width:{max(6, min(100, int(b.get("fill_pct", 50))))}%;background:{_esc(b.get("color", t["accent"]))};"></div></div>'
        "</div>"
        for b in bars
    )
    proof_html = (
        '<div class="dd-proof">'
        f'  <div class="dd-proof-t">{proof_title}</div>'
        f'  <div class="dd-proof-p">{proof_body}</div>'
        "</div>"
        if proof_title or proof_body
        else ""
    )
    return (
        f'<div class="dd-hero-pair">{kpi_html}</div>'
        '<div class="dd-chart-box">'
        f'  <div class="dd-chart-h">{chart_title}</div>'
        f'  {bar_html}'
        "</div>"
        f"{proof_html}"
    )


def _render_photo_params_body(page: dict[str, Any], search_dirs: list[Path], allow_missing: bool) -> str:
    """V2 Side-by-side action photo comparison (bottom badges avoiding faces!) + 2x2 parameter cards + warning."""
    left_uri = _resolve_image_uri(str(page.get("left_image", "")), search_dirs, allow_missing=allow_missing)
    right_uri = _resolve_image_uri(str(page.get("right_image", "")), search_dirs, allow_missing=allow_missing)
    left_pos = _esc(page.get("left_position", "center 20%"))
    right_pos = _esc(page.get("right_position", "center 20%"))
    is_light_art = str(page.get("surface", "")).lower() == "light"
    left_bg = _esc(page.get("left_bg", "#faf1ef"))
    right_bg = _esc(page.get("right_bg", "#f1f6f1"))
    l_style = f' style="background:{left_bg};"' if is_light_art else ""
    r_style = f' style="background:{right_bg};"' if is_light_art else ""
    img_cls = "pp-img-contain" if is_light_art else ""
    params = page.get("params", [])[:4]
    warn = _esc(page.get("warning", ""))

    params_html = "".join(
        '<div class="pp-param-card">'
        f'  <div class="pp-pm-k">{_esc(p.get("label", ""))}</div>'
        f'  <div class="pp-pm-v">{"<br>".join(_esc(ln) for ln in str(p.get("value", "")).splitlines() if ln.strip())}</div>'
        "</div>"
        for p in params
    )
    warn_html = f'<div class="pp-warn">{warn}</div>' if warn else ""
    return (
        '<div class="pp-photos">'
        '  <div class="pp-pbox pp-pbox-bad">'
        f'    <div class="pp-pimg {img_cls}"{l_style}>'
        f'      <img src="{_esc(left_uri)}" style="object-position:{left_pos};" alt="错误对照" />'
        f'      <div class="pp-pbadge pp-bad">✕ {_esc(page.get("left_badge", "常见误区"))}</div>'
        "    </div>"
        '    <div class="pp-pcap">'
        f'      <div class="pp-pcap-t pp-t-bad">{_esc(page.get("left_heading", ""))}</div>'
        f'      <div class="pp-pcap-d">{_esc(page.get("left_detail", ""))}</div>'
        "    </div>"
        "  </div>"
        '  <div class="pp-pbox pp-pbox-good">'
        f'    <div class="pp-pimg {img_cls}"{r_style}>'
        f'      <img src="{_esc(right_uri)}" style="object-position:{right_pos};" alt="正确对照" />'
        f'      <div class="pp-pbadge pp-good">✓ {_esc(page.get("right_badge", "稳妥做法"))}</div>'
        "    </div>"
        '    <div class="pp-pcap">'
        f'      <div class="pp-pcap-t pp-t-good">{_esc(page.get("right_heading", ""))}</div>'
        f'      <div class="pp-pcap-d">{_esc(page.get("right_detail", ""))}</div>'
        "    </div>"
        "  </div>"
        "</div>"
        f'<div class="pp-params">{params_html}</div>'
        f"{warn_html}"
    )


def build_html(
    spec: dict[str, Any],
    *,
    search_dirs: list[Path] | None = None,
    allow_missing_images: bool = False,
) -> str:
    """Compile a card deck JSON spec into a self-contained 1080x1440 HTML document."""
    theme_id = spec.get("theme", "shiwai-teal")
    t = THEMES[theme_id]
    brand = _esc(spec.get("brand", "食外 · 循证健康笔记"))
    pages = spec.get("pages", [])
    total = len(pages)
    dirs = search_dirs or []

    rendered_pages: list[str] = []
    for idx, page in enumerate(pages, start=1):
        layout = page["layout"]
        kicker = _esc(page.get("kicker", ""))
        title = _esc(page.get("title", ""))
        footer_left = _esc(page.get("footer_left", brand))
        footer_right = _esc(page.get("footer_right", f"{idx:02d} / {total:02d}"))

        if layout == "cover-sticker":
            images = _extract_page_images(page)
            uri = _resolve_image_uri(images[0]["src"], dirs, allow_missing=allow_missing_images)
            obj_pos = _esc(page.get("object_position", "56% 24%"))
            is_light = str(page.get("surface", "dark")).lower() == "light"
            bg_color = _esc(page.get("bg_color", "#f4f3ee"))
            subtitle = _esc(page.get("subtitle", ""))
            highlight = _esc(page.get("highlight", ""))
            sticker_top = _esc(page.get("sticker_top", ""))
            sticker_big = _esc(page.get("sticker_big", ""))
            stk_cls = "stk-badge stk-left" if str(page.get("sticker_side", "right")).lower() == "left" else "stk-badge"
            sticker_html = (
                f'<div class="{stk_cls}">'
                f'  <div class="stk-top">{sticker_top}</div>'
                f'  <div class="stk-big">{sticker_big}</div>'
                "</div>"
                if sticker_big
                else ""
            )
            hl_html = f'<br><span class="stk-mark">{highlight}</span>' if highlight else ""
            sub_html = f'<p class="stk-sub">{subtitle}</p>' if subtitle else ""
            if is_light:
                rendered_pages.append(
                    f'<section class="card-page layout-cover-sticker stk-light" data-index="{idx:02d}" style="background:{bg_color};">'
                    '  <div class="bg-layer" aria-hidden="true"></div>'
                    f'  {sticker_html}'
                    '  <div class="card-inner stk-light-inner">'
                    '    <div class="content-fill stk-light-fill">'
                    '      <div class="stk-light-stage">'
                    f'        <img src="{_esc(uri)}" alt="封面主图" />'
                    '      </div>'
                    '      <div class="stk-bottom-block">'
                    f'        <h1 class="stk-title">{title}{hl_html}</h1>'
                    f'        {sub_html}'
                    '      </div>'
                    '    </div>'
                    '    <footer class="card-footer stk-light-footer">'
                    f'      <span class="footer-left">{footer_left}</span>'
                    f'      <span class="footer-right">{footer_right}</span>'
                    '    </footer>'
                    '  </div>'
                    "</section>"
                )
                continue
            rendered_pages.append(
                f'<section class="card-page layout-cover-sticker" data-index="{idx:02d}">'
                '  <div class="bg-layer poster-bg-layer" aria-hidden="true">'
                f'    <img class="poster-full-img" src="{_esc(uri)}" style="object-position:{obj_pos};" alt="封面主图" />'
                '    <div class="stk-scrim"></div>'
                '  </div>'
                f'  {sticker_html}'
                '  <div class="card-inner poster-inner">'
                '    <div class="content-fill poster-fill">'
                '      <div></div>'
                '      <div class="stk-bottom-block">'
                f'        <h1 class="stk-title">{title}{hl_html}</h1>'
                f'        {sub_html}'
                '      </div>'
                '    </div>'
                '    <footer class="card-footer poster-footer">'
                f'      <span class="footer-left">{footer_left}</span>'
                f'      <span class="footer-right">{footer_right}</span>'
                '    </footer>'
                '  </div>'
                "</section>"
            )
            continue

        if layout == "cover-poster":
            images = _extract_page_images(page)
            uri = _resolve_image_uri(images[0]["src"], dirs, allow_missing=allow_missing_images)
            obj_pos = _esc(page.get("object_position", "center 28%"))
            subtitle = _esc(page.get("subtitle", ""))
            stat_badge = _esc(page.get("stat_badge", ""))
            kicker_pill = f'<span class="poster-kicker">{kicker}</span>' if kicker else ""
            stat_pill = f'<span class="poster-stat">{stat_badge}</span>' if stat_badge else ""
            sub_html = f'<p class="poster-sub">{subtitle}</p>' if subtitle else ""
            rendered_pages.append(
                f'<section class="card-page layout-cover-poster" data-index="{idx:02d}">'
                '  <div class="bg-layer poster-bg-layer" aria-hidden="true">'
                f'    <img class="poster-full-img" src="{_esc(uri)}" style="object-position:{obj_pos};" alt="封面主图" />'
                '    <div class="poster-scrim"></div>'
                '  </div>'
                '  <div class="card-inner poster-inner">'
                '    <div class="content-fill poster-fill">'
                f'      <div class="poster-top-row">{kicker_pill}{stat_pill}</div>'
                '      <div class="poster-bottom-block">'
                f'        <h1 class="poster-title">{title}</h1>'
                f'        {sub_html}'
                '      </div>'
                '    </div>'
                '    <footer class="card-footer poster-footer">'
                f'      <span class="footer-left">{footer_left}</span>'
                f'      <span class="footer-right">{footer_right}</span>'
                '    </footer>'
                '  </div>'
                '</section>'
            )
            continue

        if layout == "cover-split":
            top_src = str(page.get("top_image", "")).strip() or _extract_page_images(page)[0]["src"]
            bot_src = str(page.get("bottom_image", "")).strip() or _extract_page_images(page)[-1]["src"]
            top_uri = _resolve_image_uri(top_src, dirs, allow_missing=allow_missing_images)
            bot_uri = _resolve_image_uri(bot_src, dirs, allow_missing=allow_missing_images)
            top_badge = _esc(page.get("top_badge", "常见误区"))
            bot_badge = _esc(page.get("bottom_badge", "更稳做法"))
            top_cap = _esc(page.get("top_caption", ""))
            bot_cap = _esc(page.get("bottom_caption", ""))
            subtitle = _esc(page.get("subtitle", ""))
            sub_html = f'<p class="split-band-sub">{subtitle}</p>' if subtitle else ""
            rendered_pages.append(
                f'<section class="card-page layout-cover-split" data-index="{idx:02d}">'
                '  <div class="bg-layer" aria-hidden="true"></div>'
                '  <div class="card-inner split-cover-inner">'
                '    <div class="content-fill split-cover-fill">'
                '      <div class="split-photo-box split-top-box">'
                f'        <img src="{_esc(top_uri)}" alt="误区对比" />'
                '        <div class="split-photo-scrim-red"></div>'
                f'        <span class="split-pill split-pill-red">✕ {top_badge}</span>'
                f'        <div class="split-photo-cap">{top_cap}</div>'
                '      </div>'
                '      <div class="split-center-band">'
                f'        <h1 class="split-band-title">{title}</h1>'
                f'        {sub_html}'
                '      </div>'
                '      <div class="split-photo-box split-bot-box">'
                f'        <img src="{_esc(bot_uri)}" alt="稳妥做法" />'
                '        <div class="split-photo-scrim-green"></div>'
                f'        <span class="split-pill split-pill-green">✓ {bot_badge}</span>'
                f'        <div class="split-photo-cap">{bot_cap}</div>'
                '      </div>'
                '    </div>'
                '    <footer class="card-footer">'
                f'      <span class="footer-left">{footer_left}</span>'
                f'      <span class="footer-right">{footer_right}</span>'
                '    </footer>'
                '  </div>'
                '</section>'
            )
            continue

        if layout == "cover-anatomy":
            images = _extract_page_images(page)
            uri = _resolve_image_uri(images[0]["src"], dirs, allow_missing=allow_missing_images)
            subtitle = _esc(page.get("subtitle", ""))
            badges = [str(b).strip() for b in page.get("badges", []) if str(b).strip()]
            pills = "".join(f'<span class="ana-cover-pill">{_esc(b)}</span>' for b in badges[:3])
            kicker_html = f'<div class="kicker">{kicker}</div>' if kicker else ""
            sub_html = f'<p class="ana-cover-sub">{subtitle}</p>' if subtitle else ""
            rendered_pages.append(
                f'<section class="card-page layout-cover-anatomy" data-index="{idx:02d}">'
                '  <div class="bg-layer" aria-hidden="true"></div>'
                '  <div class="card-inner">'
                '    <div class="content-fill ana-cover-fill">'
                '      <header class="card-header">'
                f'        {kicker_html}'
                f'        <h1 class="page-title ana-cover-title">{title}</h1>'
                f'        {sub_html}'
                '      </header>'
                '      <div class="ana-cover-stage">'
                f'        <img src="{_esc(uri)}" alt="解剖图解" />'
                '      </div>'
                f'      <div class="ana-cover-badges">{pills}</div>'
                '    </div>'
                '    <footer class="card-footer">'
                f'      <span class="footer-left">{footer_left}</span>'
                f'      <span class="footer-right">{footer_right}</span>'
                '    </footer>'
                '  </div>'
                '</section>'
            )
            continue

        if layout == "cover":
            body_html = _render_cover_body(page, dirs, allow_missing_images)
        elif layout == "action":
            src = _extract_page_images(page)[0]["src"]
            uri = _resolve_image_uri(src, dirs, allow_missing=allow_missing_images)
            body_html = (
                f'<div class="demo"><img src="{_esc(uri)}" alt="动作示范"></div>'
                f'<p class="demo-copy">{_esc(page["detail"])}</p>'
            )
        elif layout == "recap":
            body_html = "".join(
                f'<div class="quick-row"><strong>{_esc(row["heading"])}</strong>'
                f'<span>{_esc(row["detail"])}</span></div>' for row in page["items"]
            )
        elif layout == "contrast":
            body_html = _render_contrast_body(page, dirs, allow_missing_images)
        elif layout == "timeline":
            body_html = _render_timeline_body(page)
        elif layout == "matrix":
            body_html = _render_matrix_body(page, dirs, allow_missing_images)
        elif layout == "data-dashboard":
            body_html = _render_data_dashboard_body(page, t)
        elif layout == "photo-params":
            body_html = _render_photo_params_body(page, dirs, allow_missing_images)
        else:
            body_html = _render_checklist_body(page)

        if layout in ("action", "recap") and page.get("note"):
            body_html += f'<p class="quick-note">{_esc(page["note"])}</p>'
        kicker_html = f'<div class="kicker">{kicker}</div>' if kicker else ""
        title_cls = "page-title cover-title" if layout == "cover" else "page-title"
        rendered_pages.append(
            f'<section class="card-page layout-{layout}" data-index="{idx:02d}">'
            '  <div class="bg-layer" aria-hidden="true"></div>'
            '  <div class="card-inner">'
            '    <div class="content-fill">'
            '      <header class="card-header">'
            f"        {kicker_html}"
            f'        <h1 class="{title_cls}">{title}</h1>'
            "      </header>"
            f'      <div class="card-body">{body_html}</div>'
            "    </div>"
            '    <footer class="card-footer">'
            f'      <span class="footer-left">{footer_left}</span>'
            f'      <span class="footer-right">{footer_right}</span>'
            "    </footer>"
            "  </div>"
            "</section>"
        )

    css = f"""
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      background: #111;
      font-family: "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    .deck {{
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 40px;
      padding: 20px 0 60px;
    }}
    .card-page {{
      width: 1080px;
      height: 1440px;
      position: relative;
      overflow: hidden;
      background: {t["bg"]};
      color: {t["text"]};
      flex-shrink: 0;
    }}
    .bg-layer {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      background:
        radial-gradient(circle at 86% 12%, {t["bg_glow_1"]} 0%, transparent 46%),
        radial-gradient(circle at 12% 88%, {t["bg_glow_2"]} 0%, transparent 48%),
        linear-gradient({t["grid_line"]} 1px, transparent 1px),
        linear-gradient(90deg, {t["grid_line"]} 1px, transparent 1px);
      background-size: 100% 100%, 100% 100%, 54px 54px, 54px 54px;
    }}
    .card-inner {{
      position: relative;
      z-index: 1;
      width: 100%;
      height: 100%;
      padding: 46px 48px 34px;
      display: flex;
      flex-direction: column;
    }}
    .content-fill {{
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      gap: 24px;
    }}
    .card-header {{
      display: flex;
      flex-direction: column;
      gap: 16px;
    }}
    .kicker {{
      display: inline-flex;
      align-self: flex-start;
      padding: 8px 20px;
      border-radius: 999px;
      background: {t["accent_soft"]};
      color: {t["accent"]};
      border: 1.5px solid {t["border"]};
      font-size: 24px;
      font-weight: 700;
      letter-spacing: 0.04em;
      line-height: 1.3;
    }}
    .page-title {{
      font-size: 52px;
      font-weight: 800;
      line-height: 1.24;
      color: {t["text"]};
      letter-spacing: -0.01em;
    }}
    .cover-title {{
      font-size: 58px;
      line-height: 1.2;
    }}
    .card-body {{
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 22px;
    }}
    .section-lead {{
      font-size: 27px;
      line-height: 1.5;
      color: {t["muted"]};
      font-weight: 500;
    }}
    .cover-top {{
      display: flex;
      flex-direction: column;
      gap: 18px;
    }}
    .cover-subtitle {{
      font-size: 29px;
      line-height: 1.48;
      color: {t["muted"]};
      font-weight: 500;
    }}
    .badge-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
    }}
    .badge-pill {{
      padding: 8px 18px;
      border-radius: 12px;
      background: {t["surface"]};
      border: 1.5px solid {t["border"]};
      color: {t["text"]};
      font-size: 24px;
      font-weight: 600;
    }}
    .cover-media {{
      flex: 1;
      min-height: 540px;
      display: grid;
      gap: 18px;
    }}
    .cover-media-1 {{
      grid-template-columns: 1fr;
    }}
    .cover-media-2 {{
      grid-template-columns: 1fr 1fr;
    }}
    .cover-media-3 {{
      grid-template-columns: 1fr 1fr;
      grid-template-rows: 1.15fr 1fr;
    }}
    .cover-media-3 .media-frame:first-child {{
      grid-column: 1 / -1;
    }}
    .media-frame {{
      position: relative;
      overflow: hidden;
      border-radius: 24px;
      border: 2px solid {t["border"]};
      background: {t["surface"]};
      height: 100%;
    }}
    .media-frame img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .media-caption {{
      position: absolute;
      left: 18px;
      bottom: 18px;
      padding: 8px 18px;
      border-radius: 12px;
      background: rgba(15, 23, 42, 0.78);
      color: #ffffff;
      font-size: 24px;
      font-weight: 700;
    }}
    .banner-media {{
      height: 300px;
      border-radius: 22px;
      overflow: hidden;
      border: 2px solid {t["border"]};
      background: {t["surface"]};
      flex-shrink: 0;
    }}
    .banner-media img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .contrast-stack {{
      flex: 1;
      display: flex;
      flex-direction: column;
      justify-content: space-evenly;
      gap: 20px;
    }}
    .contrast-pair {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
    }}
    .contrast-box {{
      background: {t["surface"]};
      border: 2px solid {t["border"]};
      border-radius: 22px;
      padding: 26px 24px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }}
    .myth-box {{
      border-top: 6px solid {t["danger"]};
    }}
    .truth-box {{
      border-top: 6px solid {t["ok"]};
    }}
    .box-tag {{
      display: inline-flex;
      align-self: flex-start;
      padding: 6px 14px;
      border-radius: 10px;
      font-size: 24px;
      font-weight: 700;
    }}
    .danger-tag {{
      background: {t["danger_soft"]};
      color: {t["danger"]};
    }}
    .ok-tag {{
      background: {t["ok_soft"]};
      color: {t["ok"]};
    }}
    .box-text {{
      font-size: 26px;
      line-height: 1.52;
      color: {t["text"]};
      font-weight: 500;
    }}
    .timeline-list {{
      flex: 1;
      display: flex;
      flex-direction: column;
      justify-content: space-evenly;
      gap: 18px;
    }}
    .timeline-row {{
      display: grid;
      grid-template-columns: 160px 1fr;
      gap: 18px;
      align-items: stretch;
    }}
    .timeline-time {{
      background: {t["accent"]};
      color: {t["accent_text"]};
      border-radius: 20px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 28px;
      font-weight: 800;
      padding: 16px;
      text-align: center;
    }}
    .timeline-card {{
      background: {t["surface"]};
      border: 2px solid {t["border"]};
      border-radius: 20px;
      padding: 24px 26px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .matrix-grid {{
      flex: 1;
      display: grid;
      gap: 18px;
    }}
    .matrix-grid-2 {{
      grid-template-columns: 1fr 1fr;
    }}
    .matrix-grid-1 {{
      grid-template-columns: 1fr;
    }}
    .matrix-card {{
      background: {t["surface"]};
      border: 2px solid {t["border"]};
      border-radius: 22px;
      padding: 28px 26px;
      display: flex;
      flex-direction: column;
      justify-content: center;
      gap: 12px;
    }}
    .matrix-tag {{
      display: inline-flex;
      align-self: flex-start;
      padding: 6px 14px;
      border-radius: 10px;
      font-size: 24px;
      font-weight: 700;
    }}
    .tone-accent {{ background: {t["accent_soft"]}; color: {t["accent"]}; }}
    .tone-ok {{ background: {t["ok_soft"]}; color: {t["ok"]}; }}
    .tone-danger {{ background: {t["danger_soft"]}; color: {t["danger"]}; }}
    .tone-neutral {{ background: {t["surface_alt"]}; color: {t["text"]}; }}
    .checklist-group {{
      margin: auto 0;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }}
    .check-card {{
      display: grid;
      grid-template-columns: 84px 1fr;
      gap: 20px;
      align-items: center;
      background: {t["surface"]};
      border: 2px solid {t["border"]};
      border-radius: 22px;
      padding: 26px 28px;
    }}
    .check-num {{
      width: 84px;
      height: 84px;
      border-radius: 20px;
      background: {t["accent"]};
      color: {t["accent_text"]};
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 34px;
      font-weight: 800;
    }}
    .check-copy {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .item-heading {{
      font-size: 31px;
      font-weight: 800;
      line-height: 1.32;
      color: {t["text"]};
    }}
    .item-detail {{
      font-size: 25px;
      line-height: 1.5;
      color: {t["muted"]};
      font-weight: 500;
    }}
    .callout-bar {{
      background: {t["surface_alt"]};
      border-left: 8px solid {t["accent"]};
      border-radius: 16px;
      padding: 22px 26px;
      font-size: 25px;
      line-height: 1.5;
      color: {t["text"]};
      font-weight: 600;
    }}
    .prompt-card {{
      background: {t["surface_alt"]};
      border: 2px solid {t["border"]};
      border-radius: 22px;
      padding: 24px 28px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .prompt-label {{
      font-size: 24px;
      font-weight: 800;
      color: {t["accent"]};
    }}
    .prompt-text {{
      font-size: 26px;
      line-height: 1.48;
      color: {t["text"]};
      font-weight: 600;
    }}
    /* High-CTR cover-poster */
    .poster-bg-layer {{
      opacity: 1;
    }}
    .poster-full-img {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .poster-scrim {{
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(10,14,18,0.42) 0%, rgba(10,14,18,0.06) 28%, rgba(10,14,18,0.22) 56%, rgba(10,14,18,0.92) 100%);
    }}
    .poster-fill {{
      justify-content: space-between;
    }}
    .poster-top-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }}
    .poster-kicker {{
      display: inline-flex;
      padding: 10px 26px;
      border-radius: 999px;
      background: {t["accent"]};
      color: {t["accent_text"]};
      font-size: 26px;
      font-weight: 800;
      letter-spacing: 0.04em;
      box-shadow: 0 8px 20px rgba(0,0,0,0.35);
    }}
    .poster-stat {{
      display: inline-flex;
      padding: 10px 26px;
      border-radius: 14px;
      background: rgba(255,255,255,0.95);
      color: #111827;
      font-size: 28px;
      font-weight: 900;
      box-shadow: 0 8px 20px rgba(0,0,0,0.35);
    }}
    .poster-bottom-block {{
      display: flex;
      flex-direction: column;
      gap: 20px;
      padding-bottom: 12px;
    }}
    .poster-title {{
      font-size: 74px;
      font-weight: 900;
      line-height: 1.18;
      color: #ffffff;
      text-shadow: 0 6px 24px rgba(0,0,0,0.65);
      letter-spacing: -0.015em;
    }}
    .poster-sub {{
      font-size: 32px;
      font-weight: 600;
      line-height: 1.45;
      color: rgba(255,255,255,0.92);
      text-shadow: 0 3px 12px rgba(0,0,0,0.55);
    }}
    .poster-footer {{
      border-top-color: rgba(255,255,255,0.28);
      color: rgba(255,255,255,0.88);
    }}

    /* High-CTR cover-split */
    .split-cover-fill {{
      justify-content: space-between;
      gap: 18px;
    }}
    .split-photo-box {{
      position: relative;
      flex: 1;
      min-height: 0;
      border-radius: 24px;
      overflow: hidden;
      border: 2px solid {t["border"]};
    }}
    .split-photo-box img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .split-photo-scrim-red {{
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(127,29,29,0.28) 0%, rgba(0,0,0,0.06) 40%, rgba(20,10,10,0.82) 100%);
    }}
    .split-photo-scrim-green {{
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(20,83,45,0.28) 0%, rgba(0,0,0,0.06) 40%, rgba(10,24,16,0.82) 100%);
    }}
    .split-pill {{
      position: absolute;
      top: 22px;
      left: 24px;
      padding: 8px 22px;
      border-radius: 12px;
      font-size: 26px;
      font-weight: 900;
      color: #ffffff;
      box-shadow: 0 6px 16px rgba(0,0,0,0.35);
    }}
    .split-pill-red {{ background: #dc2626; }}
    .split-pill-green {{ background: #15803d; }}
    .split-photo-cap {{
      position: absolute;
      left: 24px;
      right: 24px;
      bottom: 20px;
      font-size: 32px;
      font-weight: 800;
      color: #ffffff;
      text-shadow: 0 3px 12px rgba(0,0,0,0.65);
    }}
    .split-center-band {{
      background: {t["accent"]};
      color: {t["accent_text"]};
      border-radius: 22px;
      padding: 26px 32px;
      text-align: center;
      display: flex;
      flex-direction: column;
      gap: 10px;
      box-shadow: 0 12px 28px rgba(0,0,0,0.18);
    }}
    .split-band-title {{
      font-size: 56px;
      font-weight: 900;
      line-height: 1.18;
      color: {t["accent_text"]};
    }}
    .split-band-sub {{
      font-size: 27px;
      font-weight: 700;
      color: {t["accent_text"]};
      opacity: 0.94;
    }}

    /* High-CTR cover-anatomy */
    .ana-cover-fill {{
      justify-content: space-between;
      gap: 22px;
    }}
    .ana-cover-title {{
      font-size: 62px;
      line-height: 1.18;
    }}
    .ana-cover-sub {{
      font-size: 28px;
      line-height: 1.45;
      color: {t["muted"]};
      font-weight: 600;
      margin-top: 8px;
    }}
    .ana-cover-stage {{
      flex: 1;
      min-height: 0;
      background: #faf7f2;
      border: 2.5px solid {t["border"]};
      border-radius: 26px;
      padding: 18px;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      box-shadow: 0 14px 32px rgba(0,0,0,0.08);
    }}
    .ana-cover-stage img {{
      width: 100%;
      height: 100%;
      object-fit: contain;
      display: block;
    }}
    .ana-cover-badges {{
      display: flex;
      justify-content: center;
      gap: 16px;
      flex-wrap: wrap;
    }}
    .ana-cover-pill {{
      padding: 12px 26px;
      border-radius: 999px;
      background: {t["surface"]};
      border: 2px solid {t["accent"]};
      color: {t["accent"]};
      font-size: 26px;
      font-weight: 800;
    }}

    .demo {{ flex: 1; min-height: 0; }}
    .demo img {{ width: 100%; height: 100%; object-fit: contain; }}
    .demo-copy, .quick-row, .quick-note {{
      font-size: 36px; line-height: 1.5; color: {t["text"]}; margin: 0;
    }}
    .quick-row {{
      flex: 1; display: flex; align-items: center; justify-content: space-between;
      gap: 24px; border-bottom: 2px solid {t["border"]};
    }}
    .quick-row strong {{ flex: 0 0 40%; }}
    .quick-row span {{ color: {t["accent"]}; }}
    .quick-note {{ padding: 26px; border-radius: 22px; background: {t["accent_soft"]}; }}
    .card-footer {{
      margin-top: 28px;
      padding-top: 18px;
      border-top: 1.5px solid {t["border"]};
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 24px;
      font-weight: 600;
      color: {t["muted"]};
      flex-shrink: 0;
    }}
    /* V2 cover-sticker */
    .stk-scrim {{
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(0,0,0,0.06) 0%, rgba(0,0,0,0.0) 48%, rgba(12,14,18,0.92) 100%);
    }}
    .stk-badge {{
      position: absolute;
      right: 52px;
      top: 96px;
      z-index: 3;
      background: {t.get("accent_2", t["accent"])};
      color: {t["accent_text"]};
      padding: 20px 28px;
      border-radius: 22px;
      transform: rotate(3deg);
      box-shadow: 0 18px 40px rgba(0,0,0,0.42);
      text-align: center;
    }}
    .stk-badge.stk-left {{
      right: auto;
      left: 52px;
      top: 84px;
      transform: rotate(-3deg);
    }}
    .stk-top {{
      font-size: 25px;
      font-weight: 800;
    }}
    .stk-big {{
      font-size: 62px;
      font-weight: 900;
      line-height: 1.05;
    }}
    .stk-bottom-block {{
      display: flex;
      flex-direction: column;
      gap: 20px;
      margin-bottom: 12px;
    }}
    .stk-title {{
      font-size: 82px;
      font-weight: 900;
      color: #ffffff;
      line-height: 1.16;
      text-shadow: 0 8px 28px rgba(0,0,0,0.62);
    }}
    .stk-mark {{
      background: {t["accent"]};
      color: {t["accent_text"]};
      padding: 2px 16px;
      border-radius: 12px;
      display: inline-block;
      margin-top: 6px;
    }}
    .stk-sub {{
      font-size: 34px;
      font-weight: 600;
      color: rgba(255,255,255,0.92);
      line-height: 1.4;
    }}
    .stk-light .bg-layer {{
      background: radial-gradient(circle at 12% 88%, rgba(153, 27, 27, 0.04) 0%, transparent 48%);
    }}
    .stk-light-inner {{
      padding: 40px 48px 34px;
    }}
    .stk-light-fill {{
      justify-content: space-between;
      gap: 16px;
    }}
    .stk-light-stage {{
      flex: 1;
      min-height: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 16px 0 0;
    }}
    .stk-light-stage img {{
      width: 100%;
      height: 100%;
      object-fit: contain;
      display: block;
    }}
    .stk-light .stk-title {{
      color: #18181b;
      text-shadow: none;
    }}
    .stk-light .stk-sub {{
      color: #3f3f46;
    }}
    .stk-light-footer {{
      border-top-color: rgba(24,24,27,0.16);
      color: #52525b;
    }}
    /* V2 data-dashboard */
    .dd-hero-pair {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 22px;
    }}
    .dd-kpi {{
      background: {t["surface"]};
      border: 2px solid {t["border"]};
      border-radius: 24px;
      padding: 30px 28px;
    }}
    .dd-kpi-lbl {{
      font-size: 25px;
      color: {t["muted"]};
      font-weight: 700;
    }}
    .dd-kpi-val {{
      font-size: 80px;
      font-weight: 900;
      line-height: 1.05;
      margin: 12px 0 8px;
    }}
    .dd-kpi-val span {{
      font-size: 34px;
      margin-left: 4px;
    }}
    .dd-kpi-note {{
      font-size: 24px;
      color: {t["text"]};
      opacity: 0.88;
      line-height: 1.4;
    }}
    .dd-chart-box {{
      flex: 1;
      background: {t["surface"]};
      border: 2px solid {t["border"]};
      border-radius: 26px;
      padding: 32px 34px;
      display: flex;
      flex-direction: column;
      justify-content: center;
      gap: 22px;
    }}
    .dd-chart-h {{
      font-size: 30px;
      font-weight: 800;
      color: {t["text"]};
    }}
    .dd-bar-item {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .dd-bar-top {{
      display: flex;
      justify-content: space-between;
      font-size: 25px;
      font-weight: 700;
      color: {t["text"]};
    }}
    .dd-bar-bg {{
      height: 26px;
      background: {t["surface_alt"]};
      border-radius: 10px;
      overflow: hidden;
    }}
    .dd-bar-in {{
      height: 100%;
      border-radius: 10px;
    }}
    .dd-proof {{
      background: {t["ok_soft"]};
      border: 2px solid {t["ok"]};
      border-radius: 22px;
      padding: 24px 30px;
    }}
    .dd-proof-t {{
      font-size: 27px;
      font-weight: 900;
      color: {t["ok"]};
      margin-bottom: 8px;
    }}
    .dd-proof-p {{
      font-size: 24px;
      color: {t["text"]};
      line-height: 1.5;
    }}
    /* V2 photo-params */
    .pp-photos {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
    }}
    .pp-pbox {{
      background: {t["surface"]};
      border-radius: 22px;
      overflow: hidden;
      border: 2px solid {t["border"]};
    }}
    .pp-pbox-bad {{ border-color: {t["danger"]}; }}
    .pp-pbox-good {{ border-color: {t["ok"]}; }}
    .pp-pimg {{
      position: relative;
      height: 390px;
      overflow: hidden;
    }}
    .pp-pimg img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .pp-img-contain {{
      padding: 12px 10px 64px;
    }}
    .pp-img-contain img {{
      object-fit: contain;
    }}
    .pp-pbadge {{
      position: absolute;
      bottom: 14px;
      left: 14px;
      padding: 8px 18px;
      border-radius: 10px;
      font-size: 24px;
      font-weight: 900;
      color: #ffffff;
      box-shadow: 0 6px 16px rgba(0,0,0,0.4);
    }}
    .pp-bad {{ background: {t["danger"]}; }}
    .pp-good {{ background: {t["ok"]}; }}
    .pp-pcap {{
      padding: 18px 20px;
    }}
    .pp-pcap-t {{
      font-size: 27px;
      font-weight: 800;
      margin-bottom: 6px;
    }}
    .pp-t-bad {{ color: {t.get("danger_dark", t["danger"])}; }}
    .pp-t-good {{ color: {t["ok"]}; }}
    .pp-pcap-d {{
      font-size: 24px;
      color: {t["muted"]};
      line-height: 1.4;
    }}
    .pp-params {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 14px;
    }}
    .pp-param-card {{
      background: {t["surface"]};
      border-left: 6px solid {t["accent"]};
      border-radius: 16px;
      padding: 16px 20px;
    }}
    .pp-pm-k {{
      font-size: 24px;
      font-weight: 800;
      color: {t["accent"]};
    }}
    .pp-pm-v {{
      font-size: 24px;
      font-weight: 700;
      color: {t["text"]};
      margin-top: 4px;
      line-height: 1.32;
    }}
    .pp-warn {{
      background: {t["danger_soft"]};
      border: 2px solid {t["danger"]};
      border-radius: 18px;
      padding: 16px 22px;
      font-size: 24px;
      color: {t.get("danger_dark", t["danger"])};
      font-weight: 700;
      line-height: 1.42;
    }}
    """

    return (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        "  <title>小红书卡片渲染</title>\n"
        f"  <style>{css}</style>\n"
        "</head>\n"
        "<body>\n"
        f'  <main class="deck">{"".join(rendered_pages)}</main>\n'
        "</body>\n"
        "</html>\n"
    )


_PLAYWRIGHT_RENDER_JS = r"""
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const [htmlPath, outDir, pageCountStr] = process.argv.slice(2);
  const pageCount = Math.max(1, parseInt(pageCountStr, 10) || 1);
  const viewportHeight = Math.max(1600, pageCount * 1560 + 200);

  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 1200, height: viewportHeight },
      deviceScaleFactor: 1,
    });
    await page.goto('file://' + path.resolve(htmlPath), { waitUntil: 'load', timeout: 30000 });
    await page.evaluate(async () => {
      await document.fonts.ready;
      const imgs = Array.from(document.images);
      await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(res => {
        img.addEventListener('load', res, { once: true });
        img.addEventListener('error', res, { once: true });
      })));
    });
    await page.waitForTimeout(300);

    const cards = await page.$$('.card-page');
    const results = [];
    for (let i = 0; i < cards.length; i++) {
      const idx = String(i + 1).padStart(2, '0');
      const filename = `小红书卡片-${idx}.png`;
      const outPng = path.join(outDir, filename);

      const metrics = await page.evaluate((cardIndex) => {
        const card = document.querySelectorAll('.card-page')[cardIndex];
        const rect = card.getBoundingClientRect();
        const inner = card.querySelector('.card-inner');
        const content = card.querySelector('.content-fill');
        const footer = card.querySelector('.card-footer');
        const bg = card.querySelector('.bg-layer');

        const overflow =
          card.scrollHeight > card.clientHeight + 1 ||
          card.scrollWidth > card.clientWidth + 1 ||
          (inner ? inner.scrollHeight > inner.clientHeight + 1 : false) ||
          (content ? content.scrollHeight > content.clientHeight + 1 : false);

        let minFont = 999;
        const walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
        let node;
        while ((node = walker.nextNode())) {
          if (!node.nodeValue || !node.nodeValue.trim()) continue;
          const el = node.parentElement;
          if (!el) continue;
          const style = window.getComputedStyle(el);
          if (style.display === 'none' || style.visibility === 'hidden') continue;
          const fs = parseFloat(style.fontSize);
          if (!Number.isNaN(fs) && fs < minFont) minFont = fs;
        }
        if (minFont === 999) minFont = 0;

        let footerGap = 0;
        if (content && footer) {
          const footerRect = footer.getBoundingClientRect();
          let maxContentBottom = content.getBoundingClientRect().top;
          const descendants = content.querySelectorAll('*');
          for (const el of descendants) {
            const r = el.getBoundingClientRect();
            if (r.height > 0 && r.bottom > maxContentBottom) {
              maxContentBottom = r.bottom;
            }
          }
          footerGap = Math.round(footerRect.top - maxContentBottom);
        }

        const bgRect = bg ? bg.getBoundingClientRect() : null;
        const backgroundLayer = Boolean(bgRect && bgRect.width >= 1079 && bgRect.height >= 1439);

        return {
          x: Math.round(rect.x),
          y: Math.round(rect.y),
          width: Math.round(rect.width),
          height: Math.round(rect.height),
          overflow,
          min_font_px: Math.round(minFont),
          footer_gap_px: footerGap,
          background_layer: backgroundLayer,
          text: (content || card).innerText,
          has_image: Array.from(card.querySelectorAll('img')).some(img =>
            img.naturalWidth && img.clientWidth && img.clientHeight),
        };
      }, i);

      await page.screenshot({
        path: outPng,
        clip: { x: metrics.x, y: metrics.y, width: 1080, height: 1440 },
      });

      results.push({
        file: filename,
        width: metrics.width,
        height: metrics.height,
        overflow: metrics.overflow,
        min_font_px: metrics.min_font_px,
        footer_gap_px: metrics.footer_gap_px,
        background_layer: metrics.background_layer,
        text: metrics.text,
        has_image: metrics.has_image,
      });
    }

    console.log(JSON.stringify(results));
  } finally {
    await browser.close();
  }
})();
"""


def load_plan(out_dir, spec):
    path = out_dir / "xiaohongshu-strategy.json"
    if not path.exists() and not (out_dir / "workflow-state.json").exists():
        return None  # Standalone layout previews are not production reports.
    strategy = json.loads(path.read_text(encoding="utf-8"))
    plan = strategy.get("card_plan") if isinstance(strategy, dict) else None
    errors = xhs_plan.validate_plan(plan)
    if errors:
        raise ValueError("\n".join(errors))
    if len(spec["pages"]) != len(plan["pages"]):
        raise ValueError("渲染页数与方案 C 计划不符")
    return plan


def render_deck(
    spec: dict[str, Any],
    out_dir: Path,
    *,
    spec_dir: Path | None = None,
    keep_html: bool = False,
    reviewed: bool = False,
) -> dict[str, Any]:
    """Render card PNGs via Playwright Chrome and emit xiaohongshu-card-check.json."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    search_dirs = [out_dir]
    if spec_dir and spec_dir.resolve() not in search_dirs:
        search_dirs.append(spec_dir.resolve())

    errors = validate_spec(spec, search_dirs=search_dirs)
    if errors:
        raise ValueError("\n".join(errors))

    plan = load_plan(out_dir, spec)
    html_doc = build_html(spec, search_dirs=search_dirs)
    env = os.environ.copy()
    existing_np = env.get("NODE_PATH", "")
    if DEFAULT_NODE_PATH.is_dir():
        env["NODE_PATH"] = (
            f"{DEFAULT_NODE_PATH}{os.pathsep}{existing_np}" if existing_np else str(DEFAULT_NODE_PATH)
        )

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp_dir = Path(tmp_str)
        html_path = (out_dir / "xhs-cards-preview.html") if keep_html else (tmp_dir / "cards.html")
        html_path.write_text(html_doc, encoding="utf-8")
        js_path = tmp_dir / "render.js"
        js_path.write_text(_PLAYWRIGHT_RENDER_JS, encoding="utf-8")

        proc = subprocess.run(
            ["node", str(js_path), str(html_path), str(out_dir), str(len(spec["pages"]))],
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Playwright 渲染小红书卡片失败：\n{proc.stderr.strip() or proc.stdout.strip()}")

        pages_metrics = json.loads(proc.stdout.strip().splitlines()[-1])

    for page in pages_metrics:
        page["sha256"] = hashlib.sha256((out_dir / page["file"]).read_bytes()).hexdigest()
    review_flag = bool(reviewed)
    check_payload = {
        "schema_version": 1,
        "theme": spec.get("theme", "shiwai-teal"),
        "pages": pages_metrics,
        "plan_sha256": xhs_plan.digest(plan) if plan else None,
        "content_reviewed": False,
        "cover_review": {
            "reviewed": review_flag,
            "thumbnail_clear": review_flag,
            "title_clear": review_flag,
            "meaningful_visual": review_flag,
            "no_dead_space": review_flag,
            "background_supports_reading": review_flag,
        },
    }
    (out_dir / "xiaohongshu-card-check.json").write_text(
        json.dumps(check_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return check_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, nargs="?", help="Path to card deck JSON spec")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output article directory")
    parser.add_argument("--keep-html", action="store_true", help="Keep rendered preview HTML in out-dir")
    parser.add_argument("--reviewed", action="store_true", help="Mark cover_review fields true after visual check")
    parser.add_argument("--dry-run", action="store_true", help="Validate spec and compile HTML without Chrome")
    parser.add_argument("--example", action="store_true", help="Print an example card deck JSON spec and exit")
    args = parser.parse_args(argv)

    if args.example:
        print(json.dumps(EXAMPLE_SPEC, ensure_ascii=False, indent=2))
        return 0

    if not args.spec or not args.spec.is_file():
        print("ERROR: 请提供有效的卡片配置 JSON 文件路径（或使用 --example 查看模板）", file=sys.stderr)
        return 1

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    out_dir = (args.out_dir or args.spec.parent).resolve()

    if args.dry_run:
        errors = validate_spec(spec, search_dirs=[out_dir, args.spec.parent.resolve()], allow_missing_images=True)
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        try:
            load_plan(out_dir, spec)
        except (ValueError, OSError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        build_html(spec, search_dirs=[out_dir, args.spec.parent.resolve()], allow_missing_images=True)
        print("OK")
        return 0

    try:
        report = render_deck(
            spec,
            out_dir,
            spec_dir=args.spec.parent,
            keep_html=args.keep_html,
            reviewed=args.reviewed,
        )
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    issues = []
    for p in report["pages"]:
        if p["overflow"] or p["min_font_px"] < 24 or p["footer_gap_px"] < 24 or not p["background_layer"]:
            issues.append(p)
    print(f"✓ 已渲染 {len(report['pages'])} 张 1080×1440 小红书卡片至 {out_dir}")
    print(f"✓ 已写入真实 DOM 测量结果：{(out_dir / 'xiaohongshu-card-check.json').name}")
    if issues:
        print(f"WARNING: 存在 {len(issues)} 张卡片未通过 DOM 指标检查：{json.dumps(issues, ensure_ascii=False)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
