import re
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


def clock(name, f0, ppm=30, iso=(60, 70, 85), amplitude=(3.3, 3.3, 3.3), rise=1e-9, max_harmonic=40, states=None):
    f0_hz = (f"{{ iv = [{f0[0]!r}, {f0[1]!r}, {f0[2]!r}], src = \"EST: test clock\" }}" if isinstance(f0, tuple)
             else f"{{ nominal = {f0!r}, ppm = {ppm!r}, src = \"EST: test clock\" }}")
    states_line = f"states = [{', '.join(f'{s!r}' for s in states)}]\n" if states else ""
    return f"""
[[aggressor]]
name = "{name}"
kind = "line"
enabled = true
{states_line}f0_hz = {f0_hz}
amplitude_v = {{ iv = [{amplitude[0]}, {amplitude[1]}, {amplitude[2]}], src = "EST: test" }}
duty = 0.5
rise_s = {{ iv = [{rise}, {rise}, {rise}], src = "EST: test" }}
max_harmonic = {max_harmonic}
isolation_db = {{ iv = [{iso[0]}, {iso[1]}, {iso[2]}], src = "EST: test" }}
measure = "test"
"""


def mixer(mid, inputs, loss=(20, 30, 40), out_iso=(70, 80, 95)):
    """A switching mixer; inputs maps aggressor name -> injection (lo, typ, hi)."""
    rows = ",\n".join(f'  {{ aggressor = "{a}", injection_db = {{ iv = [{i[0]}, {i[1]}, {i[2]}], src = "EST: test", '
                      f'measure = "test" }} }}' for a, i in inputs.items())
    return f"""
[[mixer]]
id = "{mid}"
description = "test element"
law = "switching"
conversion_loss_db = {{ iv = [{loss[0]}, {loss[1]}, {loss[2]}], src = "EST: test", measure = "test" }}
output_isolation_db = {{ iv = [{out_iso[0]}, {out_iso[1]}, {out_iso[2]}], src = "EST: test", measure = "test" }}
inputs = [
{rows},
]
"""


ZERO = (0, 0, 0)


def board(extra="", mutate=None):
    raw = tomllib.loads(BASE + extra)
    if mutate:
        mutate(raw)
    return fp.parse_board(raw)


def drop_lna(raw):
    raw["mixer"] = [m for m in raw["mixer"] if m["id"] != "lna"]


def findings_for(b, product_id):
    """Findings of one product per window. Only the element named in the id is searched, which keeps tests fast."""
    made_in = re.fullmatch(r".*\[(\w+)\]", product_id)
    pool = (fp.mixer_products(next(x for x in b.mixers if x.id == made_in.group(1)), b) if made_in
            else fp.own_products(b))
    return {w.id: fp.finding(p, w, b) for p in pool if p.id == product_id for w in b.windows}


def problems(b, exceptions=()):
    return fp.check(b, list(exceptions), fp.rx_findings(b) + fp.tx_findings(b))


def set_f0(name, nominal):
    def edit(raw):
        a = next(a for a in raw["aggressor"] if a["name"] == name)
        a["f0_hz"] = {"nominal": nominal, "ppm": 30, "src": "EST: test", "measure": "test"}
    return edit


SEED_20TH = clock("seed", 437.4e6 / 20)
CH = "437.400/SF8-BW125"
CH500 = "437.400/SF7-BW500"


class CommittedBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = board()
        cls.findings = fp.rx_findings(cls.board)
        cls.by_target = {f.target: f for f in cls.findings}

    def test_committed_board_passes_check_with_no_exceptions(self):
        self.assertEqual(fp.check(self.board, [], self.findings + fp.tx_findings(self.board)), [])
        self.assertEqual([f.target for f in self.findings if f.receive and f.status == "FAIL"], [])

    def test_only_437_400_is_a_receive_channel(self):
        self.assertEqual({w.channel for w in self.board.windows}, {"437.400"})

    def test_free_running_buck_fails_only_in_boot_where_nothing_receives(self):
        fails = {f.product.sources for f in self.findings if f.status == "FAIL"}
        self.assertEqual(fails, {("buck_3v3_freerun",)})
        self.assertTrue(all(not f.receive for f in self.findings if f.status == "FAIL"))

    def test_438_mhz_sysclk_x3_minus_xtal_is_made_in_the_rp2354a_and_at_risk(self):
        f = self.by_target[f"sysclk*3-xtal_mcu*1[rp2354a]@{CH500}"]
        self.assertAlmostEqual(f.product.freq.typ, 438.0e6, delta=1)
        self.assertAlmostEqual(f.product.level.typ, -32.64, delta=0.01,
                               msg="weaker is sysclk*3: c = 1.1 / (pi 1.5) = 0.2334 V = -2.64 dBm; conversion loss 30")
        self.assertAlmostEqual(f.margin.typ, 25.84, delta=0.01,
                               msg="-121.10 - (-32.64 - output isolation 80 - sel(600 kHz) 49 x 350/500 = 34.3)")
        self.assertEqual(f.status, "AT RISK")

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
        f = self.by_target[f"eth_100@437.400@{CH}"]
        self.assertAlmostEqual(f.product.level.typ, -103.58, delta=0.01,
                               msg="2 x 0.5 x 1^2 x 8e-9 / 50 / (pi 437.4e6 8e-9)^2 / (pi 437.4e6 4e-9)^2 = 4.38e-14 W/Hz")
        self.assertAlmostEqual(f.level.typ, -52.61, delta=0.01, msg="-103.58 dBm/Hz + 10log10(125e3) 50.97")

    def test_synchronized_buck_harmonic_is_pinned_600_khz_from_the_channel(self):
        f = self.by_target[f"buck_3v3*292@{CH}"]
        self.assertAlmostEqual(f.product.level.hi, -35.65, delta=0.01,
                               msg="c = 2 x 5.5 x 0.66 / (pi 292 0.66) / (pi 437.987e6 1.67e-9) = 0.00522 V into 50 ohm")
        self.assertTrue(f.product.pinned, "292 x 1.5 MHz x 60 ppm = 26 kHz < 1.5 MHz")
        self.assertAlmostEqual(f.offset.typ, 600e3, delta=1)

    def test_second_tx_harmonic_is_at_risk_not_pass(self):
        t = {t.id: t for t in fp.tx_findings(self.board)}["437.400*2"]
        self.assertAlmostEqual(t.dbc.typ, -60.0, delta=0.01, msg="raw -20 typ - LPF 40 typ")
        self.assertAlmostEqual(t.dbc.hi, -42.0, delta=0.01, msg="raw -12 worst - LPF 30 worst at 874.8 MHz")
        self.assertEqual(t.status, "AT RISK", "worst -42 dBc misses -43, typical -60 meets it")


class BoardBoundary(unittest.TestCase):
    def test_malformed_interval_is_rejected(self):
        def bad(raw):
            raw["aggressor"][0]["isolation_db"]["iv"] = [80, 70, 60]
        with self.assertRaisesRegex(fp.BoardError, "lo <= typ <= hi"):
            board(mutate=bad)

    def test_estimate_without_measurement_is_rejected(self):
        def bad(raw):
            raw["mixer"][0]["conversion_loss_db"].pop("measure")
        with self.assertRaisesRegex(fp.BoardError, "measure"):
            board(mutate=bad)

    def test_spi0_above_the_sx1268_16_mhz_maximum_is_rejected(self):
        with self.assertRaisesRegex(fp.BoardError, "spi_sx: f0 .* outside the allowed 0..16 MHz"):
            board(mutate=set_f0("spi_sx", 18.75e6))

    def test_state_without_receive_needs_a_reason(self):
        def bad(raw):
            raw["operating_state"][1]["reason"] = " "
        with self.assertRaisesRegex(fp.BoardError, "needs a reason"):
            board(mutate=bad)

    def test_decision_fixing_a_missing_field_is_rejected(self):
        def bad(raw):
            raw["decision"][0]["fixes"] = ["aggressor[spi_nope].f0_hz"]
        with self.assertRaisesRegex(fp.BoardError, "D1: path 'aggressor\\[spi_nope\\].f0_hz' does not resolve"):
            board(mutate=bad)

    def test_mixer_input_must_be_a_line_aggressor(self):
        def bad(raw):
            raw["mixer"][0]["inputs"].append({"aggressor": "eth_100", "injection_db": {"iv": [0, 0, 0], "src": "DS: x"}})
        with self.assertRaisesRegex(fp.BoardError, "eth_100"):
            board(mutate=bad)


