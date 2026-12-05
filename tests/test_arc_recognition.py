"""Regression fixtures for the user's flattened U and endpoint-preserving arcs."""

import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tingbi.model import Form
from tingbi.recognition import recognize, _circle
from tingbi.math2d import uniform, distance, segment_distance
from tingbi.stroke_input import PressureProfile
from tingbi.curves import smooth_samples
from tingbi.editing import adjust, handles

USER_U = [
    (86, 98),
    (85, 113),
    (88, 130),
    (98, 141),
    (119, 153),
    (143, 164),
    (174, 174),
    (209, 183),
    (247, 190),
    (285, 193),
    (332, 193),
    (377, 193),
    (416, 189),
    (454, 182),
    (482, 176),
    (497, 171),
    (508, 159),
    (519, 137),
    (526, 113),
    (531, 100),
    (530, 90),
]


def fixture(rx, ry, start=math.pi, sweep=-math.pi, rotation=0, noise=0):
    rng = random.Random(704)
    form = Form(
        "elliptic_arc",
        family="arc",
        center=(550, 450),
        rx=rx,
        ry=ry,
        start=start,
        sweep=sweep,
        angle=rotation,
    )
    return [
        (x + rng.uniform(-noise, noise), y + rng.uniform(-noise, noise))
        for x, y in [form.conic_at(start + sweep * i / 220) for i in range(221)]
    ]


def rms(points, form):
    out = form.outline(ellipse_samples=256)
    return math.sqrt(
        sum(
            min(segment_distance(p, a, b) for a, b in zip(out, out[1:])) ** 2
            for p in points
        )
        / len(points)
    )


