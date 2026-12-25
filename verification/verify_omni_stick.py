#!/usr/bin/env python3
"""Parametric verification of the omni radio stick requirements.

Every parameter is an interval (min, typ, max) with a source. Each check is
monotone in each of its parameters, so evaluating every min/max corner gives
the exact worst case over the whole box (interval analysis). A check is:
  PASS     worst case meets the requirement
  AT RISK  typical meets it, worst case does not
  FAIL     typical does not meet it

Run: python3 verify_omni_stick.py            (markdown table)
     python3 verify_omni_stick.py --json     (machine-readable)
Standard library only.
"""
from __future__ import annotations

import itertools
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class P:
    lo: float
    typ: float
    hi: float
    unit: str
    src: str  # "DS: ..." datasheet, "EST: ..." estimate, "MEAS: ..." measured, "SPEC: ..." standard


# ---------------------------------------------------------------- parameters
PARAMS: dict[str, P] = {
    # Link geometry and the satellite (Electra)
    "orbit_km": P(400, 400, 400, "km", "EST: ISS deploy altitude, now lower (lower helps)"),
    "sat_ptx_dbm": P(27.5, 28.5, 29.5, "dBm", "MEAS: Electra RFM98PW on bench power meter 0.7 W, +/-1 dB meter (EST)"),
    "sat_loss_db": P(0.5, 0.5, 0.5, "dB", "EST: satellite feed loss"),
    "sat_nf_db": P(6.0, 7.0, 8.0, "dB", "MEAS-ish: Electra team says RX NF ~7 dB"),
    "ant_model_db": P(-1.0, 0.0, 0.5, "dB", "EST: NEC wire model vs installed antenna (segmentation 0.4 dB, mesh 0.4 dB, feed error 0.2 dB); replaced by calibrated pattern on the mast (R-ANT-1)"),
    "t_sky_k": P(250, 350, 450, "K", "EST: suburban rooftop, ITU-R P.372 man-made noise"),
    "lora_snr_sf8_db": P(-10, -10, -10, "dB", "DS: Semtech SF8 demod SNR"),
    "lora_bw_hz": P(125e3, 125e3, 125e3, "Hz", "SPEC: Electra downlink, PCR LoRaCfg"),
    # Antenna side
    "pigtail_db": P(0.1, 0.2, 0.3, "dB", "EST: 0.3 m LMR-195 antenna jumper"),
    "stub_db": P(0.05, 0.1, 0.15, "dB", "EST: shorted lambda/4 stub + GDT"),
    "presel_db": P(0.4, 0.5, 0.8, "dB", "EST: helical / high-Q LC 430-440 MHz, to be designed"),
    "sw_il_db": P(0.2, 0.2, 0.4, "dB", "DS: QPC1022 IL 5 MHz-1 GHz 0.2 typ / 0.4 max"),
    "sw_iso_db": P(35, 39, 39, "dB", "DS: QPC1022 isolation 200 MHz-1 GHz 39 typ (min EST)"),
    "lim_db": P(0.1, 0.15, 0.3, "dB", "EST: back-to-back PIN/Schottky limiter"),
    "pabox_rx_db": P(0.9, 1.1, 1.4, "dB", "EST: 25 W PA box RX bypass J3->J2 (ARCHITECTURE.md, 1.1 dB est)"),
    # LNA TQP3M9036
    "lna_nf_db": P(0.38, 0.45, 0.75, "dB", "DS: TQP3M9036 NF 0.38 @600 MHz typ, 0.75 max @900"),
    "lna_g_db": P(18.2, 22.5, 25.0, "dB", "DS: 18.2 min @900, 22.5 typ @600; 25 max at 437 (EST)"),
    "lna_absmax_in_dbm": P(22, 22, 22, "dBm", "DS: TQP3M9036 abs max RF input"),
    "lna_vdd_ma": P(68, 68, 90, "mA", "DS: TQP3M9036 IDD 68 typ / 90 max @5 V"),
    # SAW SF2446E
    "saw_il_db": P(1.9, 1.9, 3.0, "dB", "DS: SF2446E IL 1.9 typ / 3.0 max"),
    "saw_max_in_dbm": P(10, 10, 10, "dBm", "DS: SF2446E max input power"),
    # Splitter
    "split_db": P(3.3, 3.5, 3.8, "dB", "EST: 2-way Wilkinson/LC splitter incl. 3.01 dB split"),
    # SX1268
    "sx_nf_db": P(6.0, 6.5, 8.0, "dB", "DS-derived: -124 dBm @SF7/125 boosted -> NF 6.5; range EST"),
    "sx_max_op_dbm": P(0, 0, 0, "dBm", "DS: SX1268 max input for operation (Table 3-3)"),
    "sx_ptx_dbm": P(20.5, 22.0, 22.0, "dBm", "DS: +22 dBm max @490 MHz; 437 MHz match EST -1.5 dB"),
    "sx_tx_ma": P(107, 107, 118, "mA", "DS: SX1268 IDDTX 107 mA @+22 dBm DC-DC; max EST"),
    "sx_rx_ma": P(5.3, 5.3, 6.5, "mA", "DS: SX1268 RX boosted 5.3 mA"),
    "tx_duty": P(0.0, 0.1, 0.3, "", "EST: share of time transmitting, averaged over 10 min (thermal only)"),
    "tx_match_db": P(0.5, 0.8, 1.2, "dB", "EST: SX1268 TX match + harmonic LPF"),
    # External 25 W PA box
    "pa_drive_req_dbm": P(30, 30, 30, "dBm", "DS(own): PA box ARCHITECTURE.md, J2 drive +30 dBm"),
    "pa_out_dbm": P(44, 44, 44, "dBm", "DS(own): PA box 25 W at J3"),
    # Blocker
    "blocker_dbm": P(-40, -30, -25, "dBm", "EST: 433.92 MHz key fob / LMR handheld ~10 m from mast, in SAW passband"),
    # Frequency
    "tcxo_ppm": P(0.5, 0.5, 2.0, "ppm", "DS: 0.5 ppm TCXO + aging/temperature (max EST)"),
    "lora_offset_frac": P(0.25, 0.25, 0.25, "x BW", "DS: SX126x LoRa tolerates ~BW/4 offset"),
    # Power
    "poe_out_w": P(9.0, 9.0, 9.0, "W", "DS: Silvertel Ag9905MT 9 W max at 5 V"),
    "poe_eff": P(0.75, 0.83, 0.83, "", "DS: Ag9905M 83% peak; low-load EST 75%"),
    "w5500_ma": P(128, 132, 160, "mA", "DS: W5500 128-132 mA @100M; max EST"),
    "mcu_ma": P(20, 40, 100, "mA", "EST: RP2354A at 150 MHz, both cores"),
    "misc_3v3_ma": P(10, 30, 50, "mA", "EST: TCXO 2 mA, LEDs, optional GPS 25 mA"),
    # Thermal
    "t_amb_max_c": P(40, 45, 50, "C", "EST: hot-day rooftop air"),
    "t_solar_k": P(5, 15, 25, "K", "EST: solar heating of a sealed box, white+shield 5 K, dark 25 K"),
    "box_kpw": P(5, 8, 12, "K/W", "EST: ~150x100x70 mm sealed polycarbonate box, natural convection"),
    "t_part_max_c": P(85, 85, 85, "C", "DS: SX1268, W5500, RP2354A rated -40..85 C ambient"),
    # MCU
    "grc_text_kb": P(87, 87, 87, "KB", "MEAS: GRC Rust spike 87,076 B text (V2 RP2350)"),
    "grc_bss_kb": P(14, 14, 14, "KB", "MEAS: GRC Rust spike 13,776 B bss"),
    "growth_flash_kb": P(100, 160, 260, "KB", "EST: 2nd radio, embassy-net/smoltcp, SGP4, bootloader"),
    "growth_ram_kb": P(30, 50, 90, "KB", "EST: stack 8 KB, net buffers, packet queues"),
    "mcu_flash_kb": P(2048, 2048, 2048, "KB", "DS: RP2354A 2 MB stacked flash"),
    "mcu_ram_kb": P(520, 520, 520, "KB", "DS: RP2354A 520 KB SRAM"),
    # Station cost, USD per station (excludes mast, host PC, SDR, PA box, shipping, labor)
    "c_board100": P(18, 21, 26, "$", "EST: Electra study, RX board turnkey at JLC @100 excl. PoE module"),
    "c_board10_extra": P(15, 18, 22, "$", "EST: Electra study, @10 vs @100 (JLC setup, stencil, extended-part fees)"),
    "c_tx": P(2, 3, 5, "$", "EST: QPC1022, TX match, interlock, JST-SH"),
    "c_poe": P(8.65, 9, 10, "$", "DS-price: Ag9905-LPB / LP $8.65-8.75 @100 at Mouser; MT (85 C) price unchecked, EST"),
    "c_box": P(6, 9, 14, "$", "EST: IP65 polycarbonate box + white sun shield"),
    "c_rfmisc": P(5, 7, 10, "$", "EST: bulkhead, pigtail, cable glands"),
    "c_injector": P(10, 14, 20, "$", "EST: 802.3af PoE injector"),
    "c_cable": P(8, 10, 15, "$", "EST: 15 m outdoor Cat6"),
    "c_ant_mono": P(3, 5, 8, "$", "EST: DIY quarter-wave ground plane (TinyGS style)"),
    "c_ant_qfh": P(16, 26, 40, "$", "EST: full-turn self-phased QFH: 2 JLC flex helix panels, 2 FR4 end boards + L-match, 0.55 m of 4 in PVC, radome sleeve, coax + SMA"),
}

