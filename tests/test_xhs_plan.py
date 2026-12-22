import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts import render_xhs_cards, xhs_plan


def plan_for(kind, n):
    roles = ["cover", "context"] + ["step" if kind == "tutorial" else "point"] * (n - 3) + ["recap"]
    return {"kind": kind, "version": "C", "reason": "按独立动作拆分",
            "pages": [{"role": role, "key": f"内容{i}"} for i, role in enumerate(roles)]}


class PlanCTests(unittest.TestCase):
    def test_ranges_include_both_ends(self):
        for kind, low, high in (("correction", 4, 5), ("nutrition", 5, 7),
                                ("tutorial", 6, 9), ("general", 4, 9)):
            for n in range(3, 11):
                with self.subTest(kind=kind, n=n):
                    self.assertEqual(not xhs_plan.validate_plan(plan_for(kind, n)), low <= n <= high)

    def test_legacy_missing_roles_and_padding(self):
        self.assertTrue(xhs_plan.validate_plan(None))
        for i, role in [(0, "point"), (1, "point"), (-1, "optional"), (2, "cover")]:
            plan = plan_for("correction", 4)
            plan["pages"][i]["role"] = role
            self.assertTrue(xhs_plan.validate_plan(plan))
        plan = plan_for("tutorial", 7)
        plan["pages"][2]["key"] = plan["pages"][3]["key"]
        self.assertTrue(xhs_plan.validate_plan(plan))
        plan = plan_for("general", 6)
        plan["kind"] = "tutorial"
        self.assertTrue(xhs_plan.validate_plan(plan))

    def test_optional_label_and_demonstration(self):
        plan = plan_for("tutorial", 7)
        plan["pages"][-2]["role"] = "optional"
        data = {"plan_sha256": xhs_plan.digest(plan), "content_reviewed": True, "pages": []}
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for i, spec in enumerate(plan["pages"], 1):
                b = spec["key"].encode()
                (root / f"小红书卡片-{i:02d}.png").write_bytes(b)
                data["pages"].append({"text": spec["key"], "has_image": True,
                                      "sha256": hashlib.sha256(b).hexdigest()})
            data["pages"][-1]["text"] += "内容2 内容3 内容4"
            data["pages"][2]["has_image"] = False
            issues = xhs_plan.check_render(plan, data, root)
            self.assertEqual(len(issues), 2)
            data["pages"][-2]["text"] += "可选"
            data["pages"][2]["has_image"] = True
            self.assertEqual([], xhs_plan.check_render(plan, data, root))
            (root / "xiaohongshu-strategy.json").write_text(json.dumps({"card_plan": plan}))
            with self.assertRaisesRegex(ValueError, "页数"):
                render_xhs_cards.load_plan(root, render_xhs_cards.EXAMPLE_SPEC)

    def test_long_recap_preserves_every_row(self):
        spec = json.loads(json.dumps(render_xhs_cards.EXAMPLE_SPEC))
        spec["pages"][-1]["items"] = [{"heading": f"步骤{i}", "detail": "要点"} for i in range(1, 8)]
        self.assertEqual([], render_xhs_cards.validate_spec(spec, allow_missing_images=True))
        html = render_xhs_cards.build_html(spec, allow_missing_images=True)
        self.assertIn("步骤7", html)
        spec["pages"][-1]["layout"] = "checklist"
        self.assertTrue(render_xhs_cards.validate_spec(spec, allow_missing_images=True))
