import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tingbi.limits import append_point, render_error, MAX_POINTS
from tingbi.recognition import recognize


class ResourceRegressionTests(unittest.TestCase):
    def test_long_stroke_is_bounded_and_keeps_endpoints(self):
        points = []
        for i in range(100000):
            append_point(points, (float(i), math.sin(i)))
        self.assertLessEqual(len(points), MAX_POINTS)
        self.assertEqual(points[0][0], 0)
        self.assertEqual(points[-1][0], 99999)

    def test_stationary_tablet_jitter_does_not_accumulate(self):
        points = [(20.0, 20.0)]
        for _ in range(100000):
            append_point(points, (20.1, 20.1))
        self.assertEqual(len(points), 1)

    def test_bad_coordinates_and_old_hundredfold_bug_rejected(self):
        for bounds in [
            (float("nan"), 0, 50, 50),
            (0, 0, float("inf"), 50),
            (15000, 15000, 45000, 45000),
            (0, 0, 9000, 9000),
        ]:
            self.assertIsNotNone(render_error(bounds, (2480, 3508), 8))

    def test_normal_shapes_and_large_brush_guards(self):
        self.assertIsNone(render_error((100, 100, 500, 500), (2480, 3508), 50))
        self.assertIsNotNone(render_error((100, 100, 500, 500), (2480, 3508), 2048))

    def test_exact_rectangle_remains_rectangle_at_any_angle(self):
        vertices = [(0, 0), (400, 0), (400, 250), (0, 250), (0, 0)]
        for angle in range(0, 180, 7):
            ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            points = []
            for a, b in zip(vertices, vertices[1:]):
                for i in range(30):
                    x, y = a[0] + (b[0] - a[0]) * i / 30, a[1] + (b[1] - a[1]) * i / 30
                    points.append((300 + x * ca - y * sa, 300 + x * sa + y * ca))
            points.append(points[0])
            result = recognize(points)
            self.assertEqual(result[0].kind, "rect", angle)
