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


def clock(name, f0, ppm=30, mix=False, iso=(60, 70, 85), amplitude=(3.3, 3.3, 3.3), rise=1e-9, max_harmonic=40,
          dies=("test",)):
    f0_hz = (f"{{ iv = [{f0[0]!r}, {f0[1]!r}, {f0[2]!r}], src = \"EST: test clock\" }}" if isinstance(f0, tuple)
             else f"{{ nominal = {f0!r}, ppm = {ppm!r}, src = \"EST: test clock\" }}")
    return f"""
[[aggressor]]
name = "{name}"
kind = "line"
enabled = true
mix = {str(mix).lower()}
dies = [{", ".join(f'"{d}"' for d in dies)}]
f0_hz = {f0_hz}
amplitude_v = {{ iv = [{amplitude[0]}, {amplitude[1]}, {amplitude[2]}], src = "EST: test" }}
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
    return {w.id: fp.finding(p, w, b) for p in fp.products(b) if p.id == product_id for w in b.windows}


def problems(b, exceptions=()):
    return fp.check(b, list(exceptions), fp.rx_findings(b) + fp.tx_findings(b))


SEED_20TH = clock("seed", 437.4e6 / 20)
CH = "437.400/SF8-BW125"


class CommittedBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = board()
        cls.findings = fp.rx_findings(cls.board)

    def test_committed_board_blocks_on_spi_lattice_tcxo_and_buck_comb(self):
        fails = {f.product.sources for f in self.findings if f.status == "FAIL"}
        self.assertEqual(fails, {("buck_3v3",), ("spi_sx", "spi_w5500"), ("spi_sx", "tcxo"), ("xtal_mcu", "spi_sx")})
        by_target = {f.target: f for f in self.findings}
        self.assertEqual(by_target["spi_sx*33+tcxo*4@437.400/SF8-BW125"].status, "FAIL",
                         "33 x 9.375 + 4 x 32 = 437.375 MHz, 25 kHz from the nominal channel, same die (SX1268)")
        self.assertEqual(by_target["spi_sx*20+spi_w5500*10@437.485/SF8-BW125"].status, "FAIL",
                         "20 x 9.375 + 10 x 25 = 437.500 MHz, 15 kHz from 437.485, same die (RP2354A)")

    def test_noise_thresholds_follow_nf_and_protection(self):
        thr = {w.mode: w.threshold for w in self.board.windows}
        self.assertAlmostEqual(thr["SF8-BW125"].lo, -128.65, delta=0.01, msg="-174 + 10log10(125e3) 50.97 + NF 0.38 - 6")
        self.assertAlmostEqual(thr["SF7-BW500"].lo, -122.63, delta=0.01, msg="-174 + 10log10(500e3) 56.99 + NF 0.38 - 6")
        self.assertAlmostEqual(thr["SF8-BW125"].typ, -127.12, delta=0.01, msg="-174 + 50.97 + NF 1.91 - 6")

    def test_window_half_width_includes_doppler_and_tcxo(self):
        w = next(w for w in self.board.windows if w.id == CH)
        self.assertAlmostEqual(w.half_width, 73574.8, delta=0.1, msg="62.5k + Doppler 10.2k + 437.4 MHz x 2 ppm 874.8")
        self.assertAlmostEqual(w.center.lo, 437.4e6 - 11074.8, delta=0.1, msg="centre - (10.2k + 874.8)")

    def test_ethernet_100_power_in_channel_is_one_sided_mlt3_psd_times_bandwidth(self):
        f = next(f for f in self.findings if f.target == "eth_100@437.400@437.400/SF8-BW125")
        self.assertAlmostEqual(f.product.level.typ, -103.58, delta=0.01,
                               msg="2 x 0.5 x 1^2 x 8e-9 / 50 / (pi 437.4e6 8e-9)^2 / (pi 437.4e6 4e-9)^2 = 4.38e-14 W/Hz")
        self.assertAlmostEqual(f.level.typ, -52.61, delta=0.01, msg="-103.58 dBm/Hz + 10log10(125e3) 50.97")

    def test_buck_harmonic_level_uses_trapezoid_rms_at_lowest_in_span_frequency(self):
        p = next(p for p in fp.products(self.board) if p.id == "buck_3v3*199")
        self.assertAlmostEqual(p.level.hi, -26.63, delta=0.01,
                               msg="c = 2 x 5.5 x 0.66 / (pi 199 0.66) / (pi 380e6 1e-9) = 0.01474 V; (c/sqrt2)^2/50 = 2.17e-6 W")

    def test_second_tx_harmonic_is_at_risk_not_pass(self):
        t = {t.id: t for t in fp.tx_findings(self.board)}["437.400*2"]
        self.assertAlmostEqual(t.dbc.typ, -60.0, delta=0.01, msg="raw -20 typ - LPF 40 typ")
        self.assertAlmostEqual(t.dbc.hi, -42.0, delta=0.01, msg="raw -12 worst - LPF 30 worst at 874.8 MHz")
        self.assertEqual(t.status, "AT RISK", "worst -42 dBc misses -43, typical -60 meets it")

    def test_malformed_interval_is_rejected_at_the_boundary(self):
        def bad(raw):
            raw["aggressor"][0]["isolation_db"]["iv"] = [80, 70, 60]
        with self.assertRaisesRegex(fp.BoardError, "lo <= typ <= hi"):
            board(mutate=bad)

    def test_estimate_without_measurement_is_rejected(self):
        def bad(raw):
            raw["mixing"]["conversion_loss_db"]["same_die"].pop("measure")
        with self.assertRaisesRegex(fp.BoardError, "measure"):
            board(mutate=bad)


class ReceiveSpurs(unittest.TestCase):
    def test_20th_harmonic_on_channel_fails(self):
        fs = findings_for(board(SEED_20TH), "seed*20")
        for mode in ("SF8-BW125", "SF7-BW500"):
            self.assertEqual(fs[f"437.400/{mode}"].status, "FAIL")
            self.assertEqual(fs[f"437.400/{mode}"].offset.lo, 0)

    def test_margin_corners_pair_level_isolation_and_threshold(self):
        f = findings_for(board(clock("seed", 437.4e6 / 20, ppm=0, amplitude=(1, 2, 3.3))), "seed*20")[CH]
        self.assertAlmostEqual(f.level.hi, -12.33, delta=0.01,
                               msg="c = 2 x 3.3 x 0.5 / (pi 20 0.5) / (pi 437.4e6 1e-9) = 0.0764 V; (c/sqrt2)^2/50")
        self.assertAlmostEqual(f.margin.lo, -56.32, delta=0.01, msg="threshold -128.65 - (level hi -12.33 - iso lo 60 - 0)")
        self.assertAlmostEqual(f.margin.typ, -40.44, delta=0.01, msg="-127.12 - (level typ -16.68 at 2 V - iso typ 70)")

    def test_image_frequency_gets_image_rejection_not_selectivity(self):
        f = findings_for(board(clock("img", 437.9e6 / 20, ppm=0)), "img*20")[CH]
        self.assertEqual(f.rejection.lo, 35, "image 35 + sel(0) 0 beats direct sel(500 kHz) 55.2; SAW 0 in passband")
        self.assertEqual(f.rejection.typ, 54, "image 54 + sel(0) 0 beats direct sel(500 kHz) 61.2")

    def test_image_is_checked_on_both_sides_of_the_channel(self):
        for f_img in (437.9e6, 436.9e6):
            f = findings_for(board(clock("img", f_img / 20, ppm=0)), "img*20")[CH]
            self.assertEqual(f.rejection.lo, 35, f"{f_img / 1e6} MHz is centre +- 2 x IF 250 kHz: image 35 + sel(0) 0")

    def test_level_upper_corner_uses_the_lowest_frequency_of_the_interval(self):
        f = findings_for(board(clock("wide", (20e6, 21.87e6, 23e6))), "wide*20")[CH]
        self.assertAlmostEqual(f.level.hi, -11.56, delta=0.01,
                               msg="c = 2 x 3.3 x 0.5 / (pi 20 0.5) / (pi 400e6 1e-9) = 0.0836 V at 20 x 20 MHz")

    def test_selectivity_lower_corner_uses_the_lo_column(self):
        f = findings_for(board(clock("off1", 438.4e6 / 20, ppm=0)), "off1*20")[CH]
        self.assertAlmostEqual(f.rejection.lo, 64.78, delta=0.01,
                               msg="nearest 1 MHz - 11.07 kHz: 49 + 16 x (988.9 - 187.5) / 812.5; SAW 0")
        self.assertAlmostEqual(f.rejection.typ, 71.0, delta=0.01, msg="sel typ at 1 MHz 71; SAW 0")

    def test_saw_lower_corner_is_the_minimum_over_the_product_interval(self):
        f = findings_for(board(clock("saw", 420e6 / 20, ppm=11905)), "saw*20")[CH]
        self.assertAlmostEqual(f.product.freq.hi, 425e6, delta=1e3)
        self.assertAlmostEqual(f.rejection.lo, 76 + 4.76, delta=0.01,
                               msg="sel lo beyond 10 MHz 76 + SAW lo at 425 MHz: 10 + (0 - 10) x 5.5 / 10.5 = 4.76")

    def test_mixing_level_is_weaker_harmonic_minus_class_conversion_loss(self):
        def pair(dies_b):
            return board(clock("mix_a", 200e6, mix=True, amplitude=(1.1,) * 3, rise=0.3e-9, max_harmonic=3)
                         + clock("mix_b", 237.4e6, mix=True, amplitude=(1.1,) * 3, rise=0.3e-9, max_harmonic=3,
                                 dies=dies_b))
        same = findings_for(pair(("test",)), "mix_a*1+mix_b*1")[CH]
        cross = findings_for(pair(("other",)), "mix_a*1+mix_b*1")[CH]
        fund = "fundamental c = 2 x 1.1 x 0.5 / (pi 0.5) = 0.700 V = 6.91 dBm"
        self.assertAlmostEqual(same.level.typ, 6.91 - 30, delta=0.01, msg=f"{fund}; same_die typ loss 30")
        self.assertAlmostEqual(same.level.hi, 6.91 - 20, delta=0.01, msg=f"{fund}; same_die lo loss 20")
        self.assertAlmostEqual(cross.level.typ, 6.91 - 60, delta=0.01, msg=f"{fund}; cross_chip typ loss 60")
        self.assertEqual(same.status, "FAIL")
        self.assertEqual(findings_for(board(), "mix_a*1+mix_b*1"), {})

    def test_high_order_cross_chip_pair_on_channel_is_generated(self):
        fb = (437.4e6 - 12 * 9.375e6) / 13
        b = board(clock("hx_a", 9.375e6, mix=True, max_harmonic=60, dies=("a",))
                  + clock("hx_b", fb, mix=True, max_harmonic=25, dies=("b",)))
        f = findings_for(b, "hx_a*12+hx_b*13")[CH]
        self.assertEqual(f.offset.lo, 0, "12 x 9.375 + 13 x 24.9923 = 437.400 MHz")
        self.assertAlmostEqual(f.level.typ, -6.01 - 60, delta=0.01,
                               msg="weaker is hx_b*13: c = 3.3 / (pi 6.5) / (pi 324.9e6 1e-9) = 0.158 V = -6.01 dBm; cross_chip 60")

    def test_difference_product_on_channel_fails_whichever_clock_is_higher(self):
        b = board(clock("mix_lo", 237.4e6, mix=True, amplitude=(1.1,) * 3, rise=0.3e-9, max_harmonic=3)
                  + clock("mix_hi", 674.8e6, mix=True, amplitude=(1.1,) * 3, rise=0.3e-9, max_harmonic=3))
        f = findings_for(b, "mix_hi*1-mix_lo*1")[CH]
        self.assertAlmostEqual(f.product.freq.typ, 437.4e6, delta=1)
        self.assertEqual(f.status, "FAIL")

    def test_widening_tolerance_until_it_touches_the_window_flips_pass(self):
        f0 = (437.4e6 + 1.2e6) / 20
        near = findings_for(board(clock("near", f0, ppm=1, iso=(75, 80, 90))), "near*20")
        self.assertTrue(all(f.status == "PASS" for f in near.values()), {k: f.status for k, f in near.items()})
        wide = findings_for(board(clock("near", f0, ppm=3000, iso=(75, 80, 90))), "near*20")
        self.assertEqual(wide[CH].product.freq.typ, near[CH].product.freq.typ)
        self.assertEqual(wide[CH].offset.lo, 0)
        self.assertIn(wide[CH].status, ("AT RISK", "FAIL"))

    def test_unpinned_comb_typical_offset_is_the_nearest_offset(self):
        b = board(clock("comb", (0.5e6, 1.2e6, 2.2e6), max_harmonic=400) + clock("pin", 438e6 / 20))
        f = findings_for(b, "comb*300")[CH]
        self.assertEqual(f.product.freq.typ, 380e6, "300 x 1.2 MHz = 360 MHz, clipped to the span")
        self.assertEqual((f.offset.lo, f.offset.typ), (0, 0), "300 x [0.5, 2.2] MHz covers the channel")
        self.assertEqual(f.rejection.typ, 0, "typ SAW is the minimum over 380..500 MHz, 0 in the passband")
        pinned = findings_for(b, "pin*20")[CH]
        self.assertAlmostEqual(pinned.offset.typ, 600e3, delta=1, msg="a pinned harmonic keeps its own typical offset")

    def test_spur_at_450_mhz_gets_saw_rejection(self):
        def flat_saw(raw):
            raw["rejection"]["saw"]["points"] = [[0.3e6, 0, 0, 0], [1000e6, 0, 0, 0]]
        seed = clock("s450", 450e6 / 20, ppm=1)
        with_saw = findings_for(board(seed), "s450*20")[CH]
        without = findings_for(board(seed, flat_saw), "s450*20")[CH]
        self.assertAlmostEqual(with_saw.margin.typ - without.margin.typ, 27, delta=0.5)
        self.assertAlmostEqual(with_saw.margin.lo - without.margin.lo, 17, delta=0.5)


class TxHarmonics(unittest.TestCase):
    def test_removing_the_lpf_fails_the_second_harmonic(self):
        def no_lpf(raw):
            raw["tx"]["lpf_rejection_db"]["points"] = [[400e6, 0, 0, 0], [5000e6, 0, 0, 0]]
        tx = {t.id: t for t in fp.tx_findings(board(mutate=no_lpf))}
        self.assertEqual(tx["437.400*2"].status, "FAIL")


def exceptions_for(b, findings=None):
    findings = findings if findings is not None else fp.rx_findings(b) + fp.tx_findings(b)
    return [{"check": f.check, "target": f.target, "reason": "test", "approver": "test", "date": "2026-12-22",
             "fingerprint": fp.fingerprint(b, f)}
            for f in findings if f.status == "FAIL"]


class Exceptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seeded = board(SEED_20TH)
        cls.excs = exceptions_for(cls.seeded)

    def test_matching_exception_suppresses_and_edit_makes_it_stale(self):
        self.assertTrue(problems(self.seeded))
        self.assertEqual(problems(self.seeded, self.excs), [])
        moved = board(clock("seed", 437.4e6 / 20 + 100))
        stale = [p for p in problems(moved, self.excs) if p.startswith("FP-RX seed*20@")]
        self.assertTrue(stale)
        self.assertTrue(all("stale" in p for p in stale), stale)

    def test_fingerprint_covers_rejection_receiver_and_span(self):
        f = findings_for(self.seeded, "seed*20")[CH]
        edits = {
            "rejection": lambda raw: raw["rejection"]["image_rejection_db"].update(iv=[36, 54, 54]),
            "receiver": lambda raw: raw["receiver"]["protection_db"].update(iv=[6, 6, 7]),
            "span": lambda raw: raw["analysis"].update(span_hz=[381e6, 500e6]),
        }
        for name, edit in edits.items():
            edited = board(SEED_20TH, edit)
            self.assertNotEqual(fp.fingerprint(edited, findings_for(edited, "seed*20")[CH]),
                                fp.fingerprint(self.seeded, f), name)

    def test_empty_reason_approver_or_date_is_rejected(self):
        for k in ("reason", "approver", "date"):
            e = dict(self.excs[0], **{k: " "})
            with self.assertRaisesRegex(fp.BoardError, k):
                fp.parse_exceptions({"exception": [e]})

    def test_exception_for_a_missing_or_passing_finding_is_stale(self):
        findings = fp.rx_findings(self.seeded)
        passing = next(f for f in findings if f.status == "PASS")
        excs = self.excs + [dict(self.excs[0], target="nope@437.400/SF8-BW125"),
                            dict(self.excs[0], target=passing.target)]
        got = [p for p in fp.check(self.seeded, excs, findings + fp.tx_findings(self.seeded)) if "stale" in p]
        self.assertEqual(got, ["FP-RX nope@437.400/SF8-BW125: stale exception, the target matches no finding",
                               f"FP-RX {passing.target}: stale exception, the finding is now PASS"])


class CheckExitCode(unittest.TestCase):
    def run_check(self, board_text, exceptions_text=""):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "board.toml").write_text(board_text)
            (Path(d) / "exceptions.toml").write_text(exceptions_text)
            return subprocess.run([sys.executable, str(SCRIPT), "--board", str(Path(d) / "board.toml"),
                                   "--exceptions", str(Path(d) / "exceptions.toml"), "--check"],
                                  capture_output=True, text=True)

    def test_check_exits_1_on_seeded_fail(self):
        seeded = self.run_check(BASE + SEED_20TH)
        self.assertEqual(seeded.returncode, 1, seeded.stdout + seeded.stderr)
        self.assertIn("seed*20@437.400/SF8-BW125: FAIL with no exception", seeded.stdout)

    def test_check_accepts_exceptions_file(self):
        excs = exceptions_for(board(SEED_20TH))
        text = "".join('[[exception]]\n' + "".join(f'{k} = "{v}"\n' for k, v in e.items()) for e in excs)
        result = self.run_check(BASE + SEED_20TH, text)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])


if __name__ == "__main__":
    unittest.main()
