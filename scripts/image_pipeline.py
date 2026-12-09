#!/usr/bin/env python3
"""End-to-end Step 5 image pipeline: parse cover_prompt.md, export/resume batches, smart-crop cover, and verify."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import validate_workflow

BAOYU_IMAGE_GEN_MAIN = (
    PROJECT_ROOT / ".agents" / "skills" / "baoyu-image-gen" / "scripts" / "main.ts"
)


def _extract_en_prompt(section_body: str) -> str:
    """Extract the English prompt text from a markdown section."""
    m = re.search(
        r"#{2,3}\s+英文提示词[^\n]*\n+(.*?)(?=\n#{2,3}\s+|\Z)",
        section_body,
        re.DOTALL,
    )
    if not m:
        return ""
    lines = [line.strip() for line in m.group(1).strip().splitlines() if line.strip()]
    return " ".join(lines).strip()


def parse_cover_prompt(article_dir: Path | str) -> dict[str, Any]:
    """Parse cover_prompt.md into ordered image generation tasks + optional style anchor."""
    article_dir = Path(article_dir).resolve()
    prompt_path = article_dir / "cover_prompt.md"
    if not prompt_path.is_file():
        raise FileNotFoundError(f"未找到提示词文件：{prompt_path}")

    text = prompt_path.read_text(encoding="utf-8")

    # Optional Style Anchor block
    anchor_match = re.search(
        r"^#\s+本篇视觉锚点[^\n]*\n+(.*?)(?=\n---|\n#\s+|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    style_anchor = anchor_match.group(1).strip() if anchor_match else ""

    tasks: list[dict[str, Any]] = []

    # 1. WeChat cover (2.35:1)
    cover_sec = re.search(
        r"^#\s+封面图提示词[^\n]*\n+(.*?)(?=\n---|\n##\s+【|\n#\s+今日头条|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if cover_sec:
        en_prompt = _extract_en_prompt(cover_sec.group(1))
        if en_prompt:
            tasks.append(
                {
                    "id": "cover",
                    "kind": "wechat_cover",
                    "filename": "cover.png",
                    "image": str(article_dir / "cover.png"),
                    "ar": "2.35:1",
                    "target_ratio": 2.35,
                    "ratio_label": "2.35:1",
                    "prompt": en_prompt,
                }
            )

    # 2. Body illustrations (配图1..N, 16:9)
    body_pattern = re.compile(
        r"^##\s+【配图(\d+)：([^】]+)】\s*\n+(.*?)(?=\n---|\n#{1,2}\s+|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    for m in body_pattern.finditer(text):
        num = int(m.group(1))
        label = m.group(2).strip()
        en_prompt = _extract_en_prompt(m.group(3))
        if en_prompt:
            tasks.append(
                {
                    "id": f"body-{num:02d}",
                    "kind": "body",
                    "title": label,
                    "filename": f"配图{num}.png",
                    "image": str(article_dir / f"配图{num}.png"),
                    "ar": "16:9",
                    "target_ratio": 16 / 9,
                    "ratio_label": "16:9",
                    "prompt": en_prompt,
                }
            )

    # 3. Toutiao 3-image covers (toutiao-cover-1..3, 16:9)
    tt_pattern = re.compile(
        r"^##\s+【头条封面([1-3])：([^】]+)】\s*\n+(.*?)(?=\n---|\n#{1,2}\s+|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    for m in tt_pattern.finditer(text):
        num = int(m.group(1))
        label = m.group(2).strip()
        en_prompt = _extract_en_prompt(m.group(3))
        if en_prompt:
            tasks.append(
                {
                    "id": f"toutiao-cover-{num}",
                    "kind": "toutiao_cover",
                    "title": label,
                    "filename": f"toutiao-cover-{num}.png",
                    "image": str(article_dir / f"toutiao-cover-{num}.png"),
                    "ar": "16:9",
                    "target_ratio": 16 / 9,
                    "ratio_label": "16:9",
                    "prompt": en_prompt,
                }
            )

    return {
        "article_dir": str(article_dir),
        "style_anchor": style_anchor,
        "tasks": tasks,
    }


def _task_needs_generation(task: dict[str, Any]) -> bool:
    path = Path(task["image"])
    if not path.is_file() or path.stat().st_size == 0:
        return True
    errs = validate_workflow._validate_png(path, float(task["target_ratio"]), str(task["ratio_label"]))
    return bool(errs)


def build_batch_payload(
    article_dir: Path | str,
    *,
    missing_only: bool = True,
    provider: str = "codex-cli",
    quality: str = "2k",
    jobs: int = 1,
    only_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Build a baoyu-image-gen --batchfile compatible payload from cover_prompt.md."""
    parsed = parse_cover_prompt(article_dir)
    selected: list[dict[str, Any]] = []
    for task in parsed["tasks"]:
        if only_ids and task["id"] not in only_ids and task["filename"] not in only_ids:
            continue
        if missing_only and not _task_needs_generation(task):
            continue
        selected.append(
            {
                "id": task["id"],
                "prompt": task["prompt"],
                "image": task["image"],
                "provider": provider,
                "ar": task["ar"],
                "quality": quality,
            }
        )
    return {
        "jobs": max(1, int(jobs)),
        "tasks": selected,
    }