GPIO_MAP = {  # RP2354A has 30 GPIO (DS)
    "SPI0 SCK/MOSI/MISO (2x SX1268)": 3,
    "SX1268 A: NSS, BUSY, DIO1, NRESET": 4,
    "SX1268 B: NSS, BUSY, DIO1, NRESET": 4,
    "W5500: SPI1 SCK/MOSI/MISO, CS, INT, RST": 6,
    "LNA VPD (off during TX)": 1,
    "TX_EN hardware interlock (license jumper sense)": 1,
    "PA box JST-SH: PTT, UART TX/RX": 3,
    "GPS UART RX + PPS (optional)": 2,
    "Status LEDs": 2,
}
MCU_GPIO = 30

# ---------------------------------------------------------------- physics helpers
R_E, F_HZ, K_DBW = 6371.0, 437.4e6, -228.6

# Antenna tiers from the NEC2 models in antenna/ (SIM). Each table is ground gain x tumbling-dipole
# polarisation match, as the packet quantile the tier needs: tier 1 monopole, half the packets
# (q50); tier 2 self-phased quadrifilar helix (QFH), 9 in 10 (q10). Barefoot uplink (R-UL-2) counts half
# the packets on the QFH ("cp_q50"), like tier 1. Regenerate with antenna/patterns.py.
_PATTERNS = json.loads((Path(__file__).resolve().parent / "antenna" / "patterns.json").read_text())["variants"]
ANT_VARIANT = {"mono": ("mono_mast3m_pvc", "link_q50_db"), "cp": ("qfh_mast3m", "link_q10_db"), "cp_q50": ("qfh_mast3m", "link_q50_db")}
ANT = {k: list(zip(_PATTERNS[name]["el"], _PATTERNS[name][key])) for k, (name, key) in ANT_VARIANT.items()}


