"""Shared rules for 食外 complete, self-contained Xiaohongshu decks."""
from __future__ import annotations

import hashlib
import json
import re

RANGES = {"correction": (4, 5), "nutrition": (5, 7), "tutorial": (6, 9), "general": (4, 9)}
MIN_PAGES = min(low for low, _ in RANGES.values())
MAX_PAGES = max(high for _, high in RANGES.values())


def compact(text):
    return re.sub(r"\s+", "", text) if isinstance(text, str) else ""


def validate_plan(plan):
    if not isinstance(plan, dict) or plan.get("version") != "C":
        return ["缺少方案 C 的 card_plan，请重新执行 Step 7"]
    kind = plan.get("kind")
    if not isinstance(kind, str) or kind not in RANGES:
        return ["card_plan.kind 须为 " + " / ".join(RANGES)]
    low, high = RANGES[kind]
    pages = plan.get("pages")
    if not isinstance(pages, list) or not low <= len(pages) <= high:
        return [f"方案 C {kind} 必须按内容规划 {low}–{high} 页（含封面和速查）"]
    errors = []
    if not compact(plan.get("reason")):
        errors.append("card_plan.reason 须说明按哪些内容拆页")
    keys = set()
    roles = []
    for i, page in enumerate(pages, 1):
        if not isinstance(page, dict):
            return [f"第 {i} 页计划必须是对象"]
        role = page.get("role")
        allowed = ("context", "point", "step", "optional")
        if i == 1:
            allowed = ("cover",)
        elif i == len(pages):
            allowed = ("recap",)
        if role not in allowed:
            errors.append(f"第 {i} 页角色须为 {' / '.join(allowed)}")
        roles.append(role)
        key = compact(page.get("key"))
        if len(key) < 2 or key in keys:
            errors.append(f"第 {i} 页须有独立、至少两字的 key，禁止空页或重复凑页")
        keys.add(key)
    if "context" not in roles:
        errors.append("方案 C 缺少解释原因或适用边界的 context 页")
    if kind == "tutorial" and "step" not in roles:
        errors.append("动作教学须有 step 动作示范页")
    elif not any(role in ("point", "step") for role in roles):
        errors.append("缺少核心要点或动作页")
    return errors


def digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def missing_keys(plan, text):
    body = compact(text)
    return [p["key"] for p in plan["pages"]
            if p["role"] in ("point", "step") and compact(p["key"]) not in body]


def check_render(plan, report, root):
    errors = validate_plan(plan)
    if errors:
        return errors
    pages = report.get("pages")
    if not isinstance(pages, list) or len(pages) != len(plan["pages"]):
        return ["方案 C 实测页数与逐页计划不一致"]
    if report.get("plan_sha256") != digest(plan):
        errors.append("卡片与当前方案 C 计划不一致，请重新渲染")
    if report.get("content_reviewed") is not True:
        errors.append("须逐页核对字幕、示范、边界和速查后确认 content_reviewed")
    for i, (planned, actual) in enumerate(zip(plan["pages"], pages), 1):
        if not isinstance(actual, dict):
            errors.append(f"第 {i} 页缺少实测数据")
            continue
        path = root / f"小红书卡片-{i:02d}.png"
        if not path.is_file() or actual.get("sha256") != hashlib.sha256(path.read_bytes()).hexdigest():
            errors.append(f"第 {i} 页图片与渲染记录不符")
        text = compact(actual.get("text"))
        role = planned["role"]
        if compact(planned["key"]) not in text:
            errors.append(f"第 {i} 页未呈现计划要点 {planned['key']}")
        if role in ("cover", "step") and actual.get("has_image") is not True:
            errors.append(f"第 {i} 页缺少封面图或动作示范图")
        if role == "optional" and not re.search("可选|有时间|时间充裕|时间宽裕|按需", text):
            errors.append(f"第 {i} 页须明示可选")
        if role == "recap":
            missing = missing_keys(plan, text)
            if missing:
                errors.append("末页速查遗漏：" + "、".join(missing))
    return errors
