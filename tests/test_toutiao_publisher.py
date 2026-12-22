#!/usr/bin/env python3
"""Unit tests for Toutiao publisher script."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import post_to_toutiao


class TestToutiaoPublisher(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.article_dir = Path(self.temp_dir.name)

        # Create dummy Toutiao article
        (self.article_dir / "今日头条文章.md").write_text(
            "# 为什么一觉醒来浑身酸痛？斯坦福教授揭秘深睡眠真相：做对这3点很关键\n\n"
            "很多人以为只要睡够8小时就行，其实深度睡眠才是决定精力的关键。\n\n"
            "**第一点：睡前降低体温。**\n\n"
            "**第二点：拉开窗帘见晨光。**\n\n"
            "## 标题候选\n"
            "1. 标题候选一\n"
            "2. 标题候选二\n",
            encoding="utf-8",
        )

        # Create dummy weitoutiao
        (self.article_dir / "微头条.txt").write_text(
            "为什么你明明睡够了8小时，早上起来还是像没睡一样？\n\n"
            "其实决定疲劳恢复的不是睡眠时长，而是‘深度睡眠’的比例。\n"
            "分享 3 个零成本提升深睡眠的物理级小技巧：\n"
            + "用于验证草稿推送字数的测试正文。" * 12 +
            "1. 睡前 90 分钟热水澡\n"
            "2. 早晨起床先见 10 分钟太阳\n"
            "3. 卧室温度控制在 19 度左右\n\n"
            "大家平时有早起昏沉的困扰吗？评论区聊聊👇\n"
            "#深度睡眠# #健康生活# #睡眠优化#\n",
            encoding="utf-8",
        )

        # Create dummy covers and images
        (self.article_dir / "toutiao-cover-1.png").write_bytes(b"dummy1")
        (self.article_dir / "toutiao-cover-2.png").write_bytes(b"dummy2")
        (self.article_dir / "toutiao-cover-3.png").write_bytes(b"dummy3")
        for i in range(1, 4):
            (self.article_dir / f"配图{i}.png").write_bytes(b"dummy_img")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_toutiao_article(self):
        result = post_to_toutiao.parse_toutiao_article(self.article_dir)
        self.assertTrue(len(result["title"]) <= 30)
        self.assertIn("斯坦福教授揭秘深睡眠真相", result["full_title"])
        self.assertTrue(result["has_three_covers"])
        self.assertEqual(len(result["covers"]), 3)
        self.assertEqual(len(result["images"]), 3)
        self.assertNotIn("## 标题候选", result["body"])
        self.assertTrue(result["body"].startswith("很多人以为"))

    def test_parse_toutiao_article_strips_blockquote_candidates(self):
        (self.article_dir / "今日头条文章.md").write_text(
            "# 男士突然尿急总憋不住？先坐下缓呼吸\n\n"
            "> **标题候选（三段式，均≤30字）**\n"
            "> 1. 男士突然尿急总憋不住？先坐下缓呼吸\n"
            "> 2. 候选二\n\n"
            "不少中年男性都有过这种窘迫。\n",
            encoding="utf-8",
        )
        result = post_to_toutiao.parse_toutiao_article(self.article_dir)
        self.assertEqual(result["title"], "男士突然尿急总憋不住？先坐下缓呼吸")
        self.assertNotIn("标题候选", result["body"])
        self.assertTrue(result["body"].startswith("不少中年男性"))

    def test_parse_weitoutiao(self):
        result = post_to_toutiao.parse_weitoutiao(self.article_dir)
        self.assertTrue(result["length"] > 100)
        self.assertIn("深度睡眠", result["tags"])
        self.assertIn("健康生活", result["tags"])
        self.assertEqual([Path(p).name for p in result["attachments"]],
                         ["配图1.png", "配图2.png", "配图3.png"])
        (self.article_dir / "配图1.png").unlink()
        (self.article_dir / "小红书卡片-01.png").write_bytes(b"card")
        with self.assertRaisesRegex(ValueError, "配图1"):
            post_to_toutiao.parse_weitoutiao(self.article_dir)

    def test_write_draft_record(self):
        art_res = post_to_toutiao.parse_toutiao_article(self.article_dir)
        wt_res = post_to_toutiao.parse_weitoutiao(self.article_dir)
        rec_path = post_to_toutiao.write_draft_record(self.article_dir, art_res, wt_res)

        self.assertTrue(rec_path.is_file())
        text = rec_path.read_text(encoding="utf-8")
        self.assertIn("今日头条", text)
        self.assertIn("今日头条深度长文", text)
        self.assertIn("微头条短快讯", text)
        self.assertIn("已上传 (3张16:9写实封面)", text)

    def test_main_dry_run(self):
        arguments = [str(self.article_dir), "--dry-run"]
        self.assertEqual(post_to_toutiao.main(arguments), 1)
        (self.article_dir / "今日头条文章.md").write_text(
            "# 起床觉得累？看看睡眠，留意这三点\n\n先看看睡眠习惯。", encoding="utf-8"
        )
        self.assertEqual(post_to_toutiao.main(arguments), 1)
        (self.article_dir / "置顶首评.txt").write_text(
            "【建议归属微信合集】\n5 分钟居家护关节\n【微信公众号置顶首评】\n多久活动一次？\n"
            "【今日头条置顶首评】\n你一般在哪儿锻炼？\n【小红书置顶首评】\n怎么安排时间？",
            encoding="utf-8",
        )
        micro = self.article_dir / "微头条.txt"
        text = micro.read_text().replace("。1.", "。\n1.").replace("评论区聊聊👇", "有回1，没有回2。")
        micro.write_text(text, encoding="utf-8")
        ret = post_to_toutiao.main(arguments)
        self.assertEqual(ret, 0)

    def test_upload_article_media_default_and_toggle(self):
        args_default = post_to_toutiao.parse_args([str(self.article_dir)])
        self.assertTrue(args_default.upload_article_media)
        args_disabled = post_to_toutiao.parse_args([str(self.article_dir), "--no-upload-article-media"])
        self.assertFalse(args_disabled.upload_article_media)

    def test_sanitize_weitoutiao_text_and_parse(self):
        (self.article_dir / "微头条.txt").write_text(
            "很多男士30岁后总觉得精力下降？\n\n"
            "记住这 **3个方法**：\n"
            "* 早晨户外光照 5 分钟\n"
            "* 先抗阻后有氧\n"
            "* 白天纯鼻呼吸\n\n"
            "你平时怎么练？\n\n"
            "【附图：配图1.png、配图2.png】\n\n"
            "#男性健康# #健康科普 #\n",
            encoding="utf-8",
        )
        result = post_to_toutiao.parse_weitoutiao(self.article_dir)
        content = result["content"]
        self.assertNotIn("【附图", content)
        self.assertNotIn("**", content)
        self.assertNotIn("\n* ", content)
        self.assertIn("1. 早晨户外光照 5 分钟", content)
        self.assertIn("2. 先抗阻后有氧", content)
        self.assertIn("3. 白天纯鼻呼吸", content)
        self.assertIn("#健康科普#", content)
        self.assertEqual(["男性健康", "健康科普"], result["tags"])

    def test_stats_from_json_and_exports(self):
        sample_json = {
            "fetched_at": "2026-11-11T09:50:00Z",
            "account": {"user_name": "食外"},
            "weitoutiao": [
                {
                    "item_id": "1881378423260300",
                    "create_time": 1794271109,
                    "title": "男士精力｜先撸铁还是先跑步？\n#健康科普#",
                    "item_stat": {
                        "consume_data": {"impression_count": 1635, "go_detail_count": 132},
                        "consume_detail": {"read_duration": 35},
                        "interaction_data": {
                            "digg_count": 1,
                            "repin_count": 2,
                            "comment_count": 0,
                            "forward_count": 0,
                            "share_count": 0,
                        },
                        "income_data": {"total_income": 0.03},
                    },
                }
            ],
            "articles": [
                {
                    "item_id": "7693456935131169343",
                    "create_time": 1791415140,
                    "title": "长文测试标题",
                    "item_stat": {
                        "consume_data": {"impression_count": 1000, "go_detail_count": 20},
                        "consume_detail": {"read_duration": 60},
                        "interaction_data": {
                            "digg_count": 3,
                            "repin_count": 4,
                            "comment_count": 1,
                            "forward_count": 0,
                            "share_count": 2,
                        },
                        "income_data": {"total_income": 0.0},
                    },
                }
            ],
        }
        json_path = self.article_dir / "stats.json"
        csv_path = self.article_dir / "out.csv"
        md_path = self.article_dir / "out.md"
        json_path.write_text(json.dumps(sample_json, ensure_ascii=False), encoding="utf-8")

        ret = post_to_toutiao.main([
            "--from-json", str(json_path),
            "--export-csv", str(csv_path),
            "--export-md", str(md_path),
        ])
        self.assertEqual(0, ret)
        self.assertTrue(csv_path.is_file())
        self.assertTrue(md_path.is_file())
        csv_text = csv_path.read_text(encoding="utf-8-sig")
        self.assertIn("1881378423260300", csv_text)
        self.assertIn("1635,132,2,1", csv_text)
        md_text = md_path.read_text(encoding="utf-8")
        self.assertIn("账号：食外", md_text)
        self.assertIn("男士精力｜先撸铁还是先跑步？", md_text)
        self.assertIn("长文测试标题", md_text)
        self.assertIn("微头条开头类型 A/B 对比", md_text)

    def test_classify_weitoutiao_opening_and_ab_report(self):
        self.assertEqual(
            "人群痛点式",
            post_to_toutiao.classify_weitoutiao_opening("很多男性过了40岁规律去健身房，却越练越累"),
        )
        self.assertEqual(
            "场景式",
            post_to_toutiao.classify_weitoutiao_opening("早上起来走两步膝盖隐隐作痛，是不是软骨磨没了？"),
        )
        self.assertEqual(
            "问题式",
            post_to_toutiao.classify_weitoutiao_opening("男士精力｜先撸铁还是先跑步？"),
        )
        self.assertEqual(
            "其他",
            post_to_toutiao.classify_weitoutiao_opening("健身圈一直流传着一种老说法。"),
        )
        args = post_to_toutiao.parse_args([str(self.article_dir), "--upload-article-media", "--dry-run"])
        self.assertTrue(args.upload_article_media)
        self.assertEqual("mixed", args.weitoutiao_images)

    def test_parse_weitoutiao_image_modes(self):
        mixed = post_to_toutiao.parse_weitoutiao(self.article_dir, image_mode="mixed")
        self.assertEqual(
            ["toutiao-cover-1.png", "配图1.png", "配图2.png"],
            [Path(p).name for p in mixed["attachments"]],
        )
        covers = post_to_toutiao.parse_weitoutiao(self.article_dir, image_mode="covers")
        self.assertEqual(
            ["toutiao-cover-1.png", "toutiao-cover-2.png", "toutiao-cover-3.png"],
            [Path(p).name for p in covers["attachments"]],
        )
        body = post_to_toutiao.parse_weitoutiao(self.article_dir, image_mode="body")
        self.assertEqual(
            ["配图1.png", "配图2.png", "配图3.png"],
            [Path(p).name for p in body["attachments"]],
        )


if __name__ == "__main__":
    unittest.main()
