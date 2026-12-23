import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import freqplan as fp  # noqa: E402

BASE = (HERE / "board.toml").read_text()
SCRIPT = HERE / "freqplan.py"


def clock(name, f0, ppm=30, mix=False, iso=(60, 70, 85), amplitude=3.3, rise=1e-9, max_harmonic=40):
    return f"""
[[aggressor]]
name = "{name}"
kind = "line"
enabled = true
mix = {str(mix).lower()}
f0_hz = {{ nominal = {f0!r}, ppm = {ppm!r}, src = "EST: test clock" }}
amplitude_v = {{ iv = [{amplitude}, {amplitude}, {amplitude}], src = "EST: test" }}
duty = 0.5
rise_s = {{ iv = [{rise}, {rise}, {rise}], src = "EST: test" }}
max_harmonic = {max_harmonic}
isolation_db = {{ iv = [{iso[0]}, {iso[1]}, {iso[2]}], src = "EST: test" }}
measure = "test"
"""


def board(extra="", mutate=None):
    raw = tomllib.loads(BASE + extra)
    if mutate:
        mutate(raw)
    return fp.parse_board(raw)


def findings_for(b, product_id):
    return {f.window.id: f for f in fp.rx_findings(b) if f.product.id == product_id}


def problems(b, exceptions=()):
    return fp.check(b, list(exceptions), fp.rx_findings(b) + fp.tx_findings(b))


SEED_20TH = clock("seed", 437.4e6 / 20)


class CommittedBoard(unittest.TestCase):
    def test_committed_board_has_no_blocking_fail(self):
        self.assertEqual(problems(board()), [])

    def test_malformed_interval_is_rejected_at_the_boundary(self):
        def bad(raw):
            raw["aggressor"][0]["isolation_db"]["iv"] = [80, 70, 60]
        with self.assertRaisesRegex(fp.BoardError, "lo <= typ <= hi"):
            board(mutate=bad)

    def test_estimate_without_measurement_is_rejected(self):
        def bad(raw):
            raw["mixing"]["conversion_loss_db"].pop("measure")
        with self.assertRaisesRegex(fp.BoardError, "measure"):
            board(mutate=bad)


class ReceiveSpurs(unittest.TestCase):
    def test_20th_harmonic_on_channel_fails(self):
        fs = findings_for(board(SEED_20TH), "seed*20")
        for mode in ("SF8-BW125", "SF7-BW500"):
            self.assertEqual(fs[f"437.400/{mode}"].status, "FAIL")
            self.assertEqual(fs[f"437.400/{mode}"].offset.lo, 0)

    def test_low_order_mixing_product_on_channel_fails(self):
        b = board(clock("mix_a", 200e6, mix=True, amplitude=1.1, rise=0.3e-9, max_harmonic=3)
                  + clock("mix_b", 237.4e6, mix=True, amplitude=1.1, rise=0.3e-9, max_harmonic=3))
        fs = findings_for(b, "mix_a*1+mix_b*1")
        self.assertEqual(fs["437.400/SF8-BW125"].status, "FAIL")
        self.assertEqual(findings_for(board(), "mix_a*1+mix_b*1"), {})

    def test_difference_product_on_channel_fails_whichever_clock_is_higher(self):
        b = board(clock("mix_lo", 237.4e6, mix=True, amplitude=1.1, rise=0.3e-9, max_harmonic=3)
                  + clock("mix_hi", 674.8e6, mix=True, amplitude=1.1, rise=0.3e-9, max_harmonic=3))
        f = findings_for(b, "mix_hi*1-mix_lo*1")["437.400/SF8-BW125"]
        self.assertAlmostEqual(f.product.freq.typ, 437.4e6, delta=1)
        self.assertEqual(f.status, "FAIL")

    def test_widening_tolerance_until_it_touches_the_window_flips_pass(self):
        f0 = (437.4e6 + 1.2e6) / 20
        near = findings_for(board(clock("near", f0, ppm=1, iso=(75, 80, 90))), "near*20")
        self.assertTrue(all(f.status == "PASS" for f in near.values()), {k: f.status for k, f in near.items()})
        wide = findings_for(board(clock("near", f0, ppm=3000, iso=(75, 80, 90))), "near*20")
        self.assertEqual(wide["437.400/SF8-BW125"].product.freq.typ, near["437.400/SF8-BW125"].product.freq.typ)
        self.assertEqual(wide["437.400/SF8-BW125"].offset.lo, 0)
        self.assertIn(wide["437.400/SF8-BW125"].status, ("AT RISK", "FAIL"))

    def test_spur_at_450_mhz_gets_saw_rejection(self):
        def flat_saw(raw):
            raw["rejection"]["saw"]["points"] = [[0.3e6, 0, 0, 0], [1000e6, 0, 0, 0]]
        seed = clock("s450", 450e6 / 20, ppm=1)
        with_saw = findings_for(board(seed), "s450*20")["437.400/SF8-BW125"]
        without = findings_for(board(seed, flat_saw), "s450*20")["437.400/SF8-BW125"]
        self.assertAlmostEqual(with_saw.margin.typ - without.margin.typ, 27, delta=0.5)
        self.assertAlmostEqual(with_saw.margin.lo - without.margin.lo, 17, delta=0.5)


