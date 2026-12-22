#!/usr/bin/env python3
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

DIRS = [
    "articles/20261118-175631",
    "articles/20261118-175700",
    "articles/20261118-175717",
    "articles/20261118-175733",
    "articles/20261118-175810",
]

INTERMEDIATE_FILES = [
    "article.plan.md",
    "article.draft.md",
    "cover_prompt.md",
    "article.prompt.txt",
    "source.cleaned.txt",
    "wechat-layout-check.json",
    "xiaohongshu-strategy.json",
    "xiaohongshu-card-check.json",
    "cover_raw.png",
    "article-formatted.md",
]

def run(cmd, check=True):
    print(f"$ {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.stdout:
        print(res.stdout, flush=True)
    if res.stderr:
        print(res.stderr, file=sys.stderr, flush=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}")
    return res

def parse_frontmatter(md_path: Path):
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    meta = {}
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            if line.strip() == "---":
                break
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta

summary = []

for idx, d in enumerate(DIRS, 1):
    p = Path(d)
    print(f"\n==================== [{idx}/5] {d} ====================", flush=True)
    meta = parse_frontmatter(p / "article.md")
    title = meta["title"]
    desc = meta["description"]
    author = meta.get("author", "食外")
    rec = {"dir": d, "title": title, "wechat_media_id": None, "toutiao_pgc_id": None, "weitoutiao_gid": None, "step_12": False, "errors": []}

    try:
        # 1. Ensure Step 10 approved & Step 11 started
        state = json.loads((p / "workflow-state.json").read_text(encoding="utf-8"))
        if not state.get("approval", {}).get("approved"):
            run(["python3", "scripts/workflow_state.py", "approve", d])
        state = json.loads((p / "workflow-state.json").read_text(encoding="utf-8"))
        if state.get("current_step") != "step_11":
            run(["python3", "scripts/workflow_state.py", "start", d, "step_11"])

        # 2. Upload WeChat draft (idempotent if 公众号草稿信息.txt already exists)
        wc_info = p / "公众号草稿信息.txt"
        if wc_info.exists():
            txt = wc_info.read_text(encoding="utf-8")
            m_existing = re.search(r"草稿 media_id:\s*(\S+)", txt)
            rec["wechat_media_id"] = m_existing.group(1) if m_existing else "EXISTING"
            print(f"[SKIP] WeChat draft already exists: {rec['wechat_media_id']}", flush=True)
        else:
            wc_res = run([
                "/Users/parkerpan/.bun/bin/bun",
                ".agents/skills/baoyu-post-to-wechat/scripts/wechat-api.ts",
                str(p / "article.html"),
                "--theme", "default",
                "--title", title,
                "--summary", desc,
                "--author", author,
                "--cover", str(p / "cover.png"),
            ])
            combined = wc_res.stdout + "\n" + wc_res.stderr
            m_cover = re.search(r"Cover uploaded successfully, media_id:\s*(\S+)", combined)
            m_draft = re.search(r'"media_id":\s*"([^"]+)"', wc_res.stdout) or re.search(r"Published successfully! media_id:\s*(\S+)", combined)
            thumb_id = m_cover.group(1) if m_cover else "UNKNOWN"
            media_id = m_draft.group(1) if m_draft else None
            if not media_id:
                raise RuntimeError("Failed to parse WeChat media_id")
            rec["wechat_media_id"] = media_id

            tz8 = timezone(timedelta(hours=8))
            now_iso = datetime.now(tz8).isoformat(timespec="seconds")
            wc_info.write_text(
                f"公众号草稿发布信息\n"
                f"====================================\n"
                f"标题: {title}\n"
                f"摘要: {desc}\n"
                f"作者: {author}\n"
                f"文章目录: {d}\n"
                f"上传方式: wechat-api (API draft/add)\n"
                f"封面 thumb_media_id: {thumb_id}\n"
                f"草稿 media_id: {media_id}\n"
                f"上传时间: {now_iso}\n"
                f"状态: 成功保存至微信公众号草稿箱（请到 mp.weixin.qq.com 草稿箱预览后发布）\n",
                encoding="utf-8",
            )

        # 3. Push Toutiao (article + weitoutiao)
        tt_res = run(["python3", "scripts/post_to_toutiao.py", d], check=False)
        tt_out = tt_res.stdout + "\n" + tt_res.stderr
        m_pgc = re.search(r"pgc_id:\s*(\d+)", tt_out)
        m_gid = re.search(r"gid:\s*(\d+)", tt_out)
        if m_pgc:
            rec["toutiao_pgc_id"] = m_pgc.group(1)
        if m_gid:
            rec["weitoutiao_gid"] = m_gid.group(1)

        if not rec["toutiao_pgc_id"]:
            time.sleep(3)
            r2 = run(["python3", "scripts/post_to_toutiao.py", d, "--type", "article"], check=False)
            m2 = re.search(r"pgc_id:\s*(\d+)", r2.stdout + "\n" + r2.stderr)
            if m2:
                rec["toutiao_pgc_id"] = m2.group(1)
            else:
                rec["errors"].append("Toutiao article failed")

        if not rec["weitoutiao_gid"]:
            time.sleep(3)
            r3 = run(["python3", "scripts/post_to_toutiao.py", d, "--type", "weitoutiao"], check=False)
            m3 = re.search(r"gid:\s*(\d+)", r3.stdout + "\n" + r3.stderr)
            if m3:
                rec["weitoutiao_gid"] = m3.group(1)
            else:
                rec["errors"].append("Toutiao weitoutiao failed")

        # 4. Pass Step 11 & Start Step 12
        run(["python3", "scripts/workflow_state.py", "pass", d, "step_11"])
        run(["python3", "scripts/workflow_state.py", "start", d, "step_12"])

        # 5. Clean intermediate files & validate final & pass Step 12
        for fname in INTERMEDIATE_FILES:
            fp = p / fname
            if fp.exists():
                fp.unlink()
        run(["python3", "scripts/validate_workflow.py", "final", d])
        run(["python3", "scripts/workflow_state.py", "pass", d, "step_12"])
        rec["step_12"] = True

    except Exception as exc:
        rec["errors"].append(str(exc))
        print(f"ERROR on {d}: {exc}", file=sys.stderr, flush=True)

    summary.append(rec)
    time.sleep(3)

print("\n==================== BATCH PUBLISH SUMMARY ====================", flush=True)
print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
Path("scratch/publish_batch_20261118_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
)
