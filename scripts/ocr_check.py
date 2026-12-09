#!/usr/bin/env python3
"""Native macOS Vision OCR checks for Chinese-only generated images and XHS card compliance."""

from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable

ENGLISH_TOKEN_RE = re.compile(r"[A-Za-z]{2,}")
XHS_CARD_REDIRECT_TERMS = (
    "主页",
    "长文",
    "完整版",
    "公众号",
    "微信",
    "加V",
    "私信",
    "移步",
    "去翻一下",
    "其他平台",
    "站外",
)

_SWIFT_OCR_SCRIPT = r'''
import Foundation
import Vision
import ImageIO

var output: [String: [String]] = [:]
for path in CommandLine.arguments.dropFirst() {
    let url = URL(fileURLWithPath: path)
    guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
          let cg = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        output[path] = []
        continue
    }
    let req = VNRecognizeTextRequest()
    req.recognitionLanguages = ["zh-Hans", "en-US"]
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = false
    let handler = VNImageRequestHandler(cgImage: cg, options: [:])
    do {
        try handler.perform([req])
        let lines = (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }
        output[path] = lines
    } catch {
        output[path] = []
    }
}
if let data = try? JSONSerialization.data(withJSONObject: output, options: []),
   let str = String(data: data, encoding: .utf8) {
    print(str)
}
'''


def scan_images_ocr(paths: Iterable[Path]) -> dict[str, list[str]]:
    """Run macOS Vision OCR in a single Swift subprocess for a batch of image paths."""
    resolved = [str(Path(p).resolve()) for p in paths if Path(p).is_file()]
    if not resolved:
        return {}
    if platform.system() != "Darwin" or not shutil.which("swift"):
        raise RuntimeError("当前环境不支持 macOS 原生 Swift Vision OCR")
    proc = subprocess.run(
        ["swift", "-e", _SWIFT_OCR_SCRIPT, *resolved],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Vision OCR 执行失败：{proc.stderr.strip()}")
    raw = proc.stdout.strip()
    if not raw:
        return {p: [] for p in resolved}
    return json.loads(raw)


def find_english_tokens(lines: Iterable[str]) -> list[str]:
    """Extract suspicious English words (2+ consecutive Latin letters) from OCR lines."""
    found: list[str] = []
    for line in lines:
        for token in ENGLISH_TOKEN_RE.findall(line):
            if token not in found:
                found.append(token)
    return found


def find_redirect_terms(lines: Iterable[str]) -> list[str]:
    """Detect forbidden homepage / off-platform redirection keywords in XHS card OCR lines."""
    found: list[str] = []
    joined = "\n".join(lines)
    for term in XHS_CARD_REDIRECT_TERMS:
        if term in joined and term not in found:
            found.append(term)
    return found


def check_generated_images_chinese_only(
    article_dir: Path | str,
    *,
    ocr_fn: Callable[[Iterable[Path]], dict[str, list[str]]] = scan_images_ocr,
) -> list[str]:
    """Verify cover.png, 配图N.png, and toutiao-cover-1~3.png contain zero English words."""
    article_dir = Path(article_dir)
    targets: list[Path] = []
    cover = article_dir / "cover.png"
    if cover.is_file():
        targets.append(cover)
    targets.extend(sorted(article_dir.glob("配图*.png")))
    for i in (1, 2, 3):
        tc = article_dir / f"toutiao-cover-{i}.png"
        if tc.is_file():
            targets.append(tc)
    if not targets:
        return ["未找到可校验的生成图片（cover.png / 配图N.png / toutiao-cover-1~3.png）"]

    ocr_map = ocr_fn(targets)
    errors: list[str] = []
    for path in targets:
        lines = ocr_map.get(str(path.resolve()), ocr_map.get(path.name, []))
        english = find_english_tokens(lines)
        if english:
            errors.append(
                f"图片存在英文残留（违反纯中文铁律）：{path.name} -> {', '.join(english)}"
            )
    return errors


def check_xhs_cards_no_redirect(
    article_dir: Path | str,
    *,
    ocr_fn: Callable[[Iterable[Path]], dict[str, list[str]]] = scan_images_ocr,
) -> list[str]:
    """Verify 小红书卡片-*.png contain zero homepage/off-platform redirection phrases."""
    article_dir = Path(article_dir)
    cards = sorted(article_dir.glob("小红书卡片-*.png"))
    if not cards:
        return ["未找到小红书卡片（小红书卡片-*.png）"]

    ocr_map = ocr_fn(cards)
    errors: list[str] = []
    for path in cards:
        lines = ocr_map.get(str(path.resolve()), ocr_map.get(path.name, []))
        hits = find_redirect_terms(lines)
        if hits:
            errors.append(
                f"小红书卡片命中引流/主页违规词：{path.name} -> {', '.join(hits)}"
            )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("images", "cards", "all"))
    parser.add_argument("article_dir", type=Path)
    args = parser.parse_args(argv)

    errors: list[str] = []
    try:
        if args.mode in ("images", "all"):
            errors.extend(check_generated_images_chinese_only(args.article_dir))
        if args.mode in ("cards", "all"):
            errors.extend(check_xhs_cards_no_redirect(args.article_dir))
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
