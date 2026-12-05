import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tingbi.curves import smooth_samples
from tingbi.model import Form as Shape

ELLIPSE, ARC = "ellipse", "arc"
from tingbi.stroke_input import PressureProfile
from tingbi.math2d import segment_distance as point_segment_distance


class CurveSamplesTests(unittest.TestCase):
    def test_large_circle_is_subpixel_and_has_no_visible_polygon_chords(self):
        profile = PressureProfile(
            ((1200.37, 0.24), (0, 1200), (-1200, 0), (0, -1200), (1200.37, 0.24)),
            (0.3, 0.5, 0.9, 0.6, 0.3),
        )
        shape = Shape(ELLIPSE, center=(0.37, 0.24), rx=1200, ry=1200)
        samples = smooth_samples(shape, profile)
        self.assertGreater(len(samples), 1000)
        self.assertLessEqual(len(samples), 4096)
        for a, b in zip(samples, samples[1:]):
            for p in (a, b):
                self.assertAlmostEqual(
                    math.hypot(p[0] - 0.37, p[1] - 0.24), 1200, places=8
                )
            midpoint = ((a[0] + b[0]) / 2 - 0.37, (a[1] + b[1]) / 2 - 0.24)
            self.assertLess(1200 - math.hypot(*midpoint), 0.031)
        self.assertEqual(samples[0][:2], samples[-1][:2])

    def test_rotated_ellipse_stays_on_analytic_curve(self):
        shape = Shape(ELLIPSE, center=(17.2, 31.7), rx=387.4, ry=119.8, angle=0.67)
        profile = PressureProfile(
            ((350, 250), (0, 150), (-250, -150), (350, 250)), (0.2, 0.7, 0.4, 0.2)
        )
        samples = smooth_samples(shape, profile)
        c, s = math.cos(shape.angle), math.sin(shape.angle)
        for x, y, p in samples:
            x, y = x - shape.center[0], y - shape.center[1]
            self.assertAlmostEqual(
                ((c * x + s * y) / shape.rx) ** 2 + ((-s * x + c * y) / shape.ry) ** 2,
                1.0,
                places=10,
            )

    def test_arc_direction_and_pressure_are_retained(self):
        shape = Shape(ARC, center=(20.3, 60.8), rx=270.2, angle=0.23, sweep=2.6)

        def at(t):
            return (
                shape.center[0] + shape.rx * math.cos(t),
                shape.center[1] + shape.rx * math.sin(t),
            )

        profile = PressureProfile(
            (at(shape.angle + shape.sweep), at(shape.angle)), (0.15, 0.95)
        )
        samples = smooth_samples(shape, profile)
        self.assertLess(math.dist(samples[0][:2], profile.points[0]), 1e-9)
        self.assertLess(math.dist(samples[-1][:2], profile.points[-1]), 1e-9)
        self.assertAlmostEqual(samples[0][2], 0.15)
        self.assertAlmostEqual(samples[-1][2], 0.95)

    def test_zoom_does_not_reduce_document_precision(self):
        for zoom in (0.25, 1.0, 4.0):
            shape = Shape(ELLIPSE, center=(0, 0), rx=200 * zoom, ry=200 * zoom)
            profile = PressureProfile(
                ((200 * zoom, 0), (0, 200 * zoom), (-200 * zoom, 0), (200 * zoom, 0)),
                (0.4, 0.6, 0.8, 0.4),
            )
            samples = smooth_samples(shape, profile, scale=zoom)
            for a, b in zip(samples, samples[1:]):
                midpoint = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                self.assertLess((200 * zoom - math.hypot(*midpoint)) / zoom, 0.031)

    def test_thin_ellipse_tips_keep_the_same_chord_error_bound(self):
        shape = Shape(ELLIPSE, center=(0, 0), rx=400, ry=20)
        profile = PressureProfile(
            ((400, 0), (0, 20), (-400, 0), (0, -20), (400, 0)),
            (0.4, 0.5, 0.8, 0.6, 0.4),
        )
        samples = smooth_samples(shape, profile)
        self.assertLessEqual(len(samples), 4096)
        for a, b in zip(samples, samples[1:]):
            first = math.atan2(a[1] / 20, a[0] / 400)
            last = math.atan2(b[1] / 20, b[0] / 400)
            delta = math.atan2(math.sin(last - first), math.cos(last - first))
            middle = first + delta / 2
            exact = (400 * math.cos(middle), 20 * math.sin(middle))
            self.assertLess(point_segment_distance(exact, a[:2], b[:2]), 0.031)