def ant_db(v, ant: str, el: float) -> float:
    """Ground antenna gain x satellite polarisation match for the tier's packet quantile."""
    return interp(ANT[ant], el) + v["ant_model_db"]


def db2lin(x: float) -> float:
    return 10 ** (x / 10)


def lin2db(x: float) -> float:
    return 10 * math.log10(x)


def t_of_nf(nf_db: float) -> float:
    return 290 * (db2lin(nf_db) - 1)


def interp(table, x):
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return table[-1][1]


def slant_km(el_deg: float, h_km: float) -> float:
    e = math.radians(el_deg)
    return math.sqrt((R_E + h_km) ** 2 - (R_E * math.cos(e)) ** 2) - R_E * math.sin(e)


def fspl_db(el_deg: float, h_km: float) -> float:
    return 20 * math.log10(slant_km(el_deg, h_km) * 1e3) + 20 * math.log10(F_HZ) - 147.55


def noise_dbm(t_k: float, bw_hz: float) -> float:
    return K_DBW + lin2db(t_k) + lin2db(bw_hz) + 30


# ---------------------------------------------------------------- receive chain
def rx_chain(v, two_stage: bool, pa_inline: bool):
    """Stages from the antenna connector to one SX1268 input: (name, gain_dB, nf_dB)."""
    st = [("pigtail", -v["pigtail_db"], v["pigtail_db"])]
    if pa_inline:
        st.append(("PA box RX bypass", -v["pabox_rx_db"], v["pabox_rx_db"]))
    st += [
        ("stub+GDT", -v["stub_db"], v["stub_db"]),
        ("T/R switch", -v["sw_il_db"], v["sw_il_db"]),
        ("preselector", -v["presel_db"], v["presel_db"]),  # RX side of the switch: TX bypasses it
        ("limiter", -v["lim_db"], v["lim_db"]),
        ("LNA1", v["lna_g_db"], v["lna_nf_db"]),
        ("SAW", -v["saw_il_db"], v["saw_il_db"]),
    ]
    if two_stage:
        st.append(("LNA2", v["lna_g_db"], v["lna_nf_db"]))
    st += [("splitter", -v["split_db"], v["split_db"])]
    return st


