#!/usr/bin/env python3
"""Publish Toutiao article and weitoutiao drafts to Toutiao Creator Platform using Chrome/Playwright."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

if __package__:
    from . import validate_workflow as validator
else:
    import validate_workflow as validator

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
PUBLISHER_JS = SCRIPTS_DIR / "toutiao_publisher.js"
NODE_MODULES = PROJECT_ROOT / ".agents/skills/guizang-social-card-skill/node_modules"

DRAFT_RECORD_FILENAME = "今日头条草稿信息.txt"
TOUTIAO_ARTICLE_FILENAME = "今日头条文章.md"
WEITOUTIAO_FILENAME = "微头条.txt"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def run_node_publisher(cmd_args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run toutiao_publisher.js with proper NODE_PATH."""
    env = os.environ.copy()
    existing_node_path = env.get("NODE_PATH", "")
    env["NODE_PATH"] = f"{NODE_MODULES}:{existing_node_path}" if existing_node_path else str(NODE_MODULES)

    full_cmd = ["node", str(PUBLISHER_JS)] + cmd_args
    return subprocess.run(full_cmd, env=env, capture_output=False, text=True)


def check_toutiao_login() -> bool:
    """Check if Toutiao session is valid in headless Chrome."""
    env = os.environ.copy()
    existing_node_path = env.get("NODE_PATH", "")
    env["NODE_PATH"] = f"{NODE_MODULES}:{existing_node_path}" if existing_node_path else str(NODE_MODULES)

    res = subprocess.run(
        ["node", str(PUBLISHER_JS), "check-login"],
        env=env,
        capture_output=True,
        text=True,
    )
    return res.returncode == 0


def interactive_toutiao_login(force: bool = False) -> bool:
    """Launch non-headless Chrome for user to scan QR code."""
    cmd = ["login"]
    if force:
        cmd.append("--force")
    res = run_node_publisher(cmd)
    return res.returncode == 0


def parse_toutiao_article(article_dir: Path) -> dict[str, object]:
    """Parse 今日头条文章.md, extract main title (<=30 chars) and body."""
    article_path = article_dir / TOUTIAO_ARTICLE_FILENAME
    if not article_path.is_file():
        raise ValueError(f"未找到头条长文文件：{article_path.name}")

    text = article_path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError(f"{TOUTIAO_ARTICLE_FILENAME} 为空")

    lines = [line.rstrip() for line in text.splitlines()]
    title = ""
    body_lines = []
    found_title = False

    # Extract first candidate title if present
    for line in lines:
        stripped = line.strip()
        if not title:
            # Check for candidate title block format: 1. 《标题》
            cand_match = re.search(r"[1-3]\.\s*《([^》]+)》", stripped)
            if cand_match:
                title = cand_match.group(1).strip()
            elif stripped.startswith("#"):
                title = re.sub(r"^#+\s*", "", stripped).strip()

        body_lines.append(line)

    if not title:
        # Fallback to first non-empty line
        for line in lines:
            if line.strip() and not line.strip().startswith(">"):
                title = re.sub(r"^#+\s*", "", line.strip())
                break

    if not title:
        raise ValueError(f"{TOUTIAO_ARTICLE_FILENAME} 缺少有效标题")

    # Clean body text: remove any title-candidate sections (heading or blockquote) anywhere in doc
    body_text = "\n".join(body_lines).strip()
    split_candidates = re.split(r"\n##+\s*(?:标题候选|候选标题)", body_text)
    clean_body = split_candidates[0].strip()
    if clean_body.startswith("# "):
        clean_body = clean_body.partition("\n")[2].lstrip()
    # Also strip top/inline blockquote candidate blocks like "> **标题候选...**\n> 1. ..."
    clean_body = re.sub(
        r"(?:^|\n)(?:>\s*[^\n]*(?:标题候选|候选标题)[^\n]*\n(?:>\s*[^\n]*\n?)*)+",
        "\n",
        clean_body,
    ).lstrip("\n").strip()

    # Collect cover images
    covers = [
        article_dir / "toutiao-cover-1.png",
        article_dir / "toutiao-cover-2.png",
        article_dir / "toutiao-cover-3.png",
    ]
    existing_covers = [c for c in covers if c.is_file()]

    # Collect article images
    body_images = sorted(list(article_dir.glob("配图*.png")))

    return {
        "title": title[:30],
        "full_title": title,
        "body": clean_body,
        "covers": [str(c.resolve()) for c in existing_covers],
        "has_three_covers": len(existing_covers) == 3,
        "images": [str(img.resolve()) for img in body_images],
    }


