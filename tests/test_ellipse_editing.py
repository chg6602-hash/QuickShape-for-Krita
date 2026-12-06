"""Endpoint anchoring, including rotation, crossing and circular constraints."""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tingbi.editing import adjust, handles
from tingbi.model import Form
from tingbi.math2d import distance

PAIRS = {
    "radius_x": "radius_x_neg",
    "radius_x_neg": "radius_x",
    "radius_y": "radius_y_neg",
    "radius_y_neg": "radius_y",
}


class EllipseEditingTests(unittest.TestCase):
    def forms(self):
        for angle in (0, 0.43, -1.8, math.pi):
            for rx, ry in ((120, 50), (35, 140), (80, 80)):
                yield Form(
                    "ellipse", center=(400.25, 300.75), rx=rx, ry=ry, angle=angle
                )

    def assertPoint(self, actual, expected):
        self.assertLess(distance(actual, expected), 1e-8)

    def test_both_ends_of_both_axes_have_handles(self):
        for form in self.forms():
            positions = dict(handles(form))
            self.assertEqual(set(positions), {"center", *PAIRS})
            for key, opposite in PAIRS.items():
                midpoint = tuple(
                    (a + b) / 2 for a, b in zip(positions[key], positions[opposite])
                )
                self.assertPoint(midpoint, form.center)
                x, y = (
                    positions[key][0] - form.center[0],
                    positions[key][1] - form.center[1],
                )
                co, si = math.cos(form.angle), math.sin(form.angle)
                self.assertAlmostEqual(
                    ((co * x + si * y) / form.rx) ** 2
                    + ((-si * x + co * y) / form.ry) ** 2,
                    1,
                )

    def test_default_keeps_opposite_endpoint_and_follows_pointer(self):
        for form in self.forms():
            before = dict(handles(form))
            for key, opposite in PAIRS.items():
                for delta in ((70, 30), (-260, -190), (0, 200)):
                    target = (before[key][0] + delta[0], before[key][1] + delta[1])
                    with self.subTest(form=form, key=key, delta=delta):
                        changed = adjust(form, key, target)
                        after = dict(handles(changed))
                        self.assertPoint(after[opposite], before[opposite])
                        self.assertPoint(after[key], target)
                        self.assertPoint(
                            changed.center,
                            tuple(
                                (a + b) / 2 for a, b in zip(before[opposite], target)
                            ),
                        )
                        untouched = "ry" if key.startswith("radius_x") else "rx"
                        self.assertEqual(
                            getattr(changed, untouched), getattr(form, untouched)
                        )

    def test_center_mode_keeps_center_for_all_four_handles(self):
        for form in self.forms():
            for key, origin in handles(form)[1:]:
                target = (origin[0] + 70, origin[1] - 110)
                changed = adjust(form, key, target, center_anchor=True)
                self.assertEqual(changed.center, form.center)
                self.assertPoint(dict(handles(changed))[key], target)

    def test_circle_constraint_with_either_anchor(self):
        form = Form(
            "ellipse", family="circle", center=(200, 180), rx=80, ry=80, angle=0.32
        )
        before = dict(handles(form))
        for centered in (False, True):
            for key, opposite in PAIRS.items():
                changed = adjust(form, key, (370, 260), center_anchor=centered)
                self.assertEqual(changed.rx, changed.ry)
                self.assertPoint(dict(handles(changed))[key], (370, 260))
                if centered:
                    self.assertEqual(changed.center, form.center)
                else:
                    self.assertPoint(dict(handles(changed))[opposite], before[opposite])

    def test_drag_at_anchor_is_bounded_and_keeps_opposite_fixed(self):
        for form in self.forms():
            before = dict(handles(form))
            for key, opposite in PAIRS.items():
                for centered in (False, True):
                    anchor = form.center if centered else before[opposite]
                    for target in (anchor, (anchor[0] + 1e-10, anchor[1])):
                        changed = adjust(form, key, target, center_anchor=centered)
                        self.assertGreaterEqual(min(changed.rx, changed.ry), 2)
                        self.assertTrue(
                            all(
                                math.isfinite(v)
                                for v in (
                                    *changed.center,
                                    changed.rx,
                                    changed.ry,
                                    changed.angle,
                                )
                            )
                        )
                        if centered:
                            self.assertEqual(changed.center, form.center)
                        else:
                            self.assertPoint(dict(handles(changed))[opposite], anchor)

    def test_consecutive_drags_do_not_drift_opposite_endpoint(self):
        form = Form("ellipse", center=(410.2, 380.4), rx=140, ry=60, angle=0.41)
        for key, opposite in PAIRS.items():
            changed = form
            anchor = dict(handles(form))[opposite]
            for i in range(100):
                changed = adjust(changed, key, (650 + i / 3, 420 + i / 2))
                self.assertPoint(dict(handles(changed))[opposite], anchor)

    def test_center_drag_moves_shape_with_either_anchor(self):
        form = next(self.forms())
        for centered in (False, True):
            changed = adjust(form, "center", (470, 230), center_anchor=centered)
            self.assertEqual(changed.center, (470, 230))
            self.assertEqual(
                (changed.rx, changed.ry, changed.angle), (form.rx, form.ry, form.angle)
            )


if __name__ == "__main__":
    unittest.main()
