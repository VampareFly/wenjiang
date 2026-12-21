#!/usr/bin/env python3
"""Compose high-CTR WeChat (2.35:1) and Toutiao (16:9) covers from clean photography + crisp Chinese overlays.

Separates visual generation into two reliable layers:
1. AI generates clean, close-up, authentic photography or anatomical art (zero baked-in text).
2. Playwright Chrome composites crisp Simplified Chinese headlines, stat badges, and Red/Green
   split-frame contrasts with guaranteed zero typos, zero English leakage, and thumbnail legibility.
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

SUPPORTED_MODES = (
    "hero-callout",
    "magazine-left",
    "toutiao-hook",
    "toutiao-stat",
    "split-compare",
    "anatomy-spotlight",
)

PRESET_SIZES: dict[str, tuple[int, int]] = {
    "wechat": (1800, 766),
    "toutiao": (1376, 768),
}


def _esc(val: Any) -> str:
    return html.escape(str(val or "").strip())


def _img_to_data_uri(img_path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(img_path))
    mime = mime or "image/png"
    b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _resolve_img(src: str, search_dirs: list[Path]) -> Path:
    p = Path(src)
    if p.is_absolute() and p.exists():
        return p
    for base in search_dirs:
        cand = base / src
        if cand.exists():
            return cand
    raise FileNotFoundError(f"找不到底图文件：{src}")


def _collect_copy(item: dict[str, Any]) -> list[str]:
    chunks: list[str] = []
    for k in (
        "kicker",
        "eyebrow",
        "headline",
        "headline_hl",
        "subline",
        "stat_badge",
        "stat_big",
        "stat_lbl",
        "metric_num",
        "metric_txt",
        "corner_badge",
        "left_badge",
        "left_label",
        "right_badge",
        "right_label",
        "center_tag",
        "bottom_bar",
    ):
        if item.get(k):
            chunks.append(str(item[k]))
    for tag in item.get("tags", []) or []:
        chunks.append(str(tag))
    return chunks


def validate_spec(spec: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    items = spec.get("items")
    if not isinstance(items, list) or not items:
        return ["spec.items 必须为非空数组"]
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append(f"第 {idx} 项必须为对象")
            continue
        if not str(item.get("output", "")).strip():
            errors.append(f"第 {idx} 项缺少 output")
        mode = item.get("mode")
        if mode not in SUPPORTED_MODES:
            errors.append(f"第 {idx} 项不支持的 mode: {mode}（可选：{', '.join(SUPPORTED_MODES)}）")
        english = find_english_tokens(_collect_copy(item))
        if english:
            errors.append(f"第 {idx} 项（{item.get('output')}）包含英文字符：{', '.join(english)}")
    return errors


def _render_hero_callout(item: dict[str, Any], w: int, h: int, search_dirs: list[Path]) -> str:
    uri = _img_to_data_uri(_resolve_img(item["image"], search_dirs))
    obj_pos = _esc(item.get("object_position", "center 28%"))
    is_wechat = w / h > 2.0
    kicker = _esc(item.get("kicker", ""))
    headline = _esc(item.get("headline", ""))
    subline = _esc(item.get("subline", ""))
    stat_badge = _esc(item.get("stat_badge", ""))
    accent = _esc(item.get("accent", "#ea580c"))
    align = str(item.get("align", "bottom-left"))

    # For WeChat 2.35:1, keep text neatly inside the central 1:1 safe zone (width ~h) if centered,
    # or clean bottom banner inside safe zone so 1:1 Moments crop never clips headline.
    if is_wechat:
        safe_w = int(h * 0.94)
        headline_px = 54 if len(item.get("headline", "")) <= 12 else 46
        kicker_html = f'<div class="wc-kicker" style="background:{accent};">{kicker}</div>' if kicker else ""
        stat_html = f'<div class="wc-stat">{stat_badge}</div>' if stat_badge else ""
        sub_html = f'<div class="wc-sub">{subline}</div>' if subline else ""
        return f"""
        <div class="frame" style="width:{w}px;height:{h}px;">
          <img class="bg-photo" src="{uri}" style="object-position:{obj_pos};" />
          <div class="scrim-bottom-wechat"></div>
          <div class="wc-safe-box" style="width:{safe_w}px;">
            <div class="wc-top-row">{kicker_html}{stat_html}</div>
            <div class="wc-headline" style="font-size:{headline_px}px;">{headline}</div>
            {sub_html}
          </div>
        </div>
        """

    headline_px = 68 if len(item.get("headline", "")) <= 11 else 58
    kicker_html = f'<div class="tt-kicker" style="background:{accent};">{kicker}</div>' if kicker else ""
    stat_html = f'<div class="tt-stat">{stat_badge}</div>' if stat_badge else ""
    sub_html = f'<div class="tt-sub">{subline}</div>' if subline else ""
    scrim_cls = "scrim-left" if align == "left" else "scrim-bottom"
    content_cls = "tt-content-left" if align == "left" else "tt-content-bottom"
    return f"""
    <div class="frame" style="width:{w}px;height:{h}px;">
      <img class="bg-photo" src="{uri}" style="object-position:{obj_pos};" />
      <div class="{scrim_cls}"></div>
      <div class="{content_cls}">
        <div class="tt-pill-row">{kicker_html}{stat_html}</div>
        <div class="tt-headline" style="font-size:{headline_px}px;">{headline}</div>
        {sub_html}
      </div>
    </div>
    """


def _render_split_compare(item: dict[str, Any], w: int, h: int, search_dirs: list[Path]) -> str:
    left_uri = _img_to_data_uri(_resolve_img(item["left_image"], search_dirs))
    right_uri = _img_to_data_uri(_resolve_img(item["right_image"], search_dirs))
    left_pos = _esc(item.get("left_position", "center center"))
    right_pos = _esc(item.get("right_position", "center center"))
    left_badge = _esc(item.get("left_badge", "常见误区"))
    right_badge = _esc(item.get("right_badge", "更稳做法"))
    left_label = _esc(item.get("left_label", ""))
    right_label = _esc(item.get("right_label", ""))
    center_tag = _esc(item.get("center_tag", "对比"))
    bottom_bar = _esc(item.get("bottom_bar", ""))
    is_light = str(item.get("surface", "dark")).lower() == "light"
    left_bg = _esc(item.get("left_bg", "#faf1ef"))
    right_bg = _esc(item.get("right_bg", "#f1f6f1"))
    is_wechat = w / h > 2.0
    label_px = 42 if is_wechat else 52
    badge_px = 26 if is_wechat else 32
    bar_html = f'<div class="split-bottom-bar">{bottom_bar}</div>' if bottom_bar else ""
    if is_light:
        return f"""
        <div class="frame split-frame split-light" style="width:{w}px;height:{h}px;">
          <div class="split-half split-left split-light-col" style="background:{left_bg};">
            <div class="split-badge badge-red" style="font-size:{badge_px}px;">✕ {left_badge}</div>
            <div class="split-light-stage"><img src="{left_uri}" /></div>
            <div class="split-light-cap split-cap-red" style="font-size:{label_px}px;">{left_label}</div>
          </div>
          <div class="split-half split-right split-light-col" style="background:{right_bg};">
            <div class="split-badge badge-green" style="font-size:{badge_px}px;">✓ {right_badge}</div>
            <div class="split-light-stage"><img src="{right_uri}" /></div>
            <div class="split-light-cap split-cap-green" style="font-size:{label_px}px;">{right_label}</div>
          </div>
          <div class="split-divider"></div>
          <div class="split-vs">{center_tag}</div>
          {bar_html}
        </div>
        """
    return f"""
    <div class="frame split-frame" style="width:{w}px;height:{h}px;">
      <div class="split-half split-left">
        <img class="bg-photo" src="{left_uri}" style="object-position:{left_pos};" />
        <div class="split-scrim-red"></div>
        <div class="split-badge badge-red" style="font-size:{badge_px}px;">✕ {left_badge}</div>
        <div class="split-label" style="font-size:{label_px}px;">{left_label}</div>
      </div>
      <div class="split-half split-right">
        <img class="bg-photo" src="{right_uri}" style="object-position:{right_pos};" />
        <div class="split-scrim-green"></div>
        <div class="split-badge badge-green" style="font-size:{badge_px}px;">✓ {right_badge}</div>
        <div class="split-label" style="font-size:{label_px}px;">{right_label}</div>
      </div>
      <div class="split-divider"></div>
      <div class="split-vs">{center_tag}</div>
      {bar_html}
    </div>
    """


def _render_magazine_left(item: dict[str, Any], w: int, h: int, search_dirs: list[Path]) -> str:
    """Editorial magazine-left cover (dark cover photo OR seamless uncropped light-paper medical illustration)."""
    uri = _img_to_data_uri(_resolve_img(item["image"], search_dirs))
    obj_pos = _esc(item.get("object_position", "62% 20%"))
    is_light = str(item.get("surface", "dark")).lower() == "light"
    bg_color = _esc(item.get("bg_color", "#f4f3ee"))
    eyebrow = _esc(item.get("eyebrow") or item.get("kicker") or "")
    raw_headline = str(item.get("headline", "")).strip()
    headline_html = "<br>".join(_esc(line) for line in raw_headline.splitlines() if line.strip())
    accent = _esc(item.get("accent", "#068472"))
    metric_accent = _esc(item.get("metric_accent", "#ef5f6d" if is_light else accent))
    metric_num = _esc(item.get("metric_num", ""))
    metric_txt = _esc(item.get("metric_txt", ""))
    eyebrow_html = f'<div class="mag-eyebrow" style="color:{accent};"><span class="mag-bar" style="background:{metric_accent};"></span>{eyebrow}</div>' if eyebrow else ""
    metric_html = (
        f'<div class="mag-metric"><span class="mag-metric-num" style="color:{metric_accent};">{metric_num}</span>'
        f'<span class="mag-metric-txt">{metric_txt}</span></div>'
        if metric_num or metric_txt
        else ""
    )
    hl_px = 86 if w / h > 2.0 else 76
    if is_light:
        return f"""
        <div class="frame mag-frame mag-light" style="width:{w}px;height:{h}px;background:{bg_color};">
          <div class="mag-light-art"><img src="{uri}" /></div>
          <div class="mag-copy-box">
            {eyebrow_html}
            <div class="mag-headline" style="font-size:{hl_px}px;">{headline_html}</div>
            {metric_html}
          </div>
        </div>
        """
    return f"""
    <div class="frame mag-frame" style="width:{w}px;height:{h}px;">
      <img class="bg-photo" src="{uri}" style="object-position:{obj_pos};" />
      <div class="mag-vignette"></div>
      <div class="mag-copy-box">
        {eyebrow_html}
        <div class="mag-headline" style="font-size:{hl_px}px;">{headline_html}</div>
        {metric_html}
      </div>
    </div>
    """


def _render_toutiao_hook(item: dict[str, Any], w: int, h: int, search_dirs: list[Path]) -> str:
    """High-CTR Toutiao Cover 1: giant two-tone bottom hook + top-left corner tag, dark or seamless uncropped light."""
    uri = _img_to_data_uri(_resolve_img(item["image"], search_dirs))
    obj_pos = _esc(item.get("object_position", "center 22%"))
    is_light = str(item.get("surface", "dark")).lower() == "light"
    bg_color = _esc(item.get("bg_color", "#f4f3ee"))
    corner = _esc(item.get("corner_badge") or item.get("kicker") or "")
    headline = _esc(item.get("headline", ""))
    headline_hl = _esc(item.get("headline_hl", ""))
    accent = _esc(item.get("accent", "#dc2626"))
    hl_color = _esc(item.get("hl_color", "#dc2626" if is_light else "#facc15"))
    corner_html = f'<div class="tth-corner" style="background:{accent};">{corner}</div>' if corner else ""
    hl_span = f'<span style="color:{hl_color};">{headline_hl}</span>' if headline_hl else ""
    total_len = len(str(item.get("headline", ""))) + len(str(item.get("headline_hl", "")))
    title_px = 92 if total_len <= 10 else (80 if total_len <= 13 else 70)
    if is_light:
        return f"""
        <div class="frame tth-light" style="width:{w}px;height:{h}px;background:{bg_color};">
          <div class="tth-light-art"><img src="{uri}" /></div>
          {corner_html}
          <div class="tth-light-title" style="font-size:{title_px}px;">{headline}{hl_span}</div>
        </div>
        """
    return f"""
    <div class="frame" style="width:{w}px;height:{h}px;">
      <img class="bg-photo" src="{uri}" style="object-position:{obj_pos};" />
      <div class="tth-scrim"></div>
      {corner_html}
      <div class="tth-title" style="font-size:{title_px}px;">{headline}{hl_span}</div>
    </div>
    """


def _render_toutiao_stat(item: dict[str, Any], w: int, h: int, search_dirs: list[Path]) -> str:
    """High-CTR Toutiao Cover 3: top-right bold stat badge card + bottom giant takeaway (uncropped band on light)."""
    uri = _img_to_data_uri(_resolve_img(item["image"], search_dirs))
    obj_pos = _esc(item.get("object_position", "center 38%"))
    is_light = str(item.get("surface", "dark")).lower() == "light"
    bg_color = _esc(item.get("bg_color", "#f4f3ee"))
    stat_big = _esc(item.get("stat_big") or item.get("stat_badge") or "")
    stat_lbl = _esc(item.get("stat_lbl") or item.get("subline") or "")
    headline = _esc(item.get("headline", ""))
    headline_hl = _esc(item.get("headline_hl", ""))
    accent = _esc(item.get("accent", "#ea580c"))
    hl_color = _esc(item.get("hl_color", "#0f766e" if is_light else "#4ade80"))
    stat_html = (
        f'<div class="tts-stat-card" style="border-color:{accent};">'
        f'  <div class="tts-stat-big" style="color:{accent};">{stat_big}</div>'
        f'  <div class="tts-stat-lbl">{stat_lbl}</div>'
        "</div>"
        if stat_big
        else ""
    )
    hl_span = f'<span style="color:{hl_color};">{headline_hl}</span>' if headline_hl else ""
    total_len = len(str(item.get("headline", ""))) + len(str(item.get("headline_hl", "")))
    title_px = 86 if total_len <= 10 else (76 if total_len <= 13 else 66)
    if is_light:
        return f"""
        <div class="frame tth-light tts-light-col" style="width:{w}px;height:{h}px;background:{bg_color};">
          <div class="tts-light-stage"><img src="{uri}" /></div>
          {stat_html}
          <div class="tts-light-footer">
            <div class="tts-light-title" style="font-size:{title_px}px;">{headline}{hl_span}</div>
          </div>
        </div>
        """
    return f"""
    <div class="frame" style="width:{w}px;height:{h}px;">
      <img class="bg-photo" src="{uri}" style="object-position:{obj_pos};" />
      <div class="tts-scrim"></div>
      {stat_html}
      <div class="tth-title" style="font-size:{title_px}px;">{headline}{hl_span}</div>
    </div>
    """


def _render_anatomy_spotlight(item: dict[str, Any], w: int, h: int, search_dirs: list[Path]) -> str:
    uri = _img_to_data_uri(_resolve_img(item["image"], search_dirs))
    kicker = _esc(item.get("kicker", ""))
    headline = _esc(item.get("headline", ""))
    subline = _esc(item.get("subline", ""))
    accent = _esc(item.get("accent", "#991b1b"))
    tags = [_esc(t) for t in (item.get("tags") or [])[:3]]
    tags_html = "".join(f'<span class="ana-tag">{t}</span>' for t in tags)
    return f"""
    <div class="frame ana-frame" style="width:{w}px;height:{h}px;">
      <div class="ana-left">
        <div class="ana-kicker" style="background:{accent};">{kicker}</div>
        <div class="ana-headline">{headline}</div>
        <div class="ana-sub">{subline}</div>
        <div class="ana-tags">{tags_html}</div>
      </div>
      <div class="ana-right">
        <img src="{uri}" />
      </div>
    </div>
    """


def build_html(spec: dict[str, Any], search_dirs: list[Path]) -> tuple[str, list[dict[str, Any]]]:
    blocks: list[str] = []
    meta: list[dict[str, Any]] = []
    for idx, item in enumerate(spec["items"]):
        preset = str(item.get("preset", "toutiao"))
        default_w, default_h = PRESET_SIZES.get(preset, (1376, 768))
        w = int(item.get("width", default_w))
        h = int(item.get("height", default_h))
        mode = item["mode"]
        if mode == "hero-callout":
            inner = _render_hero_callout(item, w, h, search_dirs)
        elif mode == "magazine-left":
            inner = _render_magazine_left(item, w, h, search_dirs)
        elif mode == "toutiao-hook":
            inner = _render_toutiao_hook(item, w, h, search_dirs)
        elif mode == "toutiao-stat":
            inner = _render_toutiao_stat(item, w, h, search_dirs)
        elif mode == "split-compare":
            inner = _render_split_compare(item, w, h, search_dirs)
        else:
            inner = _render_anatomy_spotlight(item, w, h, search_dirs)
        blocks.append(f'<div class="item-wrap" id="item-{idx}">{inner}</div>')
        meta.append({"id": f"item-{idx}", "output": item["output"], "width": w, "height": h})

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #111;
    font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .stack {{
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 24px;
    padding: 0;
  }}
  .item-wrap {{
    flex-shrink: 0;
  }}
  .frame {{
    position: relative;
    overflow: hidden;
    background: #141414;
  }}
  .bg-photo {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  /* Toutiao hero-callout */
  .scrim-bottom {{
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, rgba(0,0,0,0.02) 32%, rgba(0,0,0,0.52) 66%, rgba(0,0,0,0.88) 100%);
  }}
  .scrim-left {{
    position: absolute;
    inset: 0;
    background: linear-gradient(90deg, rgba(12,14,18,0.88) 0%, rgba(12,14,18,0.68) 44%, rgba(12,14,18,0.08) 76%);
  }}
  .tt-content-bottom {{
    position: absolute;
    left: 56px;
    right: 56px;
    bottom: 44px;
    z-index: 2;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }}
  .tt-content-left {{
    position: absolute;
    left: 56px;
    top: 50%;
    transform: translateY(-50%);
    width: 56%;
    z-index: 2;
    display: flex;
    flex-direction: column;
    gap: 18px;
  }}
  .tt-pill-row, .wc-top-row {{
    display: flex;
    align-items: center;
    gap: 14px;
    flex-wrap: wrap;
  }}
  .tt-kicker, .wc-kicker {{
    color: #ffffff;
    font-size: 28px;
    font-weight: 800;
    padding: 8px 22px;
    border-radius: 10px;
    letter-spacing: 0.04em;
    box-shadow: 0 6px 18px rgba(0,0,0,0.32);
  }}
  .tt-stat, .wc-stat {{
    background: rgba(255,255,255,0.95);
    color: #111827;
    font-size: 26px;
    font-weight: 800;
    padding: 8px 20px;
    border-radius: 10px;
    box-shadow: 0 6px 18px rgba(0,0,0,0.28);
  }}
  .tt-headline {{
    color: #ffffff;
    font-weight: 900;
    line-height: 1.18;
    text-shadow: 0 4px 18px rgba(0,0,0,0.55);
    letter-spacing: -0.01em;
  }}
  .tt-sub {{
    color: rgba(255,255,255,0.92);
    font-size: 32px;
    font-weight: 600;
    line-height: 1.38;
    text-shadow: 0 2px 10px rgba(0,0,0,0.5);
  }}

  /* WeChat 2.35:1 hero-callout with 1:1 centered safe box */
  .scrim-bottom-wechat {{
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, rgba(0,0,0,0.0) 38%, rgba(0,0,0,0.45) 68%, rgba(0,0,0,0.86) 100%);
  }}
  .wc-safe-box {{
    position: absolute;
    left: 50%;
    transform: translateX(-50%);
    bottom: 34px;
    z-index: 2;
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 12px;
  }}
  .wc-kicker {{ font-size: 24px; padding: 6px 18px; }}
  .wc-stat {{ font-size: 22px; padding: 6px 16px; }}
  .wc-headline {{
    color: #ffffff;
    font-weight: 900;
    line-height: 1.2;
    text-shadow: 0 4px 16px rgba(0,0,0,0.65);
  }}
  .wc-sub {{
    color: rgba(255,255,255,0.92);
    font-size: 26px;
    font-weight: 600;
    text-shadow: 0 2px 10px rgba(0,0,0,0.55);
  }}

  /* Split compare */
  .split-frame {{
    display: flex;
  }}
  .split-half {{
    position: relative;
    flex: 1;
    height: 100%;
    overflow: hidden;
  }}
  .split-scrim-red {{
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, rgba(127,29,29,0.28) 0%, rgba(0,0,0,0.06) 35%, rgba(127,29,29,0.18) 65%, rgba(20,10,10,0.86) 100%);
  }}
  .split-scrim-green {{
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, rgba(20,83,45,0.28) 0%, rgba(0,0,0,0.06) 35%, rgba(20,83,45,0.18) 65%, rgba(10,24,16,0.86) 100%);
  }}
  .split-badge {{
    position: absolute;
    top: 32px;
    left: 32px;
    z-index: 3;
    padding: 10px 24px;
    border-radius: 12px;
    font-weight: 900;
    color: #ffffff;
    box-shadow: 0 8px 20px rgba(0,0,0,0.35);
  }}
  .badge-red {{ background: #dc2626; }}
  .badge-green {{ background: #15803d; }}
  .split-label {{
    position: absolute;
    left: 32px;
    right: 32px;
    bottom: 42px;
    z-index: 3;
    color: #ffffff;
    font-weight: 900;
    line-height: 1.25;
    text-shadow: 0 4px 16px rgba(0,0,0,0.65);
  }}
  .split-divider {{
    position: absolute;
    top: 0;
    bottom: 0;
    left: 50%;
    width: 6px;
    transform: translateX(-50%);
    background: #ffffff;
    z-index: 4;
    box-shadow: 0 0 18px rgba(0,0,0,0.45);
  }}
  .split-vs {{
    position: absolute;
    left: 50%;
    top: 50%;
    transform: translate(-50%, -50%);
    z-index: 5;
    background: #111827;
    color: #ffffff;
    border: 4px solid #ffffff;
    border-radius: 999px;
    padding: 12px 24px;
    font-size: 28px;
    font-weight: 900;
    box-shadow: 0 10px 24px rgba(0,0,0,0.45);
  }}
  .split-bottom-bar {{
    position: absolute;
    left: 50%;
    bottom: 24px;
    transform: translateX(-50%);
    z-index: 6;
    background: rgba(17,24,39,0.92);
    color: #f8fafc;
    border: 2px solid rgba(255,255,255,0.28);
    padding: 10px 28px;
    border-radius: 999px;
    font-size: 26px;
    font-weight: 800;
    white-space: nowrap;
  }}

  /* Anatomy spotlight */
  .ana-frame {{
    display: flex;
    background: #faf7f2;
    color: #1c1917;
  }}
  .ana-left {{
    width: 40%;
    padding: 52px 42px 52px 56px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 22px;
    background: linear-gradient(180deg, #faf7f2 0%, #f3ece0 100%);
    border-right: 2px solid #e2d7c5;
  }}
  .ana-kicker {{
    align-self: flex-start;
    color: #ffffff;
    font-size: 26px;
    font-weight: 800;
    padding: 8px 20px;
    border-radius: 10px;
  }}
  .ana-headline {{
    font-size: 54px;
    font-weight: 900;
    line-height: 1.22;
    color: #1c1917;
  }}
  .ana-sub {{
    font-size: 28px;
    line-height: 1.5;
    color: #44403c;
    font-weight: 600;
  }}
  .ana-tags {{
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 6px;
  }}
  .ana-tag {{
    padding: 8px 18px;
    border-radius: 999px;
    background: #ffffff;
    border: 2px solid #d6c8b4;
    font-size: 24px;
    font-weight: 700;
    color: #1c1917;
  }}
  .ana-right {{
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
    background: #faf7f2;
  }}
  .ana-right img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
  }}
  /* V2 Editorial Magazine Left (WeChat 2.35:1 default) */
  .mag-vignette {{
    position: absolute;
    inset: 0;
    background: linear-gradient(90deg, rgba(16,18,22,0.74) 0%, rgba(16,18,22,0.34) 36%, rgba(16,18,22,0.0) 62%);
  }}
  .mag-copy-box {{
    position: absolute;
    left: 92px;
    top: 50%;
    transform: translateY(-50%);
    width: 720px;
    z-index: 2;
    display: flex;
    flex-direction: column;
    gap: 20px;
  }}
  .mag-eyebrow {{
    display: inline-flex;
    align-items: center;
    gap: 12px;
    font-size: 24px;
    font-weight: 800;
    letter-spacing: 0.14em;
  }}
  .mag-bar {{
    width: 38px;
    height: 4px;
    border-radius: 2px;
    display: inline-block;
  }}
  .mag-headline {{
    font-weight: 900;
    line-height: 1.12;
    color: #ffffff;
    letter-spacing: -0.02em;
    text-shadow: 0 6px 28px rgba(0,0,0,0.45);
  }}
  .mag-metric {{
    display: inline-flex;
    align-items: baseline;
    gap: 14px;
    padding-top: 6px;
  }}
  .mag-metric-num {{
    font-size: 56px;
    font-weight: 900;
    line-height: 1;
  }}
  .mag-metric-txt {{
    font-size: 28px;
    font-weight: 600;
    color: rgba(255,255,255,0.92);
  }}
  /* V2 Toutiao High-CTR Hook & Stat Covers */
  .tth-scrim {{
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, rgba(0,0,0,0.0) 44%, rgba(0,0,0,0.84) 100%);
  }}
  .tts-scrim {{
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, rgba(0,0,0,0.22) 0%, rgba(0,0,0,0.10) 42%, rgba(12,15,20,0.88) 100%);
  }}
  .tth-corner {{
    position: absolute;
    top: 36px;
    left: 42px;
    z-index: 3;
    color: #ffffff;
    font-size: 38px;
    font-weight: 900;
    padding: 12px 28px;
    border-radius: 12px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.36);
  }}
  .tth-title {{
    position: absolute;
    left: 42px;
    right: 42px;
    bottom: 42px;
    z-index: 3;
    font-weight: 900;
    color: #ffffff;
    line-height: 1.08;
    text-shadow: 0 8px 28px rgba(0,0,0,0.78);
  }}
  .tts-stat-card {{
    position: absolute;
    top: 36px;
    right: 42px;
    z-index: 3;
    background: rgba(15,23,42,0.88);
    border: 4px solid #f97316;
    border-radius: 20px;
    padding: 20px 32px;
    text-align: center;
    box-shadow: 0 12px 28px rgba(0,0,0,0.4);
  }}
  .tts-stat-big {{
    font-size: 70px;
    font-weight: 900;
    line-height: 1.02;
  }}
  .tts-stat-lbl {{
    font-size: 28px;
    font-weight: 700;
    color: #ffffff;
    margin-top: 8px;
  }}
  /* Bright Light-Editorial Illustration Variants (Zero-Clipping Seamless Contain) */
  .mag-light {{
    background: #f4f3ee;
  }}
  .mag-light-art {{
    position: absolute;
    top: 12px;
    right: 28px;
    bottom: 0;
    width: 64%;
    display: flex;
    align-items: flex-end;
    justify-content: flex-end;
  }}
  .mag-light-art img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    object-position: right bottom;
    display: block;
  }}
  .mag-light .mag-headline {{
    color: #18181b;
    text-shadow: none;
  }}
  .mag-light .mag-metric-txt {{
    color: #3f3f46;
  }}
  .tth-light {{
    background: #f4f3ee;
  }}
  .tth-light-art {{
    position: absolute;
    inset: 10px 10px 0 10px;
    display: flex;
    align-items: flex-end;
    justify-content: flex-end;
  }}
  .tth-light-art img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    object-position: right bottom;
    display: block;
  }}
  .tth-light-title {{
    position: absolute;
    left: 44px;
    bottom: 44px;
    z-index: 3;
    font-weight: 900;
    color: #18181b;
    line-height: 1.08;
  }}
  .tts-light-col {{
    display: flex;
    flex-direction: column;
  }}
  .tts-light-stage {{
    flex: 1;
    min-height: 0;
    padding: 16px 24px 0 12px;
    display: flex;
    align-items: flex-end;
    justify-content: flex-start;
  }}
  .tts-light-stage img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    object-position: left bottom;
    display: block;
  }}
  .tts-light-footer {{
    height: 136px;
    flex-shrink: 0;
    padding: 0 44px 12px;
    display: flex;
    align-items: center;
    border-top: 2px solid rgba(24,24,27,0.08);
    background: rgba(255,255,255,0.55);
  }}
  .tts-light-title {{
    font-weight: 900;
    color: #18181b;
    line-height: 1.08;
  }}
  .tth-light .tts-stat-card {{
    background: rgba(255,255,255,0.97);
    box-shadow: 0 12px 28px rgba(24,24,27,0.12);
  }}
  .tth-light .tts-stat-lbl {{
    color: #27272a;
  }}
  .split-light-col {{
    display: flex;
    flex-direction: column;
    position: relative;
  }}
  .split-light-stage {{
    flex: 1;
    min-height: 0;
    padding: 96px 14px 10px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .split-light-stage img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
  }}
  .split-light-cap {{
    height: 112px;
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 900;
    letter-spacing: 0.02em;
  }}
  .split-cap-red {{
    color: #991b1b;
    background: rgba(220,38,38,0.08);
    border-top: 2px solid rgba(220,38,38,0.18);
  }}
  .split-cap-green {{
    color: #14532d;
    background: rgba(22,163,74,0.08);
    border-top: 2px solid rgba(22,163,74,0.18);
  }}
  .split-light .split-divider {{
    background: #dcdad3;
  }}
  .split-light .split-vs {{
    background: #18181b;
    color: #ffffff;
  }}
</style>
</head>
<body>
  <div class="stack">
    {"".join(blocks)}
  </div>
</body>
</html>"""
    return doc, meta


