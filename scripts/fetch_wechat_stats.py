#!/usr/bin/env python3
"""Fetch and analyze WeChat Official Account stats (articles + newspic + fans) via Playwright Chrome."""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
FETCHER_JS = SCRIPTS_DIR / "wechat_stats_fetcher.js"
NODE_MODULES = PROJECT_ROOT / ".agents/skills/guizang-social-card-skill/node_modules"


def run_node(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    existing = env.get("NODE_PATH", "")
    env["NODE_PATH"] = f"{NODE_MODULES}:{existing}" if existing else str(NODE_MODULES)
    return subprocess.run(["node", str(FETCHER_JS)] + args, env=env, text=True)


def _fmt_ts(ts: Any) -> str:
    try:
        v = int(ts)
        if v > 10_000_000_000:
            v //= 1000
        if v > 1_000_000_000:
            return datetime.fromtimestamp(v).strftime("%Y-%m-%d %H:%M")
    except Exception:
        pass
    return str(ts or "")


def _safe_int(val: Any) -> int:
    try:
        return int(float(val))
    except Exception:
        return 0


def parse_wechat_data(raw: dict[str, Any]) -> dict[str, Any]:
    account = raw.get("account") or {}
    nickname = account.get("nickname") or (account.get("wxData") or {}).get("nick_name") or "微信公众号"
    api = raw.get("api_results") or {}

    # 1. Parse fan growth
    fan_days: list[dict[str, Any]] = []
    ua = api.get("useranalysis") or {}
    user_list = ua.get("category_list") or []
    if user_list and isinstance(user_list, list):
        # WeChat useranalysis returns category_list[0].list
        first_cat = user_list[0] if isinstance(user_list[0], dict) else {}
        for row in first_cat.get("list") or []:
            fan_days.append({
                "date": row.get("date", ""),
                "new_user": _safe_int(row.get("new_user")),
                "cancel_user": _safe_int(row.get("cancel_user")),
                "netgain_user": _safe_int(row.get("netgain_user")),
                "cumulate_user": _safe_int(row.get("cumulate_user")),
            })
    elif isinstance(ua.get("list"), list):
        for row in ua["list"]:
            fan_days.append({
                "date": row.get("ref_date") or row.get("date", ""),
                "new_user": _safe_int(row.get("new_user")),
                "cancel_user": _safe_int(row.get("cancel_user")),
                "netgain_user": _safe_int(row.get("netgain_user") or (_safe_int(row.get("new_user")) - _safe_int(row.get("cancel_user")))),
                "cumulate_user": _safe_int(row.get("cumulate_user")),
            })

    # 2. Parse modern daily_v2 per-article stats (article_stat_list: msg_id, title, ref_date, total_read_uv, read_uv_ratio, tendency_list)
    single_by_msgid: dict[str, dict[str, Any]] = {}
    single_by_title: dict[str, dict[str, Any]] = {}
    for row in api.get("article_stat_list") or []:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or "").strip()
        msgid = str(row.get("msg_id") or "").strip()
        read_uv = _safe_int(row.get("total_read_uv"))
        ratio = float(row.get("read_uv_ratio") or 0.0)
        # Extract yesterday's read count from tendency_list ("YYYYMMDD_0,0,...,82")
        yesterday_read = 0
        tlist = str(row.get("tendency_list") or "")
        if "_" in tlist:
            nums = [x for x in tlist.split("_", 1)[1].split(",") if x.strip()]
            if nums:
                yesterday_read = _safe_int(nums[-1])
        rec = {
            "msg_id": msgid,
            "title": title,
            "publish_time": str(row.get("ref_date") or "").replace("/", "-"),
            "read_count": read_uv,
            "read_ratio": ratio,
            "yesterday_read": yesterday_read,
        }
        if msgid:
            single_by_msgid[msgid] = rec
        if title:
            prev = single_by_title.get(title)
            if not prev or read_uv >= prev["read_count"]:
                single_by_title[title] = rec

    # 3. Parse published list (cgi-bin/appmsgpublish) — includes BOTH articles and newspic (贴图)
    published_works: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    publish_sources = list(api.get("publish_pages") or [])

    for page_obj in publish_sources:
        if not isinstance(page_obj, dict):
            continue
        pub_page = page_obj.get("publish_page")
        if isinstance(pub_page, str):
            try:
                pub_page = json.loads(pub_page)
            except Exception:
                continue
        if not isinstance(pub_page, dict):
            continue
        for entry in pub_page.get("publish_list") or []:
            pub_info = entry.get("publish_info")
            if isinstance(pub_info, str):
                try:
                    pub_info = json.loads(pub_info)
                except Exception:
                    continue
            if not isinstance(pub_info, dict):
                continue
            sent_info = pub_info.get("sent_info") or {}
            pub_time = _fmt_ts(sent_info.get("time"))
            pub_type = pub_info.get("type")  # 9=群发, 1=发表
            for appmsg in pub_info.get("appmsgex") or []:
                title = str(appmsg.get("title") or "").strip()
                if not title:
                    continue
                dedup_key = f"{pub_time}|{title}"
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                show_type = appmsg.get("item_show_type")
                is_newspic = str(show_type) in {"8", "10"} or bool(appmsg.get("pic_cdn_url_list"))
                msgid = str(appmsg.get("appmsgid") or "").strip()
                stat = single_by_msgid.get(msgid) or single_by_title.get(title) or {}
                published_works.append({
                    "title": title,
                    "publish_time": pub_time or _fmt_ts(appmsg.get("create_time")),
                    "content_type": "贴图" if is_newspic else "长文",
                    "delivery_mode": "群发" if pub_type == 9 else "发表(公域)",
                    "read_count": _safe_int(stat.get("read_count")),
                    "yesterday_read": _safe_int(stat.get("yesterday_read")),
                    "read_ratio": float(stat.get("read_ratio") or 0.0),
                    "link": str(appmsg.get("link") or ""),
                })

    # Add any stat items not in top 100 publish_list
    pub_titles = {w["title"] for w in published_works}
    for title, rec in single_by_title.items():
        if title not in pub_titles:
            published_works.append({
                "title": rec["title"],
                "publish_time": rec["publish_time"],
                "content_type": "长文",
                "delivery_mode": "历史",
                "read_count": rec["read_count"],
                "yesterday_read": rec["yesterday_read"],
                "read_ratio": rec["read_ratio"],
                "link": "",
            })

    published_works.sort(key=lambda x: x.get("publish_time", ""), reverse=True)

    # 4. Parse daily trends & scene/source breakdown from tendency_and_source (verified against WeChat MP daily_v2 UI)
    SCENE_NAMES = {
        0: "公众号消息",
        1: "聊天会话",
        2: "朋友圈",
        4: "公众号主页",
        5: "其它",
        6: "推荐",
        7: "搜一搜",
        9999: "全部",
    }
    daily_totals: list[dict[str, Any]] = []
    source_totals: dict[str, dict[str, int]] = {}
    ts_obj = api.get("tendency_and_source") or {}
    t_list = ((ts_obj.get("all_article_stat_tendency") or {}).get("list")) or []
    for row in t_list:
        if not isinstance(row, dict):
            continue
        sc = _safe_int(row.get("scene"))
        read_uv = _safe_int(row.get("read_uv"))
        share_uv = _safe_int(row.get("share_uv"))
        coll_uv = _safe_int(row.get("collection_uv"))
        if sc == 9999:
            daily_totals.append({
                "date": _fmt_ts(row.get("date"))[:10],
                "read_uv": read_uv,
                "share_uv": share_uv,
                "collection_uv": coll_uv,
            })
        else:
            sname = SCENE_NAMES.get(sc, f"渠道{sc}")
            bucket = source_totals.setdefault(sname, {"read_uv": 0, "share_uv": 0})
            bucket["read_uv"] += read_uv
            bucket["share_uv"] += share_uv

    # 5. Parse account violation records (illegal_records)
    illegal_records: list[dict[str, Any]] = []
    now_ts = int(datetime.now().timestamp())
    for rec in api.get("illegal_records") or []:
        if not isinstance(rec, dict):
            continue
        ts = _safe_int(rec.get("create_timestamp"))
        days_ago = max(0, (now_ts - ts) // 86400) if ts > 0 else -1
        illegal_records.append({
            "id": rec.get("id"),
            "date": _fmt_ts(ts),
            "days_ago": days_ago,
            "type": rec.get("type"),
            "type_desc": str(rec.get("type_desc") or ""),
            "action_desc": str(rec.get("action_desc") or ""),
            "title": str(rec.get("title") or ""),
        })

    return {
        "fetched_at": raw.get("fetched_at", ""),
        "date_range": raw.get("date_range", {}),
        "nickname": nickname,
        "account_overview": (account.get("overviewText") or [""])[0],
        "fan_days": fan_days,
        "daily_totals": daily_totals,
        "source_totals": source_totals,
        "illegal_records": illegal_records,
        "works": published_works,
    }


def render_markdown(parsed: dict[str, Any]) -> str:
    works = parsed["works"]
    fan_days = parsed["fan_days"]
    daily_totals = parsed.get("daily_totals") or []
    source_totals = parsed.get("source_totals") or {}

    period_reads = sum(d["read_uv"] for d in daily_totals)
    period_shares = sum(d["share_uv"] for d in daily_totals)
    period_colls = sum(d["collection_uv"] for d in daily_totals)
    works_read_sum = sum(w["read_count"] for w in works)
    newspic_works = [w for w in works if w["content_type"] == "贴图"]
    article_works = [w for w in works if w["content_type"] != "贴图"]

    latest_fans = fan_days[-1]["cumulate_user"] if fan_days else 0
    net_fans = sum(d["netgain_user"] for d in fan_days)

    lines = [
        f"# 微信公众号作品数据报告（账号：{parsed['nickname']}）\n",
        f"> 拉取时间：{parsed['fetched_at']} ｜ 统计区间：{parsed['date_range'].get('begin','')} ～ {parsed['date_range'].get('end','')}\n",
        "## 一、大盘概览\n",
        f"- **统计期阅读总览**：阅读人数 **{period_reads:,}**（单篇明细累计 {works_read_sum:,}）｜ 分享 **{period_shares:,}** ｜ 收藏 **{period_colls:,}**",
        f"- **已抓取发表内容**：共 **{len(works)}** 篇（长文 **{len(article_works)}** 篇 ｜ 贴图 **{len(newspic_works)}** 篇）",
    ]
    if fan_days:
        lines.append(f"- **粉丝走势**：最新累计 **{latest_fans:,}** 人 ｜ 统计期内净增 **{net_fans:+d}** 人")
    if parsed.get("account_overview"):
        compact = " ｜ ".join(x.strip() for x in parsed["account_overview"].splitlines() if x.strip())
        lines.append(f"- **首页昨日实时看板**：{compact}")

    illegals = parsed.get("illegal_records") or []
    if illegals:
        latest_v = illegals[0]
        days_ago = latest_v.get("days_ago", -1)
        status_note = (
            f"⚠️ 距今仅 **{days_ago} 天**（处于 90 天隐性推荐修复风险窗，严防二次违规！）"
            if 0 <= days_ago < 90
            else f"✅ 距今已 **{days_ago} 天**（已过 90 天修复观察窗，但仍须严防同类误判）"
        )
        lines.append(
            f"- **账号违规巡检**：历史共 **{len(illegals)}** 条记录；最近一次 `{latest_v['date']}` "
            f"【{latest_v['type']} {latest_v['type_desc']} → {latest_v['action_desc']}】《{latest_v['title']}》｜ {status_note}"
        )
    else:
        lines.append("- **账号违规巡检**：✅ 0 条违规记录")

    if source_totals:
        lines.append("\n## 二、阅读流量来源分布（统计期内）\n")
        lines.append("| 流量渠道 | 阅读人数 | 占比 | 分享人数 |")
        lines.append("|:---|---:|---:|---:|")
        src_sum = sum(v["read_uv"] for v in source_totals.values()) or 1
        for sname, sv in sorted(source_totals.items(), key=lambda kv: kv[1]["read_uv"], reverse=True):
            if sv["read_uv"] == 0 and sv["share_uv"] == 0:
                continue
            pct = sv["read_uv"] / src_sum * 100
            lines.append(f"| {sname} | {sv['read_uv']:,} | {pct:.1f}% | {sv['share_uv']:,} |")

    top_works = sorted([w for w in works if w["read_count"] > 0], key=lambda x: x["read_count"], reverse=True)[:15]
    if top_works:
        lines.append("\n## 三、单篇阅读 Top 15（近统计期）\n")
        lines.append("| 排名 | 发布时间 | 形态 | 方式 | 标题 | 累计阅读人数 | 昨日新增 | 占比 |")
        lines.append("|---:|:---|:---:|:---:|:---|---:|---:|---:|")
        for idx, w in enumerate(top_works, 1):
            title = w["title"].replace("|", "｜")
            ratio_s = f"{w['read_ratio']*100:.1f}%" if w.get("read_ratio") else "-"
            lines.append(
                f"| {idx} | {w['publish_time']} | {w['content_type']} | {w['delivery_mode']} | {title} | "
                f"{w['read_count']:,} | +{w.get('yesterday_read', 0):,} | {ratio_s} |"
            )

    lines.append("\n## 四、最新发表作品明细（前 30 篇）\n")
    lines.append("| 序号 | 发布时间 | 形态 | 方式 | 标题 | 累计阅读人数 | 昨日新增 |")
    lines.append("|---:|:---|:---:|:---:|:---|---:|---:|")
    for idx, w in enumerate(works[:30], 1):
        title = w["title"].replace("|", "｜")
        lines.append(
            f"| {idx} | {w['publish_time']} | {w['content_type']} | {w['delivery_mode']} | {title} | "
            f"{w['read_count']:,} | +{w.get('yesterday_read', 0):,} |"
        )
    return "\n".join(lines) + "\n"


def export_csv(works: list[dict[str, Any]], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["publish_time", "content_type", "delivery_mode", "title", "read_count", "yesterday_read", "read_ratio", "link"]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for w in works:
            writer.writerow({k: w.get(k, "") for k in fields})


def main() -> int:
    parser = argparse.ArgumentParser(description="拉取微信公众号后台数据（长文 + 贴图 + 粉丝）")
    parser.add_argument("--login", action="store_true", help="弹出 Chrome 扫码登录微信公众号后台并持久化登录态")
    parser.add_argument("--check-login", action="store_true", help="检查当前微信公众号登录态是否有效")
    parser.add_argument("--stats", action="store_true", help="拉取微信公众号后台数据（默认行为）")
    parser.add_argument("--days", type=int, default=30, help="统计最近 N 天（默认 30）")
    parser.add_argument("--headed", action="store_true", help="有头浏览器模式运行")
    parser.add_argument("--from-json", type=Path, help="从已有原始 JSON 文件离线解析报告")
    parser.add_argument("--save-raw", type=Path, help="保存原始抓取 JSON 到指定路径")
    parser.add_argument("--export-csv", type=Path, help="导出作品明细 CSV")
    parser.add_argument("--export-md", type=Path, help="导出 Markdown 复盘报告")
    args = parser.parse_args()

    if args.login:
        return run_node(["login"]).returncode
    if args.check_login:
        return run_node(["check-login"]).returncode

    if args.from_json:
        raw = json.loads(args.from_json.read_text(encoding="utf-8"))
    else:
        raw_path = args.save_raw or Path(tempfile.mkdtemp(prefix="wechat-stats-")) / "wechat_raw.json"
        cmd = ["stats", str(raw_path), "--days", str(args.days)]
        if args.headed:
            cmd.append("--headed")
        res = run_node(cmd)
        if res.returncode != 0:
            return res.returncode
        raw = json.loads(raw_path.read_text(encoding="utf-8"))

    parsed = parse_wechat_data(raw)
    md = render_markdown(parsed)
    print(md)

    if args.export_md:
        args.export_md.parent.mkdir(parents=True, exist_ok=True)
        args.export_md.write_text(md, encoding="utf-8")
        print(f"✓ Markdown 报告已导出: {args.export_md}")
    if args.export_csv:
        export_csv(parsed["works"], args.export_csv)
        print(f"✓ CSV 明细已导出: {args.export_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