class DesignDecisions(unittest.TestCase):
    def test_spi0_back_at_9_375_mhz_fails_on_a_product_made_in_the_sx1268(self):
        b = board(mutate=set_f0("spi_sx", 9.375e6))
        f = findings_for(b, "spi_sx*33+tcxo*4[sx1268]")[CH]
        self.assertAlmostEqual(f.product.freq.typ, 437.375e6, delta=1, msg="33 x 9.375 + 4 x 32 = 437.375 MHz")
        self.assertEqual(f.status, "FAIL")
        self.assertTrue(any("spi_sx*33+tcxo*4[sx1268]" in p for p in problems(b)))

    def test_boot_state_blocks_once_it_receives(self):
        def receive_in_boot(raw):
            raw["operating_state"][1]["receive"] = True
        blocked = problems(board(mutate=receive_in_boot))
        self.assertTrue(blocked)
        self.assertTrue(all("buck_3v3_freerun" in p for p in blocked), blocked[:3])


class MixerModel(unittest.TestCase):
    PAIR = (clock("mix_a", 200e6, iso=(40, 50, 60), max_harmonic=3)
            + clock("mix_b", 237.4e6, iso=(40, 50, 60), max_harmonic=3))
    FUND = "fundamental c = 2 x 3.3 x 0.5 / (pi 0.5) = 2.1008 V = 16.448 dBm"

    def pair_ids(self, b):
        return {p.id for p in fp.products(b) if set(p.sources) == {"mix_a", "mix_b"}}

    def test_a_pair_that_meets_in_no_mixer_makes_nothing(self):
        self.assertEqual(self.pair_ids(board(self.PAIR, drop_lna)), set())
        self.assertEqual({i.rsplit("[", 1)[1] for i in self.pair_ids(board(self.PAIR))}, {"lna]"},
                         "with the LNA declared, the pair meets only there")

    def test_lna_second_order_level_follows_iip2(self):
        f = findings_for(board(self.PAIR), "mix_a*1+mix_b*1[lna]")[CH]
        self.assertAlmostEqual(f.product.level.typ, -90.60, delta=0.01,
                               msg=f"{self.FUND}; 2 x (16.448 - isolation 50) - IIP2 23.5")
        self.assertAlmostEqual(f.product.level.hi, -66.60, delta=0.01,
                               msg="2 x (16.448 - isolation 40) - IIP2 lo 19.5")
        self.assertEqual(f.product.isolation, fp.Iv(0, 0, 0, f.product.isolation.src, f.product.isolation.measure))

    def test_lna_third_order_route_wins_for_strong_tones(self):
        b = board(clock("im_a", 300e6, iso=ZERO, max_harmonic=3) + clock("im_b", 162.6e6, iso=ZERO, max_harmonic=3))
        f = findings_for(b, "im_a*2-im_b*1[lna]")[CH]
        self.assertAlmostEqual(f.product.freq.typ, 437.4e6, delta=1, msg="2 x 300 - 162.6")
        self.assertAlmostEqual(f.product.level.typ, 22.34, delta=0.01,
                               msg="2 P(300 MHz) + P(162.6 MHz) - 2 IIP3 = 3 x 16.448 - 27 beats IIP2 route 4.92 + 16.45 - 23.5")

    def test_switching_mixer_takes_weaker_input_minus_conversion_loss_and_output_isolation(self):
        b = board(self.PAIR + mixer("seed_mix", {"mix_a": ZERO, "mix_b": (5, 10, 15)}), drop_lna)
        f = findings_for(b, "mix_a*1+mix_b*1[seed_mix]")[CH]
        self.assertAlmostEqual(f.product.level.typ, 16.448 - 10 - 30, delta=0.01,
                               msg=f"{self.FUND}; mix_b injected 10 dB down is the weaker; conversion loss 30")
        self.assertAlmostEqual(f.product.level.hi, 16.448 - 5 - 20, delta=0.01, msg="injection lo 5, loss lo 20")
        self.assertAlmostEqual(f.margin.typ, -127.12 - (16.448 - 10 - 30 - 80), delta=0.01,
                               msg="threshold - (level - output isolation 80), SAW and selectivity 0 on channel")
        self.assertEqual(f.status, "FAIL")

    def test_output_isolation_moves_the_margin_one_for_one(self):
        def margin(out_iso):
            b = board(self.PAIR + mixer("seed_mix", {"mix_a": ZERO, "mix_b": ZERO}, out_iso=out_iso), drop_lna)
            return findings_for(b, "mix_a*1+mix_b*1[seed_mix]")[CH].margin
        self.assertAlmostEqual(margin((90, 100, 115)).typ - margin((70, 80, 95)).typ, 20, delta=1e-9)
        self.assertAlmostEqual(margin((90, 100, 115)).lo - margin((70, 80, 95)).lo, 20, delta=1e-9)

    def test_high_order_pair_on_channel_is_generated(self):
        fb = (437.4e6 - 12 * 9.375e6) / 13
        b = board(clock("hx_a", 9.375e6, max_harmonic=60) + clock("hx_b", fb, max_harmonic=25)
                  + mixer("seed_mix", {"hx_a": ZERO, "hx_b": ZERO}))
        f = findings_for(b, "hx_a*12+hx_b*13[seed_mix]")[CH]
        self.assertEqual(f.offset.lo, 0, "12 x 9.375 + 13 x 24.9923 = 437.400 MHz")
        self.assertAlmostEqual(f.product.level.typ, -6.01 - 30, delta=0.01,
                               msg="weaker is hx_b*13: c = 3.3 / (pi 6.5) / (pi 324.9e6 1e-9) = 0.158 V = -6.01 dBm; loss 30")

    def test_difference_product_on_channel_fails_whichever_clock_is_higher(self):
        b = board(clock("mix_lo", 237.4e6, max_harmonic=3) + clock("mix_hi", 674.8e6, max_harmonic=3)
                  + mixer("seed_mix", {"mix_lo": ZERO, "mix_hi": ZERO}))
        f = findings_for(b, "mix_hi*1-mix_lo*1[seed_mix]")[CH]
        self.assertAlmostEqual(f.product.freq.typ, 437.4e6, delta=1)
        self.assertEqual(f.status, "FAIL")

    def test_mixing_product_with_an_unpinned_comb_has_no_typical_offset(self):
        b = board(clock("comb", (1.0e6, 1.5e6, 2.0e6), max_harmonic=400) + clock("pin", 25e6, max_harmonic=20)
                  + mixer("seed_mix", {"comb": ZERO, "pin": ZERO}), drop_lna)
        f = findings_for(b, "comb*8+pin*17[seed_mix]")[CH]
        self.assertFalse(f.product.pinned, "comb*8 spans 8..16 MHz, wider than its 1.5 MHz spacing; pin*17 alone is pinned")
        self.assertEqual(f.offset.typ, f.offset.lo)

    def test_signals_in_disjoint_operating_states_never_mix(self):
        def pair(states_b):
            return board(clock("st_a", 200e6, max_harmonic=3, states=["run"])
                         + clock("st_b", 237.4e6, max_harmonic=3, states=states_b)
                         + mixer("seed_mix", {"st_a": ZERO, "st_b": ZERO}), drop_lna)
        self.assertEqual({p.id for p in fp.products(pair(["boot"])) if p.mixer == "seed_mix"}, set(),
                         "run and boot never coexist")
        self.assertIn("st_a*1+st_b*1[seed_mix]", {p.id for p in fp.products(pair(["run"]))})

    def test_mixing_product_listed_when_only_its_worst_corner_reaches_the_threshold(self):
        b = board(self.PAIR + mixer("seed_mix", {"mix_a": ZERO, "mix_b": ZERO}, loss=(20, 100, 110), out_iso=(60, 70, 80)),
                  drop_lna)
        f = findings_for(b, "mix_a*1+mix_b*1[seed_mix]")[CH]
        self.assertEqual(f.status, "AT RISK",
                         "worst 16.45 - 20 - 60 = -63.6 dBm reaches -128.65; typical 16.45 - 100 - 70 = -153.6 does not")

    def test_products_that_cannot_reach_the_threshold_are_not_listed(self):
        quiet = clock("quiet", 437.4e6 / 20, iso=(60, 120, 130))
        f = findings_for(board(quiet), "quiet*20")[CH]
        self.assertEqual(f.status, "AT RISK", "worst -12.3 - 60 is above the floor; typical -16.7 - 120 is below")
        self.assertEqual(findings_for(board(clock("quiet", 437.4e6 / 20, iso=(160, 170, 180))), "quiet*20"), {},
                         "worst -12.3 - 160 = -172 dBm cannot reach -128.65")