def cascade(stages):
    f_tot, g_lin = 1.0, 1.0
    for _, g, nf in stages:
        f_tot += (db2lin(nf) - 1) / g_lin
        g_lin *= db2lin(g)
    return lin2db(f_tot), lin2db(g_lin)


def system_nf(v, two_stage, pa_inline):
    nf_chain, _ = cascade(rx_chain(v, two_stage, pa_inline) + [("SX1268", 0, v["sx_nf_db"])])
    return nf_chain


def chain_gain(v, two_stage, pa_inline):
    return cascade(rx_chain(v, two_stage, pa_inline))[1]


def dl_margin(v, el, two_stage, pa_inline, ant="cp"):
    pr = v["sat_ptx_dbm"] - v["sat_loss_db"] + ant_db(v, ant, el) - fspl_db(el, v["orbit_km"])
    t_sys = v["t_sky_k"] + t_of_nf(system_nf(v, two_stage, pa_inline))
    return pr - noise_dbm(t_sys, v["lora_bw_hz"]) - v["lora_snr_sf8_db"]


def dl_floor(v, two_stage=False, pa_inline=False):
    floor = 90.5
    for half in range(180, -1, -1):
        el = half / 2
        if dl_margin(v, el, two_stage, pa_inline) < 0:
            break
        floor = el
    return floor  # 90.5 means it never closes


def dl_min_margin(v, lo_el, hi_el, ant):
    return min(dl_margin(v, e / 2, False, False, ant) for e in range(int(2 * lo_el), int(2 * hi_el) + 1))


def stick_port_dbm(v):
    # The preselector sits on the RX side of the T/R switch, so TX skips it. TX harmonics stay
    # filtered by the low-pass filter inside the TX match (tx_match_db).
    return v["sx_ptx_dbm"] - v["tx_match_db"] - v["sw_il_db"] - v["stub_db"]


