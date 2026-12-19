#!/usr/bin/env python3
"""Fetch and analyze Xiaohongshu Creator Platform stats via Playwright Chrome."""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
FETCHER_JS = SCRIPTS_DIR / "xhs_stats_fetcher.js"
NODE_MODULES = PROJECT_ROOT / ".agents/skills/guizang-social-card-skill/node_modules"


def run_node(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    existing = env.get("NODE_PATH", "")
    env["NODE_PATH"] = f"{NODE_MODULES}:{existing}" if existing else str(NODE_MODULES)
    return subprocess.run(["node", str(FETCHER_JS)] + args, env=env, text=True)


def _safe_int(val: Any) -> int:
    try:
        return int(float(val))
    except Exception:
        return 0


def _safe_float(val: Any) -> float:
    try:
        return float(val)
    except Exception:
        return 0.0


def _fmt_ts(val: Any) -> str:
    if isinstance(val, str) and ("-" in val or "/" in val):
        return val[:16]
    try:
        v = int(val)
        if v > 10_000_000_000:
            v //= 1000
        if v > 1_000_000_000:
            return datetime.fromtimestamp(v).strftime("%Y-%m-%d %H:%M")
    except Exception:
        pass
    return str(val or "")


def parse_xhs_data(raw: dict[str, Any]) -> dict[str, Any]:
    apis = raw.get("captured_apis") or {}
    notes_by_id: dict[str, dict[str, Any]] = {}
    account_info: dict[str, Any] = {}

    def merge_note(nid: str, patch: dict[str, Any]) -> None:
        if not nid:
            return
        cur = notes_by_id.setdefault(nid, {
            "note_id": nid,
            "title": "",
            "publish_time": "",
            "type": "图文",
            "impressions": 0,
            "reads": 0,
            "cover_ctr": 0.0,
            "likes": 0,
            "collects": 0,
            "comments": 0,
            "shares": 0,
            "fan_gains": 0,
            "avg_view_sec": 0.0,
        })
        for k, v in patch.items():
            if isinstance(v, str) and v and not cur.get(k):
                cur[k] = v
            elif isinstance(v, (int, float)) and v > cur.get(k, 0):
                cur[k] = v

    # Walk all captured JSON payloads to robustly extract account metrics & note lists
    for api_key, entries in apis.items():
        for entry in entries:
            payload = entry.get("data") or {}
            data = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(data, dict):
                continue

            # Account profile / base metrics
            if "user_info" in data or "fans_count" in data or "nickname" in data or "account" in api_key or "base" in api_key:
                for k in ("nickname", "name", "user_name", "fans_count", "follow_count", "liked_count", "collected_count", "note_count", "seven_day_read_count", "thirty_day_read_count"):
                    if k in data and data[k] not in (None, ""):
                        account_info[k] = data[k]
                if isinstance(data.get("base"), dict):
                    for k, v in data["base"].items():
                        if v not in (None, ""):
                            account_info[k] = v

            # Note lists (covers both note-manager posted notes and datacenter note/analyze lists)
            list_candidates = []
            for list_key in ("notes", "note_infos", "list", "items", "data_list"):
                if isinstance(data.get(list_key), list):
                    list_candidates.append(data[list_key])

            for nlist in list_candidates:
                for item in nlist:
                    if not isinstance(item, dict):
                        continue
                    nid = str(item.get("id") or item.get("note_id") or item.get("noteId") or "").strip()
                    if not nid:
                        continue
                    title = str(item.get("display_title") or item.get("title") or item.get("base_title") or "").strip()
                    pub = _fmt_ts(item.get("post_time") or item.get("time") or item.get("create_time") or item.get("publish_time"))
                    ntype = "视频" if str(item.get("type", "")).lower() in {"video", "2"} else "图文"
                    impressions = _safe_int(item.get("imp_count") or item.get("impression_count") or item.get("exposure_count"))
                    reads = _safe_int(item.get("read_count") or item.get("view_count") or item.get("views"))
                    ctr = _safe_float(item.get("coverClickRate") or item.get("cover_click_rate") or item.get("click_rate"))
                    if ctr > 1.0:
                        ctr = ctr / 100.0
                    elif ctr == 0 and impressions > 0 and reads > 0:
                        ctr = reads / impressions

                    merge_note(nid, {
                        "title": title,
                        "publish_time": pub,
                        "type": ntype,
                        "impressions": impressions,
                        "reads": reads,
                        "cover_ctr": round(ctr, 4),
                        "likes": _safe_int(item.get("like_count") or item.get("likes")),
                        "collects": _safe_int(item.get("collect_count") or item.get("collected_count") or item.get("fav_count")),
                        "comments": _safe_int(item.get("comment_count") or item.get("comments")),
                        "shares": _safe_int(item.get("share_count") or item.get("shares")),
                        "fan_gains": _safe_int(item.get("increase_fans_count") or item.get("follow_count") or item.get("fans_increase")),
                        "avg_view_sec": round(_safe_float(item.get("view_time_avg") or item.get("avg_view_time")), 1),
                    })

    notes = sorted(notes_by_id.values(), key=lambda x: x.get("publish_time", ""), reverse=True)
    return {
        "fetched_at": raw.get("fetched_at", ""),
        "account": account_info,
        "notes": notes,
        "captured_api_keys": raw.get("captured_api_keys", []),
    }


def render_markdown(parsed: dict[str, Any]) -> str:
    notes = parsed["notes"]
    acct = parsed["account"]
    total_imp = sum(n["impressions"] for n in notes)
    total_reads = sum(n["reads"] for n in notes)
    imp_notes = [n for n in notes if n["impressions"] > 0]
    imp_reads = sum(n["reads"] for n in imp_notes)
    total_likes = sum(n["likes"] for n in notes)
    total_collects = sum(n["collects"] for n in notes)
    total_comments = sum(n["comments"] for n in notes)
    total_shares = sum(n["shares"] for n in notes)
    total_fans_gain = sum(n["fan_gains"] for n in notes)
    avg_ctr = (imp_reads / total_imp * 100) if total_imp > 0 else 0.0
    collect_rate = (total_collects / total_reads * 100) if total_reads > 0 else 0.0

    nick = acct.get("nickname") or acct.get("name") or "小红书创作者账号"
    lines = [
        f"# 小红书作品数据报告（账号：{nick}）\n",
        f"> 拉取时间：{parsed['fetched_at']}\n",
        "## 一、大盘概览\n",
        f"- **已抓取笔记**：共 **{len(notes)}** 篇",
        f"- **流量汇总**：曝光 **{total_imp:,}** ｜ 观看/阅读 **{total_reads:,}**（整体点击率 **{avg_ctr:.2f}%**）",
        f"- **互动汇总**：点赞 **{total_likes:,}** ｜ 收藏 **{total_collects:,}**（收藏率 **{collect_rate:.2f}%**）｜ 评论 **{total_comments:,}** ｜ 分享 **{total_shares:,}** ｜ 笔记涨粉 **{total_fans_gain:,}**",
    ]
    if acct.get("fans_count") is not None:
        lines.append(f"- **当前粉丝总量**：**{_safe_int(acct['fans_count']):,}**")

    lines.append("\n## 二、最新笔记明细\n")
    lines.append("| 序号 | 发布时间 | 形态 | 标题 | 曝光 | 观看 | 点击率 | 点赞 | 收藏 | 评论 | 涨粉 |")
    lines.append("|---:|:---|:---:|:---|---:|---:|---:|---:|---:|---:|---:|")
    for idx, n in enumerate(notes[:50], 1):
        title = (n["title"] or "(无标题)").replace("|", "｜")
        ctr_str = f"{n['cover_ctr'] * 100:.2f}%" if n["cover_ctr"] > 0 else "-"
        lines.append(
            f"| {idx} | {n['publish_time']} | {n['type']} | {title} | "
            f"{n['impressions']:,} | {n['reads']:,} | {ctr_str} | {n['likes']:,} | {n['collects']:,} | {n['comments']:,} | {n['fan_gains']:,} |"
        )

    top_notes = sorted(notes, key=lambda x: (x["reads"], x["likes"] + x["collects"]), reverse=True)[:10]
    if top_notes:
        lines.append("\n## 三、观看 Top 10\n")
        for idx, n in enumerate(top_notes, 1):
            ctr_str = f" / 点击率 {n['cover_ctr'] * 100:.2f}%" if n["cover_ctr"] > 0 else ""
            lines.append(
                f"{idx}. `{n['publish_time']}` **{n['title'] or '(无标题)'}** — 曝光 {n['impressions']:,} / 观看 {n['reads']:,}{ctr_str} / 点赞 {n['likes']} / 收藏 {n['collects']} / 涨粉 {n['fan_gains']}"
            )
    return "\n".join(lines) + "\n"


def export_csv(notes: list[dict[str, Any]], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["note_id", "publish_time", "type", "title", "impressions", "reads", "cover_ctr", "likes", "collects", "comments", "shares", "fan_gains", "avg_view_sec"]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for n in notes:
            writer.writerow({k: n.get(k, "") for k in fields})


def main() -> int:
    parser = argparse.ArgumentParser(description="拉取小红书创作者平台数据（账号概览 + 笔记明细）")
    parser.add_argument("--login", action="store_true", help="弹出 Chrome 登录小红书创作者平台并持久化登录态")
    parser.add_argument("--check-login", action="store_true", help="检查当前小红书创作者登录态是否有效")
    parser.add_argument("--stats", action="store_true", help="拉取小红书后台数据（默认行为）")
    parser.add_argument("--headed", action="store_true", help="有头浏览器模式运行")
    parser.add_argument("--from-json", type=Path, help="从已有原始 JSON 离线解析报告")
    parser.add_argument("--save-raw", type=Path, help="保存原始抓取 JSON 到指定路径")
    parser.add_argument("--export-csv", type=Path, help="导出笔记明细 CSV")
    parser.add_argument("--export-md", type=Path, help="导出 Markdown 复盘报告")
    args = parser.parse_args()

    if args.login:
        return run_node(["login"]).returncode
    if args.check_login:
        return run_node(["check-login"]).returncode

    if args.from_json:
        raw = json.loads(args.from_json.read_text(encoding="utf-8"))
    else:
        raw_path = args.save_raw or Path(tempfile.mkdtemp(prefix="xhs-stats-")) / "xhs_raw.json"
        cmd = ["stats", str(raw_path)]
        if args.headed:
            cmd.append("--headed")
        res = run_node(cmd)
        if res.returncode != 0:
            return res.returncode
        raw = json.loads(raw_path.read_text(encoding="utf-8"))

    parsed = parse_xhs_data(raw)
    md = render_markdown(parsed)
    print(md)

    if args.export_md:
        args.export_md.parent.mkdir(parents=True, exist_ok=True)
        args.export_md.write_text(md, encoding="utf-8")
        print(f"✓ Markdown 报告已导出: {args.export_md}")
    if args.export_csv:
        export_csv(parsed["notes"], args.export_csv)
        print(f"✓ CSV 明细已导出: {args.export_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
