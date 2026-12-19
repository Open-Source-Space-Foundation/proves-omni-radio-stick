"""Synthetic reception tests. Orbit from jtmiclat/celestrak-historical @ 901c4aa."""

import base64
import json
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import calibrate_electra as cal

TLE = """1 69795U 98067YL  26290.71692972  .00107025  00000+0  11608-2 0  9990
2 69795  51.6280  48.7774 0008886 297.4012  62.6077 15.62643491 16716
"""
T = 1792257142.728


def packet(t=T, scid=3):
    frame = (scid << 4).to_bytes(2, "big") + bytes(244)
    payload = bytes(4) + frame + cal.proves_parse.crc16(frame).to_bytes(2, "big")
    report = {
        "name": "synthetic",
        "location": [0, 120],
        "usec_time": round(t * 1e6),
        "test": False,
        "crc_error": False,
        "radioChip": 1,
        "frequency_offset": 100,
        "receptionParams": {"snr": -4, "rssi": -120, "frequency_error": 5000},
    }
    return {
        "raw": base64.b64encode(payload).decode(),
        "serverTime": round(t * 1e3),
        "stations": [report],
        "mode": "LoRa",
        "sf": 8,
        "bw": 125,
        "freq": 437.4,
        "crc_error": False,
    }


class Calibration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.tle"
        self.path.write_text(TLE * 2)
        self.tles = cal.load_tles(self.path)
        self.counts = Counter()

    def test_validate_orbit(self):
        self.assertEqual(len(self.tles), 1)
        for bad in (
            "",
            TLE.splitlines()[0],
            TLE.replace("69795", "98290"),
            TLE.replace("51.6280", "51.6281"),
        ):
            self.path.write_text(bad)
            with self.assertRaises(ValueError):
                cal.load_tles(self.path)

    def test_identity_and_profile(self):
        broken = packet()
        broken["raw"] = base64.b64encode(bytes(252)).decode()
        flagged = packet()
        flagged["stations"][0]["test"] = True
        off = dict(packet(), freq=437.397)
        rows = list(cal.receptions([broken, packet(scid=4), flagged, off], self.counts))
        self.assertFalse(rows)
        self.assertEqual(self.counts["bad_frames"], 2)
        self.assertEqual(self.counts["test_or_crc"], 1)
        self.assertEqual(self.counts["off_profile_reports"], 1)

    def test_duplicates_and_repeats(self):
        p = packet()
        p["stations"].append(dict(deepcopy(p["stations"][0]), name="other"))
        rows = list(cal.receptions([packet(T + 30), p, packet(T + 1)], self.counts))
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({r["frame"] for r in rows}), 2)
        self.assertEqual(self.counts["duplicates"], 1)

    def test_clock_fallback_and_missing_coverage(self):
        p = packet(T + 86410)
        p["stations"][0]["usec_time"] = round(T * 1e6)
        rows = list(cal.receptions([p], self.counts))
        self.assertAlmostEqual(rows[0]["t"], T + 86410)
        self.assertEqual(self.counts["server_fallback"], 1)
        self.assertFalse(list(cal.score(rows, self.tles, self.counts)))
        self.assertEqual(self.counts["stale"], 1)

    def test_geometry_and_doppler_sign(self):
        el, km, hz = cal.geometry(next(iter(self.tles.values())), T, ("synthetic", 0, 120))
        self.assertAlmostEqual(el, 34.21, places=2)
        self.assertAlmostEqual(km, 635.73, places=2)
        self.assertAlmostEqual(hz, -4870.43, places=1)
        hidden = packet()
        hidden["stations"][0]["location"] = [0, -60]
        rows = list(cal.score(cal.receptions([hidden], self.counts), self.tles, self.counts))
        self.assertFalse(rows)
        self.assertEqual(self.counts["below_horizon"], 1)

    def test_group_before_binning(self):
        rows = list(cal.receptions([packet(T + dt) for dt in (0, 60, 180, 5400)], self.counts))
        groups = cal.group_passes(rows)
        self.assertEqual(list(map(len, groups.values())), [3, 1])
        rows[1]["tune"] += 1
        self.assertEqual(cal.contrasts(groups)["n"], 0)

    def test_v0_power_and_snr(self):
        v, model = cal.TYP, cal.v0
        for ant, (pattern, fade) in model.ANT.items():
            power, snr, margin = cal.prediction(30, ant)
            expected = 28.5 - 0.5 + v[fade] + model.interp(pattern, 30) - model.fspl_db(30, 400)
            self.assertAlmostEqual(power, expected)
            self.assertAlmostEqual(snr, expected - cal.NOISE)
            self.assertAlmostEqual(margin, snr + 10)

    def test_aggregate_output(self):
        p = packet()
        self.path.with_suffix(".json").write_text(json.dumps({"url": p}))
        result = cal.analyze(cal.load_details(self.path.parent), self.tles)
        self.assertEqual(result["tier1"]["n"], 1)
        self.assertEqual(result["tier2"]["n"], 1)
        self.assertEqual(result["bins"]["30-50"]["n"], 1)
        self.assertAlmostEqual(result["all"]["raw_hz"][1], -129.57, places=1)
        self.assertAlmostEqual(result["all"]["tuned_hz"][1], -29.57, places=1)
        for private in ("synthetic", p["raw"], "location", "usec_time"):
            self.assertNotIn(private, json.dumps(result))


if __name__ == "__main__":
    unittest.main()
