#!/usr/bin/env python3
"""Render crisp 1920x1080 (16:9) Simplified Chinese scientific infographics via Playwright Chrome.

Use this tool for structured diagrams (triage cards, side-by-side comparisons, step flows,
and rhythm/waveform charts) where crisp typography, zero typos, zero English leakage,
and thumbnail legibility outperform diffusion image generation.
"""

from __future__ import annotations

import argparse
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

from ocr_check import find_english_tokens

DEFAULT_NODE_PATH = (
    PROJECT_ROOT / ".agents" / "skills" / "guizang-social-card-skill" / "node_modules"
)

PALETTES: dict[str, dict[str, str]] = {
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

SUPPORTED_TYPES = ("triage", "compare", "steps", "rhythm")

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


def _collect_copy_strings(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in {"output", "type", "palette", "tone", "mode"}:
                continue
            out.extend(_collect_copy_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_collect_copy_strings(item))
    return out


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


def build_html(spec: dict[str, Any]) -> str:
    palette_id = spec.get("palette", "warm-paper")
    p = PALETTES[palette_id]
    slides: list[str] = []

    for idx, item in enumerate(spec.get("items", []), start=1):
        kind = item["type"]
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
      width: 82px;
      height: 82px;
      border-radius: 20px;
      background: {p["accent"]};
      color: #ffffff;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 36px;
      font-weight: 900;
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


def render_infographics(spec: dict[str, Any], out_dir: Path) -> list[dict[str, Any]]:
    """Render all 16:9 infographic slides in spec to out_dir."""
    errors = validate_spec(spec)
    if errors:
        raise ValueError("\n".join(errors))

    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    html_doc = build_html(spec)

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
        build_html(spec)
        print("OK")
        return 0

    out_dir = (args.out_dir or args.spec.parent).resolve()
    try:
        results = render_infographics(spec, out_dir)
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