class TxHarmonics(unittest.TestCase):
    def test_removing_the_lpf_fails_the_second_harmonic(self):
        def no_lpf(raw):
            raw["tx"]["lpf_rejection_db"]["points"] = [[400e6, 0, 0, 0], [5000e6, 0, 0, 0]]
        tx = {t.id: t for t in fp.tx_findings(board(mutate=no_lpf))}
        self.assertEqual(tx["437.400*2"].status, "FAIL")
        self.assertNotEqual({t.id: t for t in fp.tx_findings(board())}["437.400*2"].status, "FAIL")


def exceptions_for(b):
    return [{"check": f.check, "target": f.target, "reason": "test", "approver": "test", "date": "2026-12-22",
             "fingerprint": fp.fingerprint(b, f)}
            for f in fp.rx_findings(b) + fp.tx_findings(b) if f.status == "FAIL"]


class Exceptions(unittest.TestCase):
    def test_matching_exception_suppresses_and_edit_makes_it_stale(self):
        seeded = board(SEED_20TH)
        excs = exceptions_for(seeded)
        self.assertTrue(problems(seeded))
        self.assertEqual(problems(seeded, excs), [])
        moved = board(clock("seed", 437.4e6 / 20 + 100))
        stale = problems(moved, excs)
        self.assertTrue(stale)
        self.assertTrue(all("stale" in p for p in stale), stale)


class CheckExitCode(unittest.TestCase):
    def run_check(self, board_text, exceptions_text=""):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "board.toml").write_text(board_text)
            (Path(d) / "exceptions.toml").write_text(exceptions_text)
            return subprocess.run([sys.executable, str(SCRIPT), "--board", str(Path(d) / "board.toml"),
                                   "--exceptions", str(Path(d) / "exceptions.toml"), "--check"],
                                  capture_output=True, text=True)

    def test_check_exits_1_on_seeded_fail_and_0_on_committed_board(self):
        seeded = self.run_check(BASE + SEED_20TH)
        self.assertEqual(seeded.returncode, 1, seeded.stdout + seeded.stderr)
        self.assertIn("seed*20@437.400/SF8-BW125: FAIL with no exception", seeded.stdout)
        self.assertEqual(self.run_check(BASE).returncode, 0)

    def test_check_accepts_exceptions_file(self):
        excs = exceptions_for(board(SEED_20TH))
        text = "".join(f'[[exception]]\n' + "".join(f'{k} = "{v}"\n' for k, v in e.items()) for e in excs)
        self.assertEqual(self.run_check(BASE + SEED_20TH, text).returncode, 0)


if __name__ == "__main__":
    unittest.main()