def ul_margin(v, el, eirp_port_dbm, ant="cp"):
    pr = eirp_port_dbm - v["pigtail_db"] + ant_db(v, ant, el) - fspl_db(el, v["orbit_km"]) - v["sat_loss_db"]
    t_sat = 290 + t_of_nf(v["sat_nf_db"])
    return pr - noise_dbm(t_sat, v["lora_bw_hz"]) - v["lora_snr_sf8_db"]


def pa_out(v):
    deficit = max(0.0, v["pa_drive_req_dbm"] - stick_port_dbm(v))
    return v["pa_out_dbm"] - deficit  # linear-gain assumption below compression (EST)


def station_cost(v, ant="qfh", qty=100):
    c = v["c_board100"] + v["c_tx"] + v["c_poe"] + v["c_box"] + v["c_rfmisc"] + v["c_injector"] + v["c_cable"]
    c += v["c_ant_qfh"] if ant == "qfh" else v["c_ant_mono"]
    return c + (v["c_board10_extra"] if qty == 10 else 0)


COST_P = ("c_board100", "c_tx", "c_poe", "c_box", "c_rfmisc", "c_injector", "c_cable")


def load_5v_w(v, duty=1.0):
    i33 = duty * v["sx_tx_ma"] + 2 * v["sx_rx_ma"] + v["w5500_ma"] + v["mcu_ma"] + v["misc_3v3_ma"]
    return 5.0 * (v["lna_vdd_ma"] / 1e3) + 5.0 * (i33 / 1e3)  # 3V3 from 5 V via LDO (worst case)


def heat_w(v):
    out = load_5v_w(v, v["tx_duty"])
    rf_out_w = v["tx_duty"] * db2lin(stick_port_dbm(v)) / 1e3
    return out / v["poe_eff"] - rf_out_w


def box_temp(v):
    return v["t_amb_max_c"] + v["t_solar_k"] + heat_w(v) * v["box_kpw"]


def nf_budget_db(el=15.0):
    """Largest system NF that still meets R-DL-2 (tier 2) at typical link inputs (derived requirement)."""
    v = {k: p.typ for k, p in PARAMS.items()}
    pr = v["sat_ptx_dbm"] - v["sat_loss_db"] + ant_db(v, "cp", el) - fspl_db(el, v["orbit_km"])
    n_max = pr - v["lora_snr_sf8_db"]  # noise power that gives 0 dB margin
    t_sys = db2lin(n_max - 30 - K_DBW - lin2db(v["lora_bw_hz"]))
    return lin2db(1 + (t_sys - v["t_sky_k"]) / 290)


NF_BUDGET = round(nf_budget_db(), 2)


# ---------------------------------------------------------------- requirements
@dataclass
class Check:
    rid: str
    text: str
    unit: str
    fn: Callable[[dict], float]
    params: tuple[str, ...]
    ok: Callable[[float], bool]
    limit: str


def ds(*names):
    return tuple(names)


RX_P = ds("pigtail_db", "stub_db", "presel_db", "sw_il_db", "lim_db", "lna_nf_db", "lna_g_db", "saw_il_db", "split_db", "sx_nf_db")
DL_P = RX_P + ds("sat_ptx_dbm", "t_sky_k", "ant_model_db")
UL_P = ds("sx_ptx_dbm", "tx_match_db", "sw_il_db", "stub_db", "pigtail_db", "sat_nf_db", "ant_model_db")
PWR_P = ds("lna_vdd_ma", "sx_tx_ma", "sx_rx_ma", "w5500_ma", "mcu_ma", "misc_3v3_ma")

