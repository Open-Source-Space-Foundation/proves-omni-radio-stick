import functools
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


def clock(name, f0, ppm=30, iso=(60, 70, 85), amplitude=(3.3, 3.3, 3.3), rise=1e-9, states=None):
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


def repin(raw):
    """Update D0's scope digest, as a designer does for a deliberate change, so a test studies the physics."""
    scope = next(r for d in raw["decision"] if d["id"] == "D0" for r in d["requires"] if r["path"] == "evaluation_scope")
    scope["sha256"] = fp.scope_digest(raw)


def edited(extra="", mutate=None):
    """The raw board after an edit, with D0 left as committed."""
    raw = tomllib.loads(BASE + extra)
    if mutate:
        mutate(raw)
    return raw


def board(extra="", mutate=None):
    raw = edited(extra, mutate)
    repin(raw)
    return fp.parse_board(raw)


def repinned_text(text):
    return text.replace(fp.scope_digest(tomllib.loads(BASE)), fp.scope_digest(tomllib.loads(text)))


def drop_lna(raw):
    raw["mixer"] = [m for m in raw["mixer"] if m["id"] != "lna"]


def findings_for(b, product_id):
    """Findings of one product per window. Only the element named in the id is searched, which keeps tests fast."""
    made_in = re.fullmatch(r".*\[(\w+)\]", product_id)
    pool = (fp.mixer_products(next(x for x in b.mixers if x.id == made_in.group(1)), b) if made_in
            else fp.own_products(b))
    return {w.id: fp.finding(p, w, b) for p in pool if p.id == product_id for w in b.windows}


def findings_of(b, pool):
    """Findings of a chosen pool of products, sharing one rejection memo as rx_findings does."""
    memo = {}
    return [fp.finding(p, w, b, memo) for p in pool for w in b.windows]


def problems(b, exceptions=()):
    return fp.check(b, list(exceptions), fp.rx_findings(b), fp.tx_findings(b))


@functools.cache
def committed():
    """The committed board, evaluated once for every test that reads it unchanged."""
    b = board()
    findings = fp.rx_findings(b)
    return b, findings, fp.verdicts(findings)


def set_f0(name, nominal):
    def edit(raw):
        a = next(a for a in raw["aggressor"] if a["name"] == name)
        a["f0_hz"] = {"nominal": nominal, "ppm": 30, "src": "EST: test", "measure": "test"}
    return edit


def redecide(name, nominal):
    """Move an aggressor's frequency and the decision that requires it, so the physics is what gets tested."""
    def edit(raw):
        set_f0(name, nominal)(raw)
        for d in raw["decision"]:
            for r in d["requires"]:
                if r["path"] == f"aggressor[{name}].f0_hz.nominal":
                    r["equals"] = nominal
    return edit


def decision(raw, did):
    return next(d for d in raw["decision"] if d["id"] == did)


def aggressor(raw, name):
    return next(a for a in raw["aggressor"] if a["name"] == name)


def approve(did, by="test approver", on="2026-12-24"):
    """Sign a decision as an approver does: copy the content fingerprint that the pending list shows."""
    def edit(raw):
        shown = next(p for p in fp.pending(fp.parse_board(raw), []) if p.startswith(f"{did}:"))
        signed = re.search(r"Content fingerprint ([0-9a-f]{64})\.$", shown).group(1)
        decision(raw, did).update(approved_by=by, approved_on=on, approved_fingerprint=signed)
    return edit


def chain(*edits):
    def edit(raw):
        for e in edits:
            e(raw)
    return edit


SEED_20TH = clock("seed", 437.4e6 / 20)
CH = "437.400/SF8-BW125"
CH500 = "437.400/SF7-BW500"


class CommittedBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board, cls.findings, cls.units = committed()
        cls.by_target = {f.target: f for f in cls.findings}

    def test_committed_board_passes_check_with_no_exceptions(self):
        self.assertEqual(fp.check(self.board, [], self.findings, fp.tx_findings(self.board)), [])
        self.assertEqual([u.target for u in self.units if u.receive and u.status == "FAIL"], [])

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


    def test_negative_rejection_is_rejected(self):
        edits = {
            "rejection.saw": lambda raw: raw["rejection"]["saw"]["points"].__setitem__(6, [430e6, -3, 0, 0]),
            "SF8-BW125.selectivity": lambda raw: raw["mode"][0]["selectivity"]["points"].__setitem__(0, [0, -1, 0, 0]),
            "tx.lpf_rejection_db": lambda raw: raw["tx"]["lpf_rejection_db"]["points"].__setitem__(0, [437.4e6, -1, 0, 0]),
            "image_rejection_db": lambda raw: raw["rejection"]["image_rejection_db"].update(iv=[-5, 54, 54]),
        }
        for where, edit in edits.items():
            with self.subTest(where), self.assertRaisesRegex(fp.BoardError, f"{where}: rejection must not be negative"):
                board(mutate=edit)

    def test_raw_tx_harmonic_levels_may_be_negative(self):
        self.assertLess(board().tx_raw.points[0][1], 0)

    def test_mixer_input_must_be_a_line_aggressor(self):
        def bad(raw):
            raw["mixer"][0]["inputs"].append({"aggressor": "eth_100", "injection_db": {"iv": [0, 0, 0], "src": "DS: x"}})
        with self.assertRaisesRegex(fp.BoardError, "eth_100"):
            board(mutate=bad)


