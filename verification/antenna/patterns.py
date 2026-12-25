#!/usr/bin/env python3
"""Run the NEC2 antenna models with nec2c and reduce them for the link model.

    python3 verification/antenna/patterns.py           # run all variants, write out/ and patterns.json
    python3 verification/antenna/patterns.py --check   # rerun and fail if patterns.json would change
    python3 verification/antenna/patterns.py --decks   # write only the input decks (no solver needed)

Outputs, next to this file:
  out/<variant>.nec   input deck
  out/<variant>.csv   full far field: az, el, complex E_theta/E_phi, gains, axial ratio
  patterns.json       per-variant elevation summaries and the link tables
                      verify_omni_stick.py reads (committed; nightly CI reruns it)

Link reduction. Electra radiates through a dipole and tumbles, so each packet
sees a random dipole orientation. For a packet at elevation el the received
power relative to an isotropic, polarisation-matched link is

    G_ground(el, az) * G_sat(psi) * |e_ground . p_hat|^2

with e_ground the ground antenna's unit complex polarisation from NEC,
p_hat the dipole's projected field direction and psi the angle between the
dipole axis and the line of sight. The link tables hold the 50th and 10th
percentiles of that product over orientations, azimuth and a +/-2.5 deg
elevation window (tier 1 needs half the packets, tier 2 nine in ten). They
replace the old "pattern + separate fade" estimates, so polarisation is
applied once.

Standard library only; needs nec2c on PATH (Debian/Ubuntu: apt install nec2c).
"""
from __future__ import annotations

import bisect
import cmath
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import models

OUT = HERE / "out"
SUMMARY = HERE / "patterns.json"
EL_STEP, AZ_STEP = 1.0, 5.0
WINDOW_DEG = 2.5
N_ORIENT = 4000
CHI_STEP_DEG = 0.5
QUANTILES = {"q50": 0.5, "q10": 0.1}  # tier 1 needs half the packets, tier 2 nine in ten
FLOOR_DB = -60.0


def run_nec(deck: str) -> str:
    exe = shutil.which("nec2c")
    if exe is None:
        sys.exit("nec2c not found on PATH (apt install nec2c)")
    with tempfile.TemporaryDirectory() as td:
        inp, out = Path(td) / "a.nec", Path(td) / "a.out"
        inp.write_text(deck)
        subprocess.run([exe, "-i", str(inp), "-o", str(out)], check=True, capture_output=True)
        return out.read_text()


def parse(text: str):
    """Feed impedances and RP rows from nec2c output."""
    lines = text.splitlines()
    z = []
    i = next(k for k, line in enumerate(lines) if "ANTENNA INPUT PARAMETERS" in line) + 3
    while lines[i].strip():
        f = lines[i].split()
        z.append(complex(float(f[6]), float(f[7])))
        i += 1
    rows = []
    i = next(k for k, line in enumerate(lines) if "RADIATION PATTERNS" in line) + 5
    while i < len(lines) and lines[i].strip():
        f = lines[i].split()
        th, ph, total = float(f[0]), float(f[1]), float(f[4])
        em, ea, pm, pa = map(float, f[-4:])  # SENSE is blank on null rows, so index from the end
        et, ep = cmath.rect(em, math.radians(ea)), cmath.rect(pm, math.radians(pa))
        rows.append((round(90 - th, 6), ph, total, et, ep))
        i += 1
    return z, rows


def circular(total_dbi, et, ep):
    """RHCP/LHCP gain (dBic) and axial ratio (dB). RHCP = (E_t + jE_p)/sqrt2 under NEC's exp(+jwt)."""
    p = abs(et) ** 2 + abs(ep) ** 2
    if p == 0 or total_dbi < -900:
        return FLOOR_DB, FLOOR_DB, None
    er, el_ = abs(et + 1j * ep) / math.sqrt(2), abs(et - 1j * ep) / math.sqrt(2)
    g = 10 ** (total_dbi / 10)
    db = lambda x: max(FLOOR_DB, 10 * math.log10(x)) if x > 0 else FLOOR_DB
    a, b = max(er, el_), min(er, el_)
    ar = None if a - b < 1e-9 * a else 20 * math.log10((a + b) / (a - b))
    return db(g * er ** 2 / p), db(g * el_ ** 2 / p), ar


