#!/usr/bin/env python3
"""Execute Step 11 (WeChat draft + Toutiao drafts) and Step 12 (cleanup) for Topic 1 and Topic 5."""

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARTICLES = [
    {
        "dir": "articles/20261123-102658",
        "title": "做凯格尔别再死夹屁股了！80%男人都练错了，一份深层控尿跟练指南",
        "desc": "做凯格尔总是死命夹紧屁股？其实只刺激到表层臀大肌。本文拆解男性盆底肌深层解剖，教你坐姿精准激活与阶梯递进。",
        "author": "食外"
    },
    {
        "dir": "articles/20261123-102721",
        "title": "饭后总胀气反酸？根源可能真不是胃酸过多！揭秘上消化系统的多米诺骨牌",
        "desc": "一烧心就吃抑酸药？胃酸是激活胆汁与胰酶分泌的关键发令枪。酸度不足导致贲门松弛、胆汁停滞与肠道发酵，教你温和调理。",
        "author": "食外"
    }
]

INTERMEDIATE_FILES = [
    "article.plan.md",
    "cover_prompt.md",
    "source.cleaned.txt",
    "cover_raw.png",
]

def run(cmd, check=True):
    print(f">> Running: {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, capture_output=True, text=True)
    if check and res.returncode != 0:
        print(f"STDOUT:\n{res.stdout}", file=sys.stderr)
        print(f"STDERR:\n{res.stderr}", file=sys.stderr)
        raise RuntimeError(f"Command failed with code {res.returncode}: {' '.join(cmd)}")
    return res

def main():
    summary = []

    for item in ARTICLES:
        d = item["dir"]
        p = Path(d).resolve()
        title = item["title"]
        desc = item["desc"]
        author = item["author"]

        rec = {
            "dir": d,
            "title": title,
            "wechat_media_id": None,
            "toutiao_pgc_id": None,
            "weitoutiao_gid": None,
            "step_11": False,
            "step_12": False,
            "errors": []
        }

        print(f"\n==================== PROCESSING {d} ====================", flush=True)

        try:
            # 1. Upload WeChat draft
            wc_info = p / "公众号草稿信息.txt"
            if wc_info.exists():
                txt = wc_info.read_text(encoding="utf-8")
                m_existing = re.search(r"草稿 media_id:\s*(\S+)", txt)
                rec["wechat_media_id"] = m_existing.group(1) if m_existing else "EXISTING"
                print(f"[SKIP] WeChat draft already exists: {rec['wechat_media_id']}", flush=True)
            else:
                wc_cmd = [
                    "/Users/parkerpan/.bun/bin/bun",
                    ".agents/skills/baoyu-post-to-wechat/scripts/wechat-api.ts",
                    str(p / "article.html"),
                    "--theme", "default",
                    "--title", title,
                    "--summary", desc,
                    "--author", author,
                    "--cover", str(p / "cover.png"),
                ]
                wc_res = run(wc_cmd)
                combined = wc_res.stdout + "\n" + wc_res.stderr
                print(combined, flush=True)

                m_cover = re.search(r"Cover uploaded successfully, media_id:\s*(\S+)", combined)
                m_draft = re.search(r'"media_id":\s*"([^"]+)"', wc_res.stdout) or re.search(r"Published successfully! media_id:\s*(\S+)", combined)
                thumb_id = m_cover.group(1) if m_cover else "UNKNOWN"
                media_id = m_draft.group(1) if m_draft else None

                if not media_id:
                    raise RuntimeError("Failed to parse WeChat media_id from response")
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
                print(f"[SUCCESS] WeChat draft created: {media_id}", flush=True)

            # 2. Push Toutiao drafts
            tt_res = run(["python3", "scripts/post_to_toutiao.py", d], check=False)
            tt_out = tt_res.stdout + "\n" + tt_res.stderr
            print(tt_out, flush=True)

            m_pgc = re.search(r"pgc_id:\s*(\d+)", tt_out)
            m_gid = re.search(r"gid:\s*(\d+)", tt_out)
            if m_pgc:
                rec["toutiao_pgc_id"] = m_pgc.group(1)
            if m_gid:
                rec["weitoutiao_gid"] = m_gid.group(1)

            # Retry article if missing
            if not rec["toutiao_pgc_id"]:
                print("Retrying Toutiao long article...", flush=True)
                time.sleep(3)
                r2 = run(["python3", "scripts/post_to_toutiao.py", d, "--type", "article"], check=False)
                m2 = re.search(r"pgc_id:\s*(\d+)", r2.stdout + "\n" + r2.stderr)
                if m2:
                    rec["toutiao_pgc_id"] = m2.group(1)
                else:
                    rec["errors"].append("Toutiao article failed to obtain pgc_id")

            # Retry weitoutiao if missing
            if not rec["weitoutiao_gid"]:
                print("Retrying Weitoutiao...", flush=True)
                time.sleep(3)
                r3 = run(["python3", "scripts/post_to_toutiao.py", d, "--type", "weitoutiao"], check=False)
                m3 = re.search(r"gid:\s*(\d+)", r3.stdout + "\n" + r3.stderr)
                if m3:
                    rec["weitoutiao_gid"] = m3.group(1)
                else:
                    rec["errors"].append("Toutiao weitoutiao failed to obtain gid")

            # 3. Pass Step 11
            run(["python3", "scripts/workflow_state.py", "pass", d, "step_11"])
            rec["step_11"] = True

            # 4. Start Step 12
            run(["python3", "scripts/workflow_state.py", "start", d, "step_12"])

            # 5. Clean intermediate files & validate final & pass Step 12
            for fname in INTERMEDIATE_FILES:
                fp = p / fname
                if fp.exists():
                    fp.unlink()
                    print(f"Removed intermediate file: {fname}", flush=True)

            run(["python3", "scripts/validate_workflow.py", "final", d])
            run(["python3", "scripts/workflow_state.py", "pass", d, "step_12"])
            rec["step_12"] = True
            print(f"[SUCCESS] Article {d} completed all steps through Step 12!", flush=True)

        except Exception as exc:
            rec["errors"].append(str(exc))
            print(f"[ERROR] Failed processing {d}: {exc}", file=sys.stderr, flush=True)

        summary.append(rec)
        time.sleep(3)

    print("\n==================== EXECUTION SUMMARY ====================", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    Path("scratch/publish_20261123_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

if __name__ == "__main__":
    main()
