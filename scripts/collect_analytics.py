#!/usr/bin/env python3
"""Collect, archive, compare, and report 3-platform analytics (WeChat, Toutiao, Xiaohongshu).

Modes:
  --mode snapshot   Pull latest 3-platform data, save under data/analytics/snapshots/YYYY-MM-DD/,
                    compare with previous snapshot, and print 3-day review markdown.
  --mode weekly     Ensure today's snapshot exists, compare with ~7d prior snapshot,
                    archive data/analytics/weekly/YYYY-Www-YYYY-MM-DD.md, and optionally
                    push a blue Feishu weekly summary card (--push-feishu).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
ANALYTICS_ROOT = PROJECT_ROOT / "data" / "analytics"
SNAPSHOTS_DIR = ANALYTICS_ROOT / "snapshots"
WEEKLY_DIR = ANALYTICS_ROOT / "weekly"
NODE_MODULES = PROJECT_ROOT / ".agents/skills/guizang-social-card-skill/node_modules"

sys.path.insert(0, str(SCRIPTS_DIR))
import fetch_wechat_stats as fws
import fetch_xhs_stats as fxs
import notify_feishu as nf
import post_to_toutiao as pt


def _node_env() -> dict[str, str]:
    env = os.environ.copy()
    existing = env.get("NODE_PATH", "")
    env["NODE_PATH"] = f"{NODE_MODULES}:{existing}" if existing else str(NODE_MODULES)
    return env


def _fmt_delta(cur: int | float, prev: int | float | None, *, is_float: bool = False) -> str:
    if prev is None:
        return "首次留档"
    d = cur - prev
    sign = "+" if d > 0 else ""
    return f"{sign}{d:.2f}" if is_float else f"{sign}{int(d):,}"


def fetch_wechat(days: int = 30) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="wx-collect-") as td:
        raw_path = Path(td) / "wechat_raw.json"
        res = subprocess.run(
            ["node", str(SCRIPTS_DIR / "wechat_stats_fetcher.js"), "stats", str(raw_path), "--days", str(days)],
            env=_node_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        if res.returncode != 0 or not raw_path.is_file():
            return {"ok": False, "error": (res.stderr or res.stdout or "wechat fetch failed").strip()[-300:]}
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        parsed = fws.parse_wechat_data(raw)
        works = parsed.get("works", [])
        fan_days = parsed.get("fan_days", [])
        latest_fans = fan_days[-1]["cumulate_user"] if fan_days else 0
        net_fans = sum(x.get("netgain_user", 0) for x in fan_days)
        daily_totals = parsed.get("daily_totals") or []
        source_totals = parsed.get("source_totals") or {}
        period_reads = sum(d.get("read_uv", 0) for d in daily_totals)
        period_shares = sum(d.get("share_uv", 0) for d in daily_totals)
        period_colls = sum(d.get("collection_uv", 0) for d in daily_totals)
        rec_reads = source_totals.get("推荐", {}).get("read_uv", 0)
        total_src_reads = sum(v.get("read_uv", 0) for v in source_totals.values()) or 1
        illegals = parsed.get("illegal_records", [])
        return {
            "ok": True,
            "fetched_at": parsed.get("fetched_at", datetime.now().isoformat()),
            "nickname": parsed.get("nickname", "食外"),
            "fans_total": latest_fans,
            "fans_net_30d": net_fans,
            "read_30d": period_reads,
            "share_30d": period_shares,
            "collect_30d": period_colls,
            "recommend_ratio": round(rec_reads / total_src_reads * 100, 1),
            "works_count": len(works),
            "illegal_count": len(illegals),
            "latest_illegal": illegals[0] if illegals else None,
            "works": works[:40],
        }


def fetch_toutiao() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="tt-collect-") as td:
        raw_path = Path(td) / "toutiao_raw.json"
        res = subprocess.run(
            ["node", str(SCRIPTS_DIR / "toutiao_publisher.js"), "fetch-stats", str(raw_path), "--type", "all"],
            env=_node_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        if res.returncode != 0 or not raw_path.is_file():
            return {"ok": False, "error": (res.stderr or res.stdout or "toutiao fetch failed").strip()[-300:]}
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        parsed = pt.parse_stat_payload(raw)
        wtt = parsed.get("weitoutiao", [])
        art = parsed.get("articles", [])
        wtt_reads = sum(x.get("read", 0) for x in wtt)
        wtt_imps = sum(x.get("impression", 0) for x in wtt)
        wtt_fav = sum(x.get("repin", 0) for x in wtt)
        art_reads = sum(x.get("read", 0) for x in art)
        art_imps = sum(x.get("impression", 0) for x in art)
        art_fav = sum(x.get("repin", 0) for x in art)
        earnings = round(sum(float(x.get("income_yuan", 0) or 0) for x in wtt + art), 2)
        return {
            "ok": True,
            "fetched_at": raw.get("fetched_at", datetime.now().isoformat()),
            "wtt_count": len(wtt),
            "wtt_reads": wtt_reads,
            "wtt_impressions": wtt_imps,
            "wtt_ctr": round(wtt_reads / wtt_imps * 100, 2) if wtt_imps else 0.0,
            "wtt_collects": wtt_fav,
            "art_count": len(art),
            "art_reads": art_reads,
            "art_impressions": art_imps,
            "art_ctr": round(art_reads / art_imps * 100, 2) if art_imps else 0.0,
            "art_collects": art_fav,
            "earnings_total": earnings,
            "recent_wtt": wtt[:20],
            "recent_art": art[:20],
        }


def fetch_xiaohongshu() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="xhs-collect-") as td:
        raw_path = Path(td) / "xhs_raw.json"
        res = subprocess.run(
            ["node", str(SCRIPTS_DIR / "xhs_stats_fetcher.js"), "stats", str(raw_path)],
            env=_node_env(),
            capture_output=True,
            text=True,
            timeout=120,
        )
        if res.returncode != 0 or not raw_path.is_file():
            return {"ok": False, "error": (res.stderr or res.stdout or "xhs fetch failed").strip()[-300:]}
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        parsed = fxs.parse_xhs_data(raw)
        notes = parsed.get("notes", [])
        total_views = sum(n.get("reads", 0) for n in notes)
        total_likes = sum(n.get("likes", 0) for n in notes)
        total_collects = sum(n.get("collects", 0) for n in notes)
        total_comments = sum(n.get("comments", 0) for n in notes)
        return {
            "ok": True,
            "fetched_at": raw.get("fetched_at", datetime.now().isoformat()),
            "fans_total": parsed.get("account", {}).get("fans_count", 0),
            "notes_count": len(notes),
            "total_views": total_views,
            "total_likes": total_likes,
            "total_collects": total_collects,
            "total_comments": total_comments,
            "account_summary": parsed.get("account", {}),
            "notes": notes[:30],
        }


def load_snapshot(day_dir: Path) -> dict[str, Any]:
    out = {"date": day_dir.name}
    for key in ("wechat", "toutiao", "xiaohongshu"):
        p = day_dir / f"{key}.json"
        out[key] = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"ok": False, "error": "missing"}
    return out


def find_prior_snapshot(today_str: str, *, target_days_ago: int | None = None) -> dict[str, Any] | None:
    if not SNAPSHOTS_DIR.is_dir():
        return None
    dirs = sorted([d for d in SNAPSHOTS_DIR.iterdir() if d.is_dir() and d.name < today_str])
    if not dirs:
        return None
    if target_days_ago is None:
        return load_snapshot(dirs[-1])
    today_d = date.fromisoformat(today_str)
    target_d = today_d - timedelta(days=target_days_ago)
    best = min(dirs, key=lambda d: abs((date.fromisoformat(d.name) - target_d).days))
    return load_snapshot(best)


def collect_today_snapshot(today_str: str, *, force: bool = False) -> dict[str, Any]:
    day_dir = SNAPSHOTS_DIR / today_str
    day_dir.mkdir(parents=True, exist_ok=True)
    if not force and all((day_dir / f"{k}.json").is_file() for k in ("wechat", "toutiao", "xiaohongshu")):
        snap = load_snapshot(day_dir)
        if snap["wechat"].get("ok") and snap["toutiao"].get("ok") and snap["xiaohongshu"].get("ok"):
            return snap

    wx = fetch_wechat(days=30)
    tt = fetch_toutiao()
    xhs = fetch_xiaohongshu()

    (day_dir / "wechat.json").write_text(json.dumps(wx, ensure_ascii=False, indent=2), encoding="utf-8")
    (day_dir / "toutiao.json").write_text(json.dumps(tt, ensure_ascii=False, indent=2), encoding="utf-8")
    (day_dir / "xiaohongshu.json").write_text(json.dumps(xhs, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"date": today_str, "wechat": wx, "toutiao": tt, "xiaohongshu": xhs}


def build_report(cur: dict[str, Any], prev: dict[str, Any] | None, *, kind: str = "3day") -> tuple[str, str]:
    """Build (markdown_report, feishu_card_markdown)."""
    today_str = cur["date"]
    prev_label = prev["date"] if prev else "无上期基准（首次留档）"
    wx, tt, xhs = cur["wechat"], cur["toutiao"], cur["xiaohongshu"]
    pwx = prev["wechat"] if (prev and prev["wechat"].get("ok")) else None
    ptt = prev["toutiao"] if (prev and prev["toutiao"].get("ok")) else None
    pxhs = prev["xiaohongshu"] if (prev and prev["xiaohongshu"].get("ok")) else None

    # 1. Overview lines
    if wx.get("ok"):
        wx_fans_d = _fmt_delta(wx["fans_total"], pwx["fans_total"] if pwx else None)
        wx_read_d = _fmt_delta(wx["read_30d"], pwx["read_30d"] if pwx else None)
        wx_ill_d = (wx["illegal_count"] - pwx["illegal_count"]) if pwx else 0
        wx_ill_txt = "✅ 0 新增" if wx_ill_d <= 0 else f"⚠️ 新增 {wx_ill_d} 条"
        wx_line = (
            f"**微信公众号**：粉丝 `{wx['fans_total']}`（较上期 `{wx_fans_d}`）｜"
            f"近30天阅读 `{wx['read_30d']:,}`（`{wx_read_d}`，推荐占 `{wx['recommend_ratio']}%`）｜"
            f"分享 `{wx['share_30d']}`｜收藏 `{wx['collect_30d']}`｜违规：`{wx_ill_txt}`"
        )
    else:
        wx_line = f"**微信公众号**：⚠️ 拉取失败（{wx.get('error', '')[:80]}）"

    if tt.get("ok"):
        wtt_rd_d = _fmt_delta(tt["wtt_reads"], ptt["wtt_reads"] if ptt else None)
        art_rd_d = _fmt_delta(tt["art_reads"], ptt["art_reads"] if ptt else None)
        earn_d = _fmt_delta(tt["earnings_total"], ptt["earnings_total"] if ptt else None, is_float=True)
        tt_line = (
            f"**今日头条**：微头条累计阅读 `{tt['wtt_reads']:,}`（`{wtt_rd_d}`，CTR `{tt['wtt_ctr']}%`）｜"
            f"长文累计阅读 `{tt['art_reads']:,}`（`{art_rd_d}`）｜总收益 `¥{tt['earnings_total']:.2f}`（`{earn_d}`）"
        )
    else:
        tt_line = f"**今日头条**：⚠️ 拉取失败（{tt.get('error', '')[:80]}）"

    if xhs.get("ok"):
        xhs_fans = xhs.get("fans_total", xhs.get("account_summary", {}).get("fans_count", 0))
        pxhs_fans = pxhs.get("fans_total", pxhs.get("account_summary", {}).get("fans_count", 0)) if pxhs else None
        xhs_f_d = _fmt_delta(xhs_fans, pxhs_fans)
        xhs_v_d = _fmt_delta(xhs["total_views"], pxhs["total_views"] if pxhs else None)
        xhs_int = xhs["total_likes"] + xhs["total_collects"] + xhs["total_comments"]
        p_int = (pxhs["total_likes"] + pxhs["total_collects"] + pxhs["total_comments"]) if pxhs else None
        xhs_int_d = _fmt_delta(xhs_int, p_int)
        xhs_line = (
            f"**小红书**：粉丝 `{xhs_fans}`（`{xhs_f_d}`）｜已抓取笔记 `{xhs['notes_count']}` 篇｜"
            f"累计阅读 `{xhs['total_views']:,}`（`{xhs_v_d}`）｜赞藏评 `{xhs_int:,}`（`{xhs_int_d}`）"
        )
    else:
        xhs_line = f"**小红书**：⚠️ 拉取失败（{xhs.get('error', '')[:80]}）"

    # 2. Top performers
    top_lines = []
    if wx.get("ok") and wx.get("works"):
        top_wx = sorted(wx["works"], key=lambda w: w.get("read_count", 0), reverse=True)[:2]
        for w in top_wx:
            top_lines.append(
                f"- 🟢 公众号（{w.get('content_type','长文')}｜{w.get('publish_time','')[:16]}）："
                f"《{w.get('title','')[:26]}》阅读 `{w.get('read_count',0)}`（昨日 `+{w.get('yesterday_read',0)}`）"
            )
    if xhs.get("ok") and xhs.get("notes"):
        top_xhs = sorted(xhs["notes"], key=lambda n: n.get("reads", 0), reverse=True)[:1]
        for n in top_xhs:
            top_lines.append(
                f"- 🔴 小红书：《{str(n.get('title',''))[:26]}》阅读 `{n.get('reads',0):,}`｜赞 `{n.get('likes',0)}` 藏 `{n.get('collects',0)}`"
            )
    if tt.get("ok") and tt.get("recent_wtt"):
        top_tt = sorted(tt["recent_wtt"][:10], key=lambda x: x.get("read", 0), reverse=True)[:1]
        for x in top_tt:
            top_lines.append(
                f"- 🟠 头条近10条微头条最佳（{x.get('publish_time','')[:16]}）："
                f"「{str(x.get('summary',''))[:24]}…」阅读 `{x.get('read',0)}`｜CTR `{x.get('click_rate_pct',0)}%`"
            )
    if not top_lines:
        top_lines.append("- 暂无可排序作品明细")

    # 3. Alerts (low-read recent WeChat works published >24h ago or illegal increase)
    alerts = []
    if wx.get("ok"):
        if pwx and wx["illegal_count"] > pwx["illegal_count"]:
            alerts.append(f"⚠️ 微信公众号后台新增违规记录（累计 {wx['illegal_count']} 条），请立刻登录后台核查！")
        cutoff = (datetime.now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M")
        week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
        low_wx = [
            w for w in wx.get("works", [])
            if week_ago <= w.get("publish_time", "") <= cutoff and w.get("read_count", 0) < 10
        ]
        if low_wx:
            titles = "、".join(f"《{w.get('title','')[:16]}》({w.get('read_count',0)})" for w in low_wx[:3])
            alerts.append(f"⚠️ 公众号近7天发超24h仍低于10阅读（{len(low_wx)}篇）：{titles}")
    if not wx.get("ok") or not tt.get("ok") or not xhs.get("ok"):
        alerts.append("⚠️ 部分平台拉取失败（可能登录态过期），请检查对应 Chrome profile 登录态。")
    if not alerts:
        alerts.append("✅ 本期三平台无新增违规，无拉取异常。")

    # 4. Conclusions
    conclusions = [
        "1. **赛道保持主次平衡**：以已验证起量的「盆底/控尿 + 护关节」稳住推荐池，同时保持 30%~40%「稳糖/餐桌营养/中老年自查」拉高新粉留存。",
        "2. **锁死非整点错峰窗口**：继续避开 `06:00` 低谷与 `:00` 整点洪峰，坚持公众号午休 `12:25-12:45` + 贴图错峰、小红书 `09:55`、头条微头条上午 `09:15-09:35` + 长文晚间 `19:15-19:25`。",
        "3. **黄金 5 分钟首评冷启动**：关注各平台发后 5 分钟内复制飞书卡片里的置顶首评，持续放大互动率与转粉率。",
    ]

    iso_year, iso_week, _ = date.fromisoformat(today_str).isocalendar()
    if kind == "weekly":
        title = f"📊 食外 · 三平台数据周报（{iso_year}-W{iso_week:02d}｜截至 {today_str}）"
        archive_rel = f"data/analytics/weekly/{iso_year}-W{iso_week:02d}-{today_str}.md"
    else:
        title = f"📈 食外 · 三平台 3 天数据复盘（{today_str}｜对比 {prev_label}）"
        archive_rel = f"data/analytics/snapshots/{today_str}/3day-summary.md"

    card_md = (
        f"**对比基准**：`{prev_label}` → `{today_str}`\n\n"
        f"**一、三平台核心大盘**\n"
        f"- {wx_line}\n"
        f"- {tt_line}\n"
        f"- {xhs_line}\n\n"
        f"**二、近期重点作品表现**\n"
        + "\n".join(top_lines)
        + "\n\n**三、异常与风控预警**\n"
        + "\n".join(f"- {a}" for a in alerts)
        + "\n\n**四、核心结论与微调建议**\n"
        + "\n".join(conclusions)
        + f"\n\n*本地留档：`{archive_rel}`*"
    )

    full_md = f"# {title}\n\n{card_md}\n"
    return full_md, card_md


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect 3-platform analytics, archive locally, and send weekly Feishu report.")
    parser.add_argument("--mode", choices=["snapshot", "weekly"], default="snapshot")
    parser.add_argument("--force", action="store_true", help="Force fresh fetch even if today's snapshot exists.")
    parser.add_argument("--push-feishu", action="store_true", help="Push blue summary card to Feishu webhook.")
    parser.add_argument("--macos-notify", action="store_true", help="Also display a macOS desktop notification.")
    args = parser.parse_args(argv)

    today_str = date.today().isoformat()
    cur = collect_today_snapshot(today_str, force=args.force)

    if args.mode == "weekly":
        prev = find_prior_snapshot(today_str, target_days_ago=7)
        full_md, card_md = build_report(cur, prev, kind="weekly")
        WEEKLY_DIR.mkdir(parents=True, exist_ok=True)
        iso_year, iso_week, _ = date.fromisoformat(today_str).isocalendar()
        out_path = WEEKLY_DIR / f"{iso_year}-W{iso_week:02d}-{today_str}.md"
        out_path.write_text(full_md, encoding="utf-8")
        print(full_md)
        if args.push_feishu:
            webhook_url, secret = nf.load_feishu_config()
            if not webhook_url:
                print("ERROR: FEISHU_WEBHOOK_URL 未配置", file=sys.stderr)
                return 1
            header = f"📊 食外 · 三平台数据周报（{iso_year}-W{iso_week:02d}｜截至 {today_str}）"
            res = nf.send_feishu_card(webhook_url, header, card_md, template="wathet", secret=secret)
            print("OK Feishu weekly card sent:", res)
            if args.macos_notify:
                nf.send_macos_notification(header, "本周三平台数据周报已推送至飞书群")
    else:
        prev = find_prior_snapshot(today_str, target_days_ago=None)
        full_md, _ = build_report(cur, prev, kind="3day")
        out_path = SNAPSHOTS_DIR / today_str / "3day-summary.md"
        out_path.write_text(full_md, encoding="utf-8")
        print(full_md)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
