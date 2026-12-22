#!/usr/bin/env python3
"""Validate objective gates in the article production workflow."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable


if __package__:
    from . import xhs_plan
else:
    import xhs_plan


REQUIRED_FRONTMATTER = ("title", "description", "author")
TITLE_MAX_LENGTH = 32
TITLE_BANNED_WORDS = (
    "一文读懂",
    "揭秘",
    "真相",
    "密码",
    "底层逻辑",
    "颠覆认知",
    "权威解读",
    "终极指南",
    "原来",
    "竟然",
    "没想到",
    "悄悄",
    "比你想象中",
)
TITLE_BANNED_PATTERNS = (
    re.compile(r"为什么.+[？?].*(问题不在|靠的是)"),
    re.compile(r"真正的?.+[，,:：]?(是|在于|不是|并非)"),
    re.compile(r"真正.+不是"),
    re.compile(r".+骗不了你的.+"),
    re.compile(r"身体比你更懂"),
    re.compile(r"你的.+正在"),
    re.compile(r"不是.+而是"),
    re.compile(r"从.+到.+"),
    re.compile(r"重新(理解|认识|定义|看待|思考)"),
    re.compile(r"被偷走|被毁掉|正在被"),
)
XHS_COPY_BANNED_TERMS = (
    "公众号",
    "二维码",
    "微信",
    "加V",
    "私信",
    "主页",
    "长文",
    "完整版",
    "去翻一下",
    "其他平台",
    "跨平台",
    "站外",
    "底层逻辑",
    "完整真相",
    "颠覆认知",
    "完全安全",
    "保证有效",
    "根治",
    "科学清除",
    "坚决截止",
    "修复窗口",
    "暴击受体",
)
XHS_COPY_BANNED_PATTERNS = (
    re.compile(r"今天我们(?:先)?抛开.{0,12}情绪"),
    re.compile(r"这篇只是把.{0,40}拎了出来"),
    re.compile(r"完整版我写在同名主页那篇长文里了"),
    re.compile(r"想.{0,20}底层逻辑.{0,10}去翻一下"),
    re.compile(r"(?:详情|详细|完整).{0,10}(?:移步|去翻|去看看|点击|见主页|见长文|放在|整理在|收录在)"),
    re.compile(r"(?:移步|前往|去翻|翻阅|点击|查看|整理在|放在|收录在).{0,8}(?:主页|长文|同名|其他平台|站外)"),
)
SOURCE_EXPOSURE_PATTERNS = (
    re.compile(r"字幕(?:里|中)"),
    re.compile(r"字幕(?:提到|显示|写到|给出)"),
    re.compile(r"(?:视频|播客|节目|访谈)(?:里|中)(?:提到|讲到|说到|指出|给出)?"),
    re.compile(r"今天的节目"),
)
MARKER_RE = re.compile(r"【配图(\d+)：([^】]+)】")
PROMPT_MARKER_RE = re.compile(r"^##\s+【配图(\d+)：([^】]+)】\s*$", re.MULTILINE)
FINAL_FIXED = {
    "article.md",
    "article.html",
    "cover.png",
    "公众号草稿信息.txt",
    "小红书文案.txt",
    "workflow-state.json",
}
SOURCE_MAPPING_OPTIONAL = {"source-link.txt", "source-map.json"}
TOUTIAO_OPTIONAL = {"置顶首评.txt", "今日头条文章.md", "微头条.txt", "今日头条草稿信息.txt"}
WECHAT_NEWSPIC_OPTIONAL = {"公众号贴图草稿信息.txt"}
FINAL_OPTIONAL = SOURCE_MAPPING_OPTIONAL | TOUTIAO_OPTIONAL | WECHAT_NEWSPIC_OPTIONAL
FINAL_PATTERNS = (
    re.compile(r"配图\d+\.png"),
    re.compile(r"小红书卡片-\d{2}\.png"),
    re.compile(r"toutiao-cover-[1-3]\.png"),
    re.compile(r"source\.(?:srt|vtt|txt)"),
)


TOUTIAO_BANNED_TERMS = (
    "公众号",
    "二维码",
    "微信",
    "加V",
    "扫码关注",
    "私信回复",
    "底层逻辑",
    "颠覆认知",
    "完全安全",
    "保证有效",
    "根治",
    "科学清除",
)
TOUTIAO_THROTTLE_RISK_TERMS = (
    "能硬",
    "中途疲软",
    "提前交卷",
    "阳痿",
    "早泄",
    "勃起功能障碍",
    "房事",
    "性生活时间",
    "延时喷剂",
    "壮阳",
    "一夜多次",
)
WECHAT_COMPLIANCE_CONFIG_PATH = (
    Path(__file__).resolve().parent.parent / "config" / "wechat-compliance-rules.json"
)
_WECHAT_COMPLIANCE_CACHE: dict[str, object] | None = None


def _load_wechat_compliance_rules() -> dict[str, object]:
    global _WECHAT_COMPLIANCE_CACHE
    if _WECHAT_COMPLIANCE_CACHE is not None:
        return _WECHAT_COMPLIANCE_CACHE
    if not WECHAT_COMPLIANCE_CONFIG_PATH.is_file():
        _WECHAT_COMPLIANCE_CACHE = {}
        return _WECHAT_COMPLIANCE_CACHE
    try:
        data = json.loads(WECHAT_COMPLIANCE_CONFIG_PATH.read_text(encoding="utf-8"))
        _WECHAT_COMPLIANCE_CACHE = data if isinstance(data, dict) else {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        _WECHAT_COMPLIANCE_CACHE = {}
    return _WECHAT_COMPLIANCE_CACHE


def _is_negated_occurrence(text: str, pos: int, prefixes: list[str], window: int = 16) -> bool:
    prefix_slice = text[max(0, pos - window) : pos]
    return any(neg in prefix_slice for neg in prefixes)


def _check_wechat_text_compliance(
    text: str,
    target: str,
    file_label: str,
    *,
    warnings: list[str] | None = None,
) -> list[str]:
    """Check text against sourced WeChat rules in config/wechat-compliance-rules.json."""
    config = _load_wechat_compliance_rules()
    rules = config.get("text_rules", [])
    negation_prefixes = config.get("negation_prefixes", [])
    if not isinstance(rules, list):
        return []
    if not isinstance(negation_prefixes, list):
        negation_prefixes = []

    errors: list[str] = []
    warn_sink = warnings if warnings is not None else []
    is_title = target == "title"

    for rule in rules:
        if not isinstance(rule, dict):
            continue
        targets = rule.get("targets", [])
        if not isinstance(targets, list) or target not in targets:
            continue
        severity = str(rule.get("severity", "error")).lower()
        name = str(rule.get("name", rule.get("id", "微信合规规则")))
        clause = str(rule.get("clause", ""))
        guidance = str(rule.get("guidance", ""))
        allow_neg = bool(rule.get("allow_negation_in_body", False)) and not is_title

        terms = rule.get("terms", [])
        if isinstance(terms, list):
            for term in terms:
                if not isinstance(term, str) or not term or term not in text:
                    continue
                if allow_neg:
                    # Check whether EVERY occurrence is preceded by a negation/quoting context
                    positions = [m.start() for m in re.finditer(re.escape(term), text)]
                    non_negated = [
                        p for p in positions
                        if not _is_negated_occurrence(text, p, negation_prefixes)
                    ]
                    if not non_negated:
                        warn_sink.append(
                            f"{file_label} 出现否定/辟谣语境下的高敏感词「{term}」（{name}；依据：{clause}），请确认未产生误导"
                        )
                        continue
                msg = f"{file_label} 命中微信合规规则【{name}】敏感词「{term}」（依据：{clause}）。建议：{guidance}"
                if severity == "warning":
                    warn_sink.append(msg)
                else:
                    errors.append(msg)

        patterns = rule.get("patterns", [])
        if isinstance(patterns, list):
            for pat_obj in patterns:
                if not isinstance(pat_obj, dict):
                    continue
                raw_regex = pat_obj.get("regex")
                if not isinstance(raw_regex, str) or not raw_regex:
                    continue
                flags = re.I if "I" in str(pat_obj.get("flags", "")).upper() else 0
                hit = re.search(raw_regex, text, flags)
                if not hit:
                    continue
                label = str(pat_obj.get("label", hit.group(0)))
                msg = (
                    f"{file_label} 命中微信合规规则【{name}】{label}（匹配：{hit.group(0)}；"
                    f"依据：{clause}）。建议：{guidance}"
                )
                if severity == "warning":
                    warn_sink.append(msg)
                else:
                    errors.append(msg)
    return errors


def _check_wechat_prompt_compliance(
    prompt_text: str,
    file_label: str = "cover_prompt.md",
    *,
    warnings: list[str] | None = None,
) -> list[str]:
    """Check image prompts against sourced WeChat visual moderation rules."""
    config = _load_wechat_compliance_rules()
    rules = config.get("image_prompt_rules", [])
    if not isinstance(rules, list):
        return []

    errors: list[str] = []
    warn_sink = warnings if warnings is not None else []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        severity = str(rule.get("severity", "error")).lower()
        name = str(rule.get("name", rule.get("id", "微信图审规则")))
        clause = str(rule.get("clause", ""))
        guidance = str(rule.get("guidance", ""))
        patterns = rule.get("patterns", [])
        if not isinstance(patterns, list):
            continue
        for pat_obj in patterns:
            if not isinstance(pat_obj, dict):
                continue
            raw_regex = pat_obj.get("regex")
            if not isinstance(raw_regex, str) or not raw_regex:
                continue
            flags = re.I if "I" in str(pat_obj.get("flags", "")).upper() else 0
            hit = re.search(raw_regex, prompt_text, flags)
            if not hit:
                continue
            label = str(pat_obj.get("label", hit.group(0)))
            msg = (
                f"{file_label} 命中微信图审规则【{name}】{label}（匹配：{hit.group(0)}；"
                f"依据：{clause}）。建议：{guidance}"
            )
            if severity == "warning":
                warn_sink.append(msg)
            else:
                errors.append(msg)
    return errors



def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse the flat YAML subset used by article frontmatter."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    try:
        end = next(index for index in range(1, len(lines)) if lines[index].strip() == "---")
    except StopIteration:
        return {}, text

    metadata: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        metadata[key.strip()] = value
    return metadata, "\n".join(lines[end + 1 :])


def extract_markers(text: str) -> list[tuple[int, str]]:
    return [(int(number), title.strip()) for number, title in MARKER_RE.findall(text)]


def _read_text(path: Path, label: str) -> tuple[str | None, list[str]]:
    if not path.is_file():
        return None, [f"缺少{label}：{path.name}"]
    try:
        return path.read_text(encoding="utf-8"), []
    except UnicodeDecodeError:
        return None, [f"{label}不是有效 UTF-8：{path.name}"]


def _read_json(path: Path, label: str) -> tuple[dict[str, object] | None, list[str]]:
    text, errors = _read_text(path, label)
    if text is None:
        return None, errors
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, [f"{label}不是有效 JSON：{exc}"]
    if not isinstance(payload, dict):
        return None, [f"{label}顶层必须是对象"]
    return payload, errors


def validate_article(
    article_dir: Path | str,
    *,
    warnings: list[str] | None = None,
) -> list[str]:
    article_dir = Path(article_dir)
    text, errors = _read_text(article_dir / "article.md", "终稿")
    if text is None:
        return errors

    metadata, body = parse_frontmatter(text)
    for field in REQUIRED_FRONTMATTER:
        if not metadata.get(field, "").strip():
            errors.append(f"article.md frontmatter 缺少 {field}")

    title = metadata.get("title", "").strip()
    if len(title) > TITLE_MAX_LENGTH:
        errors.append(f"标题超过 {TITLE_MAX_LENGTH} 字：{len(title)}")
    for word in TITLE_BANNED_WORDS:
        if word in title:
            errors.append(f"标题包含 AI/营销高风险词：{word}")
    if any(pattern.search(title) for pattern in TITLE_BANNED_PATTERNS):
        errors.append("标题命中高频 AI 模板，必须重新生成")
    if "候选标题" in body:
        errors.append("正文残留候选标题列表")

    visible_text = "\n".join(
        (metadata.get("title", ""), metadata.get("description", ""), body)
    )
    if any(pattern.search(visible_text) for pattern in SOURCE_EXPOSURE_PATTERNS):
        errors.append("article.md 存在‘字幕里/视频中提到’等来源暴露表达")
    errors.extend(
        _check_wechat_text_compliance(title, "title", "article.md 标题", warnings=warnings)
    )
    errors.extend(
        _check_wechat_text_compliance(
            "\n".join((metadata.get("description", ""), body)),
            "article",
            "article.md 正文",
            warnings=warnings,
        )
    )

    markers = extract_markers(body)
    if not markers:
        errors.append("article.md 缺少正文配图标记")
    else:
        numbers = [number for number, _ in markers]
        expected = list(range(1, len(markers) + 1))
        if numbers != expected:
            errors.append(f"配图编号必须从 1 连续递增，当前为 {numbers}")
        if len(set(markers)) != len(markers):
            errors.append("article.md 存在重复配图标记")
    return errors


def validate_prompts(
    article_dir: Path | str,
    *,
    warnings: list[str] | None = None,
) -> list[str]:
    article_dir = Path(article_dir)
    article_text, errors = _read_text(article_dir / "article.md", "终稿")
    prompt_text, prompt_errors = _read_text(article_dir / "cover_prompt.md", "配图提示词")
    errors.extend(prompt_errors)
    if article_text is None or prompt_text is None:
        return errors

    _, body = parse_frontmatter(article_text)
    article_markers = extract_markers(body)
    prompt_markers = [
        (int(number), title.strip())
        for number, title in PROMPT_MARKER_RE.findall(prompt_text)
    ]
    if article_markers != prompt_markers:
        errors.append(
            "article.md 与 cover_prompt.md 的配图编号或标题不一致："
            f"article={article_markers}, prompts={prompt_markers}"
        )
    if "WeChat Official Account article cover, primary crop 2.35:1" not in prompt_text:
        errors.append("封面提示词缺少公众号 2.35:1 主裁剪要求")
    for i in (1, 2, 3):
        if f"头条封面{i}" not in prompt_text and f"toutiao-cover-{i}" not in prompt_text:
            errors.append(f"cover_prompt.md 缺少今日头条专属三图封面提示词【头条封面{i}】")
    if "Simplified Chinese" not in prompt_text and "纯中文" not in prompt_text:
        errors.append("cover_prompt.md 缺少全域纯中文生图约束（提示词必须声明 Simplified Chinese 或 纯中文 说明）")
    errors.extend(
        _check_wechat_prompt_compliance(prompt_text, "cover_prompt.md", warnings=warnings)
    )

    # 检查每个英文提示词块是否存在“扁平图解混入摄影词”或“英文正文意外混入中文字符”
    prompt_block_re = re.compile(
        r"(#{2,3}\s+英文提示词[^\n]*)\n+(.*?)(?=\n#{2,3}\s+|\n---|\Z)",
        re.DOTALL,
    )
    flat_diagram_re = re.compile(r"\b(?:infographic|flat illustration|schematic|diagram|vector-style)\b", re.I)
    photo_style_re = re.compile(r"\b(?:editorial photography|photorealistic|lifestyle documentary)\b", re.I)
    quoted_re = re.compile(r"'[^']*'|\"[^\"]*\"|「[^」]*」|“[^”]*”")
    stray_cjk_re = re.compile(r"[A-Za-z]+[\u4e00-\u9fff]+|[\u4e00-\u9fff]+[A-Za-z]+|[\u4e00-\u9fff]{2,}")

    for idx, match in enumerate(prompt_block_re.finditer(prompt_text), start=1):
        en_block = match.group(2).strip()
        if not en_block:
            continue
        if flat_diagram_re.search(en_block) and photo_style_re.search(en_block):
            errors.append(
                f"cover_prompt.md 第 {idx} 段英文提示词存在风格冲突："
                "扁平图解（infographic/diagram/flat illustration）中严禁混入摄影词（editorial photography/photorealistic）"
            )
        # 剔除引号内合法中文标签以及括号内纯中文说明后再检查中英混写失误
        unquoted = quoted_re.sub(" ", en_block)
        unquoted = re.sub(r"\[[^\]]*\]", " ", unquoted)
        stray = stray_cjk_re.findall(unquoted)
        if stray:
            errors.append(
                f"cover_prompt.md 第 {idx} 段英文提示词存在未加引号的中文混写残留：{', '.join(stray[:3])}"
            )
    return errors


def _png_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        data = path.read_bytes()[:24]
    except OSError:
        return None
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def _validate_png(path: Path, target_ratio: float, ratio_label: str) -> list[str]:
    if not path.is_file():
        return [f"缺少图片：{path.name}"]
    dimensions = _png_dimensions(path)
    if dimensions is None:
        return [f"图片不是可识别的 PNG：{path.name}"]
    width, height = dimensions
    if width <= 0 or height <= 0:
        return [f"图片尺寸无效：{path.name} ({width}×{height})"]
    if abs(width / height - target_ratio) > 0.08:
        return [f"图片比例不是 {ratio_label}：{path.name} ({width}×{height})"]
    return []


def validate_images(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    article_text, errors = _read_text(article_dir / "article.md", "终稿")
    if article_text is None:
        return errors
    _, body = parse_frontmatter(article_text)
    markers = extract_markers(body)

    errors.extend(_validate_png(article_dir / "cover.png", 2.35, "2.35:1"))
    for number, _ in markers:
        errors.extend(
            _validate_png(article_dir / f"配图{number}.png", 16 / 9, "16:9")
        )
    actual_numbers = sorted(
        int(match.group(1))
        for path in article_dir.glob("配图*.png")
        if (match := re.fullmatch(r"配图(\d+)\.png", path.name))
    )
    expected_numbers = [number for number, _ in markers]
    if actual_numbers != expected_numbers:
        errors.append(
            f"正文图片文件与配图标记不一致：expected={expected_numbers}, actual={actual_numbers}"
        )
    image_paths = [article_dir / "cover.png"] + [
        article_dir / f"配图{number}.png" for number, _ in markers
    ]
    toutiao_covers = [article_dir / f"toutiao-cover-{i}.png" for i in (1, 2, 3)]
    for i, path in enumerate(toutiao_covers, start=1):
        if not path.is_file():
            errors.append(f"缺少今日头条专属封面：toutiao-cover-{i}.png")
        else:
            errors.extend(_validate_png(path, 16 / 9, "16:9"))
            image_paths.append(path)

    hashes: dict[str, list[str]] = {}
    for path in image_paths:
        if path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            hashes.setdefault(digest, []).append(path.name)
    for duplicate_names in hashes.values():
        if len(duplicate_names) > 1:
            errors.append(
                "图片内容重复，禁止用同一张图代替多张配图/封面："
                + "、".join(duplicate_names)
            )
    return errors




class _ImageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.images: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "img":
            self.images.append({key.lower(): value or "" for key, value in attrs})


def validate_html(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    article_text, errors = _read_text(article_dir / "article.md", "终稿")
    html_text, html_errors = _read_text(article_dir / "article.html", "公众号 HTML")
    errors.extend(html_errors)
    if article_text is None or html_text is None:
        return errors

    _, body = parse_frontmatter(article_text)
    markers = extract_markers(body)
    if "【配图" in html_text:
        errors.append("article.html 残留配图占位符")

    if re.search(r'<span[^>]*\bleaf=["\'][^"\']+["\']', html_text):
        errors.append(
            "article.html 存在非空 leaf 属性！必须为 <span leaf=\"\">正文</span>，"
            "严禁将文字写入 leaf 属性，否则公众号后台会显示文案全空！"
        )

    # 校验 HTML 可见文本是否完整保留了 Markdown 正文
    cjk_re = re.compile(r"[\u4e00-\u9fff]")
    cjk_body = len(cjk_re.findall(body))
    # 剥离所有 HTML 标签后统计可见中文字符数
    visible_html_text = re.sub(r"<[^>]+>", "", html_text)
    cjk_html = len(cjk_re.findall(visible_html_text))
    if cjk_body > 100 and cjk_html < cjk_body * 0.7:
        errors.append(
            f"article.html 正文文字严重缺失：Markdown 有 {cjk_body} 个汉字，"
            f"而 HTML 仅解析出 {cjk_html} 个可见汉字！"
        )

    parser = _ImageParser()
    try:
        parser.feed(html_text)
    except Exception as exc:  # HTMLParser may expose malformed entity errors.
        errors.append(f"article.html 无法解析：{exc}")
        return errors
    if len(parser.images) != len(markers):
        errors.append(
            f"HTML 图片数量与正文标记不一致：expected={len(markers)}, actual={len(parser.images)}"
        )

    for index, (number, title) in enumerate(markers):
        if index >= len(parser.images):
            break
        image = parser.images[index]
        expected_src = f"配图{number}.png"
        if image.get("src") != expected_src:
            errors.append(f"HTML 图片必须使用相对路径 {expected_src}")
        if not image.get("alt", "").strip():
            errors.append(f"HTML 图片 {expected_src} 缺少 alt")
        elif image["alt"].strip() != title:
            errors.append(
                f"HTML 图片 {expected_src} 的 alt 与配图标题不一致：{image['alt']}"
            )
    return errors


IMG_STYLE = 'display: block; max-width: 100%; height: auto; margin: 1.5em auto;'


def fix_html_images(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    html_path = article_dir / "article.html"
    text, errors = _read_text(html_path, "公众号 HTML")
    if text is None:
        return errors

    fixed_count = 0

    def _fix_img_style(m: re.Match[str]) -> str:
        nonlocal fixed_count
        fixed_count += 1
        tag = m[0]
        tag = re.sub(r'\s+style=["\'][^"\']*["\']', "", tag)
        if tag.rstrip().endswith("/>"):
            tag = tag.rstrip()[:-2] + f' style="{IMG_STYLE}" />'
        else:
            tag = tag.rstrip()[:-1] + f' style="{IMG_STYLE}">'
        return tag

    updated = re.sub(r'<img\b[^>]*/?>', _fix_img_style, text, flags=re.IGNORECASE)
    if fixed_count == 0:
        if "<img" in text:
            errors.append("article.html 存在 <img 标签但正则未能匹配")
        return errors

    html_path.write_text(updated, encoding="utf-8")
    print(f"[fix-html-images] 已修正 {fixed_count} 个 <img> 标签的 style", file=sys.stderr)
    return errors


def _is_final_asset(name: str) -> bool:
    return name in FINAL_FIXED or name in FINAL_OPTIONAL or any(pattern.fullmatch(name) for pattern in FINAL_PATTERNS)


def validate_final(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    errors: list[str] = []
    for name in sorted(FINAL_FIXED):
        path = article_dir / name
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"缺少或为空的最终资产：{name}")

    body_images = sorted(article_dir.glob("配图*.png"))
    cards = sorted(article_dir.glob("小红书卡片-*.png"))
    source_subtitles = [
        path for path in article_dir.glob("source.*")
        if path.suffix.lower() in {".srt", ".vtt", ".txt"}
    ]
    if not body_images:
        errors.append("缺少正文配图最终资产")
    errors.extend(_card_count_errors(article_dir, cards))
    if not cards:
        errors.append("缺少小红书卡片最终资产")
    if len(source_subtitles) != 1 or source_subtitles[0].stat().st_size == 0:
        errors.append("必须保留且只能保留一个非空源字幕：source.srt/source.vtt/source.txt")
    mapping_assets = [name for name in SOURCE_MAPPING_OPTIONAL if (article_dir / name).is_file()]
    if mapping_assets and len(mapping_assets) != len(SOURCE_MAPPING_OPTIONAL):
        errors.append("来源链接归档必须同时保留 source-link.txt 和 source-map.json")


    for path in article_dir.iterdir() if article_dir.is_dir() else ():
        if not path.is_file() or not _is_final_asset(path.name):
            errors.append(f"发现非最终资产：{path.name}")
    return errors


def validate_cleaned_subtitle(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    text, errors = _read_text(article_dir / "source.cleaned.txt", "清洗字幕")
    if text is None:
        return errors
    if not text.strip():
        errors.append("source.cleaned.txt 为空")
    timecode = re.compile(
        r"(?:\d{1,2}:)?\d{2}:\d{2}[,.]\d{3}\s*-->\s*"
        r"(?:\d{1,2}:)?\d{2}:\d{2}[,.]\d{3}"
    )
    if timecode.search(text):
        errors.append("source.cleaned.txt 仍包含字幕时间轴")
    return errors


def validate_draft_record(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    text, errors = _read_text(article_dir / "公众号草稿信息.txt", "公众号草稿信息")
    if text is None:
        return errors
    if not re.search(r"media_id\s*[：:]\s*\S+", text):
        errors.append("公众号草稿信息.txt 缺少有效 media_id")
    return errors


def validate_wechat_newspic(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    text, errors = _read_text(article_dir / "公众号贴图草稿信息.txt", "公众号贴图草稿信息")
    if text is None:
        return errors
    if not re.search(r"media_id\s*[：:]\s*\S+", text):
        errors.append("公众号贴图草稿信息.txt 缺少有效 media_id")
    return errors


def _card_count_errors(root, cards):
    if not xhs_plan.MIN_PAGES <= len(cards) <= xhs_plan.MAX_PAGES:
        return [f"方案 C 应有 {xhs_plan.MIN_PAGES}–{xhs_plan.MAX_PAGES} 张卡片，实际 {len(cards)} 张"]
    strategy = root / "xiaohongshu-strategy.json"
    if strategy.exists():
        data, errors = _read_json(strategy, "小红书策略")
        if data is None:
            return errors
        plan = data.get("card_plan")
        errors.extend(xhs_plan.validate_plan(plan))
        if not errors and len(cards) != len(plan["pages"]):
            errors.append("实际卡片数量与方案 C 计划不一致，请检查漏页或旧图残留")
        return errors
    return []


def validate_cards(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    cards = sorted(article_dir.glob("小红书卡片-*.png"))
    if not cards:
        return ["缺少小红书卡片"]
    errors: list[str] = []
    errors.extend(_card_count_errors(article_dir, cards))
    numbers: list[int] = []
    for path in cards:
        match = re.fullmatch(r"小红书卡片-(\d{2})\.png", path.name)
        if not match:
            errors.append(f"小红书卡片命名不符合两位编号规则：{path.name}")
            continue
        numbers.append(int(match.group(1)))
        if path.stat().st_size == 0:
            errors.append(f"小红书卡片为空：{path.name}")
            continue
        dimensions = _png_dimensions(path)
        if dimensions != (1080, 1440):
            rendered = "无法识别" if dimensions is None else f"{dimensions[0]}×{dimensions[1]}"
            errors.append(f"小红书卡片必须为 1080×1440：{path.name} ({rendered})")
    expected = list(range(1, len(numbers) + 1))
    if numbers != expected:
        errors.append(f"小红书卡片编号必须从 01 连续递增，当前为 {numbers}")
    hashes: dict[str, list[str]] = {}
    for path in cards:
        if path.is_file() and path.stat().st_size > 0:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            hashes.setdefault(digest, []).append(path.name)
    for duplicate_names in hashes.values():
        if len(duplicate_names) > 1:
            errors.append(
                "小红书卡片内容重复，禁止复制同一张图片充当多张卡片："
                + "、".join(duplicate_names)
            )
    return errors


def validate_wechat_layout(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    payload, errors = _read_json(article_dir / "wechat-layout-check.json", "公众号排版检查记录")
    if payload is None:
        return errors
    expected = {
        "schema_version": 1,
        "renderer": "gzh-design-skill",
        "brand_config": "config/wechat-brand.json",
        "gzh_errors": 0,
        "gzh_warnings": 0,
    }
    for field, value in expected.items():
        if payload.get(field) != value:
            errors.append(f"公众号排版检查记录 {field} 必须为 {value!r}")
    theme_id = payload.get("theme_id")
    if theme_id not in {"shiwai-medical-teal", "graphite-minimal"}:
        errors.append("公众号排版检查记录 theme_id 必须为 'shiwai-medical-teal'（或历史 'graphite-minimal'）")
    preview = payload.get("mobile_preview")
    if not isinstance(preview, dict):
        errors.append("公众号排版检查记录缺少 mobile_preview")
        return errors
    if preview.get("viewport_width") not in range(360, 431):
        errors.append("公众号移动端预览宽度必须在 360-430px")
    for field in (
        "reviewed",
        "first_screen_clear",
        "headings_wrap_cleanly",
        "card_density_ok",
        "images_balanced",
        "spacing_consistent",
    ):
        if preview.get(field) is not True:
            errors.append(f"公众号移动端视觉检查未通过：{field}")
    html_text, html_errors = _read_text(article_dir / "article.html", "公众号 HTML")
    errors.extend(html_errors)
    if html_text is not None:
        for forbidden in ("<style", "<script", "<div", " class=", " id="):
            if forbidden in html_text.lower():
                errors.append(f"固定品牌 HTML 包含禁用结构：{forbidden.strip()}")
        if theme_id == "shiwai-medical-teal":
            for signature in ("max-width:677px", "line-height:1.85"):
                if signature not in html_text:
                    errors.append(f"食外深松青绿 HTML 缺少品牌主题签名：{signature}")
            if "#068472" not in html_text and "#0F766E" not in html_text:
                errors.append("食外深松青绿 HTML 缺少品牌主色签名：#068472（或历史 #0F766E）")
        else:
            for signature in ("max-width:677px", "line-height:1.8", "#52525B"):
                if signature not in html_text:
                    errors.append(f"固定品牌 HTML 缺少石墨极简主题签名：{signature}")
        # Guard against regex backreference leaks (\1) or unparsed markdown syntax
        plain_text = re.sub(r"<[^>]+>", "\n", html_text)
        if re.search(r"<span[^>]*>\\1</span>", html_text) or "\\1<" in html_text or "\\1" in plain_text:
            errors.append("公众号 HTML 存在正则反向引用泄漏（\\1），必须修复渲染脚本后重新生成")
        if "**" in plain_text:
            errors.append("公众号 HTML 存在未解析的 Markdown 粗体标记（**）")
        for raw_ln in plain_text.splitlines():
            s = raw_ln.strip()
            if s and re.match(r"^(#{1,6}\s|-{3,}|>\s)", s):
                errors.append(f"公众号 HTML 残留未解析 Markdown 符号：{s[:30]}")
                break
    return errors


def validate_xiaohongshu_strategy(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    payload, errors = _read_json(
        article_dir / "xiaohongshu-strategy.json", "小红书策略"
    )
    if payload is None:
        return errors
    if payload.get("schema_version") != 1:
        errors.append("小红书策略 schema_version 必须为 1")
    errors.extend(xhs_plan.validate_plan(payload.get("card_plan")))
    mode = payload.get("mode")
    if mode not in {"live", "evergreen"}:
        errors.append("小红书策略 mode 必须为 live 或 evergreen")
    for field in ("primary_keyword", "search_intent", "content_angle", "cta_reason"):
        if not isinstance(payload.get(field), str) or not str(payload[field]).strip():
            errors.append(f"小红书策略缺少非空字段：{field}")
    secondary = payload.get("secondary_keywords")
    if not isinstance(secondary, list) or not 2 <= len(secondary) <= 5 or any(
        not isinstance(item, str) or not item.strip() for item in secondary
    ):
        errors.append("小红书策略 secondary_keywords 必须包含 2-5 个非空关键词")
    boundaries = payload.get("fact_boundaries")
    if not isinstance(boundaries, list) or not boundaries:
        errors.append("小红书策略必须记录 fact_boundaries")
    if payload.get("external_facts_used") is not False:
        errors.append("小红书策略 external_facts_used 必须为 false")
    cta_mode = payload.get("cta_mode")
    if cta_mode != "omit":
        errors.append("小红书策略 cta_mode 必须固定为 omit（严禁引导主页或跨平台）")
    evidence = payload.get("trend_evidence")
    if not isinstance(evidence, list):
        errors.append("小红书策略 trend_evidence 必须为数组")
    elif mode == "live":
        if not isinstance(payload.get("researched_at"), str) or not payload["researched_at"]:
            errors.append("live 模式必须记录 researched_at")
        if len(evidence) < 2:
            errors.append("live 模式至少需要 2 条公开搜索趋势证据")
        for item in evidence:
            if not isinstance(item, dict) or not all(
                isinstance(item.get(field), str) and item.get(field)
                for field in ("title", "url", "observed_at")
            ):
                errors.append("live 模式趋势证据必须包含 title、url、observed_at")
                break
            if not re.match(r"https?://", str(item["url"])):
                errors.append("live 模式趋势证据 url 必须是完整 HTTP/HTTPS 链接")
                break
    elif mode == "evergreen":
        if payload.get("researched_at") is not None or evidence:
            errors.append("evergreen 模式不得伪造 researched_at 或 trend_evidence")
    return errors


def validate_xiaohongshu_card_check(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    payload, errors = _read_json(
        article_dir / "xiaohongshu-card-check.json", "小红书卡片检查记录"
    )
    if payload is None:
        return errors
    if payload.get("schema_version") != 1:
        errors.append("小红书卡片检查记录 schema_version 必须为 1")
    cards = sorted(article_dir.glob("小红书卡片-*.png"))
    expected_names = [path.name for path in cards]
    pages = payload.get("pages")
    if not isinstance(pages, list):
        errors.append("小红书卡片检查记录 pages 必须为数组")
    else:
        reported_names = [page.get("file") for page in pages if isinstance(page, dict)]
        if reported_names != expected_names:
            errors.append(
                "小红书卡片检查记录与实际文件不一致："
                f"expected={expected_names}, reported={reported_names}"
            )
        for page in pages:
            if not isinstance(page, dict):
                errors.append("小红书卡片检查记录包含无效页面")
                continue
            if page.get("width") != 1080 or page.get("height") != 1440:
                errors.append(f"卡片检查记录尺寸无效：{page.get('file')}")
            if page.get("overflow") is not False:
                errors.append(f"卡片存在文字溢出：{page.get('file')}")
            if not isinstance(page.get("min_font_px"), (int, float)) or page["min_font_px"] < 24:
                errors.append(f"卡片最小字号低于 24px：{page.get('file')}")
            if not isinstance(page.get("footer_gap_px"), (int, float)) or page["footer_gap_px"] < 24:
                errors.append(f"卡片 footer 安全间距不足：{page.get('file')}")
            if page.get("background_layer") is not True:
                errors.append(f"卡片缺少背景层：{page.get('file')}")
    strategy, issues = _read_json(article_dir / "xiaohongshu-strategy.json", "小红书策略")
    errors.extend(issues)
    if strategy is not None:
        errors.extend(xhs_plan.check_render(strategy.get("card_plan"), payload, article_dir))
    review = payload.get("cover_review")
    if not isinstance(review, dict):
        errors.append("小红书卡片检查记录缺少 cover_review")
    else:
        for field in (
            "reviewed",
            "thumbnail_clear",
            "title_clear",
            "meaningful_visual",
            "no_dead_space",
            "background_supports_reading",
        ):
            if review.get(field) is not True:
                errors.append(f"小红书首图视觉复查未通过：{field}")
    return errors


def validate_xiaohongshu_copy(
    article_dir: Path | str,
    *,
    warnings: list[str] | None = None,
) -> list[str]:
    article_dir = Path(article_dir)
    text, errors = _read_text(article_dir / "小红书文案.txt", "小红书文案")
    if text is None:
        return errors
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ["小红书文案.txt 为空"]
    if len(lines[0]) > 20:
        errors.append(f"小红书标题超过 20 字：{len(lines[0])}")
    if len(text) > 1000:
        errors.append(f"小红书文案总字数超过 1000 字限制（当前为 {len(text)} 字），请精简正文")
    topics = re.findall(r"(?<!\w)#[^\s#]+", text)
    if not 3 <= len(topics) <= 6:
        errors.append(f"小红书文案应包含 3-6 个话题，当前为 {len(topics)}")
    for term in XHS_COPY_BANNED_TERMS:
        if term in text:
            errors.append(f"小红书文案包含高风险/AI 模板词：{term}")
    for pattern in XHS_COPY_BANNED_PATTERNS:
        if pattern.search(text):
            errors.append(f"小红书文案命中固定 AI/引流模板：{pattern.pattern}")
    # 小红书文案同时复用于微信公众号贴图（newspic），同步执行微信合规规则校验
    errors.extend(
        _check_wechat_text_compliance(lines[0], "title", "小红书/公众号贴图标题", warnings=warnings)
    )
    errors.extend(
        _check_wechat_text_compliance(
            "\n".join(lines[1:]),
            "xhs_copy_newspic",
            "小红书/公众号贴图正文",
            warnings=warnings,
        )
    )

    strategy_path = article_dir / "xiaohongshu-strategy.json"
    strategy: dict[str, object] | None = None
    if strategy_path.is_file():
        strategy, strategy_errors = _read_json(strategy_path, "小红书策略")
        errors.extend(strategy_errors)
    if strategy is not None:
        plan = strategy.get("card_plan")
        issues = xhs_plan.validate_plan(plan)
        errors.extend(issues)
        if not issues:
            body = re.sub(r"#\S+", "", "\n".join(lines[1:]))
            total = len(plan["pages"])
            for n in re.findall(r"第\s*(\d+)\s*[张页]", body):
                if not 1 <= int(n) <= total:
                    errors.append(f"小红书正文引用了不存在的第 {n} 页，共 {total} 页")
            missing = xhs_plan.missing_keys(plan, body)
            if missing:
                errors.append("小红书正文遗漏方案 C 核心要点：" + "、".join(missing))
        primary = strategy.get("primary_keyword")
        searchable_prefix = "".join(lines)[:120]
        if isinstance(primary, str) and primary not in searchable_prefix:
            errors.append("小红书主关键词必须自然出现在标题或正文前 120 字")
        cta_mode = strategy.get("cta_mode")
        if cta_mode != "omit":
            errors.append("小红书策略 cta_mode 必须固定为 omit（严禁引导主页或跨平台）")
    return errors


def validate_toutiao_article(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    path = article_dir / "今日头条文章.md"
    text, errors = _read_text(path, "今日头条文章")
    if text is None:
        return errors
    if not text.strip():
        return ["今日头条文章.md 为空"]
    for term in TOUTIAO_BANNED_TERMS:
        if term in text:
            errors.append(f"今日头条文章包含违规/AI词：{term}")
    for term in TOUTIAO_THROTTLE_RISK_TERMS:
        if term in text:
            errors.append(
                f"今日头条文章包含高限流风险词（易触发审核限流/零阅读）：{term}，"
                "建议改用盆底肌、排尿顺畅度、血管微循环或精力状态等克制医学表述"
            )
    lines = text.lstrip("\ufeff").strip().splitlines()
    titles = [line for line in lines if re.match(r"^#\s+\S", line.strip())]
    if len(titles) != 1 or titles[0] != lines[0]:
        errors.append("今日头条文章首行须为唯一主标题（# 标题）")
    else:
        title = titles[0][1:].strip()
        if len(title) > 30:
            errors.append(f"今日头条主标题超过 30 字（当前为 {len(title)} 字）")
        parts = re.split(r"[，,。！？!?：:、｜|]+", title)
        if len([part for part in parts if part.strip()]) != 3:
            errors.append("今日头条主标题须为三段式，用逗号、问号等标点分隔")
    if re.search(r"(?m)^[ \t>#*]*(?:标题候选|候选标题|备选标题|[1-3][.、]\s*《)", text):
        errors.append("今日头条文章只保留定稿主标题，删除标题候选区")

    body = "\n".join(line.rstrip() for line in lines[1:])
    paragraphs = 0
    # 与草稿编辑器相同，单个换行仍属于同一段。
    for match in re.finditer(r"[^\n]+(?:\n[^\n]+)*", body):
        block = match.group().strip()
        if re.fullmatch(r"#{2,3}[ \t]+.+|【配图\d+(?:[：:][^】\n]*)?】", block):
            continue
        if match.end() == len(body) and re.fullmatch(r">[ \t]*免责声明[：:].+", block):
            continue
        visible = re.sub(r"\s+|\*\*", "", block)
        if not visible:
            continue
        paragraphs += 1
        sentences = [part for part in re.split(r"[。！？!?]+[”’」』）]*", visible) if part]
        if len(visible) > 50 or len(sentences) > 2:
            line = body.count("\n", 0, match.start()) + 2
            errors.append(
                f"今日头条文章第 {line} 行「{visible[:14]}…」共 {len(visible)} 字、"
                f"{len(sentences)} 句，须 ≤50 字且 ≤2 句，请用空行分段或改写"
            )
    if not paragraphs:
        errors.append("今日头条文章缺少正文")
    return errors


# 数字必须紧跟互动动词，并在标点或句末结束，避免将次数、时长当成投票。
_VOTE = re.compile(r"(?:回复?|选择?|打|扣|留言)\s*([12])(?=$|[\s，,。！？!?、；;）)或和还/])")
_PAIR = re.compile(r"(?:回复?|选择?|打|扣|留言)\s*1\s*(?:或是?|还是|、|/)\s*2(?=$|[\s，,。！？!?；;）)])")


def _validate_micro_structure(text: str) -> list[str]:
    errors = []
    tags = re.search(r"(?:#[^#\s]+#\s*)+\Z", text)
    if not tags or not 3 <= tags.group().count("#") // 2 <= 5 or "#" in text[:tags.start()]:
        errors.append("微头条末尾须有 3~5 个完整的 #话题#")
    body = text[:tags.start()].rstrip() if tags else text
    items = list(re.finditer(r"(?m)^[ \t]*(\d+)[.、．][ \t]*(?=\S)", body))
    if [item[1] for item in items] != ["1", "2", "3"]:
        errors.append("微头条须按顺序分行写 1. 2. 3. 三项要点")
    opening = body[:items[0].start()] if items else body
    if len(re.findall(r"[^。！？!?\s][。！？!?]+", opening)) < 2:
        errors.append("微头条清单前须有两句完整开场，首句写生活误区，第二句用字幕纠正")
    ending = body[items[-1].end():] if items else body
    # 收尾可以分行。投票后只允许标点和话题，防止正文中间的数字冒充结尾。
    ending = re.sub(r"[\s。！？!?）)]+$", "", ending)
    votes = list(_VOTE.finditer(ending))
    if any(pair.end() == len(ending) for pair in _PAIR.finditer(ending)):
        return errors
    if [vote[1] for vote in votes] != ["1", "2"] or votes[-1].end() != len(ending):
        errors.append("微头条标签前须以两项报数收尾，如「快走回1，慢跑回2」或「请选1或2」")
    return errors


def validate_toutiao_comment(article_dir: Path | str) -> list[str]:
    root = Path(article_dir)
    text, errors = _read_text(root / "置顶首评.txt", "三平台置顶首评")
    if text is None:
        return errors
    sections = re.split(r"(?m)^【([^】\n]+)】[ \t]*$", text.lstrip("\ufeff"))
    comments = dict(zip(sections[1::2], sections[2::2]))
    for key in ("建议归属微信合集", "微信公众号置顶首评", "今日头条置顶首评", "小红书置顶首评"):
        if not comments.get(key, "").strip() or sections[1::2].count(key) != 1:
            errors.append(f"置顶首评.txt 须有且仅有一个非空的【{key}】")
    xhs = comments.get("小红书置顶首评", "")
    if any(term in xhs for term in XHS_COPY_BANNED_TERMS) or any(p.search(xhs) for p in XHS_COPY_BANNED_PATTERNS):
        errors.append("小红书置顶首评含引流或高风险表达")
    comment = comments.get("今日头条置顶首评", "").strip()
    if comment:
        micro, _ = _read_text(root / "微头条.txt", "微头条文案")
        questions = re.findall(r"[^。！？!?\n]+[？?]", comment)
        body = re.sub(r"\W", "", micro or "")
        if not questions or _VOTE.search(comment) or any(
            re.sub(r"\W", "", question) in body for question in questions
        ):
            errors.append("今日头条置顶首评须换个角度追问，避免重复微头条问题或再次报数")
    return errors


def validate_toutiao_micro(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    path = article_dir / "微头条.txt"
    text, errors = _read_text(path, "微头条文案")
    if text is None:
        return errors
    clean_text = text.strip()
    if not clean_text:
        return ["微头条.txt 为空"]
    visible_length = len(re.sub(r"\s+", "", clean_text))
    if not 300 <= visible_length <= 500:
        errors.append(f"微头条须为 300~500 字（含标签，不计空白）：当前为 {visible_length} 字")
    errors.extend(_validate_micro_structure(clean_text))
    if re.search(r"【(?:附图|配图)[^】]*】", clean_text):
        errors.append("微头条文案不得残留【附图：...】或【配图...】占位标记")
    if re.search(r"(?m)^\s*[-*•]\s+", clean_text) or "**" in clean_text:
        errors.append("微头条为纯文本格式，请改用 1. 2. 3. 序号清单，勿保留 Markdown 符号（* / - / **）")
    if re.search(r"#(?:\s+[^#\r\n]+|[^#\r\n]+\s+)#", clean_text):
        errors.append("微头条话题标签内部不得包含多余空格（请用 #健康科普# 格式）")
    for term in TOUTIAO_BANNED_TERMS:
        if term in text:
            errors.append(f"微头条包含违规/AI词：{term}")
    for term in TOUTIAO_THROTTLE_RISK_TERMS:
        if term in text:
            errors.append(
                f"微头条包含高限流风险词（易触发审核限流/零阅读）：{term}，"
                "建议改用盆底肌、排尿顺畅度、血管微循环或精力状态等克制医学表述"
            )
    return errors



def validate_toutiao_covers(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    errors: list[str] = []
    covers = [article_dir / f"toutiao-cover-{i}.png" for i in (1, 2, 3)]
    for path in covers:
        if path.exists():
            errors.extend(_validate_png(path, 16 / 9, "16:9"))
    return errors


def validate_toutiao(article_dir: Path | str) -> list[str]:
    errors: list[str] = []
    errors.extend(validate_toutiao_article(article_dir))
    errors.extend(validate_toutiao_micro(article_dir))
    errors.extend(validate_toutiao_comment(article_dir))
    errors.extend(validate_toutiao_covers(article_dir))
    return errors



def _frontmatter_version(text: str) -> str | None:
    metadata, _ = parse_frontmatter(text)
    return metadata.get("version")


def validate_skills(
    lock_path: Path | str,
    *,
    warnings: list[str] | None = None,
) -> list[str]:
    lock_path = Path(lock_path)
    warnings = warnings if warnings is not None else []
    if not lock_path.is_file():
        return [f"缺少 Skill 锁文件：{lock_path}"]
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"Skill 锁文件无效：{exc}"]

    errors: list[str] = []
    for name, expected in lock.get("skills", {}).items():
        skill_dir = Path(expected.get("path", ""))
        if not skill_dir.is_absolute():
            skill_dir = lock_path.parent / skill_dir
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.is_file():
            errors.append(f"Skill {name} 缺少 SKILL.md：{skill_file}")
            continue
        try:
            text = skill_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"Skill {name} 无法读取：{exc}")
            continue

        actual_version = _frontmatter_version(text)
        expected_version = expected.get("version")
        if expected_version is None and actual_version is not None:
            warnings.append(
                f"Skill {name} 版本漂移：verified=unversioned, actual={actual_version}"
            )
        elif expected_version is not None and actual_version != str(expected_version):
            warnings.append(
                f"Skill {name} 版本漂移：verified={expected_version}, actual={actual_version or 'unknown'}"
            )
        for entrypoint in expected.get("entrypoints", []):
            if not (skill_dir / entrypoint).is_file():
                errors.append(f"Skill {name} 缺少入口：{entrypoint}")
        for required_text in expected.get("required_text", []):
            if required_text not in text:
                errors.append(f"Skill {name} 缺少关键能力文本：{required_text}")
    return errors


def validate_wechat_compliance(
    article_dir: Path | str,
    *,
    warnings: list[str] | None = None,
) -> list[str]:
    """Run a unified WeChat text + newspic + image-prompt compliance audit."""
    article_dir = Path(article_dir)
    errors: list[str] = []
    if not WECHAT_COMPLIANCE_CONFIG_PATH.is_file():
        return [f"缺少微信合规规则配置文件：{WECHAT_COMPLIANCE_CONFIG_PATH}"]

    article_path = article_dir / "article.md"
    if article_path.is_file():
        text, read_errs = _read_text(article_path, "终稿")
        errors.extend(read_errs)
        if text is not None:
            metadata, body = parse_frontmatter(text)
            title = metadata.get("title", "").strip()
            errors.extend(
                _check_wechat_text_compliance(title, "title", "article.md 标题", warnings=warnings)
            )
            errors.extend(
                _check_wechat_text_compliance(
                    "\n".join((metadata.get("description", ""), body)),
                    "article",
                    "article.md 正文",
                    warnings=warnings,
                )
            )

    xhs_path = article_dir / "小红书文案.txt"
    if xhs_path.is_file():
        text, read_errs = _read_text(xhs_path, "小红书/公众号贴图文案")
        errors.extend(read_errs)
        if text is not None:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if lines:
                errors.extend(
                    _check_wechat_text_compliance(lines[0], "title", "小红书/公众号贴图标题", warnings=warnings)
                )
                errors.extend(
                    _check_wechat_text_compliance(
                        "\n".join(lines[1:]),
                        "xhs_copy_newspic",
                        "小红书/公众号贴图正文",
                        warnings=warnings,
                    )
                )

    prompt_path = article_dir / "cover_prompt.md"
    if prompt_path.is_file():
        prompt_text, read_errs = _read_text(prompt_path, "配图提示词")
        errors.extend(read_errs)
        if prompt_text is not None:
            errors.extend(
                _check_wechat_prompt_compliance(prompt_text, "cover_prompt.md", warnings=warnings)
            )
    return errors


def validate_image_ocr(article_dir: Path | str) -> list[str]:
    try:
        from scripts.ocr_check import check_generated_images_chinese_only
    except ImportError:
        from ocr_check import check_generated_images_chinese_only  # type: ignore[no-redef]
    try:
        return check_generated_images_chinese_only(article_dir)
    except RuntimeError as exc:
        return [str(exc)]


def validate_card_ocr(article_dir: Path | str) -> list[str]:
    try:
        from scripts.ocr_check import check_xhs_cards_no_redirect
    except ImportError:
        from ocr_check import check_xhs_cards_no_redirect  # type: ignore[no-redef]
    try:
        return check_xhs_cards_no_redirect(article_dir)
    except RuntimeError as exc:
        return [str(exc)]


def run_checks(article_dir: Path | str) -> list[str]:
    article_dir = Path(article_dir)
    errors = validate_article(article_dir)
    if (article_dir / "cover_prompt.md").exists():
        errors.extend(validate_prompts(article_dir))
    if (article_dir / "cover.png").exists():
        errors.extend(validate_images(article_dir))
    if (article_dir / "article.html").exists():
        errors.extend(validate_html(article_dir))
    if (article_dir / "wechat-layout-check.json").exists():
        errors.extend(validate_wechat_layout(article_dir))
    strategy = (article_dir / "xiaohongshu-strategy.json").exists()
    report = (article_dir / "xiaohongshu-card-check.json").exists()
    cards = any(article_dir.glob("小红书卡片-*.png"))
    if strategy or report:
        errors.extend(validate_xiaohongshu_strategy(article_dir))
    if cards or report:
        errors.extend(validate_cards(article_dir))
        if strategy or report:
            errors.extend(validate_xiaohongshu_card_check(article_dir))
            errors.extend(validate_card_ocr(article_dir))
    if (article_dir / "小红书文案.txt").exists():
        errors.extend(validate_xiaohongshu_copy(article_dir))
    if (article_dir / "今日头条文章.md").exists() or (article_dir / "微头条.txt").exists():
        errors.extend(validate_toutiao(article_dir))
    state_path = article_dir / "workflow-state.json"
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            errors.append("workflow-state.json 无效")
        else:
            if state.get("steps", {}).get("step_12", {}).get("status") in {"running", "passed"}:
                errors.extend(validate_final(article_dir))
    return errors


def _print_result(errors: Iterable[str], warnings: Iterable[str] = ()) -> int:
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    errors = list(errors)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("OK")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "check",
        choices=(
            "article",
            "prompts",
            "images",
            "image-ocr",
            "html",
            "wechat-layout",
            "xhs-strategy",
            "cards",
            "card-ocr",
            "xhs-card-check",
            "xhs-copy",
            "toutiao-article",
            "toutiao-micro",
            "toutiao",
            "fix-html-images",
            "wechat-newspic",
            "wechat-compliance",
            "skills",
            "approval",
            "final",
            "all",
        ),
    )
    parser.add_argument("path", type=Path, help="Article directory or skills.lock.json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.check == "skills":
        warnings: list[str] = []
        return _print_result(validate_skills(args.path, warnings=warnings), warnings)
    if args.check in {"article", "prompts", "xhs-copy", "wechat-compliance"}:
        warnings = []
        warn_checks = {
            "article": validate_article,
            "prompts": validate_prompts,
            "xhs-copy": validate_xiaohongshu_copy,
            "wechat-compliance": validate_wechat_compliance,
        }
        return _print_result(warn_checks[args.check](args.path, warnings=warnings), warnings)
    if args.check == "approval":
        try:
            from scripts.workflow_state import validate_approval
        except ImportError:
            try:
                from workflow_state import validate_approval  # type: ignore[no-redef]
            except ImportError:
                return _print_result(["工作流状态模块尚未安装"])
        return _print_result(validate_approval(args.path))
    checks = {
        "article": validate_article,
        "prompts": validate_prompts,
        "images": validate_images,
        "image-ocr": validate_image_ocr,
        "html": validate_html,
        "wechat-layout": validate_wechat_layout,
        "xhs-strategy": validate_xiaohongshu_strategy,
        "cards": validate_cards,
        "card-ocr": validate_card_ocr,
        "xhs-card-check": validate_xiaohongshu_card_check,
        "xhs-copy": validate_xiaohongshu_copy,
        "toutiao-article": validate_toutiao_article,
        "toutiao-micro": validate_toutiao_micro,
        "toutiao": validate_toutiao,
        "fix-html-images": fix_html_images,
        "wechat-newspic": validate_wechat_newspic,
        "final": validate_final,
        "all": run_checks,
    }
    return _print_result(checks[args.check](args.path))


if __name__ == "__main__":
    raise SystemExit(main())

