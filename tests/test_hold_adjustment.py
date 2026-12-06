import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tingbi.editing import HoldAdjustment
from tingbi.model import Form, rectangle
from tingbi.recognition import recognize
from tingbi.math2d import distance, uniform


class HoldAdjustmentTests(unittest.TestCase):
    def test_line_keeps_other_endpoint_and_uses_frozen_fit(self):
        form = Form("line", vertices=[(100, 150), (300, 180)])
        gesture = HoldAdjustment(form, (301, 181))
        for point in ((400, 250), (80, 60), (500, 150)):
            changed = gesture.at(point)
            self.assertEqual(changed.vertices[0], form.vertices[0])
            self.assertEqual(changed.vertices[1], (point[0] - 1, point[1] - 1))
        self.assertEqual(form.vertices, [(100, 150), (300, 180)])

    def test_ellipse_scales_rotates_and_keeps_opposite_point(self):
        for angle in (0, 0.4, -1.8):
            form = Form("ellipse", center=(400, 350), rx=120, ry=50, angle=angle)
            for parameter in (0, 0.7, math.pi, 4.8):
                pointer = form.conic_at(parameter)
                gesture = HoldAdjustment(form, pointer)
                changed = gesture.at((pointer[0] + 90, pointer[1] - 70))
                self.assertAlmostEqual(changed.rx / changed.ry, form.rx / form.ry)
                self.assertLess(
                    distance(
                        changed.conic_at(parameter + math.pi),
                        form.conic_at(parameter + math.pi),
                    ),
                    1e-8,
                )
                self.assertLess(
                    distance(
                        changed.conic_at(parameter), (pointer[0] + 90, pointer[1] - 70)
                    ),
                    1e-8,
                )

    def test_rectangles_keep_opposite_corner_and_upright_orientation(self):
        for square in (False, True):
            form = rectangle((300, 300), 200, 200 if square else 100, 0, square)
            for i in range(4):
                pointer = form.vertices[i]
                changed = HoldAdjustment(form, pointer).at(
                    (pointer[0] + 50, pointer[1] + 40)
                )
                opposite = form.vertices[(i + 2) % 4]
                self.assertLess(
                    min(distance(p, opposite) for p in changed.vertices), 1e-8
                )
                self.assertEqual(changed.angle, 0)
                if square:
                    self.assertEqual(changed.rx, changed.ry)

    def test_open_arcs_and_curves_keep_start_when_resized(self):
        forms = [
            Form("arc", center=(300, 300), rx=110, angle=0.2, sweep=2.8),
            Form(
                "elliptic_arc",
                family="arc",
                center=(300, 300),
                rx=120,
                ry=40,
                angle=0.4,
                start=0,
                sweep=-math.pi,
            ),
            Form(
                "curve",
                vertices=[(100, 200), (300, 200)],
                controls=[((100, 200), (150, 100), (250, 350), (300, 200))],
            ),
        ]
        for form in forms:
            outline = form.outline()
            pointer = outline[-1]
            changed = HoldAdjustment(form, pointer).at(
                (pointer[0] + 100, pointer[1] + 60)
            )
            self.assertLess(distance(changed.outline()[0], outline[0]), 1e-8)
            self.assertLess(
                distance(changed.outline()[-1], (pointer[0] + 100, pointer[1] + 60)),
                1e-8,
            )

    def test_release_jitter_does_not_resize_or_corrupt_baseline(self):
        form = Form("ellipse", center=(400, 300), rx=100, ry=50)
        gesture = HoldAdjustment(form, (500, 300))
        self.assertIs(gesture.at((504, 303)), form)
        gesture.at((650, 400))
        self.assertIs(gesture.at((500, 300)), form)

    def test_line_collapse_retains_a_drawable_segment(self):
        form = Form("line", vertices=[(100, 100), (400, 100)])
        changed = HoldAdjustment(form, (400, 100)).at((100, 100))
        self.assertEqual(changed.vertices[0], (100, 100))
        self.assertAlmostEqual(distance(*changed.vertices), 4)


class UprightRectangleTests(unittest.TestCase):
    def stroke(self, width, height, degrees, noise=0):
        rng = random.Random(15)
        form = rectangle((400, 400), width, height, math.radians(degrees))
        points = uniform(form.vertices + form.vertices[:1], 180)
        return [
            (x + rng.uniform(-noise, noise), y + rng.uniform(-noise, noise))
            for x, y in points
        ]

    def test_near_upright_rectangles_and_squares_snap_with_noise(self):
        for width, height in ((300, 160), (220, 220)):
            for degrees in (-10, -5, -1, 1, 5, 10, 81, 89, 94):
                for noise in (0, 1.5):
                    with self.subTest(
                        size=(width, height), degrees=degrees, noise=noise
                    ):
                        result = recognize(self.stroke(width, height, degrees, noise))
                        self.assertEqual(
                            result[0].family, "square" if width == height else "rect"
                        )
                        self.assertAlmostEqual(
                            math.sin(2 * result[0].angle), 0, places=10
                        )

    def test_deliberate_tilt_is_preserved(self):
        for degrees in (22, 35, 45, 64, 120):
            result = recognize(self.stroke(300, 160, degrees, 1))
            self.assertEqual(result[0].family, "rect")
            self.assertAlmostEqual(
                math.cos(4 * (result[0].angle - math.radians(degrees))), 1, places=3
            )

    def test_snap_follows_document_axes_on_rotated_canvas(self):
        rotation = 0.65
        for offset in (-7, 4, 9):
            result = recognize(
                self.stroke(300, 160, math.degrees(rotation) + offset),
                axis_angle=rotation,
            )
            self.assertEqual(result[0].family, "rect")
            self.assertAlmostEqual(
                math.sin(2 * (result[0].angle - rotation)), 0, places=10
            )

    def test_enabled_family_filter_is_preserved(self):
        points = self.stroke(220, 220, 5, 1)
        self.assertEqual(recognize(points, allowed={"square"})[0].family, "square")
        self.assertTrue(
            all(f.family == "rect" for f in recognize(points, allowed={"rect"}))
        )
        self.assertFalse(recognize(points, allowed=set()))

    def test_slight_corner_skew_prefers_regular_upright_box(self):
        for ring in [
            [(110, 95), (390, 111), (405, 296), (102, 310), (110, 95)],
            [(100, 100), (300, 106), (307, 298), (95, 303), (100, 100)],
        ]:
            result = recognize(uniform(ring, 180))
            self.assertEqual(result[0].kind, "rect")
            self.assertAlmostEqual(math.sin(2 * result[0].angle), 0, places=10)

    def test_obvious_trapezoid_is_not_straightened_into_rectangle(self):
        ring = [(100, 100), (370, 130), (290, 300), (180, 300), (100, 100)]
        self.assertEqual(recognize(uniform(ring, 180))[0].family, "polygon")