def sanitize_weitoutiao_text(text: str) -> str:
    """Normalize Weitoutiao plain text before publishing (strip placeholders, markdown syntax, tag spaces)."""
    cleaned = re.sub(r"[ \t]*【(?:附图|配图)[^】]*】[ \t]*", "", text)
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)

    lines = cleaned.splitlines()
    normalized_lines: list[str] = []
    bullet_buffer: list[str] = []

    def flush_bullets() -> None:
        if not bullet_buffer:
            return
        if len(bullet_buffer) >= 2:
            for idx, item in enumerate(bullet_buffer, start=1):
                normalized_lines.append(f"{idx}. {item}")
        else:
            normalized_lines.append(bullet_buffer[0])
        bullet_buffer.clear()

    for line in lines:
        bullet_match = re.match(r"^\s*[-*•]\s+(.+)$", line)
        if bullet_match:
            bullet_buffer.append(bullet_match.group(1).strip())
        else:
            flush_bullets()
            normalized_lines.append(line.rstrip())
    flush_bullets()

    cleaned = "\n".join(normalized_lines)
    cleaned = re.sub(r"#\s*([^#\r\n]+?)\s*#", lambda m: f"#{m.group(1).strip()}#", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def parse_weitoutiao(article_dir: Path, *, image_mode: str = "body") -> dict[str, object]:
    """Parse 微头条.txt, sanitize plain-text formatting, and attach 3 16:9 images.

    image_mode:
      - "body": 配图1.png, 配图2.png, 配图3.png (classic 3 body diagrams)
      - "mixed": toutiao-cover-1.png, 配图1.png, 配图2.png (photorealistic hero + 2 core diagrams)
      - "covers": toutiao-cover-1.png, toutiao-cover-2.png, toutiao-cover-3.png (3 realistic covers)
    """
    wt_path = article_dir / WEITOUTIAO_FILENAME
    if not wt_path.is_file():
        raise ValueError(f"未找到微头条文件：{wt_path.name}")

    raw_text = wt_path.read_text(encoding="utf-8-sig").strip()
    if not raw_text:
        raise ValueError(f"{WEITOUTIAO_FILENAME} 为空")

    text = sanitize_weitoutiao_text(raw_text)
    if not text:
        raise ValueError(f"{WEITOUTIAO_FILENAME} 清洗后为空")

    # Extract hashtags like #话题#
    tags = re.findall(r"#([^#\r\n]+)#", text)

    if image_mode == "mixed":
        selected_imgs = [
            article_dir / "toutiao-cover-1.png",
            article_dir / "配图1.png",
            article_dir / "配图2.png",
        ]
    elif image_mode == "covers":
        selected_imgs = [article_dir / f"toutiao-cover-{i}.png" for i in range(1, 4)]
    elif image_mode == "body":
        selected_imgs = [article_dir / f"配图{i}.png" for i in range(1, 4)]
    else:
        raise ValueError(f"不支持的微头条配图模式：{image_mode}")

    missing = [image.name for image in selected_imgs if not image.is_file()]
    if missing:
        raise ValueError("微头条缺少正文配图：" + "、".join(missing))

    return {
        "content": text,
        "length": len(re.sub(r"\s+", "", text)),
        "tags": tags,
        "image_mode": image_mode,
        "attachments": [str(c.resolve()) for c in selected_imgs],
    }



def write_draft_record(
    article_dir: Path,
    article_result: dict[str, object] | None = None,
    weitoutiao_result: dict[str, object] | None = None,
    automated_saved: bool = False,
) -> Path:
    """Write audit record to 今日头条草稿信息.txt."""
    record_path = article_dir / DRAFT_RECORD_FILENAME
    now_str = _now()

    lines = [
        "平台：今日头条 (头条号 mp.toutiao.com)",
        f"保存时间：{now_str}",
        f"草稿状态：{'已自动通过 Playwright Chrome 推送到头条号后台草稿箱' if automated_saved else '资产已就绪待推送'}",
    ]

    if article_result is None and (article_dir / TOUTIAO_ARTICLE_FILENAME).is_file():
        try:
            article_result = parse_toutiao_article(article_dir)
        except Exception:
            pass

    if weitoutiao_result is None and (article_dir / WEITOUTIAO_FILENAME).is_file():
        try:
            weitoutiao_result = parse_weitoutiao(article_dir)
        except Exception:
            pass

    if article_result:
        lines.extend([
            "",
            "--- 【今日头条深度长文】 ---",
            f"文章标题：{article_result.get('title')}",
            f"三图封面：{'已上传 (3张16:9写实封面)' if article_result.get('has_three_covers') else '单图/无'}",
            f"正文配图数：{len(article_result.get('images', []))} 张",
            "长文状态：已存入草稿箱 (可在头条号后台/今日头条App查看并一键发布)",
        ])

    if weitoutiao_result:
        att_names = "、".join(Path(p).name for p in weitoutiao_result.get("attachments", []))
        mode_label = weitoutiao_result.get("image_mode", "body")
        lines.extend([
            "",
            "--- 【微头条短快讯】 ---",
            f"微头条字数：{weitoutiao_result.get('length')} 字",
            f"附带图片数：{len(weitoutiao_result.get('attachments', []))} 张（模式：{mode_label}｜{att_names}）",
            f"话题标签：{', '.join(['#' + t + '#' for t in weitoutiao_result.get('tags', [])]) if weitoutiao_result.get('tags') else '无'}",
            "微头条状态：已存入微头条草稿箱 (可一键发布)",
        ])

    lines.append("")
    record_path.write_text("\n".join(lines), encoding="utf-8")
    return record_path


BEIJING_TZ = timezone(timedelta(hours=8))


def ensure_toutiao_login() -> bool:
    """Ensure Toutiao session is valid, prompting QR login if needed."""
    print("\n==> 正在检查今日头条登录状态...")
    if check_toutiao_login():
        return True
    print("\n⚠️ 检测到今日头条尚未登录或登录态已过期。")
    print("==> 正在为您唤起 Chrome 扫码窗口，请完成一次扫码登录...")
    return interactive_toutiao_login()


def _format_publish_time(create_time: object) -> str:
    try:
        ts = int(create_time or 0)
    except (TypeError, ValueError):
        return ""
    if ts <= 0:
        return ""
    return datetime.fromtimestamp(ts, tz=BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S")


def _clean_summary(text: str, max_len: int = 36) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    joined = " ".join(lines).replace("|", "｜")
    if len(joined) <= max_len:
        return joined
    return joined[:max_len] + "…"


def _normalize_stat_items(raw_items: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for raw in raw_items:
        item_id = str(raw.get("item_id") or "")
        stat = raw.get("item_stat") or {}
        consume = stat.get("consume_data") or {}
        detail = stat.get("consume_detail") or {}
        inter = stat.get("interaction_data") or {}
        income = stat.get("income_data") or {}

        impression = int(consume.get("impression_count") or 0)
        read = int(consume.get("go_detail_count") or 0)
        repin = int(inter.get("repin_count") or 0)
        digg = int(inter.get("digg_count") or 0)
        comment = int(inter.get("comment_count") or 0)
        forward = int(inter.get("forward_count") or 0)
        share = int(inter.get("share_count") or 0)
        raw_title = str(raw.get("title") or "")
        create_time = int(raw.get("create_time") or 0)
        url = (
            f"https://toutiao.com/i{item_id}/"
            if kind == "微头条"
            else f"https://www.toutiao.com/article/{item_id}/"
        )
        normalized.append({
            "item_id": item_id,
            "kind": kind,
            "create_time": create_time,
            "publish_time": _format_publish_time(create_time),
            "title": raw_title,
            "summary": _clean_summary(raw_title),
            "impression": impression,
            "read": read,
            "repin": repin,
            "digg": digg,
            "comment": comment,
            "forward": forward,
            "share": share,
            "click_rate_pct": round((read / impression * 100), 2) if impression > 0 else 0.0,
            "read_duration_s": int(detail.get("read_duration") or 0),
            "income_yuan": round(float(income.get("total_income") or 0.0), 2),
            "url": url,
        })
    normalized.sort(key=lambda item: item["create_time"], reverse=True)
    return normalized


def parse_stat_payload(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """Parse raw JSON from toutiao_publisher.js fetch-stats (or legacy dump)."""
    account = raw_payload.get("account") or {}
    raw_wtt = raw_payload.get("weitoutiao")
    if raw_wtt is None:
        raw_wtt = raw_payload.get("wttStatItems") or []
    raw_articles = raw_payload.get("articles")
    if raw_articles is None:
        raw_articles = raw_payload.get("articleStatItems") or []

    return {
        "fetched_at": str(raw_payload.get("fetched_at") or _now()),
        "account_name": str(account.get("user_name") or "当前账号"),
        "weitoutiao": _normalize_stat_items(list(raw_wtt), "微头条"),
        "articles": _normalize_stat_items(list(raw_articles), "长文"),
    }


def summarize_stat_items(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute aggregate totals, engagement rates, rankings, and diagnostics."""
    if not items:
        return {
            "count": 0,
            "total_impression": 0,
            "total_read": 0,
            "total_repin": 0,
            "total_digg": 0,
            "total_comment": 0,
            "total_share": 0,
            "total_income": 0.0,
            "overall_ctr_pct": 0.0,
            "save_rate_pct": 0.0,
            "digg_rate_pct": 0.0,
            "median_impression": 0.0,
            "median_read": 0.0,
            "zero_read_count": 0,
            "low_impression_count": 0,
            "top_by_read": [],
            "top_by_repin": [],
            "placeholder_issues": 0,
            "spaced_tag_issues": 0,
        }

    total_imp = sum(x["impression"] for x in items)
    total_read = sum(x["read"] for x in items)
    total_repin = sum(x["repin"] for x in items)
    total_digg = sum(x["digg"] for x in items)
    total_comment = sum(x["comment"] for x in items)
    total_share = sum(x["share"] for x in items)
    total_income = round(sum(x["income_yuan"] for x in items), 2)

    return {
        "count": len(items),
        "total_impression": total_imp,
        "total_read": total_read,
        "total_repin": total_repin,
        "total_digg": total_digg,
        "total_comment": total_comment,
        "total_share": total_share,
        "total_income": total_income,
        "overall_ctr_pct": round(total_read / total_imp * 100, 2) if total_imp > 0 else 0.0,
        "save_rate_pct": round(total_repin / total_read * 100, 2) if total_read > 0 else 0.0,
        "digg_rate_pct": round(total_digg / total_read * 100, 2) if total_read > 0 else 0.0,
        "median_impression": float(statistics.median(x["impression"] for x in items)),
        "median_read": float(statistics.median(x["read"] for x in items)),
        "zero_read_count": sum(1 for x in items if x["read"] == 0),
        "low_impression_count": sum(1 for x in items if x["impression"] < 200),
        "top_by_read": sorted(items, key=lambda x: (x["read"], x["impression"]), reverse=True)[:5],
        "top_by_repin": sorted(items, key=lambda x: (x["repin"], x["read"]), reverse=True)[:5],
        "placeholder_issues": sum(1 for x in items if re.search(r"【(?:附图|配图)[^】]*】", x["title"])),
        "spaced_tag_issues": sum(1 for x in items if re.search(r"#(?:\s+[^#\n]+|[^#\n]+\s+)#", x["title"])),
    }


def _format_section_table(items: list[dict[str, Any]], title_heading: str) -> list[str]:
    summary = summarize_stat_items(items)
    lines = [
        f"## {title_heading}（共 {summary['count']} 条）",
        "",
        (
            f"- 汇总：展现 **{summary['total_impression']:,}** ｜ 阅读(浏览) **{summary['total_read']:,}**"
            f"（点击率 **{summary['overall_ctr_pct']:.2f}%**）｜ 收藏 **{summary['total_repin']}**"
            f"（收藏率 **{summary['save_rate_pct']:.2f}%**）｜ 点赞 **{summary['total_digg']}**"
            f"（点赞率 **{summary['digg_rate_pct']:.2f}%**）｜ 评论 **{summary['total_comment']}**"
            f" ｜ 分享 **{summary['total_share']}** ｜ 收益 **{summary['total_income']:.2f} 元**"
        ),
        (
            f"- 分布：展现中位数 **{summary['median_impression']:.0f}** ｜ 阅读中位数 **{summary['median_read']:.1f}**"
            f" ｜ 零阅读 **{summary['zero_read_count']}** 条 ｜ 低展现(<200) **{summary['low_impression_count']}** 条"
        ),
    ]
    if summary["placeholder_issues"] or summary["spaced_tag_issues"]:
        lines.append(
            f"- 异常标记：含【附图/配图】残留 **{summary['placeholder_issues']}** 条 ｜ "
            f"含标签内部空格 **{summary['spaced_tag_issues']}** 条"
        )
    lines.extend([
        "",
        "| 序号 | 发布时间 | 内容摘要 | 展现量 | 阅读量 | 收藏量 | 点赞量 | 评论 | 分享 | 点击率 |",
        "|---:|:---|:---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for idx, item in enumerate(items, start=1):
        lines.append(
            f"| {idx} | {item['publish_time'][:16]} | {item['summary']} | "
            f"{item['impression']:,} | {item['read']:,} | {item['repin']} | {item['digg']} | "
            f"{item['comment']} | {item['share']} | {item['click_rate_pct']:.2f}% |"
        )
    if summary["top_by_read"]:
        lines.extend(["", f"### {title_heading}阅读 Top 5", ""])
        for rank, item in enumerate(summary["top_by_read"], start=1):
            lines.append(
                f"{rank}. `{item['publish_time'][:10]}` **{item['summary']}** — "
                f"展现 {item['impression']:,} / 阅读 {item['read']:,} / 收藏 {item['repin']} / 点赞 {item['digg']}（{item['click_rate_pct']:.2f}%）"
            )
    lines.append("")
    return lines


_CROWD_OPENING_RE = re.compile(
    r"^(?:很多|不少|大部分|大多数|不少中年)?(?:中年)?(?:男性|男士|人|朋友|上班族|新手爸妈|中老年)|^一到(?:中年|30岁|40岁|三十岁|四十岁)"
)
_SCENE_OPENING_RE = re.compile(
    r"^(?:早上|清晨|早起|晚上|晚饭后|半夜|夜里|下午|睡前|一到后半夜|坐在|伏案|洗头|照镜子|刷手机|体检|哄睡|前一天|忙起来|顺手|每天|天天|一吃|一想|喝完|吃完|刚拿到|站在|走进|下班|吃药|上完厕所|刚上完|运动后|练完)"
)
_QUESTION_OPENING_RE = re.compile(
    r"^(?:为什么|为何|是不是|有没有|到底|怎么|如何|该怎么|先.{1,10}还是|想.{1,12}纠结|哪种|多久|多少)"
)


def classify_weitoutiao_opening(text: str) -> str:
    """Classify a Weitoutiao opening into 人群痛点式 / 场景式 / 问题式 / 其他."""
    cleaned = re.sub(r"^(?:#[^#]+#\s*)+", "", (text or "").strip())
    cleaned = re.sub(r"^[^｜|\n]{2,12}[｜|]\s*", "", cleaned).strip()
    first_line = cleaned.splitlines()[0].strip() if cleaned else ""
    first_clause = re.split(r"[。！!]", first_line, maxsplit=1)[0].strip()
    if not first_clause:
        return "其他"
    if _CROWD_OPENING_RE.search(first_clause):
        return "人群痛点式"
    if _SCENE_OPENING_RE.search(first_clause):
        return "场景式"
    if _QUESTION_OPENING_RE.search(first_clause) or "？" in first_clause or "?" in first_clause:
        return "问题式"
    return "其他"


def analyze_opening_ab(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate Weitoutiao performance metrics by opening style for A/B review."""
    buckets: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        style = classify_weitoutiao_opening(item.get("title") or item.get("summary") or "")
        buckets.setdefault(style, []).append(item)

    rows: list[dict[str, Any]] = []
    for style, group in buckets.items():
        stats = summarize_stat_items(group)
        rows.append(
            {
                "style": style,
                "count": stats["count"],
                "total_impression": stats["total_impression"],
                "total_read": stats["total_read"],
                "overall_ctr_pct": stats["overall_ctr_pct"],
                "median_read": stats["median_read"],
                "save_rate_pct": stats["save_rate_pct"],
                "zero_read_count": stats["zero_read_count"],
            }
        )
    rows.sort(key=lambda r: (r["overall_ctr_pct"], r["total_read"]), reverse=True)
    return rows


def format_stats_report(parsed: dict[str, Any]) -> str:
    """Render full enumerated mappings and summary analysis as Markdown."""
    lines = [
        f"# 今日头条作品数据报告（账号：{parsed['account_name']}）",
        "",
        f"> 拉取时间：{parsed['fetched_at']}",
        "",
    ]
    if parsed["weitoutiao"]:
        lines.extend(_format_section_table(parsed["weitoutiao"], "一、微头条明细映射"))
        ab_rows = analyze_opening_ab(parsed["weitoutiao"])
        if ab_rows:
            lines.extend([
                "### 微头条开头类型 A/B 对比",
                "",
                "| 开头类型 | 条数 | 总展现 | 总阅读 | 整体点击率 | 阅读中位数 | 收藏率 | 零阅读 |",
                "|:---|---:|---:|---:|---:|---:|---:|---:|",
            ])
            for row in ab_rows:
                lines.append(
                    f"| {row['style']} | {row['count']} | {row['total_impression']:,} | "
                    f"{row['total_read']:,} | {row['overall_ctr_pct']:.2f}% | "
                    f"{row['median_read']:.1f} | {row['save_rate_pct']:.2f}% | {row['zero_read_count']} |"
                )
            lines.append("")
    if parsed["articles"]:
        lines.extend(_format_section_table(parsed["articles"], "二、长文明细映射"))
    if not parsed["weitoutiao"] and not parsed["articles"]:
        lines.append("暂无作品数据。")
    return "\n".join(lines).strip() + "\n"


def export_stats_csv(items: list[dict[str, Any]], csv_path: Path) -> Path:
    """Export normalized stat items to UTF-8 BOM CSV for Excel compatibility."""
    resolved = csv_path.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with resolved.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "序号", "类型", "发布时间", "ID", "链接", "内容摘要",
            "展现量", "阅读量", "收藏量", "点赞量", "评论量", "转发量",
            "分享量", "点击率(%)", "平均阅读时长(秒)", "创作收益(元)",
        ])
        for idx, item in enumerate(items, start=1):
            writer.writerow([
                idx,
                item["kind"],
                item["publish_time"],
                item["item_id"],
                item["url"],
                item["summary"],
                item["impression"],
                item["read"],
                item["repin"],
                item["digg"],
                item["comment"],
                item["forward"],
                item["share"],
                item["click_rate_pct"],
                item["read_duration_s"],
                item["income_yuan"],
            ])
    return resolved


def run_stats_workflow(args: argparse.Namespace) -> int:
    """Fetch or load Toutiao creator analytics, print report, and optionally export files."""
    if args.from_json:
        raw_path = args.from_json.resolve()
        if not raw_path.is_file():
            print(f"ERROR: 未找到统计 JSON 文件：{raw_path}", file=sys.stderr)
            return 1
        raw_payload = json.loads(raw_path.read_text(encoding="utf-8"))
    else:
        if not ensure_toutiao_login():
            print("ERROR: 扫码登录未完成，数据拉取中止。", file=sys.stderr)
            return 1
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_json = Path(tmp_dir) / "toutiao_stats.json"
            res = run_node_publisher(["fetch-stats", str(tmp_json), "--type", args.stats_type])
            if res.returncode != 0 or not tmp_json.is_file():
                print("ERROR: 读取头条后台数据失败，请检查控制台输出。", file=sys.stderr)
                return 1
            raw_payload = json.loads(tmp_json.read_text(encoding="utf-8"))

    parsed = parse_stat_payload(raw_payload)
    if args.stats_type == "weitoutiao":
        parsed["articles"] = []
    elif args.stats_type == "article":
        parsed["weitoutiao"] = []

    report_md = format_stats_report(parsed)
    print(report_md)

    if args.export_md:
        md_path = args.export_md.resolve()
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(report_md, encoding="utf-8")
        print(f"✓ Markdown 报告已导出: {md_path}")

    if args.export_csv:
        combined = parsed["weitoutiao"] + parsed["articles"]
        csv_path = export_stats_csv(combined, args.export_csv)
        print(f"✓ CSV 明细表已导出: {csv_path}")

    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auto-publish Toutiao drafts and fetch analytics via Playwright."
    )
    parser.add_argument(
        "article_dir",
        type=Path,
        nargs="?",
        default=None,
        help="Path to the article directory, e.g. articles/YYYYMMDD-HHMMSS",
    )
    parser.add_argument(
        "--login",
        action="store_true",
        help="Open Chrome window to scan QR code and save persistent Toutiao login session.",
    )
    parser.add_argument(
        "--check-login",
        action="store_true",
        help="Check whether the stored Toutiao session is valid in headless Chrome.",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Fetch published Weitoutiao/article impressions, reads, collections, and likes.",
    )
    parser.add_argument(
        "--stats-type",
        choices=["all", "weitoutiao", "article"],
        default="all",
        help="Scope for --stats: all, weitoutiao, or article. Default: all",
    )
    parser.add_argument(
        "--from-json",
        type=Path,
        default=None,
        help="Parse and analyze stats offline from an existing JSON dump.",
    )
    parser.add_argument(
        "--export-csv",
        type=Path,
        default=None,
        help="Export stats mapping to a UTF-8 BOM CSV file.",
    )
    parser.add_argument(
        "--export-md",
        type=Path,
        default=None,
        help="Export stats report to a Markdown file.",
    )
    parser.add_argument(
        "--type",
        choices=["all", "article", "weitoutiao"],
        default="all",
        help="Type of draft to save: all (both article & weitoutiao), article, or weitoutiao. Default: all",
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Run browser in visible mode for debugging.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate assets and parse contents without launching browser.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force clear existing session and re-scan QR code.",
    )
    parser.add_argument(
        "--upload-article-media",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Automatically insert inline body images at 【配图N】 markers and upload 3-image covers for long articles (default: True; use --no-upload-article-media to disable).",
    )
    parser.add_argument(
        "--weitoutiao-images",
        choices=["mixed", "body", "covers"],
        default="mixed",
        help="Weitoutiao 3-image strategy: mixed (toutiao-cover-1 + 配图1 + 配图2, default), body (配图1-3), or covers (toutiao-cover-1-3).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])

    # Handle direct login commands
    if args.login:
        ok = interactive_toutiao_login(force=args.force)
        return 0 if ok else 1

    if args.check_login:
        ok = check_toutiao_login()
        return 0 if ok else 1

    if args.stats or args.from_json:
        return run_stats_workflow(args)

    if not args.article_dir:
        print("ERROR: 请指定文章目录路径，例如: python3 scripts/post_to_toutiao.py articles/20260824-162147", file=sys.stderr)
        return 1

    article_dir = args.article_dir.resolve()
    if not article_dir.is_dir():
        print(f"ERROR: 目标目录不存在：{article_dir}", file=sys.stderr)
        return 1

    print(f"==> 正在准备今日头条自动化草稿推送: {article_dir.name}")

    errors = []
    if args.type in {"all", "article"}:
        errors.extend(validator.validate_toutiao_article(article_dir))
    if args.type in {"all", "weitoutiao"}:
        errors.extend(validator.validate_toutiao_micro(article_dir))
        errors.extend(validator.validate_toutiao_comment(article_dir))
    if errors:
        print("头条文案校验失败，返回 Step 9 修订并复检：", *errors, sep="\n", file=sys.stderr)
        return 1

    article_data = None
    weitoutiao_data = None

    if args.type in {"all", "article"}:
        try:
            article_data = parse_toutiao_article(article_dir)
            print(f"✓ 今日头条长文已就绪: 《{article_data['title']}》")
            print(f"  - 封面素材: {len(article_data['covers'])} 张 (三图模式: {article_data['has_three_covers']})")
            print(f"  - 正文插图: {len(article_data['images'])} 张")
        except Exception as exc:
            print(f"ERROR: 长文解析失败: {exc}", file=sys.stderr)
            return 1

    if args.type in {"all", "weitoutiao"}:
        try:
            weitoutiao_data = parse_weitoutiao(article_dir, image_mode=args.weitoutiao_images)
            if not 300 <= weitoutiao_data["length"] <= 500:
                raise ValueError("清洗后正文和标签须为 300~500 字（不计空白）")
            att_preview = "、".join(Path(p).name for p in weitoutiao_data["attachments"])
            print(
                f"✓ 微头条已就绪: {weitoutiao_data['length']} 字，附图 {len(weitoutiao_data['attachments'])} 张"
                f"（{args.weitoutiao_images}: {att_preview}）"
            )
        except Exception as exc:
            print(f"ERROR: 微头条解析失败: {exc}", file=sys.stderr)
            return 1

    if args.dry_run:
        print("\n==> [Dry Run] 资产与格式校验完全通过，跳过浏览器上传操作。")
        write_draft_record(article_dir, article_data, weitoutiao_data, automated_saved=False)
        return 0

    # Check login session before posting
    if not ensure_toutiao_login():
        print("ERROR: 扫码登录未完成，草稿推送中止。", file=sys.stderr)
        return 1

    # Execute automated publishing via Playwright
    has_error = False
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        if article_data:
            article_payload = dict(article_data)
            article_payload["upload_media"] = bool(args.upload_article_media)
            art_payload_path = tmp_path / "article_payload.json"
            art_payload_path.write_text(json.dumps(article_payload, ensure_ascii=False), encoding="utf-8")
            cmd = ["post-article", str(art_payload_path)]
            if args.headed:
                cmd.append("--headed")
            res = run_node_publisher(cmd)
            if res.returncode != 0:
                print("ERROR: 长文自动化推送失败，请检查控制台输出。", file=sys.stderr)
                has_error = True

        if weitoutiao_data:
            wt_payload_path = tmp_path / "weitoutiao_payload.json"
            wt_payload_path.write_text(json.dumps(weitoutiao_data, ensure_ascii=False), encoding="utf-8")
            cmd = ["post-weitoutiao", str(wt_payload_path)]
            if args.headed:
                cmd.append("--headed")
            res = run_node_publisher(cmd)
            if res.returncode != 0:
                print("ERROR: 微头条自动化推送失败，请检查控制台输出。", file=sys.stderr)
                has_error = True

    if has_error:
        print("\n❌ 今日头条草稿自动推送未完全成功，请根据错误信息排查。", file=sys.stderr)
        return 1

    # Write draft record
    record_path = write_draft_record(
        article_dir=article_dir,
        article_result=article_data,
        weitoutiao_result=weitoutiao_data,
        automated_saved=True,
    )

    print(f"\n🎉 今日头条草稿自动推送流程完成！")
    print(f"✓ 审计记录已写入: {record_path.name}")
    print(f"💡 打开手机「今日头条 App」或「头条号后台」草稿箱即可查看并一键群发。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