class DesignDecisions(unittest.TestCase):
    def test_spi0_back_at_9_375_mhz_fails_on_a_product_made_in_the_sx1268(self):
        b = board(mutate=redecide("spi_sx", 9.375e6))
        f = findings_for(b, "spi_sx*33+tcxo*4[sx1268]")[CH]
        self.assertAlmostEqual(f.product.freq.typ, 437.375e6, delta=1, msg="33 x 9.375 + 4 x 32 = 437.375 MHz")
        self.assertEqual(f.status, "FAIL")
        rx = fp.rx_findings(b)
        line = next(u for u in fp.verdicts(rx) if f in getattr(u, "members", ()))
        self.assertEqual(line.target, f"line@437375000Hz@{CH}", "two more SX1268 products share 437.375 MHz")
        self.assertEqual(line.status, "FAIL")
        self.assertIn(f"FP-RX line@437375000Hz@{CH}: FAIL with no exception", "\n".join(fp.check(b, [], rx, [])))

    def test_rail_filter_moves_the_437_5_mhz_ripple_products(self):
        def no_filter(raw):
            for m in raw["mixer"]:
                for i in m["inputs"] if m["id"] in ("sx1268", "w5500") else []:
                    if i["aggressor"] in ("buck_3v3", "buck_3v3_freerun"):
                        i["injection_db"]["iv"] = [40, 50, 60]
            raw["decision"] = [d for d in raw["decision"] if d["id"] != "D6"]

        def line(units):
            return next(u for u in units if u.target == f"line@437500000Hz@{CH500}")
        b = board(mutate=no_filter)
        bare = line(fp.verdicts(findings_of(b, [p for x in b.mixers if x.id in ("sx1268", "w5500")
                                                for p in fp.mixer_products(x, b)])))
        filtered = line(committed()[2])
        self.assertEqual({f.product.id for f in filtered.members},
                         {"tcxo*14-buck_3v3*7[sx1268]", "eth_10*43+buck_3v3*5[w5500]"})
        self.assertEqual(bare.status, "AT RISK")
        self.assertEqual(filtered.status, "PASS")
        self.assertAlmostEqual(filtered.margin.typ - bare.margin.typ, 20.3, delta=0.1,
                               msg="typical +20 dB filter on both ripple products, power sum of the pair")

    def test_boot_state_blocks_once_it_receives(self):
        def receive_in_boot(raw):
            raw["operating_state"][1].update(receive=True, decision="")
            raw["decision"] = [d for d in raw["decision"] if d["id"] != "D5"]
        blocked = problems(board(mutate=receive_in_boot))
        self.assertTrue(blocked)
        self.assertTrue(all("buck_3v3_freerun" in p for p in blocked), blocked[:3])