def orientations(n=N_ORIENT):
    """Deterministic, near-uniform dipole axes (Fibonacci sphere) in the (r, theta, phi) frame."""
    ga = math.pi * (3 - math.sqrt(5))
    out = []
    for k in range(n):
        ur = 1 - 2 * (k + 0.5) / n
        s = math.sqrt(1 - ur * ur)
        out.append((ur, s * math.cos(ga * k), s * math.sin(ga * k)))
    return out


def ellipticity_deg(et, ep):
    """Polarisation ellipticity angle chi: 0 linear, 45 circular (either hand)."""
    p = abs(et) ** 2 + abs(ep) ** 2
    if p == 0:
        return 0.0
    r2, l2 = abs(et + 1j * ep) ** 2 / 2, abs(et - 1j * ep) ** 2 / 2
    return math.degrees(0.5 * math.asin(min(1.0, abs(r2 - l2) / p)))


def sat_factor_tables(axes):
    """Sorted G_sat * |e . p_hat|^2 samples per ellipticity angle.

    A tumbling dipole's axis is isotropic, so the distribution depends only on
    the ground polarisation's ellipticity, not its tilt or hand. Half-wave
    dipole, 2.15 dBi.
    """
    tables = []
    n = round(45 / CHI_STEP_DEG) + 1
    for k in range(n):
        chi = math.radians(k * CHI_STEP_DEG)
        a, b = math.cos(chi), 1j * math.sin(chi)
        xs = []
        for ur, ut, up in axes:
            s2 = ut * ut + up * up
            if s2 < 1e-12:
                xs.append(0.0)
                continue
            s = math.sqrt(s2)
            xs.append(1.64 * (math.cos(math.pi / 2 * ur) / s) ** 2 * abs(a * ut / s + b * up / s) ** 2)
        tables.append(sorted(xs))
    return tables


def pooled_quantile(dirs, tables, q):
    """t such that a fraction q of (direction, orientation) pairs has G * X <= t.

    dirs: (linear total gain, ellipticity deg) per direction, equally weighted.
    """
    picked = [(g, tables[round(chi / CHI_STEP_DEG)]) for g, chi in dirs if g > 0]
    n_zero = len(dirs) - len(picked)

    def cdf(t):
        c = n_zero * 1.0
        for g, tab in picked:
            c += bisect.bisect_right(tab, t / g) / len(tab)
        return c / len(dirs)

    lo, hi = 1e-9, 100.0
    if cdf(lo) >= q:
        return 0.0
    for _ in range(50):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if cdf(mid) < q else (lo, mid)
    return hi


def mismatch_db(z: complex, z0: float = 50.0) -> float:
    g = abs((z - z0) / (z + z0))
    return 10 * math.log10(1 - g * g)