def compute_smart_crop_box(
    width: int,
    height: int,
    target_ratio: float = 2.35,
    *,
    focus: str = "upper",
) -> tuple[int, int, int, int]:
    """Compute (offset_x, offset_y, crop_w, crop_h) preserving portrait headroom when cropping."""
    if width <= 0 or height <= 0:
        raise ValueError(f"无效图片尺寸：{width}x{height}")
    current_ratio = width / height
    if abs(current_ratio - target_ratio) <= 0.02:
        return (0, 0, width, height)

    if current_ratio < target_ratio:
        # Image is taller than target (e.g. 16:9 -> 2.35:1): crop height
        crop_w = width
        crop_h = max(1, int(round(width / target_ratio)))
        excess_h = max(0, height - crop_h)
        if focus == "top":
            offset_y = 0
        elif focus == "center":
            offset_y = excess_h // 2
        else:
            # upper bias (25% from top) protects faces/heads from being clipped
            offset_y = int(round(excess_h * 0.25))
        return (0, offset_y, crop_w, crop_h)

    # Image is wider than target: center-crop width
    crop_h = height
    crop_w = max(1, int(round(height * target_ratio)))
    offset_x = max(0, (width - crop_w) // 2)
    return (offset_x, 0, crop_w, crop_h)


def _run_sips(args: list[str]) -> None:
    if not shutil.which("sips"):
        raise RuntimeError("当前系统缺少 macOS sips 工具，无法自动裁切/缩放图片")
    proc = subprocess.run(["sips", *args], capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise RuntimeError(f"sips 执行失败：{proc.stderr.strip() or proc.stdout.strip()}")


def postprocess_images(
    article_dir: Path | str,
    *,
    cover_focus: str = "upper",
    normalize_size: bool = False,
) -> list[str]:
    """Smart-crop cover.png to 2.35:1 (with headroom protection) and optionally normalize dimensions."""
    article_dir = Path(article_dir).resolve()
    actions: list[str] = []

    cover_path = article_dir / "cover.png"
    if cover_path.is_file():
        dims = validate_workflow._png_dimensions(cover_path)
        if dims:
            w, h = dims
            ox, oy, cw, ch = compute_smart_crop_box(w, h, 2.35, focus=cover_focus)
            if (cw, ch) != (w, h):
                _run_sips(
                    [
                        "--cropOffset",
                        str(oy),
                        str(ox),
                        "--cropToHeightWidth",
                        str(ch),
                        str(cw),
                        str(cover_path),
                    ]
                )
                actions.append(f"cover.png 已按 {cover_focus} 偏移裁切：{w}×{h} -> {cw}×{ch}")
                w, h = cw, ch
            if normalize_size and (w < 1800 or w > 2200):
                _run_sips(["--resampleHeightWidth", "766", "1800", str(cover_path)])
                actions.append(f"cover.png 已规范化分辨率：{w}×{h} -> 1800×766")

    if normalize_size:
        for path in sorted(list(article_dir.glob("配图*.png")) + list(article_dir.glob("toutiao-cover-*.png"))):
            dims = validate_workflow._png_dimensions(path)
            if not dims:
                continue
            w, h = dims
            if w > 1920 and abs(w / h - 16 / 9) <= 0.08:
                _run_sips(["--resampleHeightWidth", "900", "1600", str(path)])
                actions.append(f"{path.name} 已降采样瘦身：{w}×{h} -> 1600×900")

    return actions


def verify_article_images(article_dir: Path | str, *, run_ocr: bool = True) -> dict[str, Any]:
    """Run image dimension/ratio validation + Vision OCR check and report full asset table."""
    article_dir = Path(article_dir).resolve()
    image_errors = validate_workflow.validate_images(article_dir)
    ocr_errors = validate_workflow.validate_image_ocr(article_dir) if run_ocr else []

    inventory: list[dict[str, Any]] = []
    targets = [article_dir / "cover.png"]
    targets.extend(sorted(article_dir.glob("配图*.png")))
    targets.extend(article_dir / f"toutiao-cover-{i}.png" for i in (1, 2, 3))
    for path in targets:
        if not path.is_file():
            inventory.append({"file": path.name, "exists": False})
            continue
        dims = validate_workflow._png_dimensions(path)
        w, h = dims if dims else (0, 0)
        inventory.append(
            {
                "file": path.name,
                "exists": True,
                "width": w,
                "height": h,
                "ratio": round(w / h, 2) if h else 0.0,
                "size_kb": round(path.stat().st_size / 1024, 1),
            }
        )

    return {
        "ok": not image_errors and not ocr_errors,
        "images": inventory,
        "image_errors": image_errors,
        "ocr_errors": ocr_errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_inspect = sub.add_parser("inspect", help="Inspect parsed cover_prompt.md tasks and asset status")
    p_inspect.add_argument("article_dir", type=Path)

    p_export = sub.add_parser("export-batch", help="Export baoyu-image-gen batch JSON from cover_prompt.md")
    p_export.add_argument("article_dir", type=Path)
    p_export.add_argument("--out", type=Path, default=None, help="Output batch JSON path (default: stdout)")
    p_export.add_argument("--all", action="store_true", help="Include already-valid images too")
    p_export.add_argument("--provider", default="codex-cli")
    p_export.add_argument("--quality", default="2k")
    p_export.add_argument("--jobs", type=int, default=1)

    p_post = sub.add_parser("postprocess", help="Smart-crop cover.png to 2.35:1 and optionally normalize sizes")
    p_post.add_argument("article_dir", type=Path)
    p_post.add_argument("--cover-focus", choices=("upper", "center", "top"), default="upper")
    p_post.add_argument("--normalize-size", action="store_true")

    p_verify = sub.add_parser("verify", help="Run validate_workflow images + image-ocr checks")
    p_verify.add_argument("article_dir", type=Path)
    p_verify.add_argument("--no-ocr", action="store_true")

    p_run = sub.add_parser("run-fallback", help="Run codex-cli fallback batch for missing/failed images")
    p_run.add_argument("article_dir", type=Path)
    p_run.add_argument("--all", action="store_true")
    p_run.add_argument("--jobs", type=int, default=1)
    p_run.add_argument("--provider", default="codex-cli")

    args = parser.parse_args(argv)

    if args.cmd == "inspect":
        parsed = parse_cover_prompt(args.article_dir)
        for t in parsed["tasks"]:
            t["needs_generation"] = _task_needs_generation(t)
        print(json.dumps(parsed, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "export-batch":
        payload = build_batch_payload(
            args.article_dir,
            missing_only=not args.all,
            provider=args.provider,
            quality=args.quality,
            jobs=args.jobs,
        )
        serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(serialized, encoding="utf-8")
            print(f"✓ 已导出 {len(payload['tasks'])} 条待生图任务至 {args.out}")
        else:
            print(serialized)
        return 0

    if args.cmd == "postprocess":
        actions = postprocess_images(
            args.article_dir,
            cover_focus=args.cover_focus,
            normalize_size=args.normalize_size,
        )
        if not actions:
            print("无需裁切或缩放，所有图片比例已符合规范。")
        else:
            for act in actions:
                print(f"✓ {act}")
        return 0

    if args.cmd == "verify":
        report = verify_article_images(args.article_dir, run_ocr=not args.no_ocr)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 1

    if args.cmd == "run-fallback":
        payload = build_batch_payload(
            args.article_dir,
            missing_only=not args.all,
            provider=args.provider,
            jobs=args.jobs,
        )
        if not payload["tasks"]:
            print("✓ 所有图片均已存在且比例有效，无需补跑。")
            return 0
        bun_bin = shutil.which("bun")
        if not bun_bin or not BAOYU_IMAGE_GEN_MAIN.is_file():
            print("ERROR: 未找到 bun 或 baoyu-image-gen/scripts/main.ts", file=sys.stderr)
            return 1
        with tempfile.TemporaryDirectory() as tmp:
            batch_file = Path(tmp) / "batch.json"
            batch_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"==> 正在使用 {args.provider} (jobs={args.jobs}) 补跑 {len(payload['tasks'])} 张图片...")
            proc = subprocess.run(
                [bun_bin, str(BAOYU_IMAGE_GEN_MAIN), "--batchfile", str(batch_file), "--jobs", str(args.jobs)],
                text=True,
            )
            return proc.returncode

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