class MixerModel(unittest.TestCase):
    PAIR = (clock("mix_a", 200e6, iso=(40, 50, 60))
            + clock("mix_b", 237.4e6, iso=(40, 50, 60)))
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
        b = board(clock("im_a", 300e6, iso=(10, 10, 10)) + clock("im_b", 162.6e6, iso=(10, 10, 10)))
        f = findings_for(b, "im_a*2-im_b*1[lna]")[CH]
        self.assertAlmostEqual(f.product.freq.typ, 437.4e6, delta=1, msg="2 x 300 - 162.6")
        self.assertAlmostEqual(f.product.level.typ, -7.66, delta=0.01,
                               msg="2 P(300 MHz) + P(162.6 MHz) - 2 IIP3 = 3 x (16.448 - isolation 10) - 27 beats the "
                                   "IIP2 route (4.92 - 10) + (16.45 - 10) - 23.5 = -22.1")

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
        b = board(clock("hx_a", 9.375e6) + clock("hx_b", fb)
                  + mixer("seed_mix", {"hx_a": ZERO, "hx_b": ZERO}))
        f = findings_for(b, "hx_a*12+hx_b*13[seed_mix]")[CH]
        self.assertEqual(f.offset.lo, 0, "12 x 9.375 + 13 x 24.9923 = 437.400 MHz")
        self.assertAlmostEqual(f.product.level.typ, -6.01 - 30, delta=0.01,
                               msg="weaker is hx_b*13: c = 3.3 / (pi 6.5) / (pi 324.9e6 1e-9) = 0.158 V = -6.01 dBm; loss 30")

    def test_difference_product_on_channel_fails_whichever_clock_is_higher(self):
        b = board(clock("mix_lo", 237.4e6) + clock("mix_hi", 674.8e6)
                  + mixer("seed_mix", {"mix_lo": ZERO, "mix_hi": ZERO}))
        f = findings_for(b, "mix_hi*1-mix_lo*1[seed_mix]")[CH]
        self.assertAlmostEqual(f.product.freq.typ, 437.4e6, delta=1)
        self.assertEqual(f.status, "FAIL")

    def test_mixing_product_with_an_unpinned_comb_has_no_typical_offset(self):
        b = board(clock("comb", (1.0e6, 1.5e6, 2.0e6)) + clock("pin", 25e6)
                  + mixer("seed_mix", {"comb": ZERO, "pin": ZERO}), drop_lna)
        f = findings_for(b, "comb*8+pin*17[seed_mix]")[CH]
        self.assertFalse(f.product.pinned, "comb*8 spans 8..16 MHz, wider than its 1.5 MHz spacing; pin*17 alone is pinned")
        self.assertEqual(f.offset.typ, f.offset.lo)

    def test_signals_in_disjoint_operating_states_never_mix(self):
        def scope_and_drop_lna(raw):
            drop_lna(raw)
            if aggressor(raw, "st_b").get("states") == ["boot"]:
                decision(raw, "D5")["scopes"].append("st_b")

        def pair(states_b):
            return board(clock("st_a", 200e6, states=["run"])
                         + clock("st_b", 237.4e6, states=states_b)
                         + mixer("seed_mix", {"st_a": ZERO, "st_b": ZERO}), scope_and_drop_lna)
        self.assertEqual(findings_for(pair(["boot"]), "st_a*1+st_b*1[seed_mix]"), {}, "run and boot never coexist")
        self.assertTrue(findings_for(pair(["run"]), "st_a*1+st_b*1[seed_mix]"))

    def test_mixing_product_listed_when_only_its_worst_corner_reaches_the_threshold(self):
        b = board(self.PAIR + mixer("seed_mix", {"mix_a": ZERO, "mix_b": ZERO}, loss=(20, 100, 110), out_iso=(60, 70, 80)),
                  drop_lna)
        f = findings_for(b, "mix_a*1+mix_b*1[seed_mix]")[CH]
        self.assertEqual(f.status, "AT RISK",
                         "worst 16.45 - 20 - 60 = -63.6 dBm reaches -128.65; typical 16.45 - 100 - 70 = -153.6 does not")

    def test_harmonics_are_searched_past_any_fixed_order(self):
        f = findings_for(board(clock("h70", 437.4e6 / 70, ppm=1)), "h70*70")[CH]
        self.assertEqual(f.offset.lo, 0, "70 x 6.2486 MHz = 437.400 MHz")
        self.assertIn("sysclk*7-xtal_mcu*51[rp2354a]", {f.product.id for f in committed()[1]},
                      "xtal_mcu harmonic 51 was beyond the old max_harmonic 50")

    def test_max_harmonic_is_refused(self):
        with self.assertRaisesRegex(fp.BoardError, "max_harmonic is gone"):
            board(mutate=lambda raw: aggressor(raw, "tcxo").update(max_harmonic=20))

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
        b = board(clock("comb", (0.5e6, 1.2e6, 2.2e6)) + clock("pin", 438e6 / 20))
        f = findings_for(b, "comb*300")[CH]
        self.assertEqual(f.product.freq.typ, 380e6, "300 x 1.2 MHz = 360 MHz, clipped to the span")
        self.assertEqual((f.offset.lo, f.offset.typ), (0, 0), "300 x [0.5, 2.2] MHz covers the channel")
        self.assertEqual(f.rejection.typ, 0, "typ SAW is the minimum over 380..500 MHz, 0 in the passband")
        pinned = findings_for(b, "pin*20")[CH]
        self.assertAlmostEqual(pinned.offset.typ, 600e3, delta=1, msg="a pinned harmonic keeps its own typical offset")

    def test_pinned_and_unpinned_products_on_one_interval_keep_their_own_offsets(self):
        b = board(clock("loose", (21.4e6, 21.9e6, 22.9e6)) + clock("tight", (42.8e6, 43.8e6, 45.8e6)))
        got = {f.product.id: f for f in findings_of(b, fp.own_products(b)) if f.window.id == CH}
        loose, tight = got["loose*20"], got["tight*10"]
        self.assertEqual((loose.product.freq.lo, loose.product.freq.hi), (tight.product.freq.lo, tight.product.freq.hi),
                         "both span 428..458 MHz")
        self.assertFalse(loose.product.pinned, "20 x 1.5 MHz spread = 30 MHz >= 21.9 MHz spacing")
        self.assertTrue(tight.product.pinned, "10 x 3 MHz spread = 30 MHz < 43.8 MHz spacing")
        self.assertEqual(loose.offset.typ, 0, "unpinned: typical offset is the nearest, the interval covers the channel")
        self.assertAlmostEqual(tight.offset.typ, 600e3, delta=1, msg="pinned: 438.0 - 437.4 MHz")

    def test_spur_at_450_mhz_gets_saw_rejection(self):
        def flat_saw(raw):
            raw["rejection"]["saw"]["points"] = [[0.3e6, 0, 0, 0], [1000e6, 0, 0, 0]]
        seed = clock("s450", 450e6 / 20, ppm=1)
        with_saw = findings_for(board(seed), "s450*20")[CH]
        without = findings_for(board(seed, flat_saw), "s450*20")[CH]
        self.assertAlmostEqual(with_saw.margin.typ - without.margin.typ, 27, delta=0.5)
        self.assertAlmostEqual(with_saw.margin.lo - without.margin.lo, 17, delta=0.5)