CHECKS = [
    Check("R-DL-1", "Tier 1, monopole: worst margin for half of Electra's packets, 10 to 70 deg", "dB",
          lambda v: dl_min_margin(v, 10, 70, "mono"), DL_P, lambda x: x >= 0, ">= 0"),
    Check("R-DL-2", "Tier 2, QFH: 90% of packets decode above this elevation", "deg",
          lambda v: dl_floor(v), DL_P, lambda x: x <= 15, "<= 15"),
    Check("R-DL-2b", "Tier 2 with the 25 W PA box inline (its RX bypass ahead of the LNA)", "deg",
          lambda v: dl_floor(v, pa_inline=True), DL_P + ds("pabox_rx_db"), lambda x: x <= 15, "<= 15"),
    Check("R-RX-1", "System noise figure at the antenna connector (baseline)", "dB",
          lambda v: system_nf(v, False, False), RX_P, lambda x: x <= NF_BUDGET, f"<= {NF_BUDGET} (derived from R-DL-2)"),
    Check("R-RX-1alt", "System NF with a 2nd gain stage after the SAW (study's original chain)", "dB",
          lambda v: system_nf(v, True, False), RX_P, lambda x: x <= NF_BUDGET, f"<= {NF_BUDGET} (derived from R-DL-2)"),
    Check("R-RX-2", "In-band blocker at SX1268 input stays below its 0 dBm operating max (baseline)", "dBm",
          lambda v: v["blocker_dbm"] + chain_gain(v, False, False), ds("blocker_dbm", "pigtail_db", "stub_db", "presel_db", "sw_il_db", "lim_db", "lna_g_db", "saw_il_db", "split_db"),
          lambda x: x <= 0, "<= 0"),
    Check("R-RX-2alt", "Same blocker with a 2nd gain stage", "dBm",
          lambda v: v["blocker_dbm"] + chain_gain(v, True, False), ds("blocker_dbm", "pigtail_db", "stub_db", "presel_db", "sw_il_db", "lim_db", "lna_g_db", "saw_il_db", "split_db"),
          lambda x: x <= 0, "<= 0"),
    Check("R-TX-3", "Own TX leaking through the T/R switch into the LNA (10 dB below its +22 dBm abs max)", "dBm",
          lambda v: v["sx_ptx_dbm"] - v["tx_match_db"] - v["sw_iso_db"], ds("sx_ptx_dbm", "tx_match_db", "sw_iso_db"),
          lambda x: x <= 12, "<= 12"),
    Check("R-TX-4", "SAW input during own TX with the LNA left on (SAW max +10 dBm)", "dBm",
          lambda v: v["sx_ptx_dbm"] - v["tx_match_db"] - v["sw_iso_db"] - v["lim_db"] + v["lna_g_db"], ds("sx_ptx_dbm", "tx_match_db", "sw_iso_db", "lim_db", "lna_g_db"),
          lambda x: x <= 10, "<= 10"),
    Check("R-TX-1", "Barefoot TX power at the antenna connector", "dBm",
          stick_port_dbm, ds("sx_ptx_dbm", "tx_match_db", "sw_il_db", "stub_db"), lambda x: x >= 19, ">= 19"),
    Check("R-IF-1", "Drive delivered to the 25 W PA box J2 (needs +30 dBm)", "dBm",
          stick_port_dbm, ds("sx_ptx_dbm", "tx_match_db", "sw_il_db", "stub_db"), lambda x: x >= 29.5, ">= 29.5"),
    Check("R-UL-1", "Uplink margin at 20 deg, 90% packets, QFH, through the PA box", "dB",
          lambda v: ul_margin(v, 20, pa_out(v)), UL_P, lambda x: x >= 6, ">= 6"),
    Check("R-UL-2", "Barefoot uplink margin at 60 deg, half of packets, QFH (high passes, bench, close range)", "dB",
          lambda v: ul_margin(v, 60, stick_port_dbm(v), "cp_q50"), UL_P, lambda x: x >= 0, ">= 0"),
    Check("R-FQ-1", "Worst frequency error at the receiver as a share of LoRa's BW/4 tolerance (no Doppler correction)", "%",
          lambda v: 100 * (7.67e3 / 3e8 * F_HZ + v["tcxo_ppm"] * 1e-6 * F_HZ) / (v["lora_offset_frac"] * v["lora_bw_hz"]),
          ds("tcxo_ppm"), lambda x: x <= 50, "<= 50"),
    Check("R-PW-1", "Worst-case 5 V load as a share of the 9 W PoE module", "%",
          lambda v: 100 * load_5v_w(v) / v["poe_out_w"], PWR_P, lambda x: x <= 80, "<= 80"),
    Check("R-EN-1", "Air inside the sealed mast box on a hot sunny day (parts rated 85 C, keep 10 K margin)", "C",
          box_temp, PWR_P + ds("tx_duty", "poe_eff", "t_amb_max_c", "t_solar_k", "box_kpw", "sx_ptx_dbm", "tx_match_db", "sw_il_db", "stub_db"),
          lambda x: x <= 75, "<= 75"),
    Check("R-CO-1", "Station cost, tier 2 (QFH), run of 100", "$",
          lambda v: station_cost(v, "qfh"), COST_P + ("c_ant_qfh",), lambda x: x <= 100, "<= 100"),
    Check("R-CO-1a", "Station cost, tier 1 (monopole), run of 100", "$",
          lambda v: station_cost(v, "mono"), COST_P + ("c_ant_mono",), lambda x: x <= 100, "<= 100"),
    Check("R-CO-1alt", "Station cost, tier 2, if built 10 at a time", "$",
          lambda v: station_cost(v, "qfh", 10), COST_P + ("c_ant_qfh", "c_board10_extra"), lambda x: x <= 100, "<= 100"),
    Check("R-SW-1", "MCU flash used (GRC + growth)", "%",
          lambda v: 100 * (v["grc_text_kb"] + v["growth_flash_kb"]) / v["mcu_flash_kb"], ds("growth_flash_kb"), lambda x: x <= 50, "<= 50"),
    Check("R-SW-2", "MCU RAM used (GRC + growth)", "%",
          lambda v: 100 * (v["grc_bss_kb"] + v["growth_ram_kb"]) / v["mcu_ram_kb"], ds("growth_ram_kb"), lambda x: x <= 50, "<= 50"),
    Check("R-SW-3", "MCU GPIO used of 30", "pins",
          lambda v: float(sum(GPIO_MAP.values())), (), lambda x: x <= MCU_GPIO - 3, "<= 27"),
]


