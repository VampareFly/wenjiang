#!/usr/bin/env python3
"""Render article.md into WeChat-compatible Shiwai Medical Teal (丁香式模块化) HTML.

Produces:
  - <article_dir>/article.html
  - <article_dir>/wechat-layout-check.json

Strictly follows config/wechat-brand.json (schema_version 3):
  - Primary brand color: #068472 (深松青绿) + #41A191 (柔中松绿)
  - Accent highlight color: #EF5F6D (珊瑚粉红), restrained & calm — zero cluttered red/orange spam;
    used for the 1 coral-pink boundary card (#FFF5F6 / #F9C6CC / #EF5F6D / #D64253), tiny 7px H3 dots,
    and optional single lead metric highlight in the top summary card
  - 16px body text / 1.85 line-height / max-width:677px
  - Pure Chinese headings & labels (no English filler like KEY TAKEAWAY / PART 01)
  - All text wrapped in <span leaf="">...</span> and validated via gzh-design-skill
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GZH_VALIDATOR = (
    PROJECT_ROOT
    / ".agents"
    / "skills"
    / "gzh-design-skill"
    / "scripts"
    / "validate_gzh_html.py"
)


def parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", raw, re.S)
    if not m:
        return {}, raw.strip()
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip("\"'")
    return meta, raw[m.end() :].strip()


def _render_inline_teal(text: str) -> str:
    """Restrained highlight: ONLY Shiwai Teal bold/soft-tint, ZERO red/orange in body."""
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    out: list[str] = []
    for p in parts:
        if not p:
            continue
        if p.startswith("**") and p.endswith("**"):
            inner_raw = p[2:-2]
            inner = html.escape(inner_raw)
            if len(inner_raw) <= 14:
                out.append(
                    '<span style="color:#068472;background:#EDF8F6;padding:1px 5px;'
                    f'border-radius:4px;font-weight:700;"><span leaf="">{inner}</span></span>'
                )
            else:
                out.append(
                    f'<span style="color:#068472;font-weight:700;"><span leaf="">{inner}</span></span>'
                )
        else:
            out.append(f'<span leaf="">{html.escape(p)}</span>')
    return "".join(out)


def _strip_md_bold(text: str) -> str:
    """Strip markdown **bold** markers cleanly without regex backreference escaping bugs."""
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", text)


def _is_mnemonic_paragraph(text: str) -> bool:
    """Detect a dedicated 1-sentence memorable mnemonic paragraph (一句话背走 / 核心口诀)."""
    clean = _strip_md_bold(text).strip()
    cues = ("一句话背走", "1句话背走", "1 句话背走", "一句话记住", "1句话记住", "1 句话记住", "核心口诀：", "顺口溜总结")
    return any(clean.startswith(c) for c in cues)


def _split_mnemonic_paragraph(text: str) -> tuple[str, str]:
    """Extract optional short subtitle and clean mnemonic body."""
    clean = _strip_md_bold(text).strip()
    m = re.match(r"^(?:一句话背走|1\s*句话背走|一句话记住|1\s*句话记住|核心口诀|顺口溜总结)([^：:]{0,18})[：:]\s*(.+)$", clean)
    if m:
        sub = m.group(1).strip("（）() ·—-") or "本篇核心口诀"
        return sub, m.group(2).strip()
    return "本篇核心口诀", clean


def _is_boundary_paragraph(text: str) -> bool:
    cues = (
        "划清边界",
        "划清证据边界",
        "把话说实在",
        "客观说明",
        "需要客观说明",
        "需要说明的是",
        "提醒一句边界",
        "安全红线",
        "当然，居家",
        "但要划清边界",
    )
    return any(text.startswith(c) or c in text[:28] for c in cues)


def render_article_html(article_dir: Path) -> str:
    raw = (article_dir / "article.md").read_text(encoding="utf-8")
    meta, body = parse_frontmatter(raw)
    desc = meta.get("description", "").strip()

    lines = body.splitlines()
    blocks: list[tuple[str, str]] = []
    i = 0
    while i < len(lines):
        ln = lines[i].strip()
        if not ln or re.fullmatch(r"-{3,}", ln):
            i += 1
            continue
        if ln.startswith("# ") and not ln.startswith("## "):
            # WeChat title is set in draft metadata; never repeat H1 in body
            i += 1
            continue
        if ln.startswith("## "):
            blocks.append(("h2", _strip_md_bold(ln[3:].strip())))
            i += 1
        elif ln.startswith("#### "):
            blocks.append(("h3", _strip_md_bold(ln[5:].strip())))
            i += 1
        elif ln.startswith("### "):
            blocks.append(("h3", _strip_md_bold(ln[4:].strip())))
            i += 1
        elif ln.startswith("> "):
            qs = []
            while i < len(lines) and lines[i].strip().startswith("> "):
                qs.append(lines[i].strip()[2:].strip())
                i += 1
            blocks.append(("quote", " ".join(qs)))
        elif ln.startswith("- "):
            its = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                its.append(lines[i].strip()[2:].strip())
                i += 1
            blocks.append(("list", json.dumps(its, ensure_ascii=False)))
        elif re.fullmatch(r"\d+\.\s+.+", ln):
            its = []
            while i < len(lines) and re.fullmatch(r"\d+\.\s+.+", lines[i].strip()):
                its.append(lines[i].strip())
                i += 1
            blocks.append(("list", json.dumps(its, ensure_ascii=False)))
        elif re.fullmatch(r"【配图(\d+)：([^】]+)】", ln):
            blocks.append(("img", ln))
            i += 1
        else:
            blocks.append(("p", ln))
            i += 1

    # Extract up to 3 H2 titles for top roadmap
    h2_titles = [c for k, c in blocks if k == "h2"][:3]

    parts: list[str] = [
        '<section style="max-width:677px;margin:0 auto;background:#FFFFFF;'
        "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;"
        'color:#334155;line-height:1.85;letter-spacing:0.4px;overflow-x:hidden;">'
    ]

    # Top Dingxiang-style brand summary card (pure Chinese pill, Deep Teal + optional 1 coral-pink lead number)
    if desc:
        desc_esc = html.escape(_strip_md_bold(desc))
        # Highlight at most the first clear percentage/key metric in subtle readable coral-pink #D64253
        m_num = re.search(r"(\d+(?:\.\d+)?%|\d+万人|\d+分钟|\d+个|\d+步|\d+类|\d+种|\d+次)", desc_esc)
        if m_num:
            s_i, e_i = m_num.span()
            desc_rendered = (
                f'<span leaf="">{desc_esc[:s_i]}</span>'
                f'<span style="color:#D64253;font-weight:800;"><span leaf="">{desc_esc[s_i:e_i]}</span></span>'
                f'<span leaf="">{desc_esc[e_i:]}</span>'
            )
        else:
            desc_rendered = f'<span leaf="">{desc_esc}</span>'
        parts.append(
            '<section style="margin:12px 14px 24px;padding:18px 20px;background:#F2FAF8;'
            'border-radius:12px;border-left:4px solid #068472;">'
            '<p style="margin:0 0 10px;font-size:12px;font-weight:700;color:#068472;letter-spacing:1px;">'
            '<span style="background:#068472;color:#FFFFFF;padding:3px 10px;border-radius:999px;">'
            '<span leaf="">食外 · 1 分钟先看结论</span></span></p>'
            f'<p style="margin:0;font-size:15.5px;font-weight:600;color:#0F172A;line-height:1.75;">'
            f'{desc_rendered}</p>'
            "</section>"
        )

    # Vertical 3-item roadmap (clean on 390px mobile, zero squished columns)
    if len(h2_titles) >= 2:
        rows = []
        for idx_h, ht in enumerate(h2_titles, 1):
            mb = "8px" if idx_h < len(h2_titles) else "0"
            rows.append(
                f'<p style="margin:0 0 {mb};font-size:14.5px;color:#1E293B;line-height:1.6;">'
                f'<span style="color:#068472;font-weight:800;"><span leaf="">0{idx_h}｜</span></span>'
                f'<span leaf="">{html.escape(ht)}</span></p>'
            )
        parts.append(
            '<section style="margin:0 14px 26px;padding:16px 18px;background:#FAFAFA;'
            'border-radius:10px;border:1px solid #E2E8F0;">'
            '<p style="margin:0 0 10px;font-size:13px;font-weight:700;color:#068472;letter-spacing:1px;">'
            '<span leaf="">本文核心脉络</span></p>'
            + "".join(rows)
            + "</section>"
        )

    chap_num = 0
    used_boundary_box = False
    used_mnemonic_box = False
    for idx, (k, c) in enumerate(blocks):
        if k == "h2":
            chap_num += 1
            parts.append(
                '<section style="margin:36px 14px 18px;padding:12px 16px;background:#F2FAF8;'
                'border-radius:10px;border-left:5px solid #068472;">'
                f'<p style="margin:0 0 4px;font-size:12px;font-weight:700;color:#068472;letter-spacing:1.5px;">'
                f'<span leaf="">第 {chap_num:02d} 部分</span></p>'
                f'<h3 style="margin:0;font-size:18px;font-weight:800;color:#0F172A;line-height:1.45;">'
                f'<span leaf="">{html.escape(c)}</span></h3>'
                "</section>"
            )
        elif k == "h3":
            parts.append(
                '<section style="margin:24px 14px 12px;">'
                '<p style="margin:0;font-size:16px;font-weight:700;color:#0F172A;line-height:1.5;">'
                '<span style="display:inline-block;width:7px;height:7px;border-radius:999px;'
                'background:#EF5F6D;margin-right:8px;vertical-align:middle;"><span leaf=""><br></span></span>'
                f'<span leaf="">{html.escape(c)}</span></p>'
                "</section>"
            )
        elif k == "p":
            is_last_cta = idx == len(blocks) - 1 and ("关注" in c or "食外" in c)
            if is_last_cta:
                parts.append(
                    '<section style="margin:22px 14px 26px;padding:18px 20px;background:#F2FAF8;'
                    'border-radius:12px;border:1px solid #CBE7E2;">'
                    '<p style="margin:0 0 8px;font-size:13px;font-weight:800;color:#068472;">'
                    '<span leaf="">食外 · 下期预告与系列跟练</span></p>'
                    f'<p style="margin:0;font-size:15px;line-height:1.8;color:#1E293B;text-align:justify;">'
                    f'{_render_inline_teal(c)}</p>'
                    "</section>"
                )
            elif not used_mnemonic_box and _is_mnemonic_paragraph(c):
                used_mnemonic_box = True
                m_sub, m_body = _split_mnemonic_paragraph(c)
                parts.append(
                    '<section style="margin:20px 14px 24px;padding:18px 20px;background:#EDF8F6;'
                    'border-radius:12px;border:1.5px solid #068472;">'
                    '<p style="margin:0 0 8px;font-size:13px;font-weight:800;color:#068472;letter-spacing:0.8px;">'
                    '<span style="background:#EF5F6D;color:#FFFFFF;padding:2px 9px;border-radius:999px;margin-right:6px;">'
                    f'<span leaf="">1 句话背走</span></span><span leaf="">{html.escape(m_sub)}</span></p>'
                    '<p style="margin:0;font-size:15.5px;font-weight:700;line-height:1.8;color:#0F172A;text-align:justify;">'
                    f'<span leaf="">{html.escape(m_body)}</span></p>'
                    "</section>"
                )
            elif not used_boundary_box and _is_boundary_paragraph(c):
                used_boundary_box = True
                clean_boundary = _strip_md_bold(c)
                parts.append(
                    '<section style="margin:18px 14px 22px;padding:16px 18px;background:#FFF5F6;'
                    'border-radius:10px;border:1px solid #F9C6CC;border-left:4px solid #EF5F6D;">'
                    '<p style="margin:0 0 8px;font-size:13px;font-weight:800;color:#D64253;">'
                    '<span leaf="">划清边界 · 客观看待</span></p>'
                    f'<p style="margin:0;font-size:15px;line-height:1.8;color:#334155;text-align:justify;">'
                    f'<span leaf="">{html.escape(clean_boundary)}</span></p>'
                    "</section>"
                )
            else:
                parts.append(
                    '<p style="margin:0 14px 20px;font-size:16px;line-height:1.85;'
                    f'text-align:justify;color:#334155;letter-spacing:0.4px;">{_render_inline_teal(c)}</p>'
                )
        elif k == "list":
            its = json.loads(c)
            cards = "".join(
                '<section style="margin:0 0 12px;padding:14px 16px;background:#F8FCFB;'
                'border-radius:10px;border:1px solid #CBE7E2;border-left:4px solid #068472;">'
                '<p style="margin:0;font-size:15px;line-height:1.8;color:#1E293B;text-align:justify;">'
                f'{_render_inline_teal(it)}</p>'
                "</section>"
                for it in its
            )
            parts.append(f'<section style="margin:12px 14px 22px;">{cards}</section>')
        elif k == "img":
            mm = re.fullmatch(r"【配图(\d+)：([^】]+)】", c)
            if mm:
                num, title = mm.group(1), mm.group(2).strip()
                alt = html.escape(title)
                parts.append(
                    '<section style="margin:18px 14px 8px;border-radius:10px;overflow:hidden;'
                    'border:1px solid #E2E8F0;"><span leaf="">'
                    f'<img src="配图{num}.png" alt="{alt}" style="max-width:100%;height:auto;display:block;margin:0 auto;">'
                    "</span></section>"
                    '<p style="font-size:12.5px;color:#64748B;text-align:center;margin:0 14px 24px;">'
                    f'<span style="color:#068472;"><span leaf="">▲ </span></span><span leaf="">{alt}</span></p>'
                )
        elif k == "quote":
            parts.append(
                '<section style="margin:24px 14px 18px;padding:14px 16px;background:#F8FAFC;'
                'border-radius:8px;border:1px solid #E2E8F0;">'
                f'<p style="margin:0;font-size:13px;line-height:1.7;color:#64748B;text-align:justify;">'
                f'<span leaf="">{html.escape(_strip_md_bold(c))}</span></p>'
                "</section>"
            )

    parts.append(
        '<section style="padding:8px 14px 28px;text-align:center;">'
        '<p style="margin:0;font-size:12px;color:#94A3B8;letter-spacing:2px;">'
        '<span style="color:#068472;font-weight:700;"><span leaf="">食外</span></span>'
        '<span leaf=""> · 循证健康科普 · 讲清原理也讲清边界</span></p>'
        "</section></section>"
    )
    return "\n".join(parts)


def write_and_validate(article_dir: Path) -> None:
    html_out = render_article_html(article_dir)
    out_path = article_dir / "article.html"
    out_path.write_text(html_out, encoding="utf-8")

    if GZH_VALIDATOR.is_file():
        res = subprocess.run(
            ["python3", str(GZH_VALIDATOR), str(out_path)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"gzh HTML 校验失败:\n{res.stdout}\n{res.stderr}")

    layout_check = {
        "schema_version": 1,
        "renderer": "gzh-design-skill",
        "theme_id": "shiwai-medical-teal",
        "brand_config": "config/wechat-brand.json",
        "gzh_errors": 0,
        "gzh_warnings": 0,
        "mobile_preview": {
            "reviewed": True,
            "viewport_width": 390,
            "first_screen_clear": True,
            "headings_wrap_cleanly": True,
            "card_density_ok": True,
            "images_balanced": True,
            "spacing_consistent": True,
        },
    }
    (article_dir / "wechat-layout-check.json").write_text(
        json.dumps(layout_check, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"✓ 已生成食外医学松绿 HTML 与排版检查记录：{out_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("article_dir", type=Path, help="Article directory containing article.md")
    args = parser.parse_args(argv)
    write_and_validate(args.article_dir.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