class Scoping(unittest.TestCase):
    def test_moving_an_aggressor_into_boot_only_fails_parse(self):
        with self.assertRaisesRegex(fp.BoardError, "aggressor spi_sx: lives only in states without receive \\(boot\\)"):
            board(mutate=lambda raw: aggressor(raw, "spi_sx").update(states=["boot"]))

    def test_deleting_the_decision_a_state_names_fails_parse(self):
        def drop_d5(raw):
            raw["decision"] = [d for d in raw["decision"] if d["id"] != "D5"]
        with self.assertRaisesRegex(fp.BoardError, "operating_state boot: names decision 'D5', which is not declared"):
            board(mutate=drop_d5)

    def test_state_without_receive_must_name_a_decision(self):
        with self.assertRaisesRegex(fp.BoardError, "operating_state boot: .* the decision that makes it true"):
            board(mutate=lambda raw: raw["operating_state"][1].pop("decision"))

    def test_scopes_must_name_exactly_the_aggressors_living_only_there(self):
        with self.assertRaisesRegex(fp.BoardError, "decision D5: scopes 'tcxo'"):
            board(mutate=lambda raw: decision(raw, "D5")["scopes"].append("tcxo"))

    def test_decision_why_must_not_be_empty(self):
        with self.assertRaisesRegex(fp.BoardError, "decision D5: .*must not be empty"):
            board(mutate=lambda raw: decision(raw, "D5").update(why=" "))

    def test_a_pair_that_shares_only_boot_needs_a_scoped_aggressor(self):
        def second_receive_state(raw):
            raw["operating_state"].append({"id": "run2", "receive": True, "description": "test"})
        extra = (clock("s_a", 200e6, states=["run", "boot"])
                 + clock("s_b", 237.4e6, states=["run2", "boot"]))
        with self.assertRaisesRegex(fp.BoardError, "mixer lna: s_a and s_b share only states without receive"):
            board(extra, second_receive_state)

    def test_half_filled_approval_is_rejected(self):
        for fields in ({"approved_by": "Michael"}, {"approved_by": "Michael", "approved_on": "2026-12-24"},
                       {"approved_fingerprint": "0" * 64}):
            with self.subTest(fields), self.assertRaisesRegex(fp.BoardError, "are set together or all left empty"):
                board(mutate=lambda raw: decision(raw, "D5").update(fields))

    def test_unapproved_scoping_decision_is_pending_with_the_findings_it_scopes(self):
        b, findings, _ = committed()
        scoped = [f for f in findings if not f.receive]
        self.assertTrue(scoped)
        self.assertTrue(all("buck_3v3_freerun" in f.product.sources for f in scoped))
        d5 = next(p for p in fp.pending(b, findings) if p.startswith("D5:"))
        self.assertIn(f"Scopes buck_3v3_freerun to states without receive: {len(scoped)} findings", d5)
        self.assertEqual(problems(b), [], "pending approval does not block")

        approved = board(mutate=approve("D5"))
        self.assertFalse([p for p in fp.pending(approved, findings) if p.startswith("D5:")])


USB_ON_CHANNEL = "sysclk*3-clk_usb*1[rp2354a]"


def receive_state_split(raw):
    raw["operating_state"].append({"id": "run2", "receive": True, "description": "test"})
    for a in raw["aggressor"]:
        a["states"] = ["run2"] if a["name"] == "clk_usb" else a.get("states", ["run", "boot"])


def boot_scope_widened(raw):
    aggressor(raw, "clk_usb")["states"] = ["boot"]
    decision(raw, "D5")["scopes"].append("clk_usb")


def new_state_new_decision(raw):
    aggressor(raw, "clk_usb")["states"] = ["usbonly"]
    raw["operating_state"].append({"id": "usbonly", "receive": False, "description": "test", "reason": "test",
                                   "decision": "D9"})
    raw["decision"].append({"id": "D9", "statement": "x", "why": "x", "source": "x", "guard": "x",
                            "requires": [{"path": "channel", "length": 1}], "scopes": ["clk_usb"],
                            "approved_by": "", "approved_on": "", "approved_fingerprint": ""})


def mixer_input_dropped(raw):
    rp = next(m for m in raw["mixer"] if m["id"] == "rp2354a")
    rp["inputs"] = [i for i in rp["inputs"] if i["aggressor"] != "clk_usb"]