def reduce_variant(v, z, rows, tables):
    by_el: dict[float, list] = {}
    for el, az, total, et, ep in rows:
        by_el.setdefault(el, []).append((az, total, et, ep))
    els = sorted(by_el)
    summ = {"el": els, "total_mean_dbi": [], "rhcp_mean_dbic": [], "ar_worst_db": []}
    lin = lambda d: 10 ** (d / 10) if d > -900 else 0.0
    dbl = lambda x: 10 * math.log10(x) if x > 0 else FLOOR_DB
    dirs_by_el = {}
    for el in els:
        pts = by_el[el]
        tot = [p[1] for p in pts]
        circ = [circular(p[1], p[2], p[3]) for p in pts]
        ars = sorted(999.0 if c[2] is None else c[2] for c in circ)
        summ["total_mean_dbi"].append(round(dbl(sum(map(lin, tot)) / len(tot)), 1))
        summ["rhcp_mean_dbic"].append(round(dbl(sum(lin(c[0]) for c in circ) / len(circ)), 1))
        summ["ar_worst_db"].append(round(ars[-1], 1))
        dirs_by_el[el] = [(lin(t), ellipticity_deg(et, ep)) for _, t, et, ep in pts]
    # One feed: the radio sees the antenna through its feed-board match, so take realised gain into 50 ohm.
    # Several feeds: a matched hybrid/hub drives them (its error is a variant of its own).
    zm = models.matched(v.model, z[0])
    mm = mismatch_db(zm) if len(z) == 1 else 0.0
    for key, q in QUANTILES.items():
        summ[f"link_{key}_db"] = [round(dbl(pooled_quantile(
            [d for e in els if abs(e - el) <= WINDOW_DEG for d in dirs_by_el[e]], tables, q)) + mm, 1) for el in els]
    summ["mismatch_db"] = round(mm, 2)
    summ["z_ohm"] = [[round(c.real, 1), round(c.imag, 1)] for c in z]
    return summ


def csv_text(rows):
    out = ["az_deg,el_deg,e_theta_re,e_theta_im,e_phi_re,e_phi_im,gain_total_dbi,gain_rhcp_dbic,gain_lhcp_dbic,axial_ratio_db"]
    for el, az, total, et, ep in rows:
        rh, lh, ar = circular(total, et, ep)
        out.append(f"{az:g},{el:g},{et.real:.5e},{et.imag:.5e},{ep.real:.5e},{ep.imag:.5e},"
                   f"{max(FLOOR_DB, total):.2f},{rh:.2f},{lh:.2f},{'' if ar is None else f'{ar:.2f}'}")
    return "\n".join(out) + "\n"


def build():
    tables = sat_factor_tables(orientations())
    OUT.mkdir(exist_ok=True)
    result = {"f_mhz": models.F_MHZ, "el_step_deg": EL_STEP, "az_step_deg": AZ_STEP,
              "window_deg": WINDOW_DEG, "n_orientations": N_ORIENT,
              "sat_antenna": "half-wave dipole, uniformly random orientation per packet",
              "variants": {}}
    write_decks()
    for v in models.VARIANTS:
        z, rows = parse(run_nec((OUT / f"{v.name}.nec").read_text()))
        (OUT / f"{v.name}.csv").write_text(csv_text(rows))
        s = reduce_variant(v, z, rows, tables)
        result["variants"][v.name] = {"tier": v.tier, "note": v.note, "tags": list(v.tags), **s}
    return result


def write_decks():
    OUT.mkdir(exist_ok=True)
    for v in models.VARIANTS:
        (OUT / f"{v.name}.nec").write_text(models.deck(v, el_step=EL_STEP, az_step=AZ_STEP))


def main():
    if "--decks" in sys.argv:
        write_decks()
        return
    result = build()
    text = json.dumps(result, separators=(",", ":")) + "\n"
    if "--check" in sys.argv:
        if SUMMARY.read_text() != text:
            sys.exit("patterns.json is stale: run verification/antenna/patterns.py")
        print("patterns.json up to date")
        return
    SUMMARY.write_text(text)
    for name, s in result["variants"].items():
        def pick(key, d, s=s):
            return s[key][s["el"].index(d)]

        print(f"{name:20s} Z={s['z_ohm'][0]} q50/q10 @15 = {pick('link_q50_db', 15)}/{pick('link_q10_db', 15)}, "
              f"@45 = {pick('link_q50_db', 45)}/{pick('link_q10_db', 45)}, @90 = {pick('link_q50_db', 90)}/{pick('link_q10_db', 90)} dB  "
              f"AR worst@15/30/60 = {pick('ar_worst_db', 15)}/{pick('ar_worst_db', 30)}/{pick('ar_worst_db', 60)} dB")


if __name__ == "__main__":
    main()
