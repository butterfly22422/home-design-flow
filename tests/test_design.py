import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

skill = Path(__file__).resolve().parents[1] / "home-design-flow"
sys.path.insert(0, str(skill / "scripts"))
import check_plan
import plan_lib
import geometry
import styles


class DesignTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "sample.json"
        example = (
            (skill / "references/survey.md")
            .read_text(encoding="utf-8")
            .split("```json")[1]
            .split("```")[0]
        )
        self.file.write_text(example, encoding="utf-8")
        self.plan = plan_lib.load(self.file)

    def check(self):
        return check_plan.check(self.plan, plan_only=True)

    def test_geometry_outdated_after_change(self):
        self.assertEqual(self.check()[:2], ([], []))
        self.plan.update(designer_approved=True, approved_revision=geometry.revision(self.plan))
        self.assertEqual(self.check()[:2], ([], []))
        for w in self.plan["walls"]:
            for point in ("start", "end"):
                if w[point][1] == 3400:
                    w[point][1] += 700
        errors, warnings, _ = self.check()
        self.assertTrue(any("700" in e for e in errors))
        self.assertTrue(any("确认版本" in w for w in warnings))
        self.assertTrue(any("边界" in w for w in warnings))

    def test_legacy_chain_is_draft_only(self):
        del self.plan["measurements"][1]["walls"]
        e, w, q = self.check()
        self.assertFalse(e)
        self.assertTrue(check_plan.awaiting_plan_confirmation(w, q))

    def test_invalid_parts(self):
        self.plan["measurements"][1]["parts"] = [900, 2200]
        self.assertTrue(self.check()[0])

    def test_wall_on_view_axis(self):
        self.plan["walls"].append(
            dict(
                id="E",
                start=[2100, 0],
                end=[2100, 3400],
                thickness=200,
                position_status="read",
                thickness_status="read",
            )
        )
        views = [dict(name="V01", position=[560, 1700], look_at=[3500, 1700], eye_height=1200)]
        self.assertTrue(any("遮挡" in w for w in check_plan.check(self.plan, views)[1]))

    def load_view(self, **kw):
        v = dict(position=[400, 600], look_at=[3000, 3800], name="V01")
        v.update(kw)
        self.file.write_text(json.dumps([v]), encoding="utf-8")
        return plan_lib.load_views(self.file)[0]

    def test_camera(self):
        front = self.load_view(eye_height=1500)
        self.assertAlmostEqual(front["shift_y"], 0.025)
        self.assertGreater(self.load_view(shift_y=-0.27)["shift_y"], 0)
        self.assertEqual(self.load_view(composition_locked=True, shift_y=0)["shift_y"], 0)
        self.assertEqual(
            (front["look_at"], front["eye_height"], front["lens_mm"]), ([400, 3800], 1200, 32)
        )
        self.assertEqual(self.load_view(perspective="oblique")["look_at"], [3000, 3800])
        with self.assertRaises(ValueError):
            self.load_view(lens_mm=26)
        self.assertEqual(self.load_view(lens_mm=26, wide_approved=True)["lens_mm"], 26)

    def test_library(self):
        with patch.object(Path, "home", return_value=self.root):
            for folder in (self.root / ".home-design-flow/styles", self.root / "风格库"):
                folder.mkdir(parents=True)
                (folder / "暖木.md").write_text(folder.name, encoding="utf-8")
            (folder / "灰.md").write_text("低饱和", encoding="utf-8")
            options = styles.rank(styles.recipes(self.root), "客厅暖木")
            self.assertEqual(options[0]["text"], "风格库")