class EvaluationScope(unittest.TestCase):
    """Seeded FAIL: clk_usb at 12.6 MHz puts sysclk*3 - clk_usb*1, made in the RP2354A, on 437.400 MHz. Each route
    below removed it from the verdicts in round 4 without touching a level."""
    SEED = staticmethod(set_f0("clk_usb", 12.6e6))
    ROUTES = {
        "receive state split": receive_state_split,
        "D5 scopes widened": boot_scope_widened,
        "new state and decision": new_state_new_decision,
        "disabled": lambda raw: aggressor(raw, "clk_usb").update(enabled=False),
        "mixer input dropped": mixer_input_dropped,
    }

    def receive_findings(self, b):
        return [f for f in findings_for(b, USB_ON_CHANNEL).values() if f.receive]

    def test_seeded_product_fails_on_channel(self):
        self.assertEqual({f.status for f in self.receive_findings(board(mutate=self.SEED))}, {"FAIL"})

    def test_each_silencing_route_fails_parse_until_d0_changes(self):
        for name, route in self.ROUTES.items():
            with self.subTest(name):
                with self.assertRaisesRegex(fp.BoardError, "decision D0.requires\\[0\\]: evaluation_scope hashes to "
                                            "[0-9a-f]{64}, the decision requires sha256"):
                    fp.parse_board(edited(mutate=chain(self.SEED, route)))
                self.assertEqual(self.receive_findings(board(mutate=chain(self.SEED, route))), [],
                                 "with D0 updated the route does silence the product, so D0 is what stops it")

    def test_mode_span_and_kind_are_in_the_pinned_scope(self):
        edits = {
            "mode deleted": lambda raw: raw.update(mode=raw["mode"][:1]),
            "span narrowed": lambda raw: raw["analysis"].update(span_hz=[436e6, 437e6]),
        }
        for name, edit in edits.items():
            with self.subTest(name):
                with self.assertRaisesRegex(fp.BoardError, "decision D0.requires\\[0\\]: evaluation_scope hashes to "):
                    fp.parse_board(edited(mutate=edit))
        raw = edited()
        before = fp.scope_digest(raw)
        aggressor(raw, "clk_usb").update(kind="broadband")
        self.assertNotEqual(fp.scope_digest(raw), before, "an aggressor's kind is part of the pinned scope")
        raw = edited()
        raw["mixer"][0]["law"] = "intercept" if raw["mixer"][0]["law"] != "intercept" else "switching"
        self.assertNotEqual(fp.scope_digest(raw), before, "a mixer's law is part of the pinned scope")
        raw = edited(mutate=lambda r: r["mode"][0].update(bw_hz=r["mode"][0]["bw_hz"] * 40))
        self.assertNotEqual(fp.scope_digest(raw), before, "a mode's bandwidth is part of the pinned scope")

    def test_d0_approval_lapses_when_the_scope_changes(self):
        signed = board(mutate=approve("D0"))
        self.assertTrue(signed.decisions["D0"].approved)
        moved = board(mutate=chain(approve("D0"), receive_state_split))
        self.assertTrue(moved.decisions["D0"].lapsed)
        self.assertTrue(next(p for p in fp.pending(moved, []) if p.startswith("D0:"))
                        .startswith("D0: approval lapsed: content changed (signed by test approver on 2026-12-24)."))

    def test_scope_table_draws_the_surface(self):
        committed_md = "\n".join(fp.scope_section(committed()[0]))
        self.assertIn("| boot | no | D5 | ", committed_md)
        self.assertIn("Disabled aggressors: none.", committed_md)
        self.assertIn("Aggressors scoped to states without receive: D5: buck_3v3_freerun.", committed_md)
        self.assertRegex(committed_md, "\\| rp2354a \\| [^|]*clk_usb")
        split = "\n".join(fp.scope_section(board(mutate=receive_state_split)))
        self.assertIn("| run2 | yes |  | clk_usb |", split)
        dropped = "\n".join(fp.scope_section(board(mutate=chain(
            mixer_input_dropped, lambda raw: aggressor(raw, "vco_usb").update(enabled=False)))))
        self.assertIn("Disabled aggressors: vco_usb.", dropped)
        self.assertNotRegex(dropped, "\\| rp2354a \\| [^|]*clk_usb")

    def test_default_states_written_out_keep_the_digest(self):
        raw = edited()
        before = fp.scope_digest(raw)
        for a in raw["aggressor"]:
            a.setdefault("states", ["run", "boot"])
            a.setdefault("enabled", True)
        self.assertEqual(fp.scope_digest(raw), before)

    def test_board_without_d0_pinning_the_scope_fails_parse(self):
        def drop_d0(raw):
            raw["decision"] = [d for d in raw["decision"] if d["id"] != "D0"]

        def weaker_pin(raw):
            decision(raw, "D0")["requires"] = [{"path": "operating_state[run].receive", "equals": True}]
        for edit in (drop_d0, weaker_pin):
            with self.subTest(edit.__name__), self.assertRaisesRegex(fp.BoardError, "decision D0 must pin the evaluation scope"):
                fp.parse_board(edited(mutate=edit))

    def test_print_scope_digest_prints_what_d0_requires_even_when_it_differs(self):
        want = decision(edited(), "D0")["requires"][0]["sha256"]
        got = subprocess.run([sys.executable, str(SCRIPT), "--print-scope-digest"], capture_output=True, text=True)
        self.assertEqual(got.stdout.strip(), want)
        text = BASE.replace('part = "RP2354A clk_usb"\nenabled = true', 'part = "RP2354A clk_usb"\nenabled = false')
        self.assertNotEqual(text, BASE)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "board.toml"
            path.write_text(text)
            got = subprocess.run([sys.executable, str(SCRIPT), "--board", str(path), "--print-scope-digest"],
                                 capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(got.stdout.strip(), fp.scope_digest(tomllib.loads(text)))
        self.assertNotEqual(got.stdout.strip(), want)

    def test_enabled_must_be_true_or_false(self):
        with self.assertRaisesRegex(fp.BoardError, "enabled must be true or false"):
            board(mutate=lambda raw: aggressor(raw, "clk_usb").update(enabled="false"))


class Approval(unittest.TestCase):
    def test_approval_holds_while_the_content_is_unchanged(self):
        b = board(mutate=approve("D5"))
        self.assertTrue(b.decisions["D5"].approved)
        self.assertFalse([p for p in fp.pending(b, []) if p.startswith("D5:")])
        self.assertIn("| test approver, 2026-12-24 |", "\n".join(fp.decision_section(b)))

    def test_approval_lapses_when_statement_why_or_requires_change(self):
        edits = {
            "statement": lambda raw: decision(raw, "D5").update(statement="The SX1268 may receive at any time."),
            "why": lambda raw: decision(raw, "D5").update(why="edited"),
            "requires": lambda raw: decision(raw, "D5")["requires"].pop(),
        }
        for name, edit in edits.items():
            with self.subTest(name):
                b = board(mutate=chain(approve("D5"), edit))
                self.assertFalse(b.decisions["D5"].approved)
                d5 = next(p for p in fp.pending(b, []) if p.startswith("D5:"))
                self.assertTrue(d5.startswith("D5: approval lapsed: content changed"), d5)
                self.assertIn("| approval lapsed: content changed |", "\n".join(fp.decision_section(b)))

    def test_fingerprint_covers_scopes(self):
        d5 = decision(edited(), "D5")
        self.assertNotEqual(fp.decision_fingerprint(d5), fp.decision_fingerprint(dict(d5, scopes=[])))

    def test_fingerprint_must_be_a_sha256_digest(self):
        with self.assertRaisesRegex(fp.BoardError, "approved_fingerprint must be a sha256 hex digest"):
            board(mutate=lambda raw: decision(raw, "D5").update(approved_by="x", approved_on="2026-12-24",
                                                                 approved_fingerprint="yes"))


class Headroom(unittest.TestCase):
    def test_coherent_headroom_is_bounded_to_0_to_40_db(self):
        for value in (-1, 40.5, 200, True):
            with self.subTest(value), self.assertRaisesRegex(fp.BoardError, "from 0 to 40 dB"):
                board(mutate=lambda raw: raw["analysis"].update(coherent_headroom_db=value))
        for value in (0, 40):
            with self.subTest(value):
                self.assertEqual(board(mutate=lambda raw: raw["analysis"].update(coherent_headroom_db=value))
                                 .coherent_headroom, value)


class ReceiverSigns(unittest.TestCase):
    def test_negative_tolerances_and_bandwidths_are_refused(self):
        def iv(v):
            return {"iv": [v, v, v], "src": "EST: test", "measure": "none"}
        edits = {
            "tcxo_ppm": lambda raw: raw["receiver"].update(tcxo_ppm=iv(-2000)),
            "doppler_hz": lambda raw: raw["receiver"].update(doppler_hz=iv(-8e5)),
            "protection_db": lambda raw: raw["receiver"].update(protection_db=iv(-20)),
        }
        for name, edit in edits.items():
            with self.subTest(name), self.assertRaisesRegex(fp.BoardError, f"receiver.{name} must be >= 0"):
                board(mutate=edit)
        with self.assertRaisesRegex(fp.BoardError, "bw_hz must be a positive number"):
            board(mutate=lambda raw: raw["mode"][0].update(bw_hz=float("nan")))


class Requirements(unittest.TestCase):
    CASES = {
        "D1": lambda raw: aggressor(raw, "spi_sx")["f0_hz"].update(nominal=9.375e6),
        "D1 sysclk": lambda raw: aggressor(raw, "sysclk")["f0_hz"].update(nominal=133e6),
        "D1 allowed range": lambda raw: aggressor(raw, "spi_sx").pop("f_allowed_hz"),
        "D2": lambda raw: aggressor(raw, "spi_w5500")["f0_hz"].update(nominal=25e6),
        "D3": lambda raw: aggressor(raw, "buck_sync")["f0_hz"].update(nominal=1.4e6),
        "D3 part": lambda raw: aggressor(raw, "buck_3v3").update(part="LMR33630"),
        "D3 RT": lambda raw: aggressor(raw, "buck_3v3_freerun").update(rt_ohm=100e3),
        "D4": lambda raw: raw["channel"].append({"id": "437.485", "freq_hz": 437.485e6}),
        "D4 frequency": lambda raw: raw["channel"][0].update(freq_hz=437.5e6),
        "D5": lambda raw: aggressor(raw, "buck_3v3_freerun").update(states=["run", "boot"]),
        "D6": lambda raw: raw["mixer"][1]["inputs"][2]["injection_db"].update(iv=[40, 50, 60]),
    }

    def test_each_decision_refuses_a_board_that_breaks_it(self):
        for case, edit in self.CASES.items():
            with self.subTest(case), self.assertRaisesRegex(fp.BoardError, f"decision {case.split()[0]}\\.requires"):
                board(mutate=edit)

    def test_malformed_or_unresolved_paths_fail_parse(self):
        for path, why in (("aggressor[spi_sx]..f0_hz", "malformed"), ("aggressor[spi_sx] f0_hz", "malformed"),
                          ("aggressor[spi_nope].f0_hz", "matches 0 entries"), ("receiver.nf_db.bogus", "no 'bogus'"),
                          ("", "malformed")):
            def edit(raw, path=path):
                decision(raw, "D2")["requires"][0]["path"] = path
            with self.subTest(path), self.assertRaisesRegex(fp.BoardError, f"decision D2.requires\\[0\\]: .*{why}"):
                board(mutate=edit)

    def test_selector_matching_two_entries_fails_parse(self):
        def twice(raw):
            raw["probe"] = [{"id": "x"}, {"name": "x"}]
            decision(raw, "D2")["requires"].append({"path": "probe[x].id", "equals": "x"})
        with self.assertRaisesRegex(fp.BoardError, "\\[x\\] matches 2 entries, not 1"):
            board(mutate=twice)

    def test_requirement_needs_exactly_one_op(self):
        def two_ops(raw):
            decision(raw, "D2")["requires"][0]["contains"] = "x"
        with self.assertRaisesRegex(fp.BoardError, "one op"):
            board(mutate=two_ops)

    def test_free_form_fixes_field_is_gone(self):
        with self.assertRaisesRegex(fp.BoardError, "unknown keys \\['fixes'\\]"):
            board(mutate=lambda raw: decision(raw, "D1").update(fixes=["aggressor[spi_sx].f0_hz"]))

    def test_equals_keeps_true_apart_from_1(self):
        self.assertFalse(fp.same(True, 1))
        self.assertTrue(fp.same(15e6, 15000000))


class CoincidentLines(unittest.TestCase):
    # c = 2 x 3.3 x 0.5 / (pi 20 0.5) / (pi 437.4e6 1e-9) = 0.0764 V: level hi -12.33 dBm, typ (2 V) -16.68 dBm.
    # Isolation lo 119.32 puts one product's worst margin at -128.65 - (-12.33 - 119.32) = +3.00 dB.
    @staticmethod
    def twins(n, iso=(119.32, 130, 140), ppm=0):
        return "".join(clock(f"twin{i}", 437.4e6 / 20, ppm=ppm, amplitude=(1, 2, 3.3), iso=iso) for i in range(n))

    def lines(self, b):
        return {u.target: u for u in fp.verdicts(findings_of(b, fp.own_products(b))) if isinstance(u, fp.Coincident)}

    def test_two_equal_lines_add_6_db_worst_and_3_db_typical(self):
        b = board(self.twins(2))
        alone = findings_for(b, "twin0*20")[CH]
        self.assertAlmostEqual(alone.margin.lo, 3.00, delta=0.01)
        self.assertEqual(alone.status, "PASS")
        line = self.lines(b)[f"line@437400000Hz@{CH}"]
        self.assertEqual({f.product.id for f in line.members}, {"twin0*20", "twin1*20"})
        self.assertAlmostEqual(line.margin.lo, 3.00 - 6.02, delta=0.01, msg="voltages add: 20 log10(2)")
        self.assertAlmostEqual(line.margin.typ, alone.margin.typ - 3.01, delta=0.01, msg="powers add: 10 log10(2)")
        self.assertEqual(line.status, "AT RISK")

    def test_a_line_that_fails_only_combined_blocks(self):
        # Typical alone: -127.12 - (-16.68 - 112.44) = +2.00 dB. Three in power: 2.00 - 4.77 = -2.77 dB.
        b = board(self.twins(3, iso=(105, 112.44, 140)))
        own = findings_of(b, fp.own_products(b))
        self.assertTrue(all(f.status != "FAIL" for f in own if f.product.sources[0].startswith("twin")))
        line = self.lines(b)[f"line@437400000Hz@{CH}"]
        self.assertAlmostEqual(line.margin.typ, -2.77, delta=0.01)
        self.assertEqual(line.status, "FAIL")
        self.assertIn(f"FP-RX line@437400000Hz@{CH}: FAIL with no exception", "\n".join(fp.check(b, [], own, [])))

    def test_a_sub_ppm_nudge_does_not_split_a_failing_line(self):
        iso = (105, 112.44, 140)
        nudged = "".join(clock(f"twin{i}", 437.4e6 / 20 + 0.1 * i, ppm=30, amplitude=(1, 2, 3.3), iso=iso)
                         for i in range(3))
        b = board(nudged)
        own = findings_of(b, fp.own_products(b))
        blocking = "\n".join(fp.check(b, [], own, []))
        self.assertIn("FAIL with no exception", blocking, "twins 2 and 4 Hz apart at the product, inside +-13 kHz")
        line = self.lines(b)[f"line@437400000Hz@{CH}"]
        self.assertEqual({f.product.id for f in line.members}, {"twin0*20", "twin1*20", "twin2*20"})
        self.assertEqual(line.status, "FAIL")

    def test_unpinned_products_stand_alone(self):
        b = board(clock("comb_a", (1.0e6, 1.5e6, 2.0e6))
                  + clock("comb_b", (1.0e6, 1.5e6, 2.0e6)), drop_lna)
        self.assertFalse([u for u in self.lines(b).values() if "comb_a" in u.sources])

    def test_lines_a_few_hz_apart_do_not_add(self):
        b = board(clock("twin0", 437.4e6 / 20, ppm=0) + clock("twin1", (437.4e6 + 40) / 20, ppm=0))
        twins = {"twin0*20", "twin1*20"}
        self.assertFalse([u for u in self.lines(b).values() if twins & {f.product.id for f in u.members}],
                         "40 Hz apart at the product: two lines, not one")


class BoardOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board, cls.findings, cls.units = committed()

    def test_headline_counts_every_aggressor_including_the_scoped_one(self):
        md = fp.render_markdown(self.board, self.findings, self.units, fp.tx_findings(self.board), [])
        head = md.splitlines()[2]
        counts = [int(x) for x in re.findall(r"[🟢🟡🔴⚪] (\d+)", head.split("TX harmonics")[0])]
        disabled = int(re.search(r"(\d+) disabled", head).group(1))
        self.assertEqual(sum(counts) + disabled, len(self.board.aggressors), head)
        self.assertIn("⚪ 1 scoped to states without receive", head)
        self.assertIn("\n".join(fp.scope_section(self.board)), md, "results.md draws the evaluation scope")

    def test_check_lists_pending_approvals_and_passes(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])
        self.assertIn("Pending approval (review, not blocking):", result.stdout)
        self.assertIn("  D5: ", result.stdout)

    def test_a_board_without_any_mixer_fails_parse(self):
        for edit, why in ((lambda raw: raw.pop("mixer"), "board: missing 'mixer'"),
                          (lambda raw: raw.update(mixer=[]), "declare at least one \\[\\[mixer\\]\\]")):
            with self.subTest(why), self.assertRaisesRegex(fp.BoardError, why):
                fp.parse_board(edited(mutate=edit))