class ArcRecognitionTests(unittest.TestCase):
    def test_user_flattened_u_is_elliptic_and_keeps_both_ends(self):
        points = uniform(USER_U, 201)
        result = recognize(points)
        self.assertEqual(result[0].kind, "elliptic_arc")
        ends = result[0].outline()
        self.assertLess(distance(ends[0], points[0]), 1e-7)
        self.assertLess(distance(ends[-1], points[-1]), 1e-7)
        center, radius = _circle(points)
        angles = [math.atan2(y - center[1], x - center[0]) for x, y in points]
        sweep = sum(
            math.atan2(math.sin(b - a), math.cos(b - a))
            for a, b in zip(angles, angles[1:])
        )
        circle = Form("arc", center=center, rx=radius, angle=angles[0], sweep=sweep)
        self.assertLess(rms(points, result[0]), rms(points, circle) * 0.9)
        self.assertAlmostEqual(abs(result[0].sweep), math.pi)
        self.assertLessEqual(max(x for x, y in ends), max(x for x, y in points) + 3)
        # Keep the user's shallow depth, rather than substituting a deep bowl.
        dx, dy = points[-1][0] - points[0][0], points[-1][1] - points[0][1]
        length = math.hypot(dx, dy)
        depth = lambda pts: max(
            (-(x - points[0][0]) * dy + (y - points[0][1]) * dx) / length
            for x, y in pts
        )
        self.assertLess(abs(depth(ends) / depth(points) - 1), 0.15)

    def test_flat_arcs_work_when_only_the_arc_checkbox_is_enabled(self):
        result = recognize(uniform(USER_U, 201), allowed={"arc"})
        self.assertEqual(result[0].kind, "elliptic_arc")
        self.assertTrue(all(f.family == "arc" for f in result))

    def test_ellipse_arc_is_not_returned_when_arcs_disabled(self):
        result = recognize(uniform(USER_U, 201), allowed={"curve", "line", "polygon"})
        self.assertTrue(all(f.kind not in ("arc", "elliptic_arc") for f in result))

    def test_noisy_half_ellipses_keep_depth_in_all_directions(self):
        for rotation in (0, 0.62, 1.5):
            for reverse in (False, True):
                points = fixture(210, 80, rotation=rotation, noise=0.8)
                if reverse:
                    points.reverse()
                with self.subTest(rotation=rotation, reverse=reverse):
                    best = recognize(points)[0]
                    self.assertEqual(best.kind, "elliptic_arc")
                    self.assertLess(rms(points, best), 2)
                    self.assertLess(distance(best.outline()[0], points[0]), 1e-6)
                    self.assertLess(distance(best.outline()[-1], points[-1]), 1e-6)

    def test_general_partial_ellipse_arcs(self):
        for span in (1.5, 2.7, 3.6, 5.1):
            for rotation in (0, 0.7):
                for reverse in (False, True):
                    points = fixture(220, 90, start=0.32, sweep=span, rotation=rotation)
                    if reverse:
                        points.reverse()
                    with self.subTest(span=span, rotation=rotation, reverse=reverse):
                        best = recognize(points)[0]
                        self.assertEqual(best.kind, "elliptic_arc")
                        self.assertLess(rms(points, best), 0.15)

    def test_standard_circles_stay_circular(self):
        for span in (0.5, 1.5, math.pi, 3.8, 5.7):
            points = fixture(180, 180, start=0.23, sweep=span, rotation=0.4, noise=0.4)
            self.assertEqual(recognize(points)[0].kind, "arc")

    def test_s_curve_and_straight_line_are_not_forced_into_arcs(self):
        points = [
            (50 + i * 4, 250 + 65 * math.sin(i * math.tau / 150)) for i in range(151)
        ]
        self.assertNotIn(recognize(points)[0].kind, ("arc", "elliptic_arc"))
        self.assertEqual(
            recognize([(i * 4, 200 + 0.3 * math.sin(i)) for i in range(101)])[0].kind,
            "line",
        )

    def test_elliptic_pressure_samples_stay_on_curve_and_keep_direction(self):
        form = Form(
            "elliptic_arc",
            family="arc",
            center=(300, 270),
            rx=240,
            ry=75,
            start=math.pi,
            sweep=-math.pi,
            angle=0.42,
        )
        source = form.outline()
        profile = PressureProfile(
            tuple(source),
            tuple(0.2 + 0.6 * i / (len(source) - 1) for i in range(len(source))),
        )
        for scale in (0.25, 1, 3):
            samples = smooth_samples(form, profile, scale)
            self.assertLessEqual(len(samples), 4096)
            self.assertLess(distance(samples[0][:2], source[0]), 1e-7)
            self.assertLess(distance(samples[-1][:2], source[-1]), 1e-7)
            self.assertAlmostEqual(samples[0][2], 0.2)
            self.assertAlmostEqual(samples[-1][2], 0.8)
            c, s = math.cos(form.angle), math.sin(form.angle)
            for x, y, p in samples:
                x, y = x - form.center[0], y - form.center[1]
                self.assertAlmostEqual(
                    ((x * c + y * s) / form.rx) ** 2
                    + ((-x * s + y * c) / form.ry) ** 2,
                    1,
                    places=9,
                )
        reversed_profile = PressureProfile(
            tuple(reversed(source)), tuple(0.4 for _ in source)
        )
        self.assertLess(
            distance(smooth_samples(form, reversed_profile)[0][:2], source[-1]), 1e-7
        )

    def test_arc_handle_edits_preserve_two_untouched_anchors(self):
        form = Form(
            "elliptic_arc",
            family="arc",
            center=(340, 300),
            rx=210,
            ry=85,
            start=math.pi,
            sweep=-math.pi,
            angle=0.43,
        )
        original = dict(handles(form))
        for key in ("start", "bend", "end"):
            p = original[key]
            target = (p[0] + 22, p[1] - 13)
            changed = adjust(form, key, target)
            positions = dict(handles(changed))
            self.assertEqual(changed.kind, "elliptic_arc")
            self.assertLess(distance(positions[key], target), 1e-6)
            for other in ("start", "bend", "end"):
                if other != key:
                    self.assertLess(distance(positions[other], original[other]), 1e-6)


if __name__ == "__main__":
    unittest.main()
