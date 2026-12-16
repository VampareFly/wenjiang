import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import compose_cover_visuals as ccv
import render_infographics as ri
import render_xhs_cards as rxc


class TestVisualEnginesV2V3(unittest.TestCase):
    def _dummy_png(self, directory: Path, name: str = "dummy.png") -> Path:
        p = directory / name
        # Minimal valid 1x1 transparent PNG
        p.write_bytes(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\x0bIDATx\x9cc\x00"
            b"\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        return p

    def test_compose_cover_v2_modes_build_and_enforce_chinese(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._dummy_png(d, "a.png")
            self._dummy_png(d, "b.png")
            spec = {
                "items": [
                    {
                        "output": "cover.png",
                        "preset": "wechat",
                        "mode": "magazine-left",
                        "image": "a.png",
                        "eyebrow": "30天盲测实录",
                        "headline": "天天练手臂\n会练废吗？",
                        "metric_num": "+4.7%",
                        "metric_txt": "超声实测肌肉增厚",
                    },
                    {
                        "output": "toutiao-cover-1.png",
                        "preset": "toutiao",
                        "mode": "toutiao-hook",
                        "image": "a.png",
                        "corner_badge": "30天实测",
                        "headline": "天天练手臂",
                        "headline_hl": "会练废吗？",
                    },
                    {
                        "output": "toutiao-cover-2.png",
                        "preset": "toutiao",
                        "mode": "split-compare",
                        "left_image": "a.png",
                        "right_image": "b.png",
                        "left_badge": "易伤肘",
                        "left_label": "晃动借力硬怼",
                        "right_badge": "真增长",
                        "right_label": "三点贴墙严控",
                    },
                    {
                        "output": "toutiao-cover-3.png",
                        "preset": "toutiao",
                        "mode": "toutiao-stat",
                        "image": "b.png",
                        "stat_big": "+1.9厘米",
                        "stat_lbl": "停练两周未缩水",
                        "headline": "吃够练稳",
                        "headline_hl": "别超30天",
                    },
                ]
            }
            self.assertEqual(ccv.validate_spec(spec), [])
            html_doc, meta = ccv.build_html(spec, [d])
            self.assertEqual(len(meta), 4)
            self.assertIn("mag-copy-box", html_doc)
            self.assertIn("tth-corner", html_doc)
            self.assertIn("tts-stat-card", html_doc)

            # English in new V2 fields must be rejected
            bad_spec = {
                "items": [
                    {
                        "output": "cover.png",
                        "preset": "wechat",
                        "mode": "magazine-left",
                        "image": "a.png",
                        "eyebrow": "FITNESS TEST",
                        "headline": "天天练手臂",
                    }
                ]
            }
            errs = ccv.validate_spec(bad_spec)
            self.assertTrue(errs)
            self.assertIn("英文字符", errs[0])

    def test_render_infographics_v2_v3_types_and_step_badge_fix(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._dummy_png(d, "wrong.png")
            self._dummy_png(d, "strict.png")
            self._dummy_png(d, "pelvic.png")
            self._dummy_png(d, "macro.png")

            spec = {
                "palette": "warm-paper",
                "items": [
                    {
                        "output": "配图1.png",
                        "type": "data-bars",
                        "kicker": "实验室盲测数据",
                        "title": "连练30天手臂：不是临时充血",
                        "source_tag": "外部技师盲评",
                        "hero_kpi": {"label": "放松臂围净增", "value": "+1.9", "unit": "厘米", "desc": "发力臂围同步增加"},
                        "mini_kpis": [
                            {"value": "11.3%", "label": "体脂微降", "color": "#0f766e"},
                            {"value": "0回落", "label": "维持两周稳住", "color": "#0f766e"},
                        ],
                        "chart_title": "各部位增幅对比",
                        "bars": [
                            {"label": "肱三头肌长头", "value": "+8.3%", "fill_pct": 94, "color": "#ea580c"},
                            {"label": "手臂平均厚度", "value": "+4.7%", "fill_pct": 55, "color": "#0f766e"},
                        ],
                        "timeline": [
                            {"badge": "阶段一", "heading": "空腹测6次", "detail": "定基线"},
                            {"badge": "阶段二", "heading": "30天高频", "detail": "每周复测"},
                            {"badge": "阶段三", "heading": "维持2周", "detail": "未缩水"},
                        ],
                    },
                    {
                        "output": "配图2.png",
                        "type": "photo-compare",
                        "title": "连练30天没练废，靠的不是硬扛",
                        "left_image": "wrong.png",
                        "right_image": "strict.png",
                        "left_badge": "常见误区",
                        "left_heading": "仰身借力甩重量",
                        "left_detail": "下背反弓极易伤肘",
                        "right_badge": "标尺动作",
                        "right_heading": "三点贴墙严格弯举",
                        "right_detail": "杜绝晃动借力",
                        "rules": [
                            {"label": "防伤线01", "text": "首周每天各2组"},
                            {"label": "防伤线02", "text": "大肌群降量让路"},
                        ],
                    },
                    {
                        "output": "配图3.png",
                        "type": "callout-diagram",
                        "image": "pelvic.png",
                        "title": "膀胱牵张信号与",
                        "title_hl": "盆底肌协同关闸",
                        "tag": "控尿原理",
                        "guide_x": 578,
                        "callouts": [
                            {
                                "x": 725,
                                "y": 385,
                                "polyline": "542,330 645,330 718,380",
                                "box_left": 72,
                                "box_top": 210,
                                "kicker": "感应开关",
                                "heading": "牵张感受器",
                                "detail": "监测尿量变化",
                                "color": "#2563eb",
                            }
                        ],
                        "bottom_main": "突发尿急别屏气狂奔",
                    },
                    {
                        "output": "配图4.png",
                        "type": "macro-split",
                        "image": "macro.png",
                        "kicker": "剂量分层实拍",
                        "title": "每天5克喂饱肌肉，进阶门槛不同",
                        "left": {"badge": "一勺 · 5克", "heading": "骨骼肌饱和", "detail": "连吃3周"},
                        "right": {"badge": "两勺 · 10克", "heading": "骨骼与大脑门槛", "detail": "按需渐进"},
                    },
                    {
                        "output": "配图5.png",
                        "type": "steps",
                        "title": "突发尿急四步刹车",
                        "steps": [
                            {"step": "第一步", "heading": "先坐下", "detail": "减轻重力压迫"},
                            {"step": "第二步", "heading": "缓呼吸", "detail": "不要屏气"},
                        ],
                    },
                ],
            }
            self.assertEqual(ri.validate_spec(spec), [])
            html_doc = ri.build_html(spec, search_dirs=[d])
            self.assertIn("layout-data-bars", html_doc)
            self.assertIn("layout-photo-compare", html_doc)
            self.assertIn("layout-callout-diagram", html_doc)
            self.assertIn("layout-macro-split", html_doc)
            # Confirm step-badge nowrap overflow fix is present
            self.assertIn("white-space: nowrap;", html_doc)

    def test_render_xhs_cards_v2_layouts_and_guards(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._dummy_png(d, "cover.png")
            self._dummy_png(d, "wrong.png")
            self._dummy_png(d, "strict.png")
            spec = {
                "theme": "graphite-kinetic",
                "brand": "食外 · 循证健康笔记",
                "pages": [
                    {
                        "layout": "cover-sticker",
                        "title": "连练30天手臂",
                        "highlight": "没练废还粗了？",
                        "subtitle": "盲测围度真相 + 防伤四条底线",
                        "sticker_top": "超声盲测增厚",
                        "sticker_big": "+4.7%",
                        "image": "cover.png",
                    },
                    {
                        "layout": "data-dashboard",
                        "kicker": "盲测实测数据",
                        "title": "不只是充血，停练两周未缩水",
                        "kpis": [
                            {"label": "放松臂围", "value": "+1.9", "unit": "厘米", "note": "发力增1.6厘米"},
                            {"label": "三头长头", "value": "+8.3%", "note": "超声随机盲评", "color": "#4ade80"},
                        ],
                        "bars": [
                            {"label": "肱三头肌长头", "value": "+8.3%", "fill_pct": 94, "color": "#f97316"},
                            {"label": "手臂平均厚度", "value": "+4.7%", "fill_pct": 55, "color": "#22c55e"},
                        ],
                        "proof_title": "✓ 排除纯充血假象",
                        "proof_body": "停练两周复测4次围度稳住。",
                    },
                    {
                        "layout": "photo-params",
                        "kicker": "防伤核心拆解",
                        "title": "靠的是这四条线",
                        "left_image": "wrong.png",
                        "right_image": "strict.png",
                        "left_badge": "伤肘做法",
                        "left_heading": "晃动借力拼力竭",
                        "left_detail": "肘肌腱易磨损",
                        "right_badge": "实验做法",
                        "right_heading": "三点贴墙严控",
                        "right_detail": "杜绝躯干借力",
                        "params": [
                            {"label": "第1周适应期", "value": "每天各2组\n留2~3次余力"},
                            {"label": "上限红线", "value": "最多3~4周\n不长期常驻"},
                        ],
                        "warning": "⚠️ 关节刺痛立刻减量。",
                    },
                ],
            }
            self.assertEqual(rxc.validate_spec(spec, search_dirs=[d]), [])
            html_doc = rxc.build_html(spec, search_dirs=[d])
            self.assertIn("layout-cover-sticker", html_doc)
            self.assertIn("dd-hero-pair", html_doc)
            self.assertIn("pp-photos", html_doc)
            # Verify bottom badge positioning avoids faces
            self.assertIn("bottom: 14px;", html_doc)

            # Redirect term in V2 page must still be rejected
            spec["pages"][1]["proof_body"] = "完整版请移步主页查看。"
            errs = rxc.validate_spec(spec, search_dirs=[d])
            self.assertTrue(errs)
            self.assertIn("红线引流", errs[0])

    def test_v4_light_illustration_seamless_contain_modes(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._dummy_png(d, "art.png")
            self._dummy_png(d, "wrong.png")
            self._dummy_png(d, "right.png")

            # Covers light contain anti-clipping
            cover_spec = {
                "items": [
                    {
                        "output": "cover.png",
                        "preset": "wechat",
                        "mode": "magazine-left",
                        "surface": "light",
                        "bg_color": "#f4f3ee",
                        "image": "art.png",
                        "eyebrow": "肩部自测",
                        "headline": "抬手肩膀痛\n别急着猛掰",
                        "metric_num": "70°/90°",
                        "metric_txt": "先测前后受限",
                    },
                    {
                        "output": "toutiao-cover-2.png",
                        "preset": "toutiao",
                        "mode": "split-compare",
                        "surface": "light",
                        "left_bg": "#faf1ef",
                        "right_bg": "#f1f6f1",
                        "left_image": "wrong.png",
                        "right_image": "right.png",
                        "left_badge": "易伤肩",
                        "left_label": "大跨步硬掰",
                        "right_badge": "更稳妥",
                        "right_label": "4分力慢呼吸",
                    },
                    {
                        "output": "toutiao-cover-3.png",
                        "preset": "toutiao",
                        "mode": "toutiao-stat",
                        "surface": "light",
                        "bg_color": "#f4f3ee",
                        "image": "art.png",
                        "stat_big": "70°/90°",
                        "stat_lbl": "停在真实活动度",
                        "headline": "先开空间",
                        "headline_hl": "再练肩袖",
                    },
                ]
            }
            self.assertEqual(ccv.validate_spec(cover_spec), [])
            c_html, _ = ccv.build_html(cover_spec, [d])
            self.assertIn("mag-light-art", c_html)
            self.assertIn("split-light-stage", c_html)
            self.assertIn("tts-light-stage", c_html)
            self.assertIn("object-fit: contain;", c_html)

            # Infographic light photo-compare
            info_spec = {
                "palette": "warm-paper",
                "items": [
                    {
                        "output": "配图3.png",
                        "type": "photo-compare",
                        "surface": "light",
                        "left_bg": "#faf1ef",
                        "right_bg": "#f1f6f1",
                        "title": "门框呼吸正反对照",
                        "left_image": "wrong.png",
                        "right_image": "right.png",
                        "left_badge": "误区",
                        "left_heading": "塌腰硬拧",
                        "left_detail": "容易代偿",
                        "right_badge": "稳妥",
                        "right_heading": "圆背慢呼",
                        "right_detail": "温和开空间",
                        "rules": [{"label": "力度", "text": "4到5分力"}],
                    }
                ],
            }
            self.assertEqual(ri.validate_spec(info_spec), [])
            i_html = ri.build_html(info_spec, search_dirs=[d])
            self.assertIn("pc-light", i_html)
            self.assertIn("object-fit: contain;", i_html)

            # Xiaohongshu light cover-sticker & photo-params contain
            xhs_spec = {
                "theme": "warm-academic",
                "brand": "食外 · 循证健康笔记",
                "pages": [
                    {
                        "layout": "cover-sticker",
                        "surface": "light",
                        "bg_color": "#f4f3ee",
                        "sticker_side": "left",
                        "sticker_top": "居家自测",
                        "sticker_big": "70°/90°",
                        "title": "抬手肩膀隐隐痛",
                        "highlight": "先测清前后受限",
                        "subtitle": "仰卧自测 + 门框呼吸",
                        "image": "art.png",
                    },
                    {
                        "layout": "photo-params",
                        "surface": "light",
                        "left_bg": "#faf1ef",
                        "right_bg": "#f1f6f1",
                        "kicker": "门框呼吸",
                        "title": "切忌大跨步硬掰",
                        "left_image": "wrong.png",
                        "right_image": "right.png",
                        "left_badge": "易伤肩",
                        "left_heading": "硬拧",
                        "left_detail": "代偿",
                        "right_badge": "更稳妥",
                        "right_heading": "慢呼气",
                        "right_detail": "温和打开",
                        "params": [{"label": "频次", "value": "2到3组"}],
                    },
                ],
            }
            self.assertEqual(rxc.validate_spec(xhs_spec, search_dirs=[d]), [])
            x_html = rxc.build_html(xhs_spec, search_dirs=[d])
            self.assertIn("stk-light-stage", x_html)
            self.assertIn("stk-left", x_html)
            self.assertIn("pp-img-contain", x_html)


if __name__ == "__main__":
    unittest.main()