class TxHarmonics(unittest.TestCase):
    def test_removing_the_lpf_fails_the_second_harmonic(self):
        def no_lpf(raw):
            raw["tx"]["lpf_rejection_db"]["points"] = [[400e6, 0, 0, 0], [5000e6, 0, 0, 0]]
        tx = {t.id: t for t in fp.tx_findings(board(mutate=no_lpf))}
        self.assertEqual(tx["437.400*2"].status, "FAIL")


@functools.cache
def seeded():
    """The committed board plus a clock whose 20th harmonic sits on the channel, evaluated once."""
    b = board(SEED_20TH)
    return b, fp.rx_findings(b), fp.tx_findings(b)


def exceptions_for(b, rx, tx):
    """One exception per blocking verdict, as an approver would write them."""
    return [{"check": u.check, "target": u.target, "reason": "test", "approver": "test", "date": "2026-12-22",
             "fingerprint": fp.fingerprint(b, u)}
            for u in [u for u in fp.verdicts(rx) if u.receive] + tx if u.status == "FAIL"]


class Exceptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seeded, cls.rx, cls.tx = seeded()
        cls.excs = exceptions_for(cls.seeded, cls.rx, cls.tx)

    def test_matching_exception_suppresses_and_edit_makes_it_stale(self):
        self.assertTrue(fp.check(self.seeded, [], self.rx, self.tx))
        self.assertEqual(fp.check(self.seeded, self.excs, self.rx, self.tx), [])
        moved = board(clock("seed", 437.4e6 / 20 + 100))
        stale = [p for p in fp.check(moved, self.excs, findings_of(moved, fp.own_products(moved)), [])
                 if p.startswith("FP-RX seed*20@")]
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
        units = fp.verdicts(self.rx)
        passing = next(u for u in units if isinstance(u, fp.Finding) and u.receive and u.status == "PASS")
        line = next(u for u in units if isinstance(u, fp.Coincident))
        member = line.members[0]
        excs = self.excs + [dict(self.excs[0], target=t)
                            for t in ("nope@437.400/SF8-BW125", passing.target, member.target)]
        got = [p for p in fp.check(self.seeded, excs, self.rx, self.tx) if "stale" in p]
        self.assertEqual(got, ["FP-RX nope@437.400/SF8-BW125: stale exception, the target matches no finding",
                               f"FP-RX {passing.target}: stale exception, the finding is now PASS",
                               f"FP-RX {member.target}: stale exception, the product is judged on {line.target}"])


