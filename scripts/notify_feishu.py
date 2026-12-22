#!/usr/bin/env python3
"""Send WeChat cold-start reminders and status cards to a Feishu custom bot webhook."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent


def load_feishu_config() -> tuple[str, str]:
    """Load FEISHU_WEBHOOK_URL and optional FEISHU_WEBHOOK_SECRET from env or .baoyu-skills/.env."""
    url = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    secret = os.environ.get("FEISHU_WEBHOOK_SECRET", "").strip()
    if url:
        return url, secret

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
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k == "FEISHU_WEBHOOK_URL" and not url:
                url = v
            elif k == "FEISHU_WEBHOOK_SECRET" and not secret:
                secret = v
    return url, secret


def _gen_sign(timestamp: str, secret: str) -> str:
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


SKIP_COLLECTION_KW = ("持久力", "中途疲软", "充盈不足", "性张力", "勃起", "早泄")
URINARY_KW = ("凯格尔", "骨盆", "盆底", "起夜", "夜尿", "尿急", "尿线", "排尿", "前列腺", "肾结石", "输尿管", "漏尿", "膀胱")
JOINT_KW = (
    "膝盖", "关节", "腰", "髋", "肩", "颈", "脖子", "脚后跟", "足底", "抽筋",
    "腿后侧", "腿麻", "梨状肌", "脊柱", "握力", "力量", "增肌", "肌肉", "有氧",
    "跑步", "骑行", "散步", "一万步", "运动", "抗阻", "拉伸", "哑铃", "屁股失忆",
    "减脂", "走路", "深蹲", "坐骨", "体态", "核心", "背痛", "久坐", "步数",
    "静息心率", "燃脂", "脚踝", "手腕", "肌少", "体能", "健身房", "卷腹", "促睾",
)
DIET_KW = (
    "血糖", "控糖", "稳糖", "胰岛素", "米面", "主食", "碳水", "餐盘", "动筷", "醋",
    "脂肪肝", "内脏脂肪", "胆固醇", "血脂", "换油", "蓝莓", "果昔", "糙米", "白米",
    "绿叶菜", "补剂", "补充剂", "维生素", "肌酸", "咖啡", "配料表", "加工食品", "超加工",
    "无糖饮料", "戒糖", "果糖", "胀气", "反酸", "腹胀", "胃", "肠道", "通畅", "便秘",
    "腹泻", "宿醉", "喝酒", "酒精", "饮品", "自噬", "节食", "断食", "食欲", "电解质",
    "喝水", "糖化", "辅食", "甲状腺", "冠脉", "营养", "食物", "水果粉", "吃", "燕麦",
    "油", "盐", "糖", "茶", "奶", "蛋", "蛋白", "鱼油", "镁", "锌", "钙", "铁",
    "益生菌", "发酵", "黑巧", "坚果", "水果", "蔬菜", "汤", "早餐", "晚饭", "晚餐",
    "代糖", "甜味剂", "护肝", "肝", "血栓", "血压", "心脏", "血管", "代谢", "减肥",
    "瘦", "尿酸", "痛风", "饮食", "斑块", "饱和脂肪", "LDL", "西芹汁", "姜黄",
    "谷物碗", "植物纯度", "假胖", "肚子大",
)


def classify_collection(title: str, hint: str = "") -> tuple[str, bool]:
    """Return (collection_name, is_sensitive_skip) matching the 4 unified collections."""
    t = (title or "").strip()
    if any(k in t for k in SKIP_COLLECTION_KW):
        return ("暂不入合集（敏感边缘话题）", True)
    h = (hint or "").strip()
    for canonical, aliases in (
        ("中老年排尿与盆底自查", ("排尿", "盆底")),
        ("5分钟居家护关节", ("护关节", "关节")),
        ("50岁+稳糖与餐桌营养", ("稳糖", "餐桌营养")),
        ("睡眠节律与日常自查", ("睡眠", "日常自查")),
    ):
        if any(a in h for a in aliases):
            return (canonical, False)
    if any(k in t for k in URINARY_KW):
        return ("中老年排尿与盆底自查", False)
    if any(k in t for k in JOINT_KW):
        return ("5分钟居家护关节", False)
    if any(k in t for k in DIET_KW):
        return ("50岁+稳糖与餐桌营养", False)
    return ("睡眠节律与日常自查", False)


def parse_article_reminder(article_dir: Path, kind: str) -> dict[str, str]:
    """Extract title, suggested WeChat collection, pinned comment, and platform details."""
    title = article_dir.name
    xhs_card_count = len(sorted(article_dir.glob("小红书卡片-*.png")))
    xhs_len = 0
    if kind == "小红书":
        xhs_file = article_dir / "小红书文案.txt"
        if xhs_file.is_file():
            xhs_txt = xhs_file.read_text(encoding="utf-8", errors="ignore").strip()
            xhs_len = len(xhs_txt)
            first_line = next((ln.strip() for ln in xhs_txt.splitlines() if ln.strip()), "")
            if first_line:
                title = first_line
    elif kind == "头条文章":
        tt_file = article_dir / "今日头条文章.md"
        if tt_file.is_file():
            for ln in tt_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = ln.strip()
                if s.startswith("# "):
                    title = s[2:].strip()
                    break
    elif kind == "微头条":
        wtt_file = article_dir / "微头条.txt"
        if wtt_file.is_file():
            first_line = next((ln.strip() for ln in wtt_file.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()), "")
            if first_line:
                title = first_line[:36] + ("…" if len(first_line) > 36 else "")
    else:
        rec_file = article_dir / ("公众号贴图草稿信息.txt" if kind == "贴图" else "公众号草稿信息.txt")
        if rec_file.is_file():
            txt = rec_file.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"^(?:文章标题|贴图标题|标题)：(.+)$", txt, re.M)
            if m:
                title = m.group(1).strip()

    raw_collection = ""
    wx_comment = "（未找到公众号置顶首评，请查看对应文章目录）"
    xhs_comment = "（未找到小红书置顶首评，请查看对应文章目录）"
    tt_comment = "（未找到今日头条置顶首评，请查看对应文章目录）"
    cp_file = article_dir / "置顶首评.txt"
    if cp_file.is_file():
        raw = cp_file.read_text(encoding="utf-8", errors="ignore")
        m_col = re.search(r"【建议归属微信合集】\s*\n([^\n【]+)", raw)
        if m_col:
            raw_collection = m_col.group(1).strip()
        m_wx = re.search(r"【微信公众号置顶首评】\s*\n(.*?)(?=\n【|\Z)", raw, re.S)
        if m_wx:
            wx_comment = m_wx.group(1).strip()
        m_xhs = re.search(r"【小红书置顶首评】\s*\n(.*?)(?=\n【|\Z)", raw, re.S)
        if m_xhs:
            xhs_comment = m_xhs.group(1).strip()
        m_tt = re.search(r"【今日头条置顶首评】\s*\n(.*?)(?=\n【|\Z)", raw, re.S)
        if m_tt:
            tt_comment = m_tt.group(1).strip()

    collection, is_skip = classify_collection(title, raw_collection)

    return {
        "title": title,
        "collection": collection,
        "collection_skip": "1" if is_skip else "0",
        "wx_comment": wx_comment,
        "xhs_comment": xhs_comment,
        "tt_comment": tt_comment,
        "xhs_card_count": str(xhs_card_count),
        "xhs_len": str(xhs_len),
    }


def send_feishu_card(
    webhook_url: str,
    header_title: str,
    markdown_body: str,
    *,
    template: str = "turquoise",
    secret: str = "",
) -> dict:
    """POST an interactive Feishu card message to the custom bot webhook."""
    payload: dict = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": header_title},
                "template": template,
            },
            "elements": [
                {"tag": "markdown", "content": markdown_body},
            ],
        },
    }
    if secret:
        ts = str(int(time.time()))
        payload["timestamp"] = ts
        payload["sign"] = _gen_sign(ts, secret)

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    code = res.get("code", res.get("StatusCode", 0))
    if code != 0:
        raise RuntimeError(f"Feishu webhook returned error: {res}")
    return res


def send_macos_notification(title: str, body: str) -> None:
    if sys.platform != "darwin":
        return
    safe_title = title.replace('"', '\\"')
    safe_body = body.replace('"', '\\"').replace("\n", " ")[:180]
    try:
        subprocess.run(
            [
                "osascript",
                "-e",
                f'display notification "{safe_body}" with title "{safe_title}" sound name "Glass"',
            ],
            check=False,
            capture_output=True,
        )
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send WeChat publish reminder cards via Feishu webhook.")
    parser.add_argument("--test", action="store_true", help="Send a test card to verify webhook connectivity.")
    parser.add_argument("--article-dir", type=Path, default=None, help="Article directory containing 置顶首评.txt.")
    parser.add_argument("--kind", choices=["长文", "贴图", "小红书", "头条文章", "微头条"], default="长文", help="Target platform/content type.")
    parser.add_argument("--publish-time", default="", help="Scheduled publish timestamp, e.g. 2026-12-22 12:35.")
    parser.add_argument("--title", default="", help="Custom card header title.")
    parser.add_argument("--body", default="", help="Custom card markdown body.")
    parser.add_argument("--macos-notify", action="store_true", help="Also show a macOS desktop notification.")
    args = parser.parse_args(argv)

    webhook_url, secret = load_feishu_config()
    if not webhook_url:
        print("ERROR: 未配置 FEISHU_WEBHOOK_URL（请写入 .baoyu-skills/.env 或环境变量）", file=sys.stderr)
        return 1

    if args.test:
        header = "食外 · 飞书提醒通道已打通"
        body = (
            "✅ **飞书自定义机器人 Webhook 测试成功！**\n\n"
            "**已挂载的公众号冷启动提醒（发后 +1 分钟自动推送）**：\n"
            "- 明天 `12-22 12:36`｜长文《久坐骨盆发紧别盲目硬夹，一套躺着做的男性盆底放松跟练》\n"
            "- 明天 `12-22 19:36`｜贴图《久坐骨盆发紧别硬夹！2枕头做盆底肌放松》\n"
            "- 后天 `12-23 08:26`｜贴图《早起脚后跟痛像踩针？下床前先做3件事》\n"
            "- 后天 `12-23 12:46`｜长文《早上一下床脚后跟像踩针？落地前先做这3件床边小事》\n\n"
            "以后凡是通过 Agent 定时或即时发布的公众号内容，到点都会自动把**置顶首评文案**推到这里。"
        )
        res = send_feishu_card(webhook_url, header, body, template="turquoise", secret=secret)
        print("OK Feishu test sent:", res)
        if args.macos_notify:
            send_macos_notification(header, "飞书自定义机器人 Webhook 已测试通过")
        return 0

    if args.article_dir:
        art_dir = args.article_dir if args.article_dir.is_absolute() else (PROJECT_ROOT / args.article_dir)
        info = parse_article_reminder(art_dir, args.kind)
        pub_str = args.publish_time or time.strftime("%Y-%m-%d %H:%M")
        if args.kind == "小红书":
            header = args.title or "食外小红书发布 & 置顶首评 + 加合集提醒"
            is_skip = info.get("collection_skip") == "1"
            col_line = (
                f"**📂 合集处理**：⚠️ `{info['collection']}`（不建议入合集，单篇自然跑流量）"
                if is_skip
                else f"**📂 顺手加合集**：`{info['collection']}`（手机 App 点该合集 → 添加笔记 → 勾最顶部第 1 篇）"
            )
            step2_line = (
                "2. 本篇偏敏感边缘，**无需加入合集**，保留单篇公开吃自然搜索即可。"
                if is_skip
                else f"2. 粘完首评后，顺手切到「我 → `{info['collection']}` → 添加笔记 → 勾最顶部第 1 篇 → 加入合集」（5 秒搞定）。"
            )
            body = (
                f"**平台形态**：小红书图文笔记（{info['xhs_card_count']} 张 3:4 卡片 · 文案约 {info['xhs_len']} 字）\n"
                f"**发布时间**：{pub_str}\n"
                f"**笔记标题**：{info['title']}\n"
                f"{col_line}\n\n"
                f"---\n"
                f"**👇 发后 5 分钟内复制 · 小红书置顶首评**：\n"
                f"{info['xhs_comment']}\n\n"
                f"---\n"
                f"**小红书发后 2 步清单（总共 15 秒）**：\n"
                f"1. 打开小红书 App 进入该笔记，粘贴上方首评并设为**置顶**；\n"
                f"{step2_line}"
            )
            res = send_feishu_card(webhook_url, header, body, template="carmine", secret=secret)
            print("OK Feishu Xiaohongshu reminder sent:", res)
            if args.macos_notify:
                send_macos_notification(header, f"小红书《{info['title']}》置顶首评 + 加合集：{info['collection']}")
            return 0

        if args.kind in ("头条文章", "微头条"):
            header = args.title or f"食外今日头条已发布提醒（{args.kind} · 快去置顶首评）"
            body = (
                f"**平台形态**：今日头条 · {args.kind}\n"
                f"**发布时间**：{pub_str}\n"
                f"**内容标题/首句**：{info['title']}\n\n"
                f"---\n"
                f"**👇 发后 5 分钟内复制 · 今日头条置顶首评**：\n"
                f"{info['tt_comment']}\n\n"
                f"---\n"
                f"**冷启动动作**：打开今日头条 App 进入该{args.kind}，粘贴上方互动首评并设为**置顶**，带动前 30 分钟评论互动率。"
            )
            res = send_feishu_card(webhook_url, header, body, template="orange", secret=secret)
            print(f"OK Feishu Toutiao ({args.kind}) reminder sent:", res)
            if args.macos_notify:
                send_macos_notification(header, f"今日头条{args.kind}已发布，快去置顶首评")
            return 0

        header = args.title or f"食外公众号已发布提醒（{args.kind} · 黄金5分钟冷启动）"
        body = (
            f"**作品形态**：微信公众号{args.kind}\n"
            f"**发表时间**：{pub_str}\n"
            f"**文章标题**：《{info['title']}》\n"
            f"**建议合集**：`{info['collection']}`\n\n"
            f"---\n"
            f"**👇 直接长按复制 · 微信置顶首评**：\n"
            f"{info['wx_comment']}\n\n"
            f"---\n"
            f"**冷启动 2 步清单（发后 5 分钟内做效果最好）**：\n"
            f"1. 打开微信进入该{args.kind}，粘贴上方首评并设为**置顶**；\n"
            f"2. 顺手转发给 1~2 个精准好友或朋友圈，帮前 30 分钟冷启动过线。"
        )
        res = send_feishu_card(webhook_url, header, body, template="turquoise", secret=secret)
        print("OK Feishu reminder sent:", res)
        if args.macos_notify:
            send_macos_notification(header, f"《{info['title']}》已发表，快去置顶首评")
        return 0

    if args.title or args.body:
        header = args.title or "食外 · 运营提醒"
        body = args.body or "定时提醒触发"
        res = send_feishu_card(webhook_url, header, body, template="turquoise", secret=secret)
        print("OK Feishu custom card sent:", res)
        if args.macos_notify:
            send_macos_notification(header, body)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