def evaluate(c: Check):
    typ = {k: p.typ for k, p in PARAMS.items()}
    v_typ = c.fn(typ)
    corners = []
    for combo in itertools.product(*[(PARAMS[n].lo, PARAMS[n].hi) for n in c.params]) if c.params else [()]:
        v = dict(typ)
        v.update(zip(c.params, combo))
        corners.append(c.fn(v))
    lo, hi = min(corners + [v_typ]), max(corners + [v_typ])
    worst = lo if c.limit.startswith(">") else hi
    status = "PASS" if c.ok(lo) and c.ok(hi) else ("AT RISK" if c.ok(v_typ) else "FAIL")
    return {"id": c.rid, "check": c.text, "unit": c.unit, "typ": round(v_typ, 2),
            "range": [round(lo, 2), round(hi, 2)], "worst": round(worst, 2), "limit": c.limit, "status": status}


def main():
    results = [evaluate(c) for c in CHECKS]
    if "--json" in sys.argv:
        print(json.dumps({"results": results, "params": {k: vars(p) for k, p in PARAMS.items()}}, indent=1))
        return
    icon = {"PASS": "🟢 PASS", "AT RISK": "🟡 AT RISK", "FAIL": "🔴 FAIL"}
    print("| ID | Check | Typical | Worst case | Limit | Result |")
    print("|---|---|---|---|---|---|")
    for r in results:
        fmt = lambda x: "never" if r["unit"] == "deg" and x > 90 else f"{x:g}"
        print(f"| {r['id']} | {r['check']} | {fmt(r['typ'])} {r['unit']} | {fmt(r['worst'])} {r['unit']} | {r['limit']} | {icon[r['status']]} |")


if __name__ == "__main__":
    main()
