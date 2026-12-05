import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tingbi.stroke_input import (
    StrokeBuffer,
    HoldLatch,
    PressureProfile,
    pressure_path,
    simplify_samples,
)
from tingbi.model import Form as Shape

LINE, ELLIPSE, RECT = "line", "ellipse", "rect"


class HoldTests(unittest.TestCase):
    def test_release_jitter_never_cancels(self):
        latch = HoldLatch((100, 100))
        for time, point in [(10, (107, 100)), (20, (111, 104)), (500, (120, 110))]:
            self.assertFalse(latch.should_resume(point, time))

    def test_short_release_excursion_is_tolerated(self):
        latch = HoldLatch((0, 0), 24, 120)
        self.assertFalse(latch.should_resume((30, 0), 100))
        self.assertFalse(latch.should_resume((33, 0), 180))
        self.assertTrue(latch.should_resume((36, 0), 230))

    def test_deliberate_fast_long_motion_resumes_immediately(self):
        self.assertTrue(HoldLatch((0, 0)).should_resume((100, 0), 1))


class PressureTests(unittest.TestCase):
    def test_arc_length_interpolation_ignores_drawing_speed(self):
        profile = PressureProfile(((0, 0), (1, 0), (10, 0)), (0.1, 0.2, 1.0))
        values = profile.at([0, 0.1, 0.55, 1])
        for actual, expected in zip(values, [0.1, 0.2, 0.6, 1.0]):
            self.assertAlmostEqual(actual, expected)

    def test_reversed_line_keeps_original_pressure_direction(self):
        shape = Shape(LINE, vertices=[(100, 0), (0, 0)])
        profile = PressureProfile(((0, 0), (100, 0)), (0.1, 1.0))
        samples = pressure_path(shape, profile)
        self.assertEqual(samples[0], (0.0, 0.0, 0.1))
        self.assertEqual(samples[-1], (100.0, 0.0, 1.0))

    def test_closed_shape_starts_at_original_start_and_keeps_direction(self):
        pts = tuple(
            (100 * math.cos(-i * math.tau / 40), 100 * math.sin(-i * math.tau / 40))
            for i in range(41)
        )
        # Move the start to the top of the circle rather than the ellipse's default.
        pts = tuple((y, -x) for x, y in pts)
        profile = PressureProfile(pts, tuple(0.1 + 0.9 * i / 40 for i in range(41)))
        samples = pressure_path(Shape(ELLIPSE, center=(0, 0), rx=100, ry=100), profile)
        self.assertLess(math.dist(samples[0][:2], pts[0]), 1)
        self.assertLess(samples[1][0], samples[0][0])
        self.assertAlmostEqual(samples[0][2], 0.1)
        self.assertAlmostEqual(samples[-1][2], 1.0)

    def test_bounded_capture_keeps_pressure_aligned(self):
        buffer = StrokeBuffer()
        for i in range(100000):
            buffer.append((i, 0), (i % 100) / 100)
        self.assertLessEqual(len(buffer.points), 2048)
        self.assertEqual(len(buffer.points), len(buffer.pressures))
        for point, pressure in zip(buffer.points, buffer.pressures):
            self.assertAlmostEqual(pressure, (point[0] % 100) / 100)

    def test_pressure_reconstruction_keeps_exact_rectangle_corners(self):
        vertices = [(0, 0), (137, 0), (137, 83), (0, 83)]
        profile = PressureProfile(
            ((17, 0), (137, 0), (137, 83), (0, 83), (0, 0), (17, 0)),
            (0.2, 0.4, 0.8, 0.9, 0.5, 0.3),
        )
        samples = pressure_path(Shape(RECT, vertices=vertices), profile, max_points=29)
        for corner in vertices:
            self.assertLess(min(math.dist(p[:2], corner) for p in samples), 1e-8)
        self.assertLessEqual(len(samples), 29)

    def test_simplification_keeps_pressure_extrema_on_straight_lines(self):
        samples = [
            (i, 0, 0.2 + 0.8 * math.sin(i * math.pi / 100) ** 2) for i in range(101)
        ]
        result = simplify_samples(samples)
        self.assertGreater(max(p[2] for p in result), 0.99)
        self.assertLess(len(result), len(samples))
