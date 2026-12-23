#!/usr/bin/env python3
"""Discover candidate YouTube videos aligned with account analytics and multi-platform health workflows."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import fetch_youtube
import link_registry
import radar

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "sources.json"
DEFAULT_CN_TOPICS_PATH = PROJECT_ROOT / "config" / "cn_seasonal_topics.json"
DEFAULT_OUTPUT_MD = PROJECT_ROOT / "candidates.md"

CORE_TRACK_KEYWORDS = (
    "膝", "关节", "腰", "肩", "颈", "腿", "力", "肌", "跑", "走", "盆底", "排尿", "泌尿", "前列腺",
    "血糖", "控糖", "稳糖", "脂肪肝", "内脏脂肪", "胆固醇", "血脂", "血压",
)


def load_cn_seasonal_topics(
    month: int | None = None,
    config_path: Path = DEFAULT_CN_TOPICS_PATH,
) -> list[dict[str, str]]:
    """Load domestic seasonal & physical-exam hot topics for the given month."""
    if not config_path.exists():
        return []
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    m = month or datetime.now().month
    months_map = data.get("months") or {}
    return list(months_map.get(str(m), []))


def classify_radar_bucket(item: dict[str, Any]) -> str:
    if item.get("radar_bucket") == "cn_hot":
        return "cn_hot"
    cat = str(item.get("category") or "")
    title = str(item.get("title") or "")
    if any(k in cat for k in CORE_TRACK_KEYWORDS) or any(
        k in title.lower()
        for k in ("knee", "back pain", "shoulder", "pelvic", "kegel", "prostate", "nocturia", "blood sugar", "glucose", "fatty liver", "muscle", "strength")
    ):
        return "core"
    return "evergreen"


def select_balanced_candidates(
    candidates: list[dict[str, Any]],
    limit: int,
    rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """Select a balanced 3-tier mix: ~50% domestic hot reverse-search, ~33% core proven track, ~17% evergreen diversity."""
    scored: list[dict[str, Any]] = []
    for item in candidates:
        enriched = dict(item)
        if "base_score" not in enriched:
            enriched["radar_score"] = score_candidate(enriched, rows)
        enriched["radar_bucket"] = classify_radar_bucket(enriched)
        scored.append(enriched)

    scored.sort(
        key=lambda x: (float(x.get("radar_score") or 0.0), int(x.get("views") or 0)),
        reverse=True,
    )

    cn_quota = max(1, round(limit * 0.5)) if any(x["radar_bucket"] == "cn_hot" for x in scored) else 0
    ev_quota = 1 if limit >= 4 and any(x["radar_bucket"] == "evergreen" for x in scored) else 0
    core_quota = max(0, limit - cn_quota - ev_quota)

    selected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_channels: set[str] = set()
    seen_cn_topics: set[str] = set()

    def pick_from(bucket: str, quota: int) -> None:
        picked = 0
        for strict_ch in (True, False):
            if picked >= quota:
                break
            for it in scored:
                if picked >= quota or len(selected) >= limit:
                    break
                vid = str(it.get("video_id") or it.get("url") or "")
                if vid in seen_ids or it["radar_bucket"] != bucket:
                    continue
                ch = str(it.get("channel_name") or "")
                cn_t = str(it.get("cn_hot_topic") or "")
                if bucket == "cn_hot" and cn_t and cn_t in seen_cn_topics:
                    continue
                if strict_ch and ch and ch in seen_channels:
                    continue
                selected.append(it)
                seen_ids.add(vid)
                if ch:
                    seen_channels.add(ch)
                if cn_t:
                    seen_cn_topics.add(cn_t)
                picked += 1

    pick_from("cn_hot", cn_quota)
    pick_from("core", core_quota)
    pick_from("evergreen", ev_quota)

    # Fill any remaining slots by highest overall score
    for it in scored:
        if len(selected) >= limit:
            break
        vid = str(it.get("video_id") or it.get("url") or "")
        if vid not in seen_ids:
            selected.append(it)
            seen_ids.add(vid)

    return selected

# Match the actual video title to the account's Chinese work summaries.
# Channel categories are deliberately broad and cannot establish a topic match.
TOPIC_TERMS = (
    (r"over 40|over 50|after 40|muscle|strength training|lifting|hypertrophy|workout", r"40岁|30岁|健身房|肌肉量|增肌|力量训练|肌少|抗阻|器械"),
    (r"kegel|pelvic floor|urinary|dribble|prostate|nocturia|bladder", r"凯格尔|盆底|前列腺|起夜|夜尿|夜.{0,12}尿意|尿流|排尿"),
    (r"knee pain|shoulder pain|impingement|back pain|sciatica|joint|hip|rotator cuff|squat", r"膝盖|软骨|肩胛|肩膀|腰酸|腰像|梨状肌|关节|臀肌"),
    (r"walking|running|cardio|belly fat|visceral fat|fat loss|shredded", r"快走|跑步|慢跑|腰围|内脏脂肪|肚腩|减肥|狂跑"),
    (r"testosterone|hormone|energy|fatigue", r"睾酮|促睾|精力|疲惫"),
    (r"fatty liver|liver|alcohol|hangover", r"脂肪肝|肝脏|饮酒|解酒|喝酒"),
    (r"glucose|blood sugar|sugar spikes?|insulin", r"血糖|控糖|胰岛素"),
    (r"sleep|insomnia|snoring|apnea|circadian", r"失眠|入睡|深睡|睡眠|呼噜"),
    (r"microbiome|gut health|bloating|digestion|ultra-processed", r"肠道菌群|肠道健康|胀气|消化|轻食"),
)

HIGH_RISK_THROTTLE_EN_RE = re.compile(
    r"\b(?:erectile dysfunction|premature ejaculation|penis size|viagra|cialis|sex drive)\b",
    re.I,
)


def collect_processed_video_ids(project_root: Path = PROJECT_ROOT) -> set[str]:
    """Collect already-processed YouTube video IDs from link-registry.json and articles/*/source-link.txt."""
    done_ids: set[str] = set()
    reg_path = project_root / "link-registry.json"
    if reg_path.is_file():
        try:
            reg = json.loads(reg_path.read_text(encoding="utf-8"))
            entries = reg.get("entries", []) if isinstance(reg, dict) else []
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                for key in (
                    "url_original",
                    "url_normalized",
                    "url",
                    "canonical_url",
                    "normalized_url",
                    "source_url",
                ):
                    val = str(entry.get(key) or "")
                    for vid in re.findall(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", val):
                        done_ids.add(vid)
        except (OSError, json.JSONDecodeError):
            pass

    articles_dir = project_root / "articles"
    if articles_dir.is_dir():
        for link_file in articles_dir.glob("*/source-link.txt"):
            try:
                text = link_file.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for vid in re.findall(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", text):
                done_ids.add(vid)
    return done_ids


def load_latest_toutiao_rows(project_root: Path = PROJECT_ROOT) -> tuple[str | None, list[dict[str, str]]]:
    """Load rows from the latest scratch/toutiao-works-stats-YYYYMMDD.csv snapshot."""
    snapshots = sorted((project_root / "scratch").glob("toutiao-works-stats-????????.csv"))
    if not snapshots:
        return None, []
    latest = snapshots[-1]
    with latest.open(encoding="utf-8-sig", newline="") as stream:
        return latest.stem[-8:], list(csv.DictReader(stream))


def match_account_rows(title: str, rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return matching Weitoutiao stat rows sorted by read count descending."""
    patterns = [cn for en, cn in TOPIC_TERMS if re.search(en, title, re.I)]
    if not patterns:
        return []
    matches = [
        row
        for row in rows
        if row.get("类型") == "微头条"
        and (row.get("阅读量") or "").isdigit()
        and any(re.search(pattern, row.get("内容摘要") or "") for pattern in patterns)
    ]
    matches.sort(key=lambda row: int(row["阅读量"]), reverse=True)
    return matches


def account_examples(title: str, rows: list[dict[str, str]]) -> str:
    matches = match_account_rows(title, rows)
    if not matches:
        return "未在本次快照摘要中匹配到可比作品。"
    samples = [matches[0], matches[-1]] if len(matches) > 1 else matches
    return f"匹配 {len(matches)} 篇；" + " / ".join(
        f"{row['发布时间'][:10]}「{row['内容摘要'][:22]}…」"
        f"{row.get('展现量') or '未知'} 展现、{row['阅读量']} 阅读、{row.get('收藏量') or '未知'} 收藏"
        for row in samples
    )


def score_candidate(item: dict[str, Any], rows: list[dict[str, str]]) -> float:
    """Score a candidate by historical account performance + YouTube views + compliance safety."""
    title = str(item.get("title") or "")
    views = item.get("views")
    view_score = math.log10(max(int(views), 100)) * 8.0 if isinstance(views, int) and views > 0 else 28.0

    matches = match_account_rows(title, rows)
    account_score = 0.0
    if matches:
        top_read = int(matches[0].get("阅读量") or 0)
        top_repin = int(matches[0].get("收藏量") or 0) if (matches[0].get("收藏量") or "").isdigit() else 0
        try:
            top_ctr = float(matches[0].get("点击率(%)") or 0.0)
        except ValueError:
            top_ctr = 0.0
        # Reward proven high-read, high-CTR, high-save tracks
        account_score = (
            min(math.log10(max(top_read, 1)) * 12.0, 38.0)
            + min(top_ctr * 2.2, 22.0)
            + min(top_repin * 0.5, 16.0)
        )

    # Penalize titles likely to trigger Toutiao sexual/explicit traffic throttling
    throttle_penalty = -25.0 if HIGH_RISK_THROTTLE_EN_RE.search(title) else 0.0

    # Mild bonus for sweet-spot duration (5-25 min) when known
    duration = item.get("duration")
    duration_bonus = 6.0 if isinstance(duration, int) and 300 <= duration <= 1500 else 0.0

    return round(view_score + account_score + duration_bonus + throttle_penalty, 2)


def add_account_evidence(candidates: list[dict[str, Any]], project_root: Path = PROJECT_ROOT) -> None:
    snap_date, rows = load_latest_toutiao_rows(project_root)
    for item in candidates:
        title = str(item.get("title", ""))
        item["account_evidence"] = (
            f"头条微头条｜{snap_date} 累计快照｜" + account_examples(title, rows)
            if snap_date
            else "暂无本号带日期的头条数据快照。"
        )
        item["radar_score"] = score_candidate(item, rows)


def filter_candidates(
    candidates: list[dict[str, Any]],
    *,
    min_duration: int = 180,
    max_duration: int = 3600,
    min_views: int = 0,
    exclude_shorts: bool = True,
) -> list[dict[str, Any]]:
    """Filter out Shorts, out-of-range durations, and low-view entries."""
    filtered: list[dict[str, Any]] = []
    for item in candidates:
        url = str(item.get("url") or "")
        raw_link = str(item.get("raw_link") or url)
        title = str(item.get("title") or "")
        if exclude_shorts and ("/shorts/" in raw_link or "#shorts" in title.lower()):
            continue
        duration = item.get("duration")
        if isinstance(duration, int) and duration > 0:
            if duration < min_duration or duration > max_duration:
                continue
        views = item.get("views")
        if min_views > 0 and isinstance(views, int) and views < min_views:
            continue
        filtered.append(item)
    return filtered


def get_channel_rss_url(channel_id: str) -> str:
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"


def parse_iso_datetime(dt_str: str) -> datetime | None:
    try:
        clean_str = dt_str.replace("Z", "+00:00")
        return datetime.fromisoformat(clean_str)
    except Exception:
        return None


def generate_health_recommendation_reason(title: str, category: str, channel_name: str) -> dict[str, str]:
    """Infer platform hook, target audience, and compliant angle based on health topics."""
    title_lower = title.lower()
    hook = "海外循证健康与运动医学科普，兼顾原理拆解与低门槛日常可执行动作。"
    audience = "关注身体养护、精力恢复、体检指标与科学运动的 30 岁以上读者"
    format_type = "4 宫格循证要点卡片 / 日常自查清单"
    suggested_title = f"把【{title[:18]}】拆明白：日常自查与稳妥起点"

    if any(k in title_lower for k in ["knee", "shoulder", "back pain", "sciatica", "impingement", "rotator", "joint", "hip pain"]):
        hook = "直击上下楼梯膝痛、抬手肩痛与久坐腰酸等高频痛点，用物理治疗思路给出居家可跟练的稳定与复位动作。"
        audience = "长期伏案上班族、运动爱好者及有关节僵硬酸痛困扰的中老年读者"
        format_type = "痛点分流自查图 + 居家康复动作打卡流"
        suggested_title = "膝盖肩膀隐隐作痛别急着停掉运动：先排查这几个代偿点"

    elif any(k in title_lower for k in ["over 40", "over 50", "muscle", "strength", "lifting", "hypertrophy", "workout"]):
        hook = "精准对标本号高点击赛道（30～40岁+力量训练与护关节恢复），拆解盲目冲大重量与过度消耗的动作纠偏。"
        audience = "30～55 岁规律健身或准备恢复力量训练、担心练伤肩膝且感觉恢复变慢的读者"
        format_type = "红绿动作对撞卡 + 4 步护关节训练清单"
        suggested_title = "40岁后练力量越练越累？先改掉这几个伤关节旧习惯"

    elif any(k in title_lower for k in ["pelvic", "kegel", "urinary", "dribble", "prostate", "nocturia", "bladder"]):
        hook = "承接本号高收藏高分享的泌尿与盆底康复赛道，用规范临床解剖视角避开限流词，给出分流排查与居家练习。"
        audience = "30 岁以上关注排尿顺畅度、夜间起夜与盆底肌养护的男性读者"
        format_type = "暖杏学术分流排查卡 + 收放节律图示"
        suggested_title = "男士排尿困扰别硬忍：先看懂伴随信号再做盆底收放"

    elif any(k in title_lower for k in ["walking", "running", "cardio", "belly fat", "visceral", "fat loss"]):
        hook = "打破“必须狂跑挨饿才能瘦肚子”的常见误区，拆解低门槛步数、省关节有氧与内脏脂肪代谢边界。"
        audience = "久坐小肚子明显、跑步卡平台期、想靠省力方式稳步减腰围的人群"
        format_type = "运动/饮食反差对比卡 + 低门槛行动清单"
        suggested_title = "不用每天狂跑一小时：看懂有氧误区再减腰围更省力"

    elif any(k in title_lower for k in ["liver", "alcohol", "fatty liver", "detox"]):
        hook = "聚焦不喝酒不吃肥肉却查出脂肪肝的反常识饮食误区与隐匿信号，给出日常餐桌减负参考。"
        audience = "体检提示脂肪肝或转氨酶波动、常吃轻食甜饮或应酬聚餐较多的人群"
        format_type = "翡翠纸质食材红黑榜 + 护肝日常自查卡"
        suggested_title = "滴酒不沾也查出脂肪肝？日常餐桌最容易被忽略的负担"

    elif any(k in title_lower for k in ["glucose", "sugar", "insulin", "diabetes", "carb", "spike"]):
        hook = "解析餐后血糖大幅波动与午后犯困、腰腹囤脂的关联，给出不用极端戒碳水的进食顺序与餐后活动起点。"
        audience = "饭后容易犯困、关注空腹血糖与体重管理的上班族及家庭读者"
        format_type = "餐序对比卡片 + 3 步稳糖日常清单"
        suggested_title = "吃完饭就犯困想吃甜食？调整这几个餐桌细节更稳糖"

    elif any(k in title_lower for k in ["sleep", "deep sleep", "insomnia", "circadian", "wake", "snoring", "apnea"]):
        hook = "拆解非药物睡眠节律调节与夜间呼吸信号，聚焦晨光对时、夜间光线控制与深睡眠恢复条件。"
        audience = "浅睡易醒、早起疲惫、作息紊乱或夜间打鼾的职场与家庭人群"
        format_type = "深空微光昼夜时间轴 + 睡前自查卡"
        suggested_title = "睡够时间还是觉得累？先排查打断深睡眠的这几个信号"

    elif any(k in title_lower for k in ["gut", "microbiome", "inflammation", "ultra-processed", "fiber", "bloating"]):
        hook = "从肠道微生态与超加工食品入手，梳理腹胀、精力下降背后的日常饮食诱因与渐进调整方式。"
        audience = "餐后容易腹胀、排便不规律或关注抗炎饮食的人群"
        format_type = "配料表避坑图鉴 + 肠道减负饮食卡"
        suggested_title = "天天吃轻食还是腹胀？留心配料表里常被忽略的成分"

    return {
        "hook": hook,
        "audience": audience,
        "format_type": format_type,
        "suggested_title": suggested_title,
    }


def fetch_channel_videos_rss(
    channel_id: str,
    channel_name: str,
    category: str,
    days_limit: int = 30,
) -> list[dict[str, Any]]:
    """Fetch recent videos from YouTube Channel RSS feed."""
    rss_url = get_channel_rss_url(channel_id)
    req = urllib.request.Request(
        rss_url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_data = resp.read()
    except Exception:
        return []

    try:
        root = ET.fromstring(xml_data)
    except Exception:
        return []

    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }

    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(days=days_limit)

    results: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", ns):
        video_id_el = entry.find("yt:videoId", ns)
        title_el = entry.find("atom:title", ns)
        published_el = entry.find("atom:published", ns)
        author_el = entry.find("atom:author/atom:name", ns)
        link_el = entry.find("atom:link", ns)
        media_group = entry.find("media:group", ns)
        desc = ""
        views = None

        raw_link = link_el.attrib.get("href", "") if link_el is not None else ""

        if media_group is not None:
            desc_el = media_group.find("media:description", ns)
            if desc_el is not None and desc_el.text:
                desc = desc_el.text.strip()
            comm = media_group.find("media:community", ns)
            if comm is not None:
                stats = comm.find("media:statistics", ns)
                if stats is not None:
                    views_attr = stats.attrib.get("views")
                    if views_attr and views_attr.isdigit():
                        views = int(views_attr)

        if video_id_el is None or title_el is None or video_id_el.text is None:
            continue

        video_id = video_id_el.text.strip()
        title = title_el.text.strip()
        pub_str = published_el.text.strip() if published_el is not None and published_el.text else ""
        pub_dt = parse_iso_datetime(pub_str) if pub_str else None

        if pub_dt and pub_dt < cutoff:
            continue

        author = author_el.text.strip() if author_el is not None and author_el.text else channel_name
        rec = generate_health_recommendation_reason(title, category, author)

        results.append({
            "source_type": "channel",
            "category": category,
            "channel_name": author,
            "video_id": video_id,
            "title": title,
            "url": f"https://youtu.be/{video_id}",
            "raw_link": raw_link,
            "published_at": pub_str[:10] if pub_str else "近期",
            "description": desc[:300] if desc else "",
            "views": views,
            "duration": None,
            "recommendation": rec,
        })

    return results


def fetch_keyword_videos_ytdlp(
    query: str,
    category: str,
    max_results: int = 3,
    ytdlp_cmd: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Search YouTube videos by keyword using yt-dlp flat extraction."""
    if not ytdlp_cmd:
        return []

    cmd = [
        *ytdlp_cmd,
        "--flat-playlist",
        "--dump-single-json",
        "--no-warnings",
        f"ytsearch{max_results}:{query}",
    ]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
        data = json.loads(proc.stdout)
    except Exception:
        return []

    entries = data.get("entries") or []
    results: list[dict[str, Any]] = []

    for item in entries:
        if not item:
            continue
        video_id = item.get("id")
        title = item.get("title")
        if not video_id or not title:
            continue

        channel = item.get("uploader") or item.get("channel") or "未知频道"
        duration = item.get("duration")
        view_count = item.get("view_count")
        raw_link = item.get("url") or f"https://youtu.be/{video_id}"

        rec = generate_health_recommendation_reason(title, category, channel)

        results.append({
            "source_type": "keyword",
            "query": query,
            "category": category,
            "channel_name": channel,
            "video_id": video_id,
            "title": title,
            "url": f"https://youtu.be/{video_id}",
            "raw_link": str(raw_link),
            "published_at": "近期",
            "description": (item.get("description") or "")[:300],
            "views": int(view_count) if isinstance(view_count, (int, float)) else None,
            "duration": int(duration) if isinstance(duration, (int, float)) else None,
            "recommendation": rec,
        })

    return results


def select_ranked_candidates(
    candidates: list[dict[str, Any]],
    limit: int,
    rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """Rank candidates by score_candidate and pick top N with channel & category diversity."""
    scored: list[dict[str, Any]] = []
    for item in candidates:
        enriched = dict(item)
        if "base_score" not in enriched:
            enriched["radar_score"] = score_candidate(enriched, rows)
        scored.append(enriched)

    scored.sort(
        key=lambda x: (float(x.get("radar_score") or 0.0), int(x.get("views") or 0)),
        reverse=True,
    )

    selected: list[dict[str, Any]] = []
    seen_channels: set[str] = set()
    seen_categories: set[str] = set()

    # Pass 1: diverse channel AND category
    for item in scored:
        ch = str(item.get("channel_name", ""))
        cat = str(item.get("category", ""))
        if ch not in seen_channels and cat not in seen_categories:
            seen_channels.add(ch)
            seen_categories.add(cat)
            selected.append(item)
            if len(selected) >= limit:
                return selected

    # Pass 2: diverse channel
    for item in scored:
        if item in selected:
            continue
        ch = str(item.get("channel_name", ""))
        if ch not in seen_channels:
            seen_channels.add(ch)
            selected.append(item)
            if len(selected) >= limit:
                return selected

    # Pass 3: fill remaining by highest score
    for item in scored:
        if item not in selected:
            selected.append(item)
            if len(selected) >= limit:
                break
    return selected


def load_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        return {}
    try:
        return json.loads(config_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"无法读取配置文件 {config_path}: {exc}") from exc


def generate_markdown_report(
    candidates: list[dict[str, Any]],
    output_path: Path,
) -> None:
    """Format candidate videos into an actionable Markdown board with account analytics evidence."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines: list[str] = [
        "# 🥑 健康科普·数据驱动选题雷达看板",
        "",
        f"> 🕒 更新时间：`{now_str}` | 🎯 本次精选：`{len(candidates)}` 篇（按本号实测高转赛道 × 原片播放量 × 历史全库去重排序）",
        "",
        "### 💡 使用指南（自主选择）",
        "- **选择单篇生成**：复制对应选题下方的 `一键开工` 命令，或在对话中直接回复序号（如 `1`、`12`）",
        "- **全部批量生成**：运行 `python3 scripts/discover_youtube.py --ingest-all`，或在对话中说：`“全部生成”`",
        "",
        "---",
        "",
    ]

    for index, item in enumerate(candidates, start=1):
        title = item.get("title", "未知标题")
        channel = item.get("channel_name", "未知博主")
        url = item.get("url", "")
        category = item.get("category", "健康生活")
        pub = item.get("published_at", "近期")
        views = item.get("views")
        views_str = f"{views:,} 次播放" if isinstance(views, int) else "播放量未知"
        duration_str = fetch_youtube.format_duration(item.get("duration")) if item.get("duration") else "时长未知"
        score = item.get("radar_score")
        score_str = f" | ⭐ 综合评分：`{score:.1f}`" if isinstance(score, (int, float)) else ""

        rec = item.get("recommendation", {})  # type: ignore[assignment]
        hook = rec.get("hook", "")
        audience = rec.get("audience", "")
        format_type = rec.get("format_type", "")
        suggested_title = rec.get("suggested_title", "")

        bucket = item.get("radar_bucket", "")
        bucket_badge = {
            "cn_hot": "🔥 国内热点反搜",
            "core": "🎯 账号主力赛道",
            "evergreen": "🌱 海外常青新题材",
        }.get(bucket, "🌟 精选推荐")
        lines.append(f"### {bucket_badge} [{index:02d}]：{title}")
        if item.get("cn_hot_topic"):
            cn_col = item.get("target_collection") or "待定"
            lines.append(
                f"- **🔥 对应国内当下热点**：`{item['cn_hot_topic']}`（{item.get('cn_hot_reason', '当月高需求')}）｜📂 建议合集：`{cn_col}`"
            )
        lines.append(f"- **本号同题参考**：{item.get('account_evidence', '未提供本号快照。')}")
        if "base_score" in item:
            lines.append(f"- 评分拆分　基础 {item['base_score']}　历史 {item['history_score']:+}　外部线索不计分")
            for note in item.get("domestic_notes", []):
                lines.append(f"- {note}")
            lines.append(f"- 百度联想 {item['demand_date']}（仅选题，须核字幕）　"+ " · ".join(item["queries"] or ["暂无匹配"]))
        lines.append(f"- **🏷️ 领域分类**: `{category}` | **👤 出处**: `{channel}`{score_str}")
        lines.append(f"- **📊 视频数据**: 📅 {pub} | 👁️ {views_str} | ⏱️ {duration_str}")
        lines.append(f"- **🔗 原始链接**: [{url}]({url})")
        lines.append("- **💡 推荐理由**:")
        lines.append(f"  > {hook}")
        lines.append(f"- **🎯 目标受众**: {audience}")
        lines.append(f"- **📱 多平台切入建议**: 建议方向《{suggested_title}》，搭配【{format_type}】")
        lines.append(f"- **🚀 一键单篇开工**: `python3 scripts/fetch_youtube.py {url} --languages en`")
        lines.append("")
        lines.append("---")
        lines.append("")

    lines.append("## ⚡ 批量全选操作")
    lines.append(f"如需将上方 {len(candidates)} 篇视频全部自动建档并启动，请运行：")
    lines.append("```bash")
    lines.append("python3 scripts/discover_youtube.py --ingest-all")
    lines.append("```")
    lines.append("")

    if output_path != DEFAULT_OUTPUT_MD:
        import shlex
        lines = [line.replace("--ingest-all", "--ingest-all --output " + shlex.quote(str(output_path))) for line in lines]
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Discover candidate YouTube videos aligned with account analytics."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help=f"Path to sources.json config file. Default: {DEFAULT_CONFIG_PATH}",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_MD,
        help=f"Output Markdown report path. Default: {DEFAULT_OUTPUT_MD}",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=6,
        help="Number of recommended candidate videos to output (default: 6, range: 3-10).",
    )
    parser.add_argument(
        "--no-cn-trends",
        action="store_true",
        help="Disable domestic seasonal hot-topic reverse search on YouTube.",
    )
    parser.add_argument(
        "--month",
        type=int,
        default=None,
        help="Override current month (1-12) for domestic seasonal hot-topic lookup.",
    )
    parser.add_argument(
        "--days",
        type=int,
        help="Filter videos published within the last N days (overrides config).",
    )
    parser.add_argument(
        "--ingest",
        help="Directly fetch and initialize an article task by YouTube URL or Video ID.",
    )
    parser.add_argument(
        "--ingest-all",
        action="store_true",
        help="Ingest all current candidate videos from candidates.md in sequence.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output raw candidates as JSON to stdout.",
    )
    parser.add_argument("--replay", type=Path, help="离线回放本地候选池，禁用联网刷新及推送")
    parser.add_argument("--linked", action="store_true", help="使用本地三平台历史和近期需求快照")
    parser.add_argument("--refresh-signals", action="store_true", help="联动并联网刷新百度、Telegram 和封面")
    parser.add_argument("--push-feishu", action="store_true", help="明确发送联动选题卡片")
    return parser.parse_args(argv)


def ingest_all_from_candidates(output_path: Path) -> int:
    """Read candidates.md and sequentially trigger fetch_youtube for all candidates."""
    if not output_path.exists():
        print(f"ERROR: 未找到候选看板文件 {output_path}，请先执行扫描。", file=sys.stderr)
        return 1
    content = output_path.read_text(encoding="utf-8")
    urls = list(dict.fromkeys(re.findall(r"https://youtu\.be/[A-Za-z0-9_-]{11}", content)))
    if not urls:
        print("未在看板中找到待处理的有效 YouTube 链接。", file=sys.stderr)
        return 1
    print(f"==> 准备批量处理 {len(urls)} 个健康科普选题：")
    for i, u in enumerate(urls, 1):
        print(f"\n[{i}/{len(urls)}] 正在拉取建档: {u}")
        ret = fetch_youtube.main([u])
        if ret != 0:
            print(f"⚠️ 选题 {u} 拉取遇到异常，继续下一个...", file=sys.stderr)
    print("\n🎉 全部候选选题批量建档与 Step 1 清洗完成！")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])

    if args.replay and (args.ingest or args.ingest_all or args.refresh_signals or args.push_feishu):
        raise ValueError("回放不可与建档、联网刷新或外发组合")
    if args.ingest:
        return fetch_youtube.main([args.ingest])

    if args.ingest_all:
        return ingest_all_from_candidates(args.output)

    config = load_config(args.config)
    channels: list[dict[str, str]] = config.get("channels", [])  # type: ignore[assignment]
    keywords: list[dict[str, Any]] = config.get("keywords", [])  # type: ignore[assignment]
    filters: dict[str, Any] = config.get("filters", {})  # type: ignore[assignment]

    days_limit = args.days or int(filters.get("published_within_days", 30))
    min_duration = int(filters.get("min_duration_seconds", 180))
    max_duration = int(filters.get("max_duration_seconds", 3600))
    min_views = int(filters.get("min_views", 0))
    exclude_shorts = bool(filters.get("exclude_shorts", True))
    recommend_limit = max(3, min(args.limit, 10))
    ytdlp_cmd = None if args.replay else fetch_youtube.get_ytdlp_command()

    print("==> 正在扫描数据驱动健康科普雷达 (运动康复/泌尿盆底/代谢抗衰频道 + 高转关键词)...", file=sys.stderr)
    all_candidates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    if args.replay:
        args.linked = True
        channels = []
        for row in json.loads(args.replay.read_text()):
            vid = row["video_id"]
            if vid in seen_ids or not re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid):
                continue
            seen_ids.add(vid)
            row["url"] = "https://youtu.be/" + vid
            for key in ("base_score","history_score","demand_score","account_evidence","radar_score","relative","delta"):
                row.pop(key,None)
            all_candidates.append(row)

    # 0. Domestic seasonal & physical-exam hot topics -> reverse-search evidence-based YouTube videos
    cn_topics = [] if (args.replay or args.no_cn_trends or not ytdlp_cmd) else load_cn_seasonal_topics(args.month)
    if cn_topics and ytdlp_cmd:
        print(f"==> 正在按国内 {args.month or datetime.now().month} 月热点/时令词反搜 YouTube 循证视频 ({len(cn_topics)} 个热点)...", file=sys.stderr)
        for ct in cn_topics:
            q = str(ct.get("yt_query", "")).strip()
            cat = str(ct.get("category", "国内热点科普"))
            if not q:
                continue
            vids = fetch_keyword_videos_ytdlp(q, cat, 3, ytdlp_cmd)
            for v in vids:
                vid = str(v["video_id"])
                if vid not in seen_ids:
                    v["radar_bucket"] = "cn_hot"
                    v["cn_hot_topic"] = str(ct.get("cn_topic", ""))
                    v["cn_hot_reason"] = str(ct.get("cn_reason", ""))
                    v["target_collection"] = str(ct.get("collection", ""))
                    seen_ids.add(vid)
                    all_candidates.append(v)

    # 1. Scan Channels via RSS
    for ch in channels:
        ch_id = ch.get("channel_id")
        ch_name = ch.get("name", "未知")
        cat = ch.get("category", "健康科普")
        if not ch_id:
            continue
        vids = fetch_channel_videos_rss(ch_id, ch_name, cat, days_limit=days_limit)
        for v in vids:
            vid = str(v["video_id"])
            if vid not in seen_ids:
                seen_ids.add(vid)
                all_candidates.append(v)

    # 2. Scan Keywords via yt-dlp
    if ytdlp_cmd and keywords:
        for kw in keywords:
            query = str(kw.get("query", ""))
            cat = str(kw.get("category", "健康科普"))
            max_res = int(kw.get("max_results", 3))
            if not query:
                continue
            vids = fetch_keyword_videos_ytdlp(query, cat, max_res, ytdlp_cmd)
            for v in vids:
                vid = str(v["video_id"])
                if vid not in seen_ids:
                    seen_ids.add(vid)
                    all_candidates.append(v)

    # 3. Filter Shorts, invalid durations, and low views
    eligible = filter_candidates(
        all_candidates,
        min_duration=min_duration,
        max_duration=max_duration,
        min_views=min_views,
        exclude_shorts=exclude_shorts,
    )

    # 4. Deduplicate against BOTH link-registry.json AND articles/*/source-link.txt
    processed_ids = collect_processed_video_ids(PROJECT_ROOT)
    fresh_candidates: list[dict[str, Any]] = []
    for item in eligible:
        url = str(item["url"])
        vid = str(item.get("video_id") or "")
        if vid in processed_ids or link_registry.find_url(PROJECT_ROOT, url):
            continue
        fresh_candidates.append(item)

    # 5. Rank by account performance + YouTube views with 3-tier domestic/core/evergreen balance
    _, stat_rows = load_latest_toutiao_rows(PROJECT_ROOT)
    linked = args.linked or args.refresh_signals or args.push_feishu
    use_balanced = (not args.no_cn_trends) and any(c.get("radar_bucket") == "cn_hot" for c in fresh_candidates)
    selector = select_balanced_candidates if use_balanced else select_ranked_candidates
    baseline = selector(fresh_candidates, recommend_limit, stat_rows)
    selected_candidates = baseline
    if linked:
        if args.refresh_signals:
            try:
                subprocess.run(["node", PROJECT_ROOT/"intelligence/collect.mjs"], check=True,
                               timeout=300, stdout=sys.stderr)
            except (OSError, subprocess.SubprocessError):
                print("需求刷新失败，仅使用七天内有效缓存。", file=sys.stderr)
        works = radar.load_history()
        snapshot = radar.signals()
        radar.enrich(fresh_candidates, works, snapshot, lambda item: score_candidate(item, []))
        selected_candidates = selector(fresh_candidates, recommend_limit, [])

    if not selected_candidates and not linked:
        evergreen_samples: list[dict[str, Any]] = [
            {
                "source_type": "curated",
                "category": "膝肩腰背痛与动作康复",
                "channel_name": "Squat University",
                "video_id": "MnssBu_cmC0",
                "title": "Get Rid of Knee Pain Fast [4 PROVEN STRATEGIES]",
                "url": "https://youtu.be/MnssBu_cmC0",
                "published_at": "热门精选",
                "views": 1235029,
                "duration": 604,
                "recommendation": generate_health_recommendation_reason(
                    "Get Rid of Knee Pain Fast [4 PROVEN STRATEGIES]", "膝肩腰背痛与动作康复", "Squat University"
                ),
            },
            {
                "source_type": "curated",
                "category": "膝肩腰背痛与动作康复",
                "channel_name": "ATHLEAN-X™",
                "video_id": "ssH35JwmwTM",
                "title": "How to Fix Shoulder Pain & Impingement (FOREVER)",
                "url": "https://youtu.be/ssH35JwmwTM",
                "published_at": "热门精选",
                "views": 5844780,
                "duration": 571,
                "recommendation": generate_health_recommendation_reason(
                    "How to Fix Shoulder Pain & Impingement (FOREVER)", "膝肩腰背痛与动作康复", "ATHLEAN-X™"
                ),
            },
            {
                "source_type": "curated",
                "category": "低门槛运动与减脂纠偏",
                "channel_name": "Jeff Nippard",
                "video_id": "crPb62o-z_E",
                "title": "The Worst Cardio Mistakes Everyone Makes For Fat Loss (Avoid These)",
                "url": "https://youtu.be/crPb62o-z_E",
                "published_at": "热门精选",
                "views": 7640023,
                "duration": 807,
                "recommendation": generate_health_recommendation_reason(
                    "The Worst Cardio Mistakes Everyone Makes For Fat Loss (Avoid These)", "低门槛运动与减脂纠偏", "Jeff Nippard"
                ),
            },
            {
                "source_type": "curated",
                "category": "男性泌尿与盆底健康",
                "channel_name": "Rena Malik, M.D.",
                "video_id": "E_3l5CGEEU0",
                "title": "Best Ways to Prevent Prostate Enlargement, Explained by a Urologist",
                "url": "https://youtu.be/E_3l5CGEEU0",
                "published_at": "热门精选",
                "views": 3834467,
                "duration": 1050,
                "recommendation": generate_health_recommendation_reason(
                    "Best Ways to Prevent Prostate Enlargement, Explained by a Urologist", "男性泌尿与盆底健康", "Rena Malik, M.D."
                ),
            },
        ]
        selected_candidates = [
            c for c in evergreen_samples if c["video_id"] not in processed_ids
        ][:recommend_limit]

    print(f"✓ 智能推荐已就绪！本次为您精选 {len(selected_candidates)} 篇数据驱动高潜选题。", file=sys.stderr)

    if linked:
        run = radar.save(fresh_candidates, selected_candidates, baseline, works, snapshot,
                         args.refresh_signals, args.push_feishu, replay=bool(args.replay))
        print(f"联动复盘 {run / 'index.html'}", file=sys.stderr)
        if not selected_candidates:
            print("没有新候选，保留已有看板。", file=sys.stderr)
            return 1
        if args.output == DEFAULT_OUTPUT_MD:
            args.output = run / "candidates.md"
    else:
        add_account_evidence(selected_candidates, PROJECT_ROOT)
    if args.json:
        print(json.dumps(selected_candidates, ensure_ascii=False, indent=2))
        return 0

    generate_markdown_report(selected_candidates, args.output)
    print(f"✓ 已为您生成数据驱动选题雷达看板: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