def render_all(spec: dict[str, Any], out_dir: Path, search_dirs: list[Path]) -> list[Path]:
    errors = validate_spec(spec)
    if errors:
        raise ValueError("合成配置校验失败：\n- " + "\n- ".join(errors))

    html_doc, meta = build_html(spec, search_dirs)
    out_dir.mkdir(parents=True, exist_ok=True)
    max_w = max(m["width"] for m in meta) + 40
    total_h = sum(m["height"] + 30 for m in meta) + 80

    with tempfile.TemporaryDirectory(prefix="compose_covers_") as tmp:
        tmp_dir = Path(tmp)
        html_path = tmp_dir / "covers.html"
        html_path.write_text(html_doc, encoding="utf-8")
        meta_path = tmp_dir / "meta.json"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        js_path = tmp_dir / "capture.js"
        js_path.write_text(
            f"""
const {{ chromium }} = require('playwright');
const fs = require('fs');
const path = require('path');

(async () => {{
  const meta = JSON.parse(fs.readFileSync({json.dumps(str(meta_path))}, 'utf8'));
  const browser = await chromium.launch({{ channel: 'chrome', headless: true }});
  const page = await browser.newPage({{
    viewport: {{ width: {max_w}, height: {total_h} }},
    deviceScaleFactor: 1
  }});
  await page.goto('file://' + {json.dumps(str(html_path))}, {{ waitUntil: 'networkidle' }});
  await page.evaluate(() => document.fonts ? document.fonts.ready : Promise.resolve());
  for (const item of meta) {{
    const el = page.locator('#' + item.id);
    const outFile = path.join({json.dumps(str(out_dir))}, item.output);
    await el.screenshot({{ path: outFile }});
  }}
  await browser.close();
}})().catch(err => {{ console.error(err); process.exit(1); }});
""",
            encoding="utf-8",
        )
        env = os.environ.copy()
        node_path = env.get("NODE_PATH", "")
        env["NODE_PATH"] = f"{DEFAULT_NODE_PATH}:{node_path}" if node_path else str(DEFAULT_NODE_PATH)
        res = subprocess.run(["node", str(js_path)], env=env, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Playwright 封面合成失败：\n{res.stderr or res.stdout}")

    return [out_dir / m["output"] for m in meta]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="合成公众号封面与今日头条三图（实拍底图 + 纯中文高清视觉层）")
    parser.add_argument("spec_json", help="合成配置 JSON 文件路径")
    parser.add_argument("--out-dir", required=True, help="输出文章目录")
    args = parser.parse_args(argv)

    spec_path = Path(args.spec_json).resolve()
    out_dir = Path(args.out_dir).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    outputs = render_all(spec, out_dir, [out_dir, spec_path.parent, PROJECT_ROOT])
    print(f"✓ 已合成 {len(outputs)} 张高清纯中文封面图至 {out_dir}")
    for p in outputs:
        print(f"  - {p.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