class ReceiveSpurs(unittest.TestCase):
    def test_20th_harmonic_on_channel_fails(self):
        fs = findings_for(board(SEED_20TH), "seed*20")
        for w in (CH, CH500):
            self.assertEqual(fs[w].status, "FAIL")
            self.assertEqual(fs[w].offset.lo, 0)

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
            for f in findings if f.status == "FAIL" and getattr(f, "receive", True)]


class Exceptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seeded = board(SEED_20TH)
        cls.findings = fp.rx_findings(cls.seeded) + fp.tx_findings(cls.seeded)
        cls.excs = exceptions_for(cls.seeded, cls.findings)

    def test_matching_exception_suppresses_and_edit_makes_it_stale(self):
        self.assertTrue(fp.check(self.seeded, [], self.findings))
        self.assertEqual(fp.check(self.seeded, self.excs, self.findings), [])
        moved = board(clock("seed", 437.4e6 / 20 + 100))
        stale = [p for p in problems(moved, self.excs) if p.startswith("FP-RX seed*20@")]
        self.assertTrue(stale)
        self.assertTrue(all("stale" in p for p in stale), stale)

    def test_fingerprint_covers_rejection_receiver_span_mixer_and_states(self):
        f = findings_for(self.seeded, "seed*20")[CH]
        m = findings_for(self.seeded, "sysclk*3-xtal_mcu*1[rp2354a]")[CH500]
        edits = {
            "rejection": (f, lambda raw: raw["rejection"]["image_rejection_db"].update(iv=[36, 54, 54])),
            "receiver": (f, lambda raw: raw["receiver"]["protection_db"].update(iv=[6, 6, 7])),
            "span": (f, lambda raw: raw["analysis"].update(span_hz=[381e6, 500e6])),
            "states": (f, lambda raw: raw["operating_state"][0].update(description="edited")),
            "mixer": (m, lambda raw: raw["mixer"][0]["conversion_loss_db"].update(iv=[21, 30, 40])),
        }
        for name, (finding, edit) in edits.items():
            edited = board(SEED_20TH, edit)
            again = findings_for(edited, finding.product.id)[finding.window.id]
            self.assertNotEqual(fp.fingerprint(edited, again), fp.fingerprint(self.seeded, finding), name)

    def test_empty_reason_approver_or_date_is_rejected(self):
        for k in ("reason", "approver", "date"):
            e = dict(self.excs[0], **{k: " "})
            with self.assertRaisesRegex(fp.BoardError, k):
                fp.parse_exceptions({"exception": [e]})

    def test_exception_for_a_missing_or_passing_finding_is_stale(self):
        passing = next(f for f in self.findings if f.status == "PASS")
        excs = self.excs + [dict(self.excs[0], target="nope@437.400/SF8-BW125"),
                            dict(self.excs[0], target=passing.target)]
        got = [p for p in fp.check(self.seeded, excs, self.findings) if "stale" in p]
        self.assertEqual(got, ["FP-RX nope@437.400/SF8-BW125: stale exception, the target matches no finding",
                               f"{passing.check} {passing.target}: stale exception, the finding is now PASS"])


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
