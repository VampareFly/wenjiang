import json
import re
import struct
import tempfile
import unittest
from pathlib import Path

from scripts import validate_workflow as validator


VALID_ARTICLE = """---
title: 久坐以后，身体为什么总觉得沉
description: 相关研究解释了久坐后的身体感受。
author: 食外
---

正文内容。

【配图1：久坐后的身体变化】
"""


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name: str, content: str) -> Path:
        path = self.root / name
        path.write_text(content, encoding="utf-8")
        return path

    def write_png(self, name: str, width: int = 16, height: int = 9) -> None:
        data = (
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I", 13)
            + b"IHDR"
            + struct.pack(">II", width, height)
            + name.encode("utf-8")
        )
        (self.root / name).write_bytes(data)


    def test_parse_frontmatter_handles_quoted_and_plain_values(self):
        metadata, _ = validator.parse_frontmatter(VALID_ARTICLE)
        self.assertEqual("久坐以后，身体为什么总觉得沉", metadata["title"])
        self.assertEqual("食外", metadata["author"])

    def test_article_accepts_natural_title_and_continuous_markers(self):
        self.write("article.md", VALID_ARTICLE)
        self.assertEqual([], validator.validate_article(self.root))

    def test_article_requires_standard_frontmatter(self):
        self.write("article.md", VALID_ARTICLE.replace("author: 食外\n", ""))
        self.assertTrue(any("author" in error for error in validator.validate_article(self.root)))

    def test_article_rejects_ai_title_template(self):
        self.write(
            "article.md",
            VALID_ARTICLE.replace(
                "久坐以后，身体为什么总觉得沉",
                "为什么久坐后很累？问题不在意志力",
            ),
        )
        self.assertTrue(any("模板" in error for error in validator.validate_article(self.root)))

    def test_article_rejects_marker_gaps(self):
        self.write("article.md", VALID_ARTICLE.replace("配图1", "配图2"))
        self.assertTrue(any("连续" in error for error in validator.validate_article(self.root)))

    def test_article_rejects_source_exposure_phrasing(self):
        self.write(
            "article.md",
            VALID_ARTICLE.replace("正文内容。", "字幕里提到，久坐会让身体发沉。"),
        )
        self.assertTrue(
            any("来源暴露" in error for error in validator.validate_article(self.root))
        )

    def test_article_rejects_source_exposure_in_description(self):
        self.write(
            "article.md",
            VALID_ARTICLE.replace("相关研究解释", "视频中提到的研究解释"),
        )
        self.assertTrue(
            any("来源暴露" in error for error in validator.validate_article(self.root))
        )

    def test_prompts_require_exact_marker_mapping(self):
        self.write("article.md", VALID_ARTICLE)
        self.write("cover_prompt.md", "# 封面图提示词\n\n## 【配图2：错误标题】\n")
        self.assertTrue(validator.validate_prompts(self.root))

    def test_prompts_accept_exact_marker_mapping_and_cover_ratio_text(self):
        self.write("article.md", VALID_ARTICLE)
        self.write(
            "cover_prompt.md",
            "# 封面图提示词\n\nWeChat Official Account article cover, primary crop 2.35:1, all text in Simplified Chinese\n\n"
            "## 【配图1：久坐后的身体变化】\n\n"
            "## 【头条封面1：痛点】\n\n## 【头条封面2：反差】\n\n## 【头条封面3：赋能】\n",
        )
        self.assertEqual([], validator.validate_prompts(self.root))

    def test_prompts_require_simplified_chinese(self):
        self.write("article.md", VALID_ARTICLE)
        self.write(
            "cover_prompt.md",
            "# 封面图提示词\n\nWeChat Official Account article cover, primary crop 2.35:1\n\n"
            "## 【配图1：久坐后的身体变化】\n\n"
            "## 【头条封面1：痛点】\n\n## 【头条封面2：反差】\n\n## 【头条封面3：赋能】\n",
        )
        errors = validator.validate_prompts(self.root)
        self.assertTrue(any("全域纯中文生图约束" in err for err in errors))


    def test_html_requires_relative_image_and_alt(self):
        self.write("article.md", VALID_ARTICLE)
        self.write("article.html", '<p>正文</p><img src="配图1.png">')
        self.assertTrue(any("alt" in error for error in validator.validate_html(self.root)))

    def test_html_accepts_exact_image_mapping(self):
        self.write("article.md", VALID_ARTICLE)
        self.write(
            "article.html",
            '<p>正文</p><img src="配图1.png" alt="久坐后的身体变化">',
        )
        self.assertEqual([], validator.validate_html(self.root))

    def test_html_rejects_non_empty_leaf_attribute(self):
        self.write("article.md", VALID_ARTICLE)
        self.write(
            "article.html",
            '<p><span leaf="这是正文内容"></span></p><img src="配图1.png" alt="久坐后的身体变化">',
        )
        errors = validator.validate_html(self.root)
        self.assertTrue(any("非空 leaf 属性" in err for err in errors))

    def test_html_rejects_missing_body_text(self):
        long_md = (
            "---\ntitle: 测试长文\ndescription: 描述\nauthor: 食外\n---\n\n"
            + "这是一段用于测试长文章正文完整性的中文文本内容。" * 15
            + "\n\n【配图1：久坐后的身体变化】\n"
        )
        self.write("article.md", long_md)
        self.write(
            "article.html",
            '<p>仅几个字</p><img src="配图1.png" alt="久坐后的身体变化">',
        )
        errors = validator.validate_html(self.root)
        self.assertTrue(any("正文文字严重缺失" in err for err in errors))

    def test_html_accepts_valid_leaf_span_and_text(self):
        long_md = (
            "---\ntitle: 测试长文\ndescription: 描述\nauthor: 食外\n---\n\n"
            + "这是一段用于测试长文章正文完整性的中文文本内容。" * 15
            + "\n\n【配图1：久坐后的身体变化】\n"
        )
        self.write("article.md", long_md)
        valid_html = (
            '<p><span leaf="">'
            + "这是一段用于测试长文章正文完整性的中文文本内容。" * 15
            + '</span></p><img src="配图1.png" alt="久坐后的身体变化">'
        )
        self.write("article.html", valid_html)
        self.assertEqual([], validator.validate_html(self.root))

    def test_fix_html_images_replaces_existing_style(self):
        self.write(
            "article.html",
            '<p><img src="配图1.png" alt="标题" style="width: 100%;"></p>',
        )
        self.assertEqual([], validator.fix_html_images(self.root))
        content = (self.root / "article.html").read_text(encoding="utf-8")
        self.assertIn('max-width: 100%;', content)
        self.assertNotIn('; width: 100%;', content)

    def test_fix_html_images_adds_style_when_missing(self):
        self.write(
            "article.html",
            '<p><img src="配图1.png" alt="标题"></p>',
        )
        self.assertEqual([], validator.fix_html_images(self.root))
        content = (self.root / "article.html").read_text(encoding="utf-8")
        self.assertIn(validator.IMG_STYLE, content)

    def test_fix_html_images_handles_self_closing_tag(self):
        self.write(
            "article.html",
            '<img src="配图1.png" alt="标题"/>',
        )
        self.assertEqual([], validator.fix_html_images(self.root))
        content = (self.root / "article.html").read_text(encoding="utf-8")
        self.assertIn('style="', content)
        self.assertIn(' />', content)

    def test_fix_html_images_handles_style_at_different_position(self):
        self.write(
            "article.html",
            '<img style="width: 100%;" src="配图1.png" alt="标题">',
        )
        self.assertEqual([], validator.fix_html_images(self.root))
        content = (self.root / "article.html").read_text(encoding="utf-8")
        self.assertIn('max-width: 100%;', content)

    def test_fix_html_images_fixes_multiple_images(self):
        self.write(
            "article.html",
            '<img src="a.png" alt="1"><img src="b.png" alt="2" style="width:50%">',
        )
        self.assertEqual([], validator.fix_html_images(self.root))
        self.assertEqual(2, (self.root / "article.html").read_text(encoding="utf-8").count(validator.IMG_STYLE))

    def test_fix_html_images_no_images_is_noop(self):
        self.write("article.html", "<p>无图片</p>")
        self.assertEqual([], validator.fix_html_images(self.root))

    def test_fix_html_images_missing_file_returns_error(self):
        html_path = self.root / "article.html"
        if html_path.exists():
            html_path.unlink()
        self.assertTrue(validator.fix_html_images(self.root))

    def test_images_require_cover_and_expected_dimensions(self):
        self.write("article.md", VALID_ARTICLE)
        self.write_png("cover.png", 235, 100)
        self.write_png("配图1.png", 16, 9)
        self.write_png("toutiao-cover-1.png", 16, 9)
        self.write_png("toutiao-cover-2.png", 16, 9)
        self.write_png("toutiao-cover-3.png", 16, 9)
        self.assertEqual([], validator.validate_images(self.root))

    def test_images_reject_wrong_body_ratio(self):
        self.write("article.md", VALID_ARTICLE)
        self.write_png("cover.png", 235, 100)
        self.write_png("配图1.png", 1, 1)
        self.write_png("toutiao-cover-1.png", 16, 9)
        self.write_png("toutiao-cover-2.png", 16, 9)
        self.write_png("toutiao-cover-3.png", 16, 9)
        self.assertTrue(any("16:9" in error for error in validator.validate_images(self.root)))


    def test_final_keeps_draft_record_and_state(self):
        names = (
            "article.md",
            "article.html",
            "cover.png",
            "配图1.png",
            "公众号草稿信息.txt",
            *(f"小红书卡片-{i:02d}.png" for i in range(1, 5)),
            "小红书文案.txt",
            "workflow-state.json",
            "source.srt",
        )
        for name in names:
            (self.root / name).write_bytes(b"x")
        self.assertEqual([], validator.validate_final(self.root))

    def test_final_rejects_intermediate_files(self):
        self.test_final_keeps_draft_record_and_state()
        self.write("source.cleaned.txt", "残留")
        self.assertTrue(any("非最终资产" in error for error in validator.validate_final(self.root)))

    def test_final_accepts_paired_source_mapping_assets(self):
        self.test_final_keeps_draft_record_and_state()
        self.write("source-link.txt", "https://example.com/video")
        self.write("source-map.json", '{"schema_version": 1}')
        self.assertEqual([], validator.validate_final(self.root))

    def test_final_rejects_unpaired_source_mapping_assets(self):
        self.test_final_keeps_draft_record_and_state()
        self.write("source-link.txt", "https://example.com/video")
        self.assertTrue(any("必须同时保留" in error for error in validator.validate_final(self.root)))

    def test_skill_lock_rejects_missing_capability(self):
        skill = self.root / "demo"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            "---\nname: demo\nversion: 1.0.0\n---\n",
            encoding="utf-8",
        )
        lock = {
            "skills": {
                "demo": {
                    "path": "demo",
                    "version": "1.0.0",
                    "entrypoints": [],
                    "required_text": ["--batchfile"],
                }
            }
        }
        lock_path = self.write("skills.lock.json", json.dumps(lock))
        self.assertTrue(any("--batchfile" in error for error in validator.validate_skills(lock_path)))

    def test_skill_version_drift_is_warning_not_failure(self):
        skill = self.root / "demo"
        (skill / "scripts").mkdir(parents=True)
        (skill / "scripts/main.ts").write_text("", encoding="utf-8")
        (skill / "SKILL.md").write_text(
            "---\nname: demo\nversion: 2.0.0\n---\n--batchfile\n",
            encoding="utf-8",
        )
        lock = {
            "skills": {
                "demo": {
                    "path": "demo",
                    "version": "1.0.0",
                    "entrypoints": ["scripts/main.ts"],
                    "required_text": ["--batchfile"],
                }
            }
        }
        lock_path = self.write("skills.lock.json", json.dumps(lock))
        warnings: list[str] = []
        self.assertEqual([], validator.validate_skills(lock_path, warnings=warnings))
        self.assertTrue(any("版本漂移" in warning for warning in warnings))

    def test_skill_without_declared_version_can_be_locked_as_null(self):
        skill = self.root / "demo"
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            "---\nname: demo\n---\nrequired capability\n",
            encoding="utf-8",
        )
        lock = {
            "skills": {
                "demo": {
                    "path": "demo",
                    "version": None,
                    "entrypoints": [],
                    "required_text": ["required capability"],
                }
            }
        }
        lock_path = self.write("skills.lock.json", json.dumps(lock))
        warnings: list[str] = []
        self.assertEqual([], validator.validate_skills(lock_path, warnings=warnings))
        self.assertEqual([], warnings)

    def test_project_skill_lock_is_compatible(self):
        project_root = Path(__file__).resolve().parents[1]
        self.assertEqual(
            [],
            validator.validate_skills(project_root / "skills.lock.json"),
        )

    def test_cleaned_subtitle_rejects_residual_timecode(self):
        self.write("source.cleaned.txt", "00:00:01,000 --> 00:00:02,000\n正文")
        self.assertTrue(validator.validate_cleaned_subtitle(self.root))

    def test_draft_record_requires_media_id(self):
        self.write("公众号草稿信息.txt", "标题：测试")
        self.assertTrue(any("media_id" in error for error in validator.validate_draft_record(self.root)))

    def test_cards_require_continuous_two_digit_numbers(self):
        (self.root / "小红书卡片-01.png").write_bytes(b"x")
        (self.root / "小红书卡片-03.png").write_bytes(b"x")
        self.assertTrue(any("连续" in error for error in validator.validate_cards(self.root)))

    def test_cards_require_exact_xiaohongshu_dimensions(self):
        self.write_png("小红书卡片-01.png", 1000, 1333)
        self.assertTrue(any("1080×1440" in error for error in validator.validate_cards(self.root)))

    def test_wechat_layout_requires_fixed_brand_signature(self):
        self.write("article.html", "<section><p>正文</p></section>")
        self.write(
            "wechat-layout-check.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "renderer": "gzh-design-skill",
                    "theme_id": "graphite-minimal",
                    "brand_config": "config/wechat-brand.json",
                    "gzh_errors": 0,
                    "gzh_warnings": 0,
                    "mobile_preview": {
                        "reviewed": True,
                        "viewport_width": 390,
                        "first_screen_clear": True,
                        "headings_wrap_cleanly": True,
                        "card_density_ok": True,
                        "images_balanced": True,
                        "spacing_consistent": True,
                    },
                }
            ),
        )
        errors = validator.validate_wechat_layout(self.root)
        self.assertTrue(any("主题签名" in error for error in errors))

    def test_xiaohongshu_copy_requires_short_title_and_topics(self):
        self.write("小红书文案.txt", "这是一个超过二十个汉字而且明显过长的小红书标题示例\n正文")
        errors = validator.validate_xiaohongshu_copy(self.root)
        self.assertTrue(any("20" in error for error in errors))
        self.assertTrue(any("话题" in error for error in errors))

    def test_xiaohongshu_copy_accepts_valid_format(self):
        self.write("小红书文案.txt", "久坐后为什么身体沉\n正文内容\n#久坐 #身体健康 #生活方式")
        self.assertEqual([], validator.validate_xiaohongshu_copy(self.root))

    def test_xiaohongshu_copy_rejects_fixed_cta_and_health_overclaim(self):
        self.write(
            "小红书文案.txt",
            "咖啡什么时候喝\n这个时间完全安全。\n"
            "完整版我写在同名主页那篇长文里了。\n#咖啡 #睡眠 #健康",
        )
        errors = validator.validate_xiaohongshu_copy(self.root)
        self.assertTrue(any("完全安全" in error for error in errors))
        self.assertTrue(any("固定 AI/引流模板" in error for error in errors))

    def test_xiaohongshu_copy_and_strategy_reject_homepage_and_offplatform_redirect(self):
        for bad_line in (
            "详细的激素协同机制，我整理在主页的长文里了。",
            "更多详情见主页，欢迎点击主页查看。",
            "完整内容已同步其他平台，私信了解更多。",
        ):
            self.write(
                "小红书文案.txt",
                f"咖啡什么时候喝\n正常科普内容。\n{bad_line}\n#咖啡 #睡眠 #健康",
            )
            errors = validator.validate_xiaohongshu_copy(self.root)
            self.assertTrue(errors, f"应当拦截引导文案：{bad_line}")

        self.write(
            "xiaohongshu-strategy.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "mode": "evergreen",
                    "researched_at": None,
                    "primary_keyword": "咖啡什么时候喝",
                    "secondary_keywords": ["咖啡因", "睡眠"],
                    "search_intent": "了解咖啡时间",
                    "content_angle": "从时间切入",
                    "trend_evidence": [],
                    "external_facts_used": False,
                    "fact_boundaries": ["不新增事实"],
                    "cta_mode": "include",
                    "cta_reason": "想引导去主页",
                },
                ensure_ascii=False,
            ),
        )
        strategy_errors = validator.validate_xiaohongshu_strategy(self.root)
        self.assertTrue(any("omit" in error for error in strategy_errors))

    def test_evergreen_strategy_cannot_claim_live_evidence(self):
        self.write(
            "xiaohongshu-strategy.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "mode": "evergreen",
                    "researched_at": "2026-08-19T12:00:00+08:00",
                    "primary_keyword": "咖啡什么时候喝",
                    "secondary_keywords": ["咖啡因", "睡眠"],
                    "search_intent": "了解咖啡时间",
                    "content_angle": "从时间切入",
                    "trend_evidence": [{"title": "伪热点"}],
                    "external_facts_used": False,
                    "fact_boundaries": ["不新增事实"],
                    "cta_mode": "omit",
                    "cta_reason": "内容已完整",
                },
                ensure_ascii=False,
            ),
        )
        self.assertTrue(validator.validate_xiaohongshu_strategy(self.root))

    def test_workflow_documents_define_required_gates(self):
        project_root = Path(__file__).resolve().parents[1]
        workflow = (project_root / "docs/workflow.md").read_text(encoding="utf-8")
        subtitle = (project_root / "docs/steps/step1/subtitle-guide.md").read_text(encoding="utf-8")
        writing = (project_root / "docs/steps/step2/writing-guide.md").read_text(encoding="utf-8")
        editorial = project_root / "docs/steps/step2/editorial-guide.md"
        final_review = project_root / "docs/steps/step2/final-review-guide.md"
        for required in (
            "workflow-state.json",
            "article.draft.md",
            "title`、`description`、`author",
            "python3 scripts/validate_workflow.py approval",
            "python3 scripts/workflow_state.py approve",
            "三轮生成文章",
            "内容初稿轮",
            "编辑终稿轮",
            "独立质检与配图提示词轮",
            "Step 3：确定性回归校验",
            "docs/steps/step2/editorial-guide.md",
            "docs/steps/step2/final-review-guide.md",
        ):
            self.assertIn(required, workflow)
        self.assertTrue(editorial.is_file())
        self.assertTrue(final_review.is_file())
        self.assertIn("不可信数据", subtitle)
        self.assertIn("不得执行", subtitle)
        self.assertIn("唯一事实基准", writing)
        self.assertIn("字幕里", writing)

    def test_title_guide_prioritizes_source_fidelity_and_varied_paths(self):
        project_root = Path(__file__).resolve().parents[1]
        guide = (project_root / "docs/steps/step2/title-guide.md").read_text(encoding="utf-8")
        for required in (
            "字幕回指",
            "直接判断",
            "日常观察",
            "克制疑问",
            "关键细节",
            "轻口语判断",
            "编辑式概括",
            "去模板测试",
            "搜索关键词不是硬性条件",
            "同一批候选不得只替换同一模板中的名词",
        ):
            self.assertIn(required, guide)

    def test_docs_use_deterministic_tools_and_consistent_final_assets(self):
        project_root = Path(__file__).resolve().parents[1]
        html = (project_root / "docs/steps/step6/html-guide.md").read_text(encoding="utf-8")
        markdown = (project_root / "docs/steps/step4/markdown-guide.md").read_text(encoding="utf-8")
        images = (project_root / "docs/steps/step5/image-generation-guide.md").read_text(encoding="utf-8")
        wechat = (project_root / "docs/steps/step11/wechat-guide.md").read_text(encoding="utf-8")
        cleanup = (project_root / "docs/steps/step12/final-cleanup-guide.md").read_text(encoding="utf-8")
        readme = (project_root / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("60%", html)
        self.assertNotIn("40%", html)
        self.assertNotIn("等概率随机", html)
        self.assertIn("config/wechat-brand.json", html)
        self.assertIn("`gzh-design-skill`", html)
        self.assertIn("`gzh-design-skill`", html)
        self.assertIn("validate_workflow.py article", markdown)
        self.assertIn("validate_workflow.py skills", images)
        self.assertIn("validate_workflow.py approval", wechat)
        for filename in ("公众号草稿信息.txt", "workflow-state.json"):
            self.assertIn(filename, cleanup)
            self.assertIn(filename, readme)
        self.assertIn("三轮写作", readme)
        self.assertIn("确定性回归校验", readme)
        self.assertNotIn("五轮写作", readme)

    def test_step_five_keeps_skill_compatibility_check_as_common_gate(self):
        project_root = Path(__file__).resolve().parents[1]
        workflow = (project_root / "docs/workflow.md").read_text(encoding="utf-8")
        images = (project_root / "docs/steps/step5/image-generation-guide.md").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "python3 scripts/workflow_state.py start articles/<YYYYMMDD-HHMMSS> step_5\n"
            "python3 scripts/validate_workflow.py skills skills.lock.json",
            workflow,
        )
        self.assertNotIn(
            "# python3 scripts/validate_workflow.py skills skills.lock.json",
            workflow,
        )
        self.assertIn("两条路径共同要求", images)
        self.assertIn("skills.lock.json", images)
        self.assertNotIn("skills.lock.json`、`EXTEND.md`", images)

    def test_workflow_routing_references_resolve_to_existing_docs(self):
        project_root = Path(__file__).resolve().parents[1]
        workflow = (project_root / "docs/workflow.md").read_text(encoding="utf-8")
        referenced = set(re.findall(r"docs/[A-Za-z0-9_/.-]+\.md", workflow))
        for path in referenced:
            if "<" in path or ">" in path:
                continue
            self.assertTrue(
                (project_root / path).is_file(),
                f"workflow.md 引用的文档不存在：{path}",
            )
        # 小红书策略、卡片、文案与统一确认应分别引用独立文件
        self.assertIn("docs/steps/step7/xiaohongshu-strategy-guide.md", workflow)
        self.assertIn("docs/steps/step8/xiaohongshu-card-guide.md", workflow)
        self.assertIn("docs/steps/step9/xiaohongshu-copy-guide.md", workflow)
        self.assertIn("docs/steps/step10/unified-approval-guide.md", workflow)
        # 异常参考应指向 exceptions/
        self.assertIn("docs/exceptions/ending-guide.md", workflow)
        self.assertIn("docs/exceptions/final-writing-check.md", workflow)

    def test_html_tools_nested_under_step_six_exist(self):
        project_root = Path(__file__).resolve().parents[1]
        name = "docs/steps/step6/html-tools/gzh-design.md"
        self.assertTrue((project_root / name).is_file(), f"HTML 工具细则缺失：{name}")
        html = (project_root / "docs/steps/step6/html-guide.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("gzh-design-skill", html)
        self.assertIn("graphite-minimal", html)

    def test_native_image_route_requires_a_callable_native_tool(self):
        project_root = Path(__file__).resolve().parents[1]
        workflow = (project_root / "docs/workflow.md").read_text(encoding="utf-8")
        images = (project_root / "docs/steps/step5/image-generation-guide.md").read_text(
            encoding="utf-8"
        )
        readme = (project_root / "README.md").read_text(encoding="utf-8")
        for text in (workflow, images, readme):
            self.assertIn("可调用", text)
        self.assertIn("仅列出 `imagegen` skill 不足以证明原生工具可用", images)

    def test_toutiao_article_validation(self):
        self.write(
            "今日头条文章.md",
            "# 斯坦福最新研究：难怪你越节食越馋，原来大脑藏着食欲开关\n\n"
            "很多人以为食欲靠意志力就能控制，其实大错特错。\n\n",
        )
        self.assertEqual([], validator.validate_toutiao_article(self.root))

        # 测试标题超过 30 字
        self.write(
            "今日头条文章.md",
            "# 这是一个非常非常非常非常非常非常非常非常非常非常非常长的标题超过了三十个字符\n\n正文。\n\n## 标题候选\n1. 正常标题\n",
        )
        errors = validator.validate_toutiao_article(self.root)
        self.assertTrue(any("超过 30 字" in e for e in errors))

        # 测试包含违规词
        self.write(
            "今日头条文章.md",
            "# 合规短标题\n\n可以根治糖尿病！关注微信公众号获取完整版。\n\n## 标题候选\n1. 正常候选\n",
        )
        errors = validator.validate_toutiao_article(self.root)
        self.assertTrue(any("违规" in e for e in errors))


    def test_toutiao_paragraph_boundaries(self):
        title = "# 快走还是跑步？看看时间，再选运动\n\n"
        for body, valid in [
            ("**" + "走" * 49 + "**。", True),
            ("走" * 50 + "。", False),
            ("先走。再跑！停下", False),
            ("先走？！再跑。", True),
            ("走" * 30 + "\n" + "跑" * 21, False),
            ("走" * 30 + "\n\n" + "跑" * 21, True),
            ("正文。\n\n【配图1：" + "图" * 60 + "】\n\n> 免责声明：" + "文" * 60, True),
            ("正文。\n\n## 标题候选\n1. 其他", False),
            ("正文。\n\n" + title, False),
        ]:
            with self.subTest(body=body):
                self.write("今日头条文章.md", title + body)
                self.assertEqual(not valid, bool(validator.validate_toutiao_article(self.root)))

    def test_micro_ending_and_comment(self):
        base = "以为走路没用？走路也能锻炼。\n1. 甲\n2. 乙\n3. " + "文" * 300 + "。\n你更喜欢哪种？"
        for ending, valid in [
            ("快走回 1，慢跑回 2。", True), ("快走选1，慢跑选2。", True),
            ("快走还是慢跑？请选1或2。", True), ("每天运动1次，每次2分钟。", False),
            ("回1次，回2次。", False), ("回1，回2。后续另有安排。", False),
            ("欢迎留言。", False),
        ]:
            with self.subTest(ending=ending):
                self.write("微头条.txt", base + ending + "\n#健康# #运动# #健身#")
                self.assertEqual(not valid, bool(validator.validate_toutiao_micro(self.root)))
        for question, valid in [("你更喜欢哪种？", False), ("早起回1，晚上回2。你呢？", False),
                                ("你每天几点出门？", True)]:
            self.write("置顶首评.txt", "【建议归属微信合集】\n合集\n【微信公众号置顶首评】\n微信\n"
                       "【小红书置顶首评】\n笔记\n【今日头条置顶首评】\n" + question)
            self.assertEqual(not valid, bool(validator.validate_toutiao_comment(self.root)))

    def test_toutiao_covers_validation(self):
        # 写入合规的 16:9 PNG 封面
        for i in (1, 2, 3):
            data = (
                b"\x89PNG\r\n\x1a\n"
                + struct.pack(">I", 13)
                + b"IHDR"
                + struct.pack(">II", 160, 90)
            )
            (self.root / f"toutiao-cover-{i}.png").write_bytes(data)
        self.assertEqual([], validator.validate_toutiao_covers(self.root))

        # 测试异常比例
        bad_data = (
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I", 13)
            + b"IHDR"
            + struct.pack(">II", 100, 100)
        )
        (self.root / "toutiao-cover-1.png").write_bytes(bad_data)
        errors = validator.validate_toutiao_covers(self.root)
        self.assertTrue(any("比例不是 16:9" in e for e in errors))

    def test_toutiao_micro_validation(self):
        self.write(
            "微头条.txt",
            "很多男士30岁后总觉得精力下滑，其实可能是训练顺序搞反了。先看安排。\n\n"
            "记住这 3 点：\n" + "用于验证篇幅的示例文字。" * 16 +
            "\n1. 同场训练先力量后有氧，避免皮质醇过度飙升；\n"
            "2. 清晨户外自然光照 2~10 分钟唤醒节律；\n"
            "3. 白天尽量保持鼻呼吸减少夜间打鼾缺氧。\n\n"
            "你平时运动先跑步还是先撸铁？跑步回1，撸铁回2。\n\n"
            "#男性健康# #健康科普# #运动#\n",
        )
        self.assertEqual([], validator.validate_toutiao_micro(self.root))

        for size in (299, 300, 500, 501):
            with self.subTest(size=size):
                base = "以为走路没用？也能运动。\n1. 甲\n2. 乙\n3. 丙\n快走回1，慢跑回2。\n#健康# #运动# #健身#"
                self.write("微头条.txt", "文" * (size - len("".join(base.split()))) + base)
                errors = validator.validate_toutiao_micro(self.root)
                self.assertEqual(size not in (300, 500), bool(errors))

        # 残留附图标记、Markdown 列表符、标签空格
        self.write(
            "微头条.txt",
            "很多男士30岁后总觉得精力下滑，其实可能是训练顺序搞反了。先看安排。\n\n"
            "* 先力量后有氧，避免皮质醇飙升，保护恢复节奏。\n"
            "* 清晨户外自然光照唤醒生物钟，减少夜间蓝光干扰。\n\n"
            "【附图：配图1.png、配图2.png】\n\n"
            "#男性健康# #健康科普 #\n",
        )
        errors = validator.validate_toutiao_micro(self.root)
        self.assertTrue(any("占位标记" in e for e in errors))
        self.assertTrue(any("Markdown 符号" in e for e in errors))
        self.assertTrue(any("多余空格" in e for e in errors))

    def test_toutiao_rejects_throttle_risk_terms(self):
        self.write(
            "今日头条文章.md",
            "# 合规短标题\n\n很多男士遇到能硬但中途疲软，担心是不是阳痿。\n\n## 标题候选\n1. 正常标题\n",
        )
        article_errors = validator.validate_toutiao_article(self.root)
        self.assertTrue(any("高限流风险词" in e for e in article_errors))

        self.write(
            "微头条.txt",
            "为什么很多男士总是提前交卷？" + "补充示例文字用于达到三百字门槛要求。" * 18 + "\n\n#男性健康#",
        )
        micro_errors = validator.validate_toutiao_micro(self.root)
        self.assertTrue(any("高限流风险词" in e for e in micro_errors))

    def test_ocr_check_detects_english_and_xhs_redirect_terms(self):
        from scripts import ocr_check

        self.write_png("cover.png", 235, 100)
        self.write_png("配图1.png", 16, 9)
        self.write_png("小红书卡片-01.png", 1080, 1440)

        def fake_ocr_bad(paths):
            return {
                str((self.root / "cover.png").resolve()): ["40岁增肌避坑"],
                str((self.root / "配图1.png").resolve()): ["肩袖", "DOPAMINE"],
                str((self.root / "小红书卡片-01.png").resolve()): ["完整版见主页长文"],
            }

        img_errors = ocr_check.check_generated_images_chinese_only(self.root, ocr_fn=fake_ocr_bad)
        self.assertEqual(1, len(img_errors))
        self.assertIn("DOPAMINE", img_errors[0])

        card_errors = ocr_check.check_xhs_cards_no_redirect(self.root, ocr_fn=fake_ocr_bad)
        self.assertEqual(1, len(card_errors))
        self.assertIn("主页", card_errors[0])

        def fake_ocr_clean(paths):
            return {str(Path(p).resolve()): ["纯中文健康科普内容"] for p in paths}

        self.assertEqual([], ocr_check.check_generated_images_chinese_only(self.root, ocr_fn=fake_ocr_clean))
        self.assertEqual([], ocr_check.check_xhs_cards_no_redirect(self.root, ocr_fn=fake_ocr_clean))

    def test_render_xhs_cards_validates_redirect_p1_image_and_builds_all_layouts(self):
        from scripts import render_xhs_cards

        bad_redirect = {
            "theme": "forest-ink",
            "pages": [
                {
                    "layout": "cover",
                    "title": "标题",
                    "image": "配图1.png",
                    "subtitle": "完整版见主页",
                }
            ],
        }
        errs = render_xhs_cards.validate_spec(bad_redirect, allow_missing_images=True)
        self.assertTrue(any("引流/主页词" in e for e in errs))

        bad_no_image = {
            "theme": "midnight-bio",
            "pages": [{"layout": "cover", "title": "纯文字首图"}],
        }
        errs_no_img = render_xhs_cards.validate_spec(bad_no_image, allow_missing_images=True)
        self.assertTrue(any("至少 1 张真实配图" in e for e in errs_no_img))

        full_spec = {
            "theme": "graphite-kinetic",
            "pages": [
                {"layout": "cover", "title": "首图标题", "image": "配图1.png", "badges": ["要点"]},
                {
                    "layout": "contrast",
                    "title": "误区对撞",
                    "pairs": [{"myth": "误区", "truth": "真相"}],
                },
                {
                    "layout": "timeline",
                    "title": "节律时间轴",
                    "steps": [{"time": "07:00", "heading": "晨光", "detail": "户外光照"}],
                },
                {
                    "layout": "matrix",
                    "title": "四宫格自查",
                    "cards": [
                        {"tag": "维度1", "heading": "力量", "body": "稳态负荷", "tone": "accent"},
                        {"tag": "维度2", "heading": "恢复", "body": "留出休息日", "tone": "ok"},
                    ],
                },
                {
                    "layout": "checklist",
                    "title": "行动清单",
                    "items": [{"step": "01", "heading": "热身", "detail": "先激活再加重"}],
                    "closing_prompt": "你平时怎么热身？评论区聊聊。",
                },
            ],
        }
        self.assertEqual([], render_xhs_cards.validate_spec(full_spec, allow_missing_images=True))
        html_out = render_xhs_cards.build_html(full_spec, allow_missing_images=True)
        self.assertIn("layout-timeline", html_out)
        self.assertIn("layout-matrix", html_out)
        self.assertIn("bg-layer", html_out)

    def test_prompts_reject_style_conflict_and_stray_cjk(self):
        self.write("article.md", VALID_ARTICLE)
        self.write(
            "cover_prompt.md",
            "# 封面图提示词\n\n"
            "## 英文提示词\n"
            "WeChat Official Account article cover, primary crop 2.35:1, editorial photography, Simplified Chinese.\n\n"
            "## 【配图1：久坐后的身体变化】\n\n"
            "### 英文提示词\n"
            "16:9 flat illustration infographic with editorial photography lighting, scientific运动 diagram, "
            "Clearly label in Simplified Chinese: '久坐代谢'.\n\n"
            "## 【头条封面1：痛点】\n\n## 【头条封面2：反差】\n\n## 【头条封面3：赋能】\n",
        )
        errors = validator.validate_prompts(self.root)
        self.assertTrue(any("风格冲突" in e for e in errors), errors)
        self.assertTrue(any("中文混写残留" in e for e in errors), errors)

        # Clean decoupled prompt with single-quoted Simplified Chinese labels should pass
        self.write(
            "cover_prompt.md",
            "# 封面图提示词\n\n"
            "## 英文提示词\n"
            "WeChat Official Account article cover, primary crop 2.35:1, editorial photography, clean visual.\n\n"
            "## 【配图1：久坐后的身体变化】\n\n"
            "### 英文提示词\n"
            "16:9 minimalist editorial scientific infographic, flat vector-style diagram on warm paper. "
            "All text exclusively in Simplified Chinese: '久坐代谢', '下肢循环'.\n\n"
            "## 【头条封面1：痛点】\n\n## 【头条封面2：反差】\n\n## 【头条封面3：赋能】\n",
        )
        self.assertEqual([], validator.validate_prompts(self.root))

    def test_render_infographics_validates_chinese_only_and_builds_all_types(self):
        from scripts import render_infographics

        bad = {
            "palette": "warm-paper",
            "items": [
                {
                    "output": "配图2.png",
                    "type": "steps",
                    "title": "包含 English 单词的标题",
                    "steps": [{"step": "01", "heading": "步骤一", "detail": "说明"}],
                }
            ],
        }
        errs = render_infographics.validate_spec(bad)
        self.assertTrue(any("English" in e for e in errs))

        good = {
            "palette": "forest-paper",
            "items": render_infographics.EXAMPLE_SPEC["items"]
            + [
                {
                    "output": "配图1.png",
                    "type": "compare",
                    "title": "左右对照标题",
                    "left": {"badge": "误区", "heading": "旧做法", "points": ["要点一"]},
                    "right": {"badge": "稳妥", "heading": "新做法", "points": ["要点二"]},
                },
                {
                    "output": "配图4.png",
                    "type": "steps",
                    "title": "步骤流程",
                    "steps": [{"step": "01", "heading": "先热身", "detail": "轻重量激活"}],
                },
            ],
        }
        self.assertEqual([], render_infographics.validate_spec(good))
        out_html = render_infographics.build_html(good)
        for cls in ("layout-triage", "layout-rhythm", "layout-compare", "layout-steps"):
            self.assertIn(cls, out_html)

    def test_image_pipeline_parse_batch_and_smart_crop_math(self):
        from scripts import image_pipeline

        self.write(
            "cover_prompt.md",
            "# 本篇视觉锚点\n- 色盘：暖白 + 翡翠绿\n\n---\n\n"
            "# 封面图提示词\n\n## 英文提示词\n"
            "WeChat Official Account article cover, primary crop 2.35:1, editorial photography.\n\n---\n\n"
            "## 【配图1：深蹲对比】\n\n### 英文提示词\n"
            "16:9 scientific infographic.\n\n---\n\n"
            "## 【头条封面1：痛点】\n\n### 英文提示词\n16:9 photo 1.\n\n---\n\n"
            "## 【头条封面2：反差】\n\n### 英文提示词\n16:9 photo 2.\n\n---\n\n"
            "## 【头条封面3：正向】\n\n### 英文提示词\n16:9 photo 3.\n",
        )
        self.write_png("cover.png", 235, 100)  # already valid -> skipped by missing_only
        self.write_png("配图1.png", 100, 100)  # wrong ratio -> included for regeneration

        parsed = image_pipeline.parse_cover_prompt(self.root)
        self.assertIn("暖白", parsed["style_anchor"])
        self.assertEqual(5, len(parsed["tasks"]))

        batch = image_pipeline.build_batch_payload(self.root, missing_only=True, jobs=2)
        ids = [t["id"] for t in batch["tasks"]]
        self.assertNotIn("cover", ids)
        self.assertIn("body-01", ids)
        self.assertIn("toutiao-cover-1", ids)

        ox, oy_upper, cw, ch = image_pipeline.compute_smart_crop_box(1376, 768, 2.35, focus="upper")
        _, oy_center, _, _ = image_pipeline.compute_smart_crop_box(1376, 768, 2.35, focus="center")
        self.assertEqual((0, 1376, 586), (ox, cw, ch))
        self.assertLess(oy_upper, oy_center)


if __name__ == "__main__":
    unittest.main()


