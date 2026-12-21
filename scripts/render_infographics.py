#!/usr/bin/env python3
"""Render crisp 1920x1080 (16:9) Simplified Chinese scientific infographics via Playwright Chrome.

Use this tool for structured diagrams (triage cards, side-by-side comparisons, step flows,
and rhythm/waveform charts) where crisp typography, zero typos, zero English leakage,
and thumbnail legibility outperform diffusion image generation.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import mimetypes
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

from ocr_check import find_english_tokens

DEFAULT_NODE_PATH = (
    PROJECT_ROOT / ".agents" / "skills" / "guizang-social-card-skill" / "node_modules"
)

PALETTES: dict[str, dict[str, str]] = {
    "shiwai-teal": {
        "bg": "#f4f3ee",
        "surface": "#ffffff",
        "surface_alt": "#edf8f6",
        "border": "#cbe7e2",
        "text": "#0f172a",
        "muted": "#475569",
        "accent": "#068472",
        "accent_soft": "rgba(6, 132, 114, 0.10)",
        "danger": "#ef5f6d",
        "danger_soft": "#fff5f6",
        "warn": "#ef5f6d",
        "warn_soft": "#fff5f6",
        "ok": "#068472",
        "ok_soft": "#edf8f6",
        "grid": "rgba(6, 132, 114, 0.035)",
    },
    "warm-paper": {
        "bg": "#faf7f2",
        "surface": "#ffffff",
        "surface_alt": "#f2ebe0",
        "border": "#dfd5c5",
        "text": "#1c1917",
        "muted": "#57534e",
        "accent": "#991b1b",
        "accent_soft": "rgba(153, 27, 27, 0.10)",
        "danger": "#b91c1c",
        "danger_soft": "#fef2f2",
        "warn": "#b45309",
        "warn_soft": "#fffbeb",
        "ok": "#166534",
        "ok_soft": "#f0fdf4",
        "grid": "rgba(28, 25, 23, 0.035)",
    },
    "forest-paper": {
        "bg": "#f4f6f0",
        "surface": "#ffffff",
        "surface_alt": "#eaf0e5",
        "border": "#d2ddd0",
        "text": "#16211b",
        "muted": "#4b5a52",
        "accent": "#1b4931",
        "accent_soft": "rgba(27, 73, 49, 0.10)",
        "danger": "#b91c1c",
        "danger_soft": "#fef2f2",
        "warn": "#b45309",
        "warn_soft": "#fffbeb",
        "ok": "#15803d",
        "ok_soft": "#ecfdf5",
        "grid": "rgba(27, 73, 49, 0.04)",
    },
    "slate-light": {
        "bg": "#f8fafc",
        "surface": "#ffffff",
        "surface_alt": "#eef2f6",
        "border": "#d5dee8",
        "text": "#0f172a",
        "muted": "#475569",
        "accent": "#1e3a5f",
        "accent_soft": "rgba(30, 58, 95, 0.10)",
        "danger": "#be123c",
        "danger_soft": "#fff1f2",
        "warn": "#b45309",
        "warn_soft": "#fffbeb",
        "ok": "#0f766e",
        "ok_soft": "#f0fdfa",
        "grid": "rgba(15, 23, 42, 0.035)",
    },
    "deep-night": {
        "bg": "#0d131a",
        "surface": "#15202b",
        "surface_alt": "#1b2938",
        "border": "#2a3d52",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "accent": "#38bdf8",
        "accent_soft": "rgba(56, 189, 248, 0.14)",
        "danger": "#f87171",
        "danger_soft": "rgba(248, 113, 113, 0.12)",
        "warn": "#fbbf24",
        "warn_soft": "rgba(251, 191, 36, 0.12)",
        "ok": "#34d399",
        "ok_soft": "rgba(52, 211, 153, 0.12)",
        "grid": "rgba(148, 163, 184, 0.05)",
    },
}

SUPPORTED_TYPES = (
    "triage",
    "compare",
    "steps",
    "rhythm",
    "data-bars",
    "photo-compare",
    "callout-diagram",
    "macro-split",
)

EXAMPLE_SPEC: dict[str, Any] = {
    "palette": "warm-paper",
    "items": [
        {
            "output": "配图2.png",
            "type": "triage",
            "kicker": "伴随信号分流参考",
            "title": "同样是排尿收尾滴沥，先看有没有这三类信号",
            "columns": [
                {
                    "badge": "优先就医排查",
                    "tone": "danger",
                    "heading": "尿流分叉或明显费力",
                    "points": ["排尿需刻意用力等待", "尿线持续变细或分叉", "提示需排查尿道狭窄等器质问题"],
                },
                {
                    "badge": "结合专科评估",
                    "tone": "warn",
                    "heading": "频繁起夜与尿流断续",
                    "points": ["后半夜多次被尿意憋醒", "排尿中段停顿、有残余感", "建议结合前列腺与残余尿检查"],
                },
                {
                    "badge": "适合居家习惯调整",
                    "tone": "ok",
                    "heading": "平时排尿整体顺畅",
                    "points": ["仅在排完提起裤子后滴几滴", "无痛无灼热且无明显夜尿增多", "可先练习尿后轻推与盆底收放"],
                },
            ],
            "footnote": "本图仅作健康科普分流示意，不替代线下泌尿专科诊断",
        },
        {
            "output": "配图3.png",
            "type": "rhythm",
            "kicker": "居家盆底收放节律",
            "title": "盆底肌训练的关键不是死憋，而是收缩与放松等长",
            "mode": "square_wave",
            "wave_high": "温和上提收缩 · 保持五秒",
            "wave_low": "彻底卸力放松 · 保持五秒",
            "nodes": [
                {"label": "第一步", "heading": "尿后轻推排空", "detail": "排尿结束后向前上方轻推一至两次，协助排出残液"},
                {"label": "第二步", "heading": "等长收放节奏", "detail": "吸气放松、呼气轻提，避免憋气或夹紧臀部代偿"},
                {"label": "重要提醒", "heading": "切勿排尿时刹尿", "detail": "长期中途憋停易打乱排尿反射，反而不利膀胱排空"},
            ],
            "footnote": "如伴疼痛或症状加重，请及时咨询专业人员",
        },
    ],
}


_NON_COPY_KEYS = {
    "output",
    "type",
    "palette",
    "tone",
    "mode",
    "surface",
    "image",
    "left_image",
    "right_image",
    "object_position",
    "left_position",
    "right_position",
    "color",
    "accent",
    "badge_position",
    "left_bg",
    "right_bg",
    "bg",
    "polyline",
    "fill_pct",
    "x",
    "y",
    "box_left",
    "box_top",
    "box_right",
    "box_width",
    "guide_x",
}


def _collect_copy_strings(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in _NON_COPY_KEYS:
                continue
            out.extend(_collect_copy_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_collect_copy_strings(item))
    return out


def _resolve_img_uri(src: str, search_dirs: list[Path], allow_missing: bool = False) -> str:
    if not src:
        return ""
    if src.startswith("data:"):
        return src
    p = Path(src)
    if p.is_absolute() and p.is_file():
        resolved = p
    else:
        resolved = None
        for base in search_dirs:
            cand = base / src
            if cand.is_file():
                resolved = cand
                break
        if resolved is None:
            if allow_missing:
                return ""
            raise FileNotFoundError(f"找不到图解配图文件：{src}")
    mime, _ = mimetypes.guess_type(str(resolved))
    b64 = base64.b64encode(resolved.read_bytes()).decode("ascii")
    return f"data:{mime or 'image/png'};base64,{b64}"


def validate_spec(spec: dict[str, Any]) -> list[str]:
    """Validate infographic JSON spec and enforce strict Chinese-only copy."""
    errors: list[str] = []
    if not isinstance(spec, dict):
        return ["spec 顶层必须是 JSON 对象"]

    palette = spec.get("palette", "warm-paper")
    if palette not in PALETTES:
        errors.append(f"不支持的色盘：{palette}（可选：{', '.join(PALETTES)}）")

    items = spec.get("items")
    if not isinstance(items, list) or not items:
        errors.append("spec.items 必须为非空数组")
        return errors

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append(f"第 {idx} 张图解配置必须是对象")
            continue
        if not str(item.get("output", "")).strip():
            errors.append(f"第 {idx} 张图解缺少 output 文件名（如 配图2.png）")
        kind = item.get("type")
        if kind not in SUPPORTED_TYPES:
            errors.append(f"第 {idx} 张图解不支持的类型：{kind}（可选：{', '.join(SUPPORTED_TYPES)}）")
        if not str(item.get("title", "")).strip():
            errors.append(f"第 {idx} 张图解缺少 title")
        english = find_english_tokens(_collect_copy_strings(item))
        if english:
            errors.append(
                f"第 {idx} 张图解（{item.get('output', '')}）包含英文字符（违反纯中文铁律）：{', '.join(english)}"
            )
    return errors


def _esc(val: Any) -> str:
    return html.escape(str(val or "").strip())


def _render_triage(item: dict[str, Any]) -> str:
    cols = item.get("columns", [])[:4]
    grid_cls = f"triage-cols-{max(2, min(len(cols), 4))}"
    cards: list[str] = []
    for col in cols:
        tone = str(col.get("tone", "ok"))
        tone_cls = tone if tone in {"danger", "warn", "ok", "accent"} else "accent"
        badge = _esc(col.get("badge", ""))
        heading = _esc(col.get("heading", ""))
        points = "".join(f"<li>{_esc(p)}</li>" for p in col.get("points", [])[:4])
        cards.append(
            f'<article class="triage-card tone-border-{tone_cls}">'
            f'  <div class="pill tone-pill-{tone_cls}">{badge}</div>'
            f'  <h2 class="col-heading">{heading}</h2>'
            f'  <ul class="point-list">{points}</ul>'
            "</article>"
        )
    return f'<div class="triage-grid {grid_cls}">{"".join(cards)}</div>'


def _render_compare(item: dict[str, Any]) -> str:
    left = item.get("left", {})
    right = item.get("right", {})
    left_pts = "".join(f"<li>{_esc(p)}</li>" for p in left.get("points", [])[:4])
    right_pts = "".join(f"<li>{_esc(p)}</li>" for p in right.get("points", [])[:4])
    summary = _esc(item.get("summary", ""))
    summary_html = f'<div class="summary-strip">{summary}</div>' if summary else ""
    return (
        '<div class="compare-grid">'
        '  <article class="compare-card tone-border-danger">'
        f'    <div class="pill tone-pill-danger">✕ {_esc(left.get("badge", "常见误区"))}</div>'
        f'    <h2 class="col-heading">{_esc(left.get("heading", ""))}</h2>'
        f'    <ul class="point-list">{left_pts}</ul>'
        "  </article>"
        '  <div class="vs-divider">对照</div>'
        '  <article class="compare-card tone-border-ok">'
        f'    <div class="pill tone-pill-ok">✓ {_esc(right.get("badge", "稳妥思路"))}</div>'
        f'    <h2 class="col-heading">{_esc(right.get("heading", ""))}</h2>'
        f'    <ul class="point-list">{right_pts}</ul>'
        "  </article>"
        "</div>"
        f"{summary_html}"
    )


def _render_steps(item: dict[str, Any]) -> str:
    steps = item.get("steps", [])[:4]
    cards: list[str] = []
    for idx, step in enumerate(steps, start=1):
        num = _esc(step.get("step", f"0{idx}"))
        heading = _esc(step.get("heading", ""))
        detail = _esc(step.get("detail", ""))
        cards.append(
            '<article class="step-card">'
            f'  <div class="step-badge">{num}</div>'
            f'  <h2 class="col-heading">{heading}</h2>'
            f'  <p class="step-detail">{detail}</p>'
            "</article>"
        )
    callout = _esc(item.get("callout", ""))
    callout_html = f'<div class="summary-strip">{callout}</div>' if callout else ""
    return f'<div class="steps-grid steps-cols-{max(2, min(len(steps), 4))}">{"".join(cards)}</div>{callout_html}'


def _render_rhythm(item: dict[str, Any], palette: dict[str, str]) -> str:
    high_lbl = _esc(item.get("wave_high", "阶段一：主动发力"))
    low_lbl = _esc(item.get("wave_low", "阶段二：充分放松"))
    stroke = palette["ok"]
    muted = palette["muted"]
    accent = palette["accent"]

    svg_wave = (
        '<div class="wave-panel">'
        '  <svg viewBox="0 0 1680 280" width="100%" height="260" xmlns="http://www.w3.org/2000/svg">'
        f'    <line x1="60" y1="220" x2="1620" y2="220" stroke="{muted}" stroke-width="3" stroke-dasharray="10 10" opacity="0.45" />'
        f'    <line x1="60" y1="70" x2="1620" y2="70" stroke="{stroke}" stroke-width="3" stroke-dasharray="10 10" opacity="0.35" />'
        '    <polyline points="80,220 260,220 260,70 620,70 620,220 980,220 980,70 1340,70 1340,220 1600,220" '
        f'      fill="none" stroke="{stroke}" stroke-width="10" stroke-linejoin="round" stroke-linecap="round" />'
        f'    <rect x="230" y="10" width="420" height="46" rx="12" fill="{palette["ok_soft"]}" stroke="{stroke}" stroke-width="2" />'
        f'    <text x="440" y="42" text-anchor="middle" font-size="26" font-weight="800" fill="{stroke}">{high_lbl}</text>'
        f'    <rect x="590" y="232" width="420" height="46" rx="12" fill="{palette["surface_alt"]}" stroke="{accent}" stroke-width="2" />'
        f'    <text x="800" y="264" text-anchor="middle" font-size="26" font-weight="800" fill="{accent}">{low_lbl}</text>'
        "  </svg>"
        "</div>"
    )

    nodes = item.get("nodes", [])[:3]
    node_cards: list[str] = []
    for node in nodes:
        lbl = _esc(node.get("label", ""))
        heading = _esc(node.get("heading", ""))
        detail = _esc(node.get("detail", ""))
        tone = "warn" if "提醒" in lbl or "注意" in lbl or "切勿" in heading else "ok"
        node_cards.append(
            f'<article class="node-card tone-border-{tone}">'
            f'  <div class="pill tone-pill-{tone}">{lbl}</div>'
            f'  <h3 class="node-heading">{heading}</h3>'
            f'  <p class="node-detail">{detail}</p>'
            "</article>"
        )
    return f'{svg_wave}<div class="nodes-grid">{"".join(node_cards)}</div>'


def _render_data_bars_slide(item: dict[str, Any], idx: int) -> str:
    """V2 Magazine-grade data visualization (dark hero KPI + mini KPIs + real proportional bars + timeline)."""
    kicker = _esc(item.get("kicker", "实测数据可视化"))
    title = _esc(item.get("title", ""))
    source_tag = _esc(item.get("source_tag", ""))
    footnote = _esc(item.get("footnote", "健康科普图解 · 供日常理解与自查参考"))
    hero = item.get("hero_kpi", {})
    mini_kpis = item.get("mini_kpis", [])[:2]
    bars = item.get("bars", [])[:5]
    timeline = item.get("timeline", [])[:3]

    source_html = f'<div class="db-source">{source_tag}</div>' if source_tag else ""
    mini_html = "".join(
        f'<div class="db-mini"><div class="db-mini-num" style="color:{_esc(m.get("color", "#0f766e"))};">{_esc(m.get("value", ""))}</div>'
        f'<div class="db-mini-lbl">{_esc(m.get("label", ""))}</div></div>'
        for m in mini_kpis
    )
    bar_rows = []
    for b in bars:
        pct = max(6, min(100, int(b.get("fill_pct", 50))))
        col = _esc(b.get("color", "#ef5f6d"))
        bar_rows.append(
            '<div class="db-bar-row">'
            f'  <div class="db-bar-lbl">{_esc(b.get("label", ""))}</div>'
            f'  <div class="db-bar-track"><div class="db-bar-fill" style="width:{pct}%;background:{col};"></div></div>'
            f'  <div class="db-bar-val" style="color:{col};">{_esc(b.get("value", ""))}</div>'
            "</div>"
        )
    tl_html = ""
    if timeline:
        steps = "".join(
            '<div class="db-tl-step">'
            f'  <div class="db-tl-badge">{_esc(t.get("badge", ""))}</div>'
            f'  <div class="db-tl-main">{_esc(t.get("heading", ""))}</div>'
            f'  <div class="db-tl-sub">{_esc(t.get("detail", ""))}</div>'
            "</div>"
            for t in timeline
        )
        tl_html = f'<div class="db-timeline">{steps}</div>'

    return (
        f'<section class="slide layout-data-bars" data-output="{_esc(item["output"])}" data-index="{idx}">'
        '  <div class="slide-inner db-inner">'
        '    <div class="db-top-bar">'
        '      <div>'
        f'        <div class="db-kicker">{kicker}</div>'
        f'        <h1 class="db-h1">{title}</h1>'
        "      </div>"
        f"      {source_html}"
        "    </div>"
        '    <div class="db-main-grid">'
        '      <div class="db-left-col">'
        '        <div class="db-hero-kpi">'
        f'          <div class="db-kpi-tag">{_esc(hero.get("label", ""))}</div>'
        f'          <div class="db-kpi-num">{_esc(hero.get("value", ""))}<span>{_esc(hero.get("unit", ""))}</span></div>'
        f'          <div class="db-kpi-desc">{_esc(hero.get("desc", ""))}</div>'
        "        </div>"
        f'        <div class="db-sub-kpis">{mini_html}</div>'
        "      </div>"
        '      <div class="db-right-col">'
        '        <div class="db-chart-card">'
        '          <div>'
        f'            <div class="db-chart-title">{_esc(item.get("chart_title", "核心指标变化对比"))}</div>'
        f'            <div class="db-chart-sub">{_esc(item.get("chart_sub", ""))}</div>'
        "          </div>"
        f'          <div class="db-bars">{"".join(bar_rows)}</div>'
        "        </div>"
        f"        {tl_html}"
        "      </div>"
        "    </div>"
        f'    <footer class="db-footer"><span>{footnote}</span><span>循证科普图解</span></footer>'
        "  </div>"
        "</section>"
    )


def _render_photo_compare_slide(item: dict[str, Any], idx: int, search_dirs: list[Path], allow_missing: bool) -> str:
    """V2 Real action photo comparison (wrong vs right) + bottom guardrail strip."""
    left_uri = _resolve_img_uri(str(item.get("left_image", "")), search_dirs, allow_missing)
    right_uri = _resolve_img_uri(str(item.get("right_image", "")), search_dirs, allow_missing)
    left_pos = _esc(item.get("left_position", "center 20%"))
    right_pos = _esc(item.get("right_position", "center 20%"))
    kicker = _esc(item.get("kicker", "动作标尺与防伤底线"))
    title = _esc(item.get("title", ""))
    pill = _esc(item.get("pill", ""))
    badge_pos = str(item.get("badge_position", "bottom-left"))
    badge_cls = "pc-badge-bottom" if badge_pos == "bottom-left" else "pc-badge-top"
    is_light = str(item.get("surface", "dark")).lower() == "light"
    left_bg = _esc(item.get("left_bg", "#faf1ef"))
    right_bg = _esc(item.get("right_bg", "#f1f6f1"))
    slide_cls = "slide layout-photo-compare pc-light" if is_light else "slide layout-photo-compare"
    bad_title_col = "#d64253" if is_light else "#fca5a5"
    good_title_col = "#068472" if is_light else "#86efac"
    left_wrap_style = f' style="background:{left_bg};"' if is_light else ""
    right_wrap_style = f' style="background:{right_bg};"' if is_light else ""
    rules = item.get("rules", [])[:4]
    rules_html = "".join(
        '<div class="pc-rule">'
        f'  <div class="pc-rule-num">{_esc(r.get("label", ""))}</div>'
        f'  <div class="pc-rule-txt">{_esc(r.get("text", ""))}</div>'
        "</div>"
        for r in rules
    )
    pill_html = f'<div class="pc-pill">{pill}</div>' if pill else ""
    return (
        f'<section class="{slide_cls}" data-output="{_esc(item["output"])}" data-index="{idx}">'
        '  <div class="slide-inner pc-inner">'
        '    <div class="pc-header">'
        '      <div>'
        f'        <div class="pc-kicker">{kicker}</div>'
        f'        <h1 class="pc-h1">{title}</h1>'
        "      </div>"
        f"      {pill_html}"
        "    </div>"
        '    <div class="pc-grid">'
        '      <div class="pc-panel pc-panel-bad">'
        f'        <div class="pc-photo-wrap"{left_wrap_style}>'
        f'          <img src="{_esc(left_uri)}" style="object-position:{left_pos};" />'
        f'          <div class="pc-badge pc-badge-bad {badge_cls}">✕ {_esc(item.get("left_badge", "常见误区"))}</div>'
        "        </div>"
        '        <div class="pc-panel-body">'
        f'          <div class="pc-pt" style="color:{bad_title_col};">{_esc(item.get("left_heading", ""))}</div>'
        f'          <div class="pc-pd">{_esc(item.get("left_detail", ""))}</div>'
        "        </div>"
        "      </div>"
        '      <div class="pc-panel pc-panel-good">'
        f'        <div class="pc-photo-wrap"{right_wrap_style}>'
        f'          <img src="{_esc(right_uri)}" style="object-position:{right_pos};" />'
        f'          <div class="pc-badge pc-badge-good {badge_cls}">✓ {_esc(item.get("right_badge", "稳妥做法"))}</div>'
        "        </div>"
        '        <div class="pc-panel-body">'
        f'          <div class="pc-pt" style="color:{good_title_col};">{_esc(item.get("right_heading", ""))}</div>'
        f'          <div class="pc-pd">{_esc(item.get("right_detail", ""))}</div>'
        "        </div>"
        "      </div>"
        "    </div>"
        f'    <div class="pc-rules" style="grid-template-columns:repeat({max(2, len(rules))}, 1fr);">{rules_html}</div>'
        "  </div>"
        "</section>"
    )


def _render_callout_diagram_slide(item: dict[str, Any], idx: int, search_dirs: list[Path], allow_missing: bool) -> str:
    """V3 Studio anatomy or BioRender-style medical cross-section with precision SVG callout pointers."""
    bg_uri = _resolve_img_uri(str(item.get("image", "")), search_dirs, allow_missing)
    bg_color = _esc(item.get("bg", "#f7f6f2"))
    title = _esc(item.get("title", ""))
    title_hl = _esc(item.get("title_hl", ""))
    hl_color = _esc(item.get("accent", "#0f766e"))
    tag = _esc(item.get("tag", ""))
    bottom_main = _esc(item.get("bottom_main", ""))
    bottom_sub = _esc(item.get("bottom_sub", "医学科普示意 · 不替代临床诊疗"))

    svg_parts: list[str] = []
    guide_x = item.get("guide_x")
    if guide_x is not None:
        gx = int(guide_x)
        svg_parts.append(
            f'<line x1="{gx}" y1="60" x2="{gx}" y2="1020" stroke="{hl_color}" stroke-width="5" stroke-dasharray="14 10" opacity="0.9"/>'
        )
    cards_html: list[str] = []
    for c in item.get("callouts", [])[:6]:
        ccol = _esc(c.get("color", hl_color))
        if "x" in c and "y" in c:
            cx, cy = int(c["x"]), int(c["y"])
            svg_parts.append(f'<circle cx="{cx}" cy="{cy}" r="11" fill="{ccol}" stroke="#ffffff" stroke-width="4"/>')
        if c.get("polyline"):
            svg_parts.append(
                f'<polyline points="{_esc(c["polyline"])}" fill="none" stroke="{ccol}" stroke-width="4"/>'
            )
        pos_css = []
        if "box_left" in c:
            pos_css.append(f'left:{int(c["box_left"])}px;')
        if "box_right" in c:
            pos_css.append(f'right:{int(c["box_right"])}px;')
        if "box_top" in c:
            pos_css.append(f'top:{int(c["box_top"])}px;')
        pos_css.append(f'width:{int(c.get("box_width", 470))}px;')
        ckicker = _esc(c.get("kicker", ""))
        ck_html = f'<div class="cd-ck" style="color:{ccol};">{ckicker}</div>' if ckicker else ""
        cards_html.append(
            f'<div class="cd-card" style="{"".join(pos_css)}border-top:6px solid {ccol};">'
            f"  {ck_html}"
            f'  <div class="cd-ct">{_esc(c.get("heading", ""))}</div>'
            f'  <div class="cd-cb">{_esc(c.get("detail", ""))}</div>'
            "</div>"
        )

    title_hl_html = f'<span style="color:{hl_color};">{title_hl}</span>' if title_hl else ""
    tag_html = f'<div class="cd-tag">{tag}</div>' if tag else ""
    bottom_html = (
        '<div class="cd-bottom">'
        f'  <div class="cd-bb-main">{bottom_main}</div>'
        f'  <div class="cd-bb-sub">{bottom_sub}</div>'
        "</div>"
        if bottom_main
        else ""
    )
    return (
        f'<section class="slide layout-callout-diagram" data-output="{_esc(item["output"])}" data-index="{idx}" style="background:{bg_color};">'
        f'  <img class="cd-bg" src="{_esc(bg_uri)}" />'
        f'  <svg class="cd-svg" viewBox="0 0 1920 1080">{"".join(svg_parts)}</svg>'
        '  <div class="cd-header">'
        f'    <h1 class="cd-h1">{title}{title_hl_html}</h1>'
        f"    {tag_html}"
        "  </div>"
        f'  {"".join(cards_html)}'
        f"  {bottom_html}"
        "</section>"
    )


def _render_macro_split_slide(item: dict[str, Any], idx: int, search_dirs: list[Path], allow_missing: bool) -> str:
    """V3 Non-person luxury macro dosage/food split comparison."""
    bg_uri = _resolve_img_uri(str(item.get("image", "")), search_dirs, allow_missing)
    kicker = _esc(item.get("kicker", "实物分层对照"))
    title = _esc(item.get("title", ""))
    pill = _esc(item.get("pill", ""))
    left = item.get("left", {})
    right = item.get("right", {})
    pill_html = f'<div class="ms-pill">{pill}</div>' if pill else ""
    return (
        f'<section class="slide layout-macro-split" data-output="{_esc(item["output"])}" data-index="{idx}">'
        f'  <img class="ms-bg" src="{_esc(bg_uri)}" />'
        '  <div class="ms-top-scrim"></div>'
        '  <div class="ms-bot-scrim"></div>'
        '  <div class="ms-divider"></div>'
        '  <div class="ms-header">'
        '    <div>'
        f'      <div class="ms-kicker">{kicker}</div>'
        f'      <h1 class="ms-h1">{title}</h1>'
        "    </div>"
        f"    {pill_html}"
        "  </div>"
        f'  <div class="ms-badge ms-left-b">{_esc(left.get("badge", ""))}</div>'
        f'  <div class="ms-badge ms-right-b">{_esc(right.get("badge", ""))}</div>'
        '  <div class="ms-bottom-grid">'
        '    <div class="ms-box" style="border-left:7px solid #14b8a6;">'
        f'      <div class="ms-bt" style="color:#5eead4;">{_esc(left.get("heading", ""))}</div>'
        f'      <div class="ms-bd">{_esc(left.get("detail", ""))}</div>'
        "    </div>"
        '    <div class="ms-box" style="border-left:7px solid #f97316;">'
        f'      <div class="ms-bt" style="color:#fdba74;">{_esc(right.get("heading", ""))}</div>'
        f'      <div class="ms-bd">{_esc(right.get("detail", ""))}</div>'
        "    </div>"
        "  </div>"
        "</section>"
    )


def build_html(
    spec: dict[str, Any],
    *,
    search_dirs: list[Path] | None = None,
    allow_missing_images: bool = False,
) -> str:
    palette_id = spec.get("palette", "warm-paper")
    p = PALETTES[palette_id]
    dirs = search_dirs or [PROJECT_ROOT]
    slides: list[str] = []

    for idx, item in enumerate(spec.get("items", []), start=1):
        kind = item["type"]
        if kind == "data-bars":
            slides.append(_render_data_bars_slide(item, idx))
            continue
        if kind == "photo-compare":
            slides.append(_render_photo_compare_slide(item, idx, dirs, allow_missing_images))
            continue
        if kind == "callout-diagram":
            slides.append(_render_callout_diagram_slide(item, idx, dirs, allow_missing_images))
            continue
        if kind == "macro-split":
            slides.append(_render_macro_split_slide(item, idx, dirs, allow_missing_images))
            continue

        kicker = _esc(item.get("kicker", ""))
        title = _esc(item.get("title", ""))
        footnote = _esc(item.get("footnote", "健康科普图解 · 供日常理解与自查参考"))
        kicker_html = f'<div class="kicker">{kicker}</div>' if kicker else ""

        if kind == "triage":
            body_html = _render_triage(item)
        elif kind == "compare":
            body_html = _render_compare(item)
        elif kind == "steps":
            body_html = _render_steps(item)
        else:
            body_html = _render_rhythm(item, p)

        slides.append(
            f'<section class="slide layout-{kind}" data-output="{_esc(item["output"])}" data-index="{idx}">'
            '  <div class="bg-grid" aria-hidden="true"></div>'
            '  <div class="slide-inner">'
            '    <header class="slide-header">'
            f"      {kicker_html}"
            f'      <h1 class="slide-title">{title}</h1>'
            "    </header>"
            f'    <div class="slide-body">{body_html}</div>'
            f'    <footer class="slide-footer"><span>{footnote}</span><span>循证科普图示</span></footer>'
            "  </div>"
            "</section>"
        )

    css = f"""
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      background: #111;
      font-family: "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    .canvas-stack {{
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 40px;
      padding: 20px 0 60px;
    }}
    .slide {{
      width: 1920px;
      height: 1080px;
      position: relative;
      overflow: hidden;
      background: {p["bg"]};
      color: {p["text"]};
      flex-shrink: 0;
    }}
    .bg-grid {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      background:
        linear-gradient({p["grid"]} 1px, transparent 1px),
        linear-gradient(90deg, {p["grid"]} 1px, transparent 1px);
      background-size: 64px 64px;
    }}
    .slide-inner {{
      position: relative;
      z-index: 1;
      width: 100%;
      height: 100%;
      padding: 58px 76px 44px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 32px;
    }}
    .slide-header {{
      display: flex;
      flex-direction: column;
      gap: 16px;
    }}
    .kicker {{
      display: inline-flex;
      align-self: flex-start;
      padding: 8px 22px;
      border-radius: 999px;
      background: {p["accent_soft"]};
      color: {p["accent"]};
      border: 2px solid {p["border"]};
      font-size: 28px;
      font-weight: 800;
    }}
    .slide-title {{
      font-size: 58px;
      font-weight: 800;
      line-height: 1.2;
      color: {p["text"]};
      letter-spacing: -0.01em;
    }}
    .slide-body {{
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 28px;
    }}
    .triage-grid, .steps-grid {{
      flex: 1;
      display: grid;
      gap: 32px;
    }}
    .triage-cols-2, .steps-cols-2 {{ grid-template-columns: repeat(2, 1fr); }}
    .triage-cols-3, .steps-cols-3 {{ grid-template-columns: repeat(3, 1fr); }}
    .triage-cols-4, .steps-cols-4 {{ grid-template-columns: repeat(4, 1fr); }}
    .triage-card, .compare-card, .step-card, .node-card {{
      background: {p["surface"]};
      border: 2.5px solid {p["border"]};
      border-radius: 26px;
      padding: 40px 38px;
      display: flex;
      flex-direction: column;
      justify-content: center;
      gap: 24px;
      box-shadow: 0 12px 28px rgba(0, 0, 0, 0.04);
    }}
    .tone-border-danger {{ border-top: 10px solid {p["danger"]}; }}
    .tone-border-warn {{ border-top: 10px solid {p["warn"]}; }}
    .tone-border-ok {{ border-top: 10px solid {p["ok"]}; }}
    .tone-border-accent {{ border-top: 10px solid {p["accent"]}; }}
    .pill {{
      display: inline-flex;
      align-self: flex-start;
      padding: 8px 20px;
      border-radius: 12px;
      font-size: 27px;
      font-weight: 800;
    }}
    .tone-pill-danger {{ background: {p["danger_soft"]}; color: {p["danger"]}; }}
    .tone-pill-warn {{ background: {p["warn_soft"]}; color: {p["warn"]}; }}
    .tone-pill-ok {{ background: {p["ok_soft"]}; color: {p["ok"]}; }}
    .tone-pill-accent {{ background: {p["accent_soft"]}; color: {p["accent"]}; }}
    .col-heading {{
      font-size: 40px;
      font-weight: 800;
      line-height: 1.28;
      color: {p["text"]};
    }}
    .point-list {{
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 24px;
    }}
    .point-list li {{
      font-size: 33px;
      line-height: 1.5;
      color: {p["muted"]};
      font-weight: 600;
      padding-left: 28px;
      position: relative;
    }}
    .point-list li::before {{
      content: "•";
      position: absolute;
      left: 0;
      color: {p["accent"]};
      font-weight: 900;
    }}
    .compare-grid {{
      flex: 1;
      display: grid;
      grid-template-columns: 1fr 110px 1fr;
      gap: 24px;
      align-items: stretch;
    }}
    .vs-divider {{
      align-self: center;
      justify-self: center;
      width: 96px;
      height: 96px;
      border-radius: 999px;
      background: {p["surface_alt"]};
      border: 3px solid {p["border"]};
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 32px;
      font-weight: 900;
      color: {p["accent"]};
    }}
    .step-badge {{
      min-width: 82px;
      width: fit-content;
      height: 76px;
      padding: 0 24px;
      border-radius: 20px;
      background: {p["accent"]};
      color: #ffffff;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-size: 34px;
      font-weight: 900;
      white-space: nowrap;
    }}
    .step-detail {{
      font-size: 30px;
      line-height: 1.52;
      color: {p["muted"]};
      font-weight: 600;
    }}
    .wave-panel {{
      background: {p["surface"]};
      border: 2.5px solid {p["border"]};
      border-radius: 26px;
      padding: 26px 36px;
    }}
    .nodes-grid {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 28px;
      flex: 1;
    }}
    .node-heading {{
      font-size: 35px;
      font-weight: 800;
      color: {p["text"]};
    }}
    .node-detail {{
      font-size: 28px;
      line-height: 1.48;
      color: {p["muted"]};
      font-weight: 600;
    }}
    .summary-strip {{
      background: {p["surface_alt"]};
      border-left: 10px solid {p["accent"]};
      border-radius: 18px;
      padding: 22px 32px;
      font-size: 30px;
      font-weight: 700;
      color: {p["text"]};
    }}
    .slide-footer {{
      border-top: 2px solid {p["border"]};
      padding-top: 18px;
      display: flex;
      justify-content: space-between;
      font-size: 26px;
      font-weight: 600;
      color: {p["muted"]};
    }}
    /* V2 data-bars */
    .layout-data-bars {{ background: #f6f4ef; color: #18181b; }}
    .db-inner {{ padding: 60px 78px 48px; gap: 28px; }}
    .db-top-bar {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 3px solid #18181b; padding-bottom: 22px; }}
    .db-kicker {{ font-size: 24px; font-weight: 800; color: #ef5f6d; letter-spacing: 0.1em; margin-bottom: 8px; }}
    .db-h1 {{ font-size: 54px; font-weight: 900; color: #18181b; letter-spacing: -0.02em; }}
    .db-source {{ background: #18181b; color: #f6f4ef; font-size: 22px; font-weight: 700; padding: 12px 24px; border-radius: 999px; white-space: nowrap; }}
    .db-main-grid {{ display: grid; grid-template-columns: 580px 1fr; gap: 44px; flex: 1; min-height: 0; }}
    .db-left-col {{ display: flex; flex-direction: column; gap: 22px; }}
    .db-hero-kpi {{ flex: 1; background: #0d2b27; color: #ffffff; border-radius: 28px; padding: 38px 40px; display: flex; flex-direction: column; justify-content: space-between; }}
    .db-kpi-tag {{ font-size: 24px; color: #ef5f6d; font-weight: 700; }}
    .db-kpi-num {{ font-size: 112px; font-weight: 900; color: #ffffff; line-height: 1; letter-spacing: -0.03em; }}
    .db-kpi-num span {{ font-size: 44px; color: #ef5f6d; margin-left: 6px; }}
    .db-kpi-desc {{ font-size: 24px; color: #d4d4d8; line-height: 1.5; }}
    .db-sub-kpis {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
    .db-mini {{ background: #ffffff; border: 2px solid #e4e2dc; border-radius: 22px; padding: 24px 26px; }}
    .db-mini-num {{ font-size: 52px; font-weight: 900; line-height: 1.1; }}
    .db-mini-lbl {{ font-size: 21px; color: #52525b; font-weight: 600; margin-top: 8px; }}
    .db-right-col {{ display: flex; flex-direction: column; gap: 24px; }}
    .db-chart-card {{ flex: 1; background: #ffffff; border: 2px solid #e4e2dc; border-radius: 28px; padding: 34px 42px; display: flex; flex-direction: column; justify-content: space-between; }}
    .db-chart-title {{ font-size: 32px; font-weight: 800; color: #18181b; }}
    .db-chart-sub {{ font-size: 21px; color: #71717a; margin-top: 6px; }}
    .db-bars {{ display: flex; flex-direction: column; gap: 24px; margin-top: 18px; }}
    .db-bar-row {{ display: grid; grid-template-columns: 230px 1fr 130px; align-items: center; gap: 20px; }}
    .db-bar-lbl {{ font-size: 26px; font-weight: 700; color: #27272a; }}
    .db-bar-track {{ height: 38px; background: #f1efe9; border-radius: 12px; overflow: hidden; }}
    .db-bar-fill {{ height: 100%; border-radius: 12px; }}
    .db-bar-val {{ font-size: 32px; font-weight: 900; text-align: right; }}
    .db-timeline {{ background: #fff5f6; border: 2px solid #f9c6cc; border-radius: 24px; padding: 24px 34px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 22px; }}
    .db-tl-step {{ display: flex; flex-direction: column; gap: 6px; }}
    .db-tl-badge {{ font-size: 20px; font-weight: 800; color: #d64253; }}
    .db-tl-main {{ font-size: 25px; font-weight: 800; color: #18181b; }}
    .db-tl-sub {{ font-size: 20px; color: #52525b; }}
    .db-footer {{ display: flex; justify-content: space-between; font-size: 21px; color: #71717a; font-weight: 600; }}
    /* V2 photo-compare */
    .layout-photo-compare {{ background: #141619; color: #ffffff; }}
    .pc-inner {{ padding: 52px 70px 44px; gap: 26px; }}
    .pc-header {{ display: flex; justify-content: space-between; align-items: flex-end; }}
    .pc-kicker {{ font-size: 24px; font-weight: 800; color: #ef5f6d; letter-spacing: 0.08em; margin-bottom: 6px; }}
    .pc-h1 {{ font-size: 50px; font-weight: 900; color: #ffffff; }}
    .pc-pill {{ background: #27272a; border: 1.5px solid #3f3f46; color: #e4e4e7; font-size: 22px; font-weight: 700; padding: 12px 24px; border-radius: 999px; white-space: nowrap; }}
    .pc-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 34px; flex: 1; min-height: 0; }}
    .pc-panel {{ background: #1e2126; border-radius: 26px; overflow: hidden; display: flex; flex-direction: column; border: 2px solid #2e333b; }}
    .pc-panel-bad {{ border-color: rgba(239,95,109,0.55); }}
    .pc-panel-good {{ border-color: rgba(6,132,114,0.55); }}
    .pc-photo-wrap {{ position: relative; height: 505px; overflow: hidden; }}
    .pc-photo-wrap img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .pc-badge {{ position: absolute; left: 24px; padding: 10px 24px; border-radius: 12px; font-size: 28px; font-weight: 900; color: #fff; box-shadow: 0 8px 20px rgba(0,0,0,0.35); }}
    .pc-badge-top {{ top: 22px; }}
    .pc-badge-bottom {{ bottom: 20px; }}
    .pc-badge-bad {{ background: #ef5f6d; }}
    .pc-badge-good {{ background: #068472; }}
    .pc-panel-body {{ padding: 24px 30px; display: flex; flex-direction: column; gap: 12px; flex: 1; justify-content: center; }}
    .pc-pt {{ font-size: 32px; font-weight: 800; }}
    .pc-pd {{ font-size: 23px; color: #cbd5e1; line-height: 1.48; }}
    .pc-rules {{ display: grid; gap: 20px; }}
    .pc-rule {{ background: #20242a; border-left: 6px solid #ef5f6d; border-radius: 14px; padding: 16px 22px; }}
    .pc-rule-num {{ font-size: 20px; font-weight: 800; color: #ef5f6d; }}
    .pc-rule-txt {{ font-size: 22px; font-weight: 700; color: #f8fafc; margin-top: 4px; }}
    /* V4 Bright Light-Paper Photo Compare (for Dingxiang-style medical illustrations) */
    .pc-light {{ background: #f6f4ef; color: #18181b; }}
    .pc-light .pc-kicker {{ color: #ef5f6d; }}
    .pc-light .pc-h1 {{ color: #18181b; }}
    .pc-light .pc-pill {{ background: #18181b; border-color: #18181b; color: #fafaf9; }}
    .pc-light .pc-panel {{ background: #ffffff; border: 2px solid #e4e2dc; box-shadow: 0 10px 26px rgba(24,24,27,0.05); }}
    .pc-light .pc-panel-bad {{ border-color: #f9c6cc; }}
    .pc-light .pc-panel-good {{ border-color: #cbe7e2; }}
    .pc-light .pc-photo-wrap {{ padding: 12px 16px 76px; }}
    .pc-light .pc-photo-wrap img {{ object-fit: contain; }}
    .pc-light .pc-pd {{ color: #52525b; }}
    .pc-light .pc-rule {{ background: #ffffff; border: 1.5px solid #e4e2dc; border-left: 6px solid #ef5f6d; }}
    .pc-light .pc-rule-num {{ color: #d64253; }}
    .pc-light .pc-rule-txt {{ color: #18181b; }}
    /* V3 callout-diagram */
    .cd-bg {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
    .cd-svg {{ position: absolute; inset: 0; width: 1920px; height: 1080px; pointer-events: none; z-index: 2; }}
    .cd-header {{ position: absolute; top: 42px; left: 72px; right: 72px; z-index: 3; display: flex; justify-content: space-between; align-items: center; }}
    .cd-h1 {{ font-size: 48px; font-weight: 900; color: #1c1917; }}
    .cd-tag {{ background: rgba(231,229,224,0.92); color: #44403c; font-size: 22px; font-weight: 800; padding: 10px 24px; border-radius: 999px; }}
    .cd-card {{ position: absolute; z-index: 3; background: rgba(255,255,255,0.93); border: 2px solid #e7e5e0; border-radius: 20px; padding: 20px 24px; box-shadow: 0 10px 24px rgba(28,25,23,0.07); }}
    .cd-ck {{ font-size: 20px; font-weight: 800; letter-spacing: 0.05em; margin-bottom: 6px; }}
    .cd-ct {{ font-size: 28px; font-weight: 900; color: #1c1917; margin-bottom: 6px; }}
    .cd-cb {{ font-size: 21px; color: #57534e; line-height: 1.48; font-weight: 500; }}
    .cd-bottom {{ position: absolute; left: 72px; right: 72px; bottom: 38px; z-index: 3; background: #1c1917; color: #fafaf9; border-radius: 18px; padding: 20px 34px; display: flex; justify-content: space-between; align-items: center; }}
    .cd-bb-main {{ font-size: 24px; font-weight: 700; }}
    .cd-bb-sub {{ font-size: 20px; color: #a8a29e; }}
    /* V3 macro-split */
    .layout-macro-split {{ background: #1e2124; color: #ffffff; }}
    .ms-bg {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
    .ms-top-scrim {{ position: absolute; top: 0; left: 0; right: 0; height: 290px; background: linear-gradient(180deg, rgba(16,18,21,0.88) 0%, rgba(16,18,21,0.45) 65%, rgba(16,18,21,0) 100%); }}
    .ms-bot-scrim {{ position: absolute; bottom: 0; left: 0; right: 0; height: 260px; background: linear-gradient(0deg, rgba(16,18,21,0.92) 0%, rgba(16,18,21,0.5) 68%, rgba(16,18,21,0) 100%); }}
    .ms-divider {{ position: absolute; left: 50%; top: 205px; bottom: 185px; width: 3px; background: linear-gradient(180deg, rgba(255,255,255,0), rgba(255,255,255,0.45), rgba(255,255,255,0)); }}
    .ms-header {{ position: absolute; top: 44px; left: 72px; right: 72px; z-index: 3; display: flex; justify-content: space-between; align-items: flex-end; }}
    .ms-kicker {{ font-size: 24px; font-weight: 800; color: #38bdf8; letter-spacing: 0.1em; margin-bottom: 8px; }}
    .ms-h1 {{ font-size: 54px; font-weight: 900; color: #ffffff; }}
    .ms-pill {{ background: rgba(255,255,255,0.12); border: 1.5px solid rgba(255,255,255,0.28); color: #f4f4f5; font-size: 22px; font-weight: 700; padding: 12px 24px; border-radius: 999px; white-space: nowrap; }}
    .ms-badge {{ position: absolute; top: 215px; z-index: 3; padding: 12px 28px; border-radius: 14px; font-size: 32px; font-weight: 900; color: #ffffff; }}
    .ms-left-b {{ left: 72px; background: #0f766e; }}
    .ms-right-b {{ left: 1015px; background: #ea580c; }}
    .ms-bottom-grid {{ position: absolute; left: 72px; right: 72px; bottom: 42px; z-index: 3; display: grid; grid-template-columns: 1fr 1fr; gap: 56px; }}
    .ms-box {{ background: rgba(24,27,31,0.88); border: 1.5px solid rgba(255,255,255,0.16); border-radius: 20px; padding: 24px 30px; }}
    .ms-bt {{ font-size: 29px; font-weight: 900; margin-bottom: 8px; }}
    .ms-bd {{ font-size: 22px; color: #e4e4e7; line-height: 1.5; }}
    """

    return (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        "  <title>16:9 科普图解渲染</title>\n"
        f"  <style>{css}</style>\n"
        "</head>\n"
        "<body>\n"
        f'  <main class="canvas-stack">{"".join(slides)}</main>\n'
        "</body>\n"
        "</html>\n"
    )


_PLAYWRIGHT_JS = r"""
const { chromium } = require('playwright');
const path = require('path');

(async () => {
  const [htmlPath, outDir, countStr] = process.argv.slice(2);
  const count = Math.max(1, parseInt(countStr, 10) || 1);
  const viewportHeight = Math.max(1200, count * 1160 + 200);

  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 2040, height: viewportHeight },
      deviceScaleFactor: 1,
    });
    await page.goto('file://' + path.resolve(htmlPath), { waitUntil: 'load', timeout: 30000 });
    await page.evaluate(async () => { await document.fonts.ready; });
    await page.waitForTimeout(250);

    const slides = await page.$$('.slide');
    const results = [];
    for (let i = 0; i < slides.length; i++) {
      const info = await page.evaluate((idx) => {
        const el = document.querySelectorAll('.slide')[idx];
        const r = el.getBoundingClientRect();
        const inner = el.querySelector('.slide-inner');
        const overflow =
          el.scrollHeight > el.clientHeight + 1 ||
          el.scrollWidth > el.clientWidth + 1 ||
          (inner ? inner.scrollHeight > inner.clientHeight + 1 : false);
        return {
          output: el.getAttribute('data-output'),
          x: Math.round(r.x),
          y: Math.round(r.y),
          width: Math.round(r.width),
          height: Math.round(r.height),
          overflow,
        };
      }, i);
      const outPng = path.join(outDir, info.output);
      await page.screenshot({
        path: outPng,
        clip: { x: info.x, y: info.y, width: 1920, height: 1080 },
      });
      results.push({
        file: info.output,
        width: info.width,
        height: info.height,
        overflow: info.overflow,
      });
    }
    console.log(JSON.stringify(results));
  } finally {
    await browser.close();
  }
})();
"""


def render_infographics(
    spec: dict[str, Any],
    out_dir: Path,
    *,
    search_dirs: list[Path] | None = None,
) -> list[dict[str, Any]]:
    """Render all 16:9 infographic slides in spec to out_dir."""
    errors = validate_spec(spec)
    if errors:
        raise ValueError("\n".join(errors))

    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    dirs = list(search_dirs or [])
    for candidate in (out_dir, PROJECT_ROOT):
        if candidate not in dirs:
            dirs.append(candidate)
    html_doc = build_html(spec, search_dirs=dirs)

    env = os.environ.copy()
    existing_np = env.get("NODE_PATH", "")
    if DEFAULT_NODE_PATH.is_dir():
        env["NODE_PATH"] = (
            f"{DEFAULT_NODE_PATH}{os.pathsep}{existing_np}" if existing_np else str(DEFAULT_NODE_PATH)
        )

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp_dir = Path(tmp_str)
        html_path = tmp_dir / "infographics.html"
        html_path.write_text(html_doc, encoding="utf-8")
        js_path = tmp_dir / "render.js"
        js_path.write_text(_PLAYWRIGHT_JS, encoding="utf-8")

        proc = subprocess.run(
            ["node", str(js_path), str(html_path), str(out_dir), str(len(spec["items"]))],
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"16:9 图解渲染失败：\n{proc.stderr.strip() or proc.stdout.strip()}")

        return json.loads(proc.stdout.strip().splitlines()[-1])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, nargs="?", help="Path to infographic JSON spec")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output article directory")
    parser.add_argument("--dry-run", action="store_true", help="Validate spec and build HTML without Chrome")
    parser.add_argument("--example", action="store_true", help="Print an example infographic JSON spec")
    args = parser.parse_args(argv)

    if args.example:
        print(json.dumps(EXAMPLE_SPEC, ensure_ascii=False, indent=2))
        return 0

    if not args.spec or not args.spec.is_file():
        print("ERROR: 请提供有效的图解配置 JSON 文件路径（或运行 --example 查看模板）", file=sys.stderr)
        return 1

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    if args.dry_run:
        errors = validate_spec(spec)
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        build_html(spec, search_dirs=[args.spec.parent.resolve(), PROJECT_ROOT], allow_missing_images=True)
        print("OK")
        return 0

    out_dir = (args.out_dir or args.spec.parent).resolve()
    try:
        results = render_infographics(spec, out_dir, search_dirs=[out_dir, args.spec.parent.resolve(), PROJECT_ROOT])
    except (ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    overflowed = [r for r in results if r["overflow"]]
    print(f"✓ 已渲染 {len(results)} 张 1920×1080 高清中文图解至 {out_dir}")
    if overflowed:
        print(f"WARNING: 存在溢出页面：{json.dumps(overflowed, ensure_ascii=False)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
