#!/usr/bin/env python3
"""Publish WeChat Official Account newspic (贴图/图片消息) drafts from article cards."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import struct
import sys
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent

DRAFT_RECORD_FILENAME = "公众号贴图草稿信息.txt"
XHS_COPY_FILENAME = "小红书文案.txt"
TITLE_MAX_LEN = 32
BODY_MAX_LEN = 1000
DEFAULT_AUTHOR = "食外"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _png_size(path: Path) -> tuple[int, int] | None:
    try:
        header = path.read_bytes()[:24]
        if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        return struct.unpack(">II", header[16:24])
    except OSError:
        return None


def load_wechat_credentials() -> tuple[str, str, str]:
    """Load WECHAT_APP_ID and WECHAT_APP_SECRET from env or .baoyu-skills/.env."""
    env_app_id = os.environ.get("WECHAT_APP_ID", "").strip()
    env_secret = os.environ.get("WECHAT_APP_SECRET", "").strip()
    if env_app_id and env_secret:
        return env_app_id, env_secret, "environment"

    candidates = [
        PROJECT_ROOT / ".baoyu-skills" / ".env",
        Path.cwd() / ".baoyu-skills" / ".env",
        Path.home() / ".baoyu-skills" / ".env",
    ]
    seen: set[Path] = set()
    for env_file in candidates:
        resolved = env_file.resolve()
        if resolved in seen or not env_file.is_file():
            continue
        seen.add(resolved)
        vals: dict[str, str] = {}
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip("\"'")
        app_id = vals.get("WECHAT_APP_ID", "").strip()
        secret = vals.get("WECHAT_APP_SECRET", "").strip()
        if app_id and secret:
            return app_id, secret, str(env_file)

    raise RuntimeError(
        "未找到微信公众号凭证 WECHAT_APP_ID / WECHAT_APP_SECRET（已检查环境变量与 .baoyu-skills/.env）"
    )


def resolve_author(article_dir: Path, cli_author: str | None) -> str:
    if cli_author and cli_author.strip():
        return cli_author.strip()[:16]
    article_md = article_dir / "article.md"
    if article_md.is_file():
        text = article_md.read_text(encoding="utf-8-sig")
        match = re.match(r"^---\s*\n(.*?)\n---", text, flags=re.DOTALL)
        if match:
            for line in match.group(1).splitlines():
                if line.strip().startswith("author:"):
                    val = line.split(":", 1)[1].strip().strip("\"'")
                    if val:
                        return val[:16]
    return DEFAULT_AUTHOR


def parse_newspic_payload(
    article_dir: Path,
    override_title: str | None = None,
) -> tuple[str, str, list[Path]]:
    """Parse title, plain-text body, and ordered 3:4 cards for WeChat newspic."""
    copy_path = article_dir / XHS_COPY_FILENAME
    if not copy_path.is_file():
        raise ValueError(f"缺少文案文件：{copy_path}")

    raw = copy_path.read_text(encoding="utf-8-sig").strip()
    if not raw:
        raise ValueError(f"文案文件为空：{copy_path}")

    lines = raw.splitlines()
    title = ""
    rest_start = 0
    for idx, line in enumerate(lines):
        if line.strip():
            title = line.strip()
            rest_start = idx + 1
            break

    if override_title and override_title.strip():
        title = override_title.strip()

    if not title:
        raise ValueError(f"无法从 {XHS_COPY_FILENAME} 提取有效标题")

    if len(title) > TITLE_MAX_LEN:
        title = title[:TITLE_MAX_LEN]

    body = "\n".join(line.rstrip() for line in lines[rest_start:]).strip()
    body = re.sub(r"\n{3,}", "\n\n", body)
    body = body.replace("**", "")
    if not body:
        raise ValueError(f"{XHS_COPY_FILENAME} 缺少有效正文内容")

    if len(body) > BODY_MAX_LEN:
        body = body[: BODY_MAX_LEN - 3].rstrip() + "..."

    cards = sorted(article_dir.glob("小红书卡片-*.png"))
    if not cards:
        raise ValueError(f"缺少 3:4 卡片图片：{article_dir}/小红书卡片-*.png")

    for card in cards:
        if card.stat().st_size == 0:
            raise ValueError(f"卡片图片为空：{card}")
        dims = _png_size(card)
        if dims != (1080, 1440):
            raise ValueError(f"卡片尺寸必须为 1080x1440：{card.name} 实际为 {dims}")

    return title, body, cards


def _http_json(url: str, payload: dict | None = None, timeout: int = 30) -> dict:
    data = None
    headers: dict[str, str] = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_access_token(app_id: str, app_secret: str) -> str:
    url = (
        "https://api.weixin.qq.com/cgi-bin/token"
        f"?grant_type=client_credential&appid={app_id}&secret={app_secret}"
    )
    res = _http_json(url, timeout=20)
    if res.get("errcode"):
        errcode = res.get("errcode")
        errmsg = res.get("errmsg", "")
        if errcode == 40164:
            raise RuntimeError(
                f"微信 API IP 白名单校验失败 (40164): {errmsg}\n"
                "请先将报错中的当前公网 IP 添加到微信公众号后台「设置与开发 → 基本配置 → IP 白名单」后重试。"
            )
        raise RuntimeError(f"获取 access_token 失败 ({errcode}): {errmsg}")
    token = res.get("access_token", "")
    if not token:
        raise RuntimeError(f"access_token 响应异常：{res}")
    return token


def find_existing_cloud_newspic(access_token: str, target_title: str) -> str | None:
    """Return existing cloud newspic media_id if a matching title already exists."""
    offset = 0
    while True:
        res = _http_json(
            f"https://api.weixin.qq.com/cgi-bin/draft/batchget?access_token={access_token}",
            {"offset": offset, "count": 20, "no_content": 1},
            timeout=25,
        )
        if res.get("errcode"):
            return None
        items = res.get("item") or []
        for item in items:
            mid = item.get("media_id", "")
            for news in (item.get("content") or {}).get("news_item") or []:
                if news.get("article_type") == "newspic" and news.get("title", "").strip() == target_title:
                    return mid
        total = int(res.get("total_count", 0))
        offset += len(items)
        if not items or offset >= total:
            break
    return None


def upload_permanent_image(access_token: str, image_path: Path, retries: int = 3) -> str:
    url = f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={access_token}&type=image"
    mime = mimetypes.guess_type(image_path.name)[0] or "image/png"
    img_bytes = image_path.read_bytes()

    for attempt in range(1, retries + 1):
        boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="media"; filename="{image_path.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8") + img_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            if res.get("media_id"):
                return str(res["media_id"])
            raise RuntimeError(f"上传永久素材失败：{res}")
        except Exception as exc:
            if attempt == retries:
                raise
            print(f"  [retry {attempt}/{retries}] {image_path.name}: {exc}", file=sys.stderr)
            time.sleep(2 * attempt)
    raise RuntimeError("unreachable")


def create_newspic_draft(
    access_token: str,
    title: str,
    author: str,
    body: str,
    image_media_ids: list[str],
    retries: int = 3,
) -> str:
    payload = {
        "articles": [
            {
                "article_type": "newspic",
                "title": title,
                "author": author,
                "content": body,
                "need_open_comment": 1,
                "only_fans_can_comment": 0,
                "image_info": {
                    "image_list": [{"image_media_id": mid} for mid in image_media_ids],
                },
            }
        ]
    }
    url = f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={access_token}"
    for attempt in range(1, retries + 1):
        try:
            res = _http_json(url, payload, timeout=30)
            if res.get("media_id"):
                return str(res["media_id"])
            raise RuntimeError(f"创建贴图草稿失败：{res}")
        except Exception as exc:
            if attempt == retries:
                raise
            print(f"  [retry {attempt}/{retries}] draft/add: {exc}", file=sys.stderr)
            time.sleep(2 * attempt)
    raise RuntimeError("unreachable")


def write_draft_record(
    article_dir: Path,
    media_id: str,
    title: str,
    author: str,
    image_count: int,
    body_len: int,
    note: str = "API 自动创建微信公众号贴图（newspic）草稿",
) -> Path:
    record_path = article_dir / DRAFT_RECORD_FILENAME
    content = (
        f"贴图标题：{title}\n"
        f"作者：{author}\n"
        f"草稿类型：newspic（公众号贴图/图片消息）\n"
        f"草稿 media_id：{media_id}\n"
        f"图片数量：{image_count} 张（1080×1440）\n"
        f"正文字数：{body_len} 字\n"
        f"更新时间：{_now()}\n"
        f"说明：{note}\n"
    )
    record_path.write_text(content, encoding="utf-8")
    return record_path


def read_existing_local_media_id(article_dir: Path) -> str | None:
    record_path = article_dir / DRAFT_RECORD_FILENAME
    if not record_path.is_file():
        return None
    text = record_path.read_text(encoding="utf-8-sig")
    match = re.search(r"media_id\s*[：:]\s*(\S+)", text)
    if match:
        val = match.group(1).strip()
        if val and not val.upper().startswith("SKIPPED"):
            return val
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="上传微信公众号贴图（newspic）草稿并写入 公众号贴图草稿信息.txt"
    )
    parser.add_argument("article_dir", help="文章目录路径，例如 articles/20261216-145413")
    parser.add_argument("--title", default=None, help="覆盖贴图标题（默认取小红书文案首行，<=32字）")
    parser.add_argument("--author", default=None, help="覆盖作者名（默认取 article.md author 或 食外）")
    parser.add_argument("--dry-run", action="store_true", help="仅本地解析与校验，不调用微信 API")
    parser.add_argument("--force", action="store_true", help="忽略本地/云端同名去重，强制新建贴图草稿")
    args = parser.parse_args()

    article_dir = Path(args.article_dir).resolve()
    if not article_dir.is_dir():
        print(f"错误：目录不存在：{article_dir}", file=sys.stderr)
        return 1

    title, body, cards = parse_newspic_payload(article_dir, override_title=args.title)
    author = resolve_author(article_dir, args.author)

    if args.dry_run:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "article_dir": str(article_dir),
                    "article_type": "newspic",
                    "title": title,
                    "title_len": len(title),
                    "author": author,
                    "body_len": len(body),
                    "images": [c.name for c in cards],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if (article_dir / "workflow-state.json").exists():
        if __package__:
            from .workflow_state import validate_approval
        else:
            from workflow_state import validate_approval
        issues = validate_approval(article_dir)
        if issues:
            print("；".join(issues), file=sys.stderr)
            return 1

    if not args.force:
        local_mid = read_existing_local_media_id(article_dir)
        if local_mid:
            print(
                json.dumps(
                    {
                        "success": True,
                        "skipped": True,
                        "reason": "existing_local_record",
                        "media_id": local_mid,
                        "title": title,
                        "article_type": "newspic",
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

    app_id, app_secret, source = load_wechat_credentials()
    print(f"[wechat-newspic] 凭证来源: {source}", file=sys.stderr)
    access_token = fetch_access_token(app_id, app_secret)

    if not args.force:
        existing_mid = find_existing_cloud_newspic(access_token, title)
        if existing_mid:
            write_draft_record(
                article_dir,
                media_id=existing_mid,
                title=title,
                author=author,
                image_count=len(cards),
                body_len=len(body),
                note="云端已存在同标题 newspic 贴图草稿，幂等复用并补写本地记录",
            )
            print(
                json.dumps(
                    {
                        "success": True,
                        "skipped": True,
                        "reason": "existing_cloud_draft",
                        "media_id": existing_mid,
                        "title": title,
                        "article_type": "newspic",
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

    image_media_ids: list[str] = []
    for idx, card in enumerate(cards, 1):
        print(f"[wechat-newspic] 上传图片 {idx}/{len(cards)}: {card.name}", file=sys.stderr)
        mid = upload_permanent_image(access_token, card)
        image_media_ids.append(mid)

    print(f"[wechat-newspic] 正在创建贴图草稿：{title}", file=sys.stderr)
    media_id = create_newspic_draft(
        access_token=access_token,
        title=title,
        author=author,
        body=body,
        image_media_ids=image_media_ids,
    )
    record_path = write_draft_record(
        article_dir,
        media_id=media_id,
        title=title,
        author=author,
        image_count=len(cards),
        body_len=len(body),
    )
    print(f"[wechat-newspic] 已写入记录: {record_path.name}", file=sys.stderr)
    print(
        json.dumps(
            {
                "success": True,
                "skipped": False,
                "media_id": media_id,
                "title": title,
                "author": author,
                "image_count": len(cards),
                "body_len": len(body),
                "article_type": "newspic",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
