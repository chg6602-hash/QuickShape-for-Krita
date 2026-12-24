import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tingbi.recognition import recognize
from tingbi.model import Form, FAMILIES, rectangle
from tingbi.math2d import uniform, cubic, distance
from tingbi.editing import adjust, handles
from tingbi.stroke_input import PressureProfile, StrokeBuffer, HoldLatch
from tingbi.curves import smooth_samples


def oval(rx=120, ry=120, rotation=0, noise=0, reverse=False):
    rng = random.Random(52)
    result = []
    for i in range(241):
        t = 0.71 + (-1 if reverse else 1) * math.tau * i / 240
        x, y = rx * math.cos(t), ry * math.sin(t)
        result.append(
            (
                400
                + x * math.cos(rotation)
                - y * math.sin(rotation)
                + rng.uniform(-noise, noise),
                380
                + x * math.sin(rotation)
                + y * math.cos(rotation)
                + rng.uniform(-noise, noise),
            )
        )
    return result


class RecognitionTests(unittest.TestCase):
    def test_circle_and_ellipse_with_rotation_noise_and_reversed_direction(self):
        for ry in (120, 65, 18):
            for angle in (0, 0.43, 1.55):
                for reverse in (False, True):
                    points = oval(120, ry, angle, 1.2, reverse)
                    with self.subTest(ry=ry, angle=angle, reverse=reverse):
                        found = recognize(points)
                        self.assertTrue(found)
                        self.assertEqual(
                            found[0].family, "circle" if ry == 120 else "ellipse"
                        )
                        self.assertLess(distance(found[0].center, (400, 380)), 3)

    def test_lines_arcs_and_cubic_curves(self):
        points = [(80 + i * 4, 120 + 0.6 * math.sin(i * 0.31)) for i in range(100)]
        self.assertEqual(recognize(points)[0].family, "line")
        for extent in (0.5, 1.5, 3.8, 5.7):
            points = [
                (
                    400 + 150 * math.cos(0.2 + extent * i / 200),
                    400 + 150 * math.sin(0.2 + extent * i / 200),
                )
                for i in range(201)
            ]
            self.assertEqual(recognize(points)[0].family, "arc")
        control = ((80, 400), (220, 60), (350, 710), (540, 360))
        points = [cubic(*control, i / 200) for i in range(201)]
        self.assertEqual(recognize(points)[0].family, "curve")

    def test_rectangle_square_and_triangle(self):
        for angle in (0, 0.35, 1.4):
            for width, height in ((250, 130), (180, 180)):
                form = rectangle((400, 400), width, height, angle)
                ring = form.vertices + [form.vertices[0]]
                found = recognize(uniform(ring, 180))
                self.assertEqual(
                    found[0].family, "square" if width == height else "rect"
                )
        ring = [(150, 100), (360, 420), (60, 420), (150, 100)]
        self.assertEqual(recognize(uniform(ring, 160))[0].family, "triangle")

    def test_disabled_shapes_never_return(self):
        for family in FAMILIES:
            for shape in recognize(oval(120, 110), allowed={family}):
                self.assertEqual(shape.family, family)
        self.assertEqual(recognize(oval(), allowed=set()), [])
        self.assertNotIn(
            "circle", [f.family for f in recognize(oval(), allowed={"ellipse"})]
        )

    def test_bad_or_small_input_is_not_corrected(self):
        for points in (
            [],
            [(0, 0)] * 50,
            [(i / 5, 0) for i in range(30)],
            [(float("nan"), 0)] * 50,
        ):
            self.assertEqual(recognize(points), [])
        rng = random.Random(7)
        scribble = [(rng.uniform(100, 600), rng.uniform(100, 600)) for _ in range(150)]
        self.assertEqual(recognize(scribble), [])

    def test_sensitivity_actually_changes_acceptance(self):
        points = oval(120, 90, noise=12)
        strict = recognize(points, sensitivity=0)
        loose = recognize(points, sensitivity=100)
        self.assertLess(len(strict), len(loose))


class StrokeTests(unittest.TestCase):
    def test_subpixel_conics_keep_pressure_and_close_exactly(self):
        for zoom in (0.25, 1, 3):
            form = Form(
                "ellipse", center=(400, 380), rx=120 * zoom, ry=25 * zoom, angle=0.4
            )
            points = form.outline()
            points.append(points[0])
            profile = PressureProfile(
                tuple(points),
                tuple(0.15 + 0.7 * i / (len(points) - 1) for i in range(len(points))),
            )
            out = smooth_samples(form, profile, zoom)
            self.assertLessEqual(len(out), 4096)
            self.assertEqual(out[0][:2], out[-1][:2])
            self.assertAlmostEqual(out[0][2], 0.15)
            self.assertAlmostEqual(out[-1][2], 0.85)
            c, s = math.cos(0.4), math.sin(0.4)
            for x, y, p in out:
                u, v = x - 400, y - 380
                self.assertAlmostEqual(
                    ((u * c + v * s) / form.rx) ** 2
                    + ((-u * s + v * c) / form.ry) ** 2,
                    1,
                    places=9,
                )

    def test_latch_ignores_release_drift_but_allows_drawing_to_resume(self):
        latch = HoldLatch((100, 100))
        self.assertFalse(latch.should_resume((115, 112), 0))
        self.assertFalse(latch.should_resume((140, 100), 5))
        self.assertFalse(latch.should_resume((140, 100), 70))
        self.assertTrue(latch.should_resume((140, 100), 130))

    def test_pressure_capture_memory_is_bounded(self):
        buffer = StrokeBuffer()
        for i in range(16000):
            buffer.append((i, i % 20), i % 100 / 99)
        self.assertLessEqual(len(buffer.points), 2048)
        self.assertEqual(len(buffer.points), len(buffer.pressures))

    def test_handles_preserve_circle_and_square_constraints(self):
        circle = Form("ellipse", family="circle", center=(300, 300), rx=80, ry=80)
        changed = adjust(circle, "radius_y", (350, 450))
        self.assertEqual(changed.rx, changed.ry)
        box = rectangle((300, 300), 180, 180, 0.5, True)
        changed = adjust(box, "0", (190, 130))
        self.assertAlmostEqual(changed.rx, changed.ry)
        moved = adjust(circle, "center", (450, 250))
        self.assertEqual(moved.center, (450, 250))
        self.assertEqual(moved.rx, 80)


class LineRecognitionTests(unittest.TestCase):
    def test_retraced_line_is_not_straightened(self):
        points = [(x, 0) for x in (*range(101), *range(99, 29, -1), *range(31, 121))]
        self.assertEqual(recognize(points, {"line"}), [])

    def test_line_only_skips_disabled_fits(self):
        from unittest.mock import patch

        points = [(x, 0.3 * math.sin(x)) for x in range(120)]
        with patch("tingbi.recognition._open_ellipse", side_effect=AssertionError):
            for stroke in (points, points[::-1]):
                self.assertEqual(recognize(stroke, {"line"})[0].family, "line")


if __name__ == "__main__":
    unittest.main()