class CheckExitCode(unittest.TestCase):
    def run_check(self, board_text, exceptions_text=""):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "board.toml").write_text(board_text)
            (Path(d) / "exceptions.toml").write_text(exceptions_text)
            return subprocess.run([sys.executable, str(SCRIPT), "--board", str(Path(d) / "board.toml"),
                                   "--exceptions", str(Path(d) / "exceptions.toml"), "--check"],
                                  capture_output=True, text=True)

    def test_check_exits_1_on_a_seeded_fail_and_on_a_line_that_fails_only_combined(self):
        seed = clock("seed", 437.42e6 / 20)
        result = self.run_check(repinned_text(BASE + seed + CoincidentLines.twins(3, iso=(105, 112.44, 140))))
        self.assertEqual(result.returncode, 1, result.stdout[-2000:] + result.stderr)
        self.assertIn(f"FP-RX seed*20@{CH}: FAIL with no exception", result.stdout, "20 kHz off the twins' line")
        self.assertIn(f"FP-RX line@437400000Hz@{CH}: FAIL with no exception", result.stdout)

    def test_check_accepts_exceptions_file(self):
        excs = exceptions_for(*seeded())
        text = "".join('[[exception]]\n' + "".join(f'{k} = "{v}"\n' for k, v in e.items()) for e in excs)
        result = self.run_check(repinned_text(BASE + SEED_20TH), text)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])


if __name__ == "__main__":
    unittest.main()
