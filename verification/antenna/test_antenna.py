#!/usr/bin/env python3
"""Checks on the antenna pipeline. python3 -m unittest verification/antenna/test_antenna.py"""
from __future__ import annotations

import cmath
import json
import math
import random
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import models
import patterns

SUMMARY = json.loads((HERE / "patterns.json").read_text())["variants"]
TABLES = patterns.sat_factor_tables(patterns.orientations())


def at(name, key, el):
    s = SUMMARY[name]
    return s[key][s["el"].index(el)]


class Polarisation(unittest.TestCase):
    def test_kit_radiates_rhcp_overhead_and_reversed_feed_gives_lhcp(self):
        self.assertGreater(at("cp_free", "rhcp_mean_dbic", 90), 6.0)
        self.assertLess(at("cp_lhcp", "rhcp_mean_dbic", 90), -15.0)

    def test_link_tables_do_not_depend_on_hand_for_a_linear_satellite(self):
        for key in ("link_q10_db", "link_q50_db"):
            for a, b in zip(SUMMARY["cp_free"][key], SUMMARY["cp_lhcp"][key], strict=True):
                self.assertAlmostEqual(a, b, delta=0.05)

    def test_ideal_cp_matches_closed_form_tumbling_half_wave_dipole(self):
        # Ideal CP: X = 1.64 f(u_r)^2 / 2 with u_r uniform on [-1, 1]; X falls with |u_r|,
        # so the 10th percentile sits at |u_r| = 0.9.
        f = math.cos(math.pi / 2 * 0.9) / math.sqrt(1 - 0.81)
        expect = 10 * math.log10(1.64 * f * f / 2)
        got = 10 * math.log10(patterns.pooled_quantile([(1.0, 45.0)], TABLES, 0.1))
        self.assertAlmostEqual(got, expect, delta=0.1)

    def test_ellipticity_shortcut_matches_brute_force_with_random_tilt(self):
        rng = random.Random(7)
        et, ep = cmath.rect(1.0, 0.3), cmath.rect(0.45, 1.6)  # elliptical, tilted
        n = math.hypot(abs(et), abs(ep))
        xs = []
        for _ in range(40000):
            u = [rng.gauss(0, 1) for _ in range(3)]
            r = math.sqrt(sum(c * c for c in u))
            ur, ut, up = (c / r for c in u)
            s = math.hypot(ut, up)
            xs.append(1.64 * (math.cos(math.pi / 2 * ur) / s) ** 2 * abs((et * ut + ep * up) / (n * s)) ** 2)
        xs.sort()
        chi = patterns.ellipticity_deg(et, ep)
        for q in (0.1, 0.5):
            brute = 10 * math.log10(xs[int(q * len(xs))])
            fast = 10 * math.log10(patterns.pooled_quantile([(1.0, chi)], TABLES, q))
            self.assertAlmostEqual(fast, brute, delta=0.25, msg=f"q={q}")


class Models(unittest.TestCase):
    def test_monopole_feed_is_near_50_ohm(self):
        r, x = SUMMARY["mono_free"]["z_ohm"][0]
        self.assertLess(abs(complex(r, x) - 50) / abs(complex(r, x) + 50), 0.1)

    def test_monopole_has_its_overhead_null(self):
        self.assertLess(at("mono_free", "total_mean_dbi", 90), -30)

    def test_self_phased_qfh_matches_50_ohm_on_one_feed_through_its_l_match(self):
        self.assertEqual(models.deck(models.Variant("q", "cp", models.QFH_SP, "")).count("\nEX "), 1)
        z = models.matched(models.QFH_SP, complex(*SUMMARY["qfh_free"]["z_ohm"][0]))
        self.assertLess(abs(z - 50) / abs(z + 50), 0.2)  # VSWR < 1.5

    def test_self_phased_qfh_fills_the_sky_and_is_circular_overhead(self):
        self.assertGreater(at("qfh_free", "rhcp_mean_dbic", 15), 0.0)
        self.assertGreater(at("qfh_free", "rhcp_mean_dbic", 90), at("qfh_free", "rhcp_mean_dbic", 0))
        self.assertLess(at("qfh_free", "ar_worst_db", 90), 3.0)

    def test_every_variant_builds_a_deck(self):
        for v in models.VARIANTS:
            self.assertIn("EN", models.deck(v))


@unittest.skipIf(shutil.which("nec2c") is None, "nec2c not installed")
class Solver(unittest.TestCase):
    def test_half_wave_dipole_broadside_gain(self):
        deck = "CM d\nCE\nGW 1 21 0 0 -.1655 0 0 .1655 .001\nGE 0\nFR 0 1 0 0 437.4 0\nEX 0 1 11 0 1 0\nRP 0 1 1 1000 90 0 1 1 0 0\nEN\n"
        rows = patterns.parse(patterns.run_nec(deck))[1]
        self.assertAlmostEqual(rows[0][2], 2.15, delta=0.1)

    def test_patterns_json_is_fresh(self):
        subprocess.run([sys.executable, str(HERE / "patterns.py"), "--check"], check=True)


if __name__ == "__main__":
    unittest.main()
