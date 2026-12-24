#!/usr/bin/env python3
"""Frequency plan check for the omni radio stick (ticket #16).

Do any harmonics or mixing products of the board's clocks, switchers and Ethernet land in the receive windows,
and how much isolation does the layout need to keep them out of the LNA? Also: do the TX harmonics stay under
the limit, and which allocations do they hit?

Every input is an interval with a source, read from board.toml. Status follows the house rule:
  PASS     worst corner meets the limit
  AT RISK  typical meets it, worst corner does not
  FAIL     typical misses it

Run: python3 freqplan.py [--board PATH] [--exceptions PATH] [--json] [--svg PATH] [--check]
Standard library only, Python >= 3.11.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
import re
import sys
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE_PREFIXES = ("DS:", "EST:", "MEAS:", "SPEC:")
STATUS_ORDER = {"SCOPED": -1, "PASS": 0, "AT RISK": 1, "FAIL": 2}
ICON = {"PASS": "🟢", "AT RISK": "🟡", "FAIL": "🔴", "SCOPED": "⚪"}
COL = {"lo": 1, "typ": 2, "hi": 3}


class BoardError(ValueError):
    pass


# ---------------------------------------------------------------- data shape
@dataclass(frozen=True)
class Iv:
    lo: float
    typ: float
    hi: float
    src: str = ""
    measure: str = ""


@dataclass(frozen=True)
class Table:
    points: tuple[tuple[float, float, float, float], ...]
    src: str
    measure: str = ""

    @cached_property
    def xs(self) -> list[float]:
        return [p[0] for p in self.points]

    def at(self, x: float, col: str) -> float:
        c, pts = COL[col], self.points
        i = bisect.bisect_left(self.xs, x)
        if i == 0:
            return pts[0][c]
        if i == len(pts):
            return pts[-1][c]
        p0, p1 = pts[i - 1], pts[i]
        return p0[c] + (p1[c] - p0[c]) * (x - p0[0]) / (p1[0] - p0[0])

    def extreme(self, lo: float, hi: float, col: str, fn) -> float:
        xs = [lo, hi] + [p[0] for p in self.points if lo < p[0] < hi]
        return fn(self.at(x, col) for x in xs)


@dataclass(frozen=True)
class Line:
    name: str
    f0: Iv
    amplitude: Iv
    duty: float
    rise: Iv
    max_harmonic: int
    isolation: Iv
    measure: str
    part: str
    enabled: bool
    note: str
    states: frozenset[str]


@dataclass(frozen=True)
class Broadband:
    name: str
    symbol_s: float
    power_factor: Iv
    amplitude: Iv
    rise: Iv
    isolation: Iv
    measure: str
    part: str
    enabled: bool
    note: str
    states: frozenset[str]


Aggressor = Line | Broadband


@dataclass(frozen=True)
class State:
    id: str
    receive: bool
    description: str
    reason: str


@dataclass(frozen=True)
class MixerInput:
    aggressor: str
    injection: Iv | None  # None: arrives at the aggressor's own isolation budget


Arrival = Callable[[int], Iv]  # harmonic number -> level arriving at the mixer, dBm


@dataclass(frozen=True)
class Switching:
    """Hard-switched element: the product takes the weaker arriving harmonic minus a conversion loss."""
    conversion_loss: Iv

    def level(self, a: Arrival, m: int, b: Arrival, k: int) -> Iv:
        return minus(min_iv([a(m), b(k)]), self.conversion_loss)

    def bound(self, a: Arrival, n: int, b: Arrival) -> float:
        return a(n).hi - self.conversion_loss.lo


@dataclass(frozen=True)
class Intercept:
    """Weakly nonlinear amplifier: products from the input intercepts, P_im2 = Pa + Pb - IIP2,
    P_im3 = 2 Pa + Pb - 2 IIP3."""
    iip2: Iv
    iip3: Iv

    def level(self, a: Arrival, m: int, b: Arrival, k: int) -> Iv:
        twice_iip3 = plus(self.iip3, self.iip3)
        routes = [minus(plus(a(m), b(k)), self.iip2)]
        if m % 2 == 0:
            routes.append(minus(plus(plus(a(m // 2), a(m // 2)), b(k)), twice_iip3))
        if k % 2 == 0:
            routes.append(minus(plus(plus(b(k // 2), b(k // 2)), a(m)), twice_iip3))
        return max_iv(routes)

    def bound(self, a: Arrival, n: int, b: Arrival) -> float:
        strongest_b = b(1).hi
        return max(a(n).hi + strongest_b - self.iip2.lo,
                   2 * a(math.ceil(n / 2)).hi + strongest_b - 2 * self.iip3.lo,
                   a(n).hi + 2 * strongest_b - 2 * self.iip3.lo)


Law = Switching | Intercept


@dataclass(frozen=True)
class Mixer:
    id: str
    description: str
    law: Law
    output_isolation: Iv
    inputs: tuple[MixerInput, ...]


@dataclass(frozen=True)
class Decision:
    id: str
    statement: str
    why: str
    source: str
    fixes: tuple[str, ...]
    guard: str


@dataclass(frozen=True)
class Window:
    id: str
    channel: str
    mode: str
    center: Iv
    half_width: float
    bw: float
    threshold: Iv
    if_hz: Iv
    selectivity: Table


@dataclass(frozen=True)
class Product:
    id: str
    freq: Iv
    level: Iv
    psd: bool
    sources: tuple[str, ...]
    isolation: Iv
    pinned: bool
    states: frozenset[str]
    mixer: str | None = None


@dataclass(frozen=True)
class Finding:
    product: Product
    window: Window
    offset: Iv
    level: Iv
    rejection: Iv
    margin: Iv
    required: Iv
    status: str
    receive: bool
    check: str = "FP-RX"

    @property
    def target(self) -> str:
        return f"{self.product.id}@{self.window.id}"


@dataclass(frozen=True)
class TxFinding:
    id: str
    n: int
    freq: Iv
    bands: tuple[dict, ...]
    raw: Iv
    lpf: Iv
    dbc: Iv
    dbm: Iv
    limit: Iv
    status: str
    check: str = "FP-TX"

    @property
    def target(self) -> str:
        return self.id


@dataclass(frozen=True)
class Board:
    raw: dict
    span: tuple[float, float]
    inband: tuple[float, float]
    aggressors: tuple[Aggressor, ...]
    windows: tuple[Window, ...]
    saw: Table
    image_rejection: Iv
    mixers: tuple[Mixer, ...]
    states: dict[str, State]
    decisions: tuple[Decision, ...]
    tx_power: Iv
    tx_channels: tuple[tuple[str, float], ...]
    tx_max_harmonic: int
    tx_limit: Iv
    tx_raw: Table
    tx_lpf: Table
    tcxo_ppm: Iv
    bands: tuple[dict, ...]
    assumptions: tuple[str, ...]

    @property
    def by_name(self) -> dict[str, Aggressor]:
        return {a.name: a for a in self.aggressors}

    @property
    def cutoff(self) -> float:
        """The lowest receive threshold. A product below it at the LNA input in its worst corner passes everywhere."""
        return min(w.threshold.lo for w in self.windows)


# ---------------------------------------------------------------- parsing (the only validation boundary)
def need(d: dict, key: str, where: str):
    if key not in d:
        raise BoardError(f"{where}: missing '{key}'")
    return d[key]


def parse_src(d: dict, where: str, ctx_measure: str) -> tuple[str, str]:
    src = need(d, "src", where)
    if not isinstance(src, str) or not src.startswith(SOURCE_PREFIXES):
        raise BoardError(f"{where}: src must start with one of {', '.join(SOURCE_PREFIXES)}, got {src!r}")
    measure = d.get("measure", "")
    if src.startswith("EST:") and not (measure or ctx_measure):
        raise BoardError(f"{where}: an EST needs a 'measure' naming the measurement that replaces it")
    return src, measure


def parse_iv(d, where: str, ctx_measure: str = "") -> Iv:
    if not isinstance(d, dict):
        raise BoardError(f"{where}: expected {{ iv = [lo, typ, hi], src = ... }}, got {d!r}")
    src, measure = parse_src(d, where, ctx_measure)
    if "nominal" in d:
        f, ppm = float(need(d, "nominal", where)), float(need(d, "ppm", where))
        if ppm < 0:
            raise BoardError(f"{where}: ppm must be >= 0")
        return Iv(f * (1 - ppm * 1e-6), f, f * (1 + ppm * 1e-6), src, measure)
    v = need(d, "iv", where)
    if not (isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)):
        raise BoardError(f"{where}: iv must be [lo, typ, hi], got {v!r}")
    lo, typ, hi = map(float, v)
    if not lo <= typ <= hi:
        raise BoardError(f"{where}: iv must satisfy lo <= typ <= hi, got {v!r}")
    return Iv(lo, typ, hi, src, measure)


def parse_table(d, where: str) -> Table:
    if not isinstance(d, dict):
        raise BoardError(f"{where}: expected {{ points = [[x, lo, typ, hi], ...], src = ... }}")
    src, measure = parse_src(d, where, "")
    pts = need(d, "points", where)
    if not pts or any(not (isinstance(p, list) and len(p) == 4) for p in pts):
        raise BoardError(f"{where}: points must be a non-empty list of [x, lo, typ, hi]")
    pts = tuple(tuple(float(x) for x in p) for p in pts)
    for a, b in zip(pts, pts[1:]):
        if b[0] <= a[0]:
            raise BoardError(f"{where}: x values must increase strictly, got {a[0]} then {b[0]}")
    if any(not p[1] <= p[2] <= p[3] for p in pts):
        raise BoardError(f"{where}: each point must satisfy lo <= typ <= hi")
    return Table(pts, src, measure)


def parse_states(raw, where: str, declared: dict[str, State]) -> frozenset[str]:
    if raw is None:
        return frozenset(declared)
    if not (isinstance(raw, list) and raw and all(x in declared for x in raw)):
        raise BoardError(f"{where}: states must be a non-empty list of declared operating states {sorted(declared)}, got {raw!r}")
    return frozenset(raw)


def check_allowed(d: dict, f0: Iv, where: str) -> None:
    if "f_allowed_hz" not in d:
        return
    a = d["f_allowed_hz"]
    parse_src(a, f"{where}.f_allowed_hz", "")
    lo, hi = need(a, "range", f"{where}.f_allowed_hz")
    if f0.lo < lo or f0.hi > hi:
        raise BoardError(f"{where}: f0 {f0.lo / 1e6:g}..{f0.hi / 1e6:g} MHz is outside the allowed "
                         f"{lo / 1e6:g}..{hi / 1e6:g} MHz ({a['src']})")


def common(d: dict, where: str, states: dict[str, State]) -> dict:
    measure = need(d, "measure", where)
    return dict(name=d["name"], amplitude=parse_iv(need(d, "amplitude_v", where), f"{where}.amplitude_v", measure),
                rise=parse_iv(need(d, "rise_s", where), f"{where}.rise_s", measure),
                isolation=parse_iv(need(d, "isolation_db", where), f"{where}.isolation_db", measure),
                measure=measure, part=d.get("part", ""), enabled=bool(d.get("enabled", True)), note=d.get("note", ""),
                states=parse_states(d.get("states"), where, states))


def parse_line(d: dict, where: str, states: dict[str, State]) -> Line:
    c = common(d, where, states)
    duty = float(need(d, "duty", where))
    if not 0 < duty < 1:
        raise BoardError(f"{where}: duty must be in (0, 1)")
    f0 = parse_iv(need(d, "f0_hz", where), f"{where}.f0_hz", c["measure"])
    check_allowed(d, f0, where)
    return Line(f0=f0, duty=duty, max_harmonic=int(need(d, "max_harmonic", where)), **c)


def parse_broadband(d: dict, where: str, states: dict[str, State]) -> Broadband:
    c = common(d, where, states)
    return Broadband(symbol_s=float(need(d, "symbol_s", where)),
                     power_factor=parse_iv(need(d, "power_factor", where), f"{where}.power_factor", c["measure"]), **c)


AGGRESSOR_KINDS = {"line": parse_line, "broadband": parse_broadband}


def parse_aggressor(d: dict, i: int, states: dict[str, State]) -> Aggressor:
    where = f"aggressor[{i}] {d.get('name', '?')}"
    need(d, "name", where)
    kind = need(d, "kind", where)
    if kind not in AGGRESSOR_KINDS:
        raise BoardError(f"{where}: kind must be one of {sorted(AGGRESSOR_KINDS)}, got {kind!r}")
    return AGGRESSOR_KINDS[kind](d, where, states)


def parse_state(d: dict) -> State:
    where = f"operating_state {d.get('id', '?')}"
    receive = need(d, "receive", where)
    if not isinstance(receive, bool):
        raise BoardError(f"{where}: receive must be true or false")
    reason = str(d.get("reason", "")).strip()
    if not receive and not reason:
        raise BoardError(f"{where}: a state where the radio does not receive needs a reason")
    return State(str(need(d, "id", where)), receive, str(need(d, "description", where)), reason)


MIXER_LAWS = {
    "switching": lambda d, w: Switching(parse_iv(need(d, "conversion_loss_db", w), f"{w}.conversion_loss_db")),
    "intercept": lambda d, w: Intercept(parse_iv(need(d, "iip2_dbm", w), f"{w}.iip2_dbm"),
                                        parse_iv(need(d, "iip3_dbm", w), f"{w}.iip3_dbm")),
}


def parse_mixer_input(d: dict, where: str, lines: dict[str, Line]) -> MixerInput:
    name = need(d, "aggressor", where)
    if name not in lines:
        raise BoardError(f"{where}: aggressor {name!r} is not a declared line aggressor (broadband codes do not mix)")
    return MixerInput(name, parse_iv(need(d, "injection_db", where), f"{where}.injection_db"))


def parse_mixer(d: dict, aggressors: tuple[Aggressor, ...]) -> Mixer:
    where = f"mixer {d.get('id', '?')}"
    law = need(d, "law", where)
    if law not in MIXER_LAWS:
        raise BoardError(f"{where}: law must be one of {sorted(MIXER_LAWS)}, got {law!r}")
    lines = {a.name: a for a in aggressors if isinstance(a, Line)}
    raw_inputs = need(d, "inputs", where)
    if raw_inputs == "all":
        parse_src({"src": need(d, "injection_src", where), "measure": d.get("injection_measure", "")},
                  f"{where}.injection_src", "")
        inputs = tuple(MixerInput(n, None) for n in lines)
    elif isinstance(raw_inputs, list) and raw_inputs:
        inputs = tuple(parse_mixer_input(x, f"{where}.inputs[{i}]", lines) for i, x in enumerate(raw_inputs))
    else:
        raise BoardError(f"{where}: inputs must be a non-empty list or \"all\"")
    names = [i.aggressor for i in inputs]
    if len(set(names)) != len(names):
        raise BoardError(f"{where}: an aggressor is listed twice in inputs")
    return Mixer(str(need(d, "id", where)), str(need(d, "description", where)), MIXER_LAWS[law](d, where),
                 parse_iv(need(d, "output_isolation_db", where), f"{where}.output_isolation_db"), inputs)


def resolve(raw: dict, path: str):
    """Follow a path like aggressor[spi_sx].f0_hz through the raw board, or raise."""
    obj = raw
    for key, sel in re.findall(r"([A-Za-z_0-9]+)(?:\[([^\]]*)\])?", path):
        obj = obj[key] if isinstance(obj, dict) and key in obj else None
        if sel and isinstance(obj, list):
            obj = next((x for x in obj if sel in (x.get("name"), x.get("id"))), None)
        if obj is None:
            raise BoardError(f"path {path!r} does not resolve in the board file")
    return obj


def parse_decision(d: dict, raw: dict) -> Decision:
    where = f"decision {d.get('id', '?')}"
    fields = {k: str(need(d, k, where)).strip() for k in ("id", "statement", "why", "source", "guard")}
    if not all(fields.values()):
        raise BoardError(f"{where}: id, statement, why, source and guard must not be empty")
    fixes = need(d, "fixes", where)
    if not (isinstance(fixes, list) and fixes):
        raise BoardError(f"{where}: fixes must list the board.toml fields the decision sets")
    for f in fixes:
        try:
            resolve(raw, f)
        except BoardError as e:
            raise BoardError(f"{where}: {e}") from e
    return Decision(fixes=tuple(fixes), **fields)


def noise_threshold(nf: Iv, protection: Iv, bw: float) -> Iv:
    def floor(n: float) -> float:
        return -174 + 10 * math.log10(bw) + n

    return Iv(floor(nf.lo) - protection.hi, floor(nf.typ) - protection.typ, floor(nf.hi) - protection.lo)


def parse_windows(raw: dict) -> tuple[Window, ...]:
    rx = need(raw, "receiver", "board")
    nf = parse_iv(need(rx, "nf_db", "receiver"), "receiver.nf_db")
    protection = parse_iv(need(rx, "protection_db", "receiver"), "receiver.protection_db")
    doppler = parse_iv(need(rx, "doppler_hz", "receiver"), "receiver.doppler_hz")
    ppm = parse_iv(need(rx, "tcxo_ppm", "receiver"), "receiver.tcxo_ppm")
    windows = []
    for ch in need(raw, "channel", "board"):
        f = float(need(ch, "freq_hz", f"channel {ch.get('id')}"))
        swing = doppler.hi + f * ppm.hi * 1e-6
        for mode in need(raw, "mode", "board"):
            where = f"mode {mode.get('id')}"
            bw = float(need(mode, "bw_hz", where))
            windows.append(Window(
                id=f"{ch['id']}/{mode['id']}", channel=ch["id"], mode=mode["id"],
                center=Iv(f - swing, f, f + swing), half_width=bw / 2 + swing, bw=bw,
                threshold=noise_threshold(nf, protection, bw),
                if_hz=parse_iv(need(mode, "if_hz", where), f"{where}.if_hz"),
                selectivity=parse_table(need(mode, "selectivity", where), f"{where}.selectivity")))
    return tuple(windows)


def parse_band(d: dict, i: int) -> dict:
    where = f"band[{i}] {d.get('name', '?')}"
    parse_src(d, where, "")
    lo, hi = float(need(d, "lo_hz", where)), float(need(d, "hi_hz", where))
    if not lo < hi:
        raise BoardError(f"{where}: lo_hz must be below hi_hz")
    return {"lo_hz": lo, "hi_hz": hi, "name": str(need(d, "name", where)), "safety": bool(need(d, "safety", where))}


def parse_board(raw: dict) -> Board:
    an = need(raw, "analysis", "board")
    rej = need(raw, "rejection", "board")
    tx = need(raw, "tx", "board")
    states = {st.id: st for st in (parse_state(d) for d in need(raw, "operating_state", "board"))}
    if not any(st.receive for st in states.values()):
        raise BoardError("operating_state: at least one state must receive")
    aggressors = tuple(parse_aggressor(d, i, states) for i, d in enumerate(need(raw, "aggressor", "board")))
    names = [a.name for a in aggressors]
    if len(set(names)) != len(names):
        raise BoardError(f"aggressor names must be unique: {names}")
    mixers = tuple(parse_mixer(d, aggressors) for d in raw.get("mixer", []))
    if len({m.id for m in mixers}) != len(mixers):
        raise BoardError("mixer ids must be unique")
    span = tuple(float(x) for x in need(an, "span_hz", "analysis"))
    return Board(
        raw=raw, span=span, inband=tuple(float(x) for x in need(an, "inband_hz", "analysis")),
        aggressors=aggressors, windows=parse_windows(raw),
        saw=parse_table(need(rej, "saw", "rejection"), "rejection.saw"),
        image_rejection=parse_iv(need(rej, "image_rejection_db", "rejection"), "rejection.image_rejection_db"),
        mixers=mixers, states=states, decisions=tuple(parse_decision(d, raw) for d in raw.get("decision", [])),
        tx_power=parse_iv(need(tx, "power_dbm", "tx"), "tx.power_dbm"),
        tx_channels=tuple((c["id"], float(c["freq_hz"])) for c in need(tx, "channel", "tx")),
        tx_max_harmonic=int(need(tx, "max_harmonic", "tx")),
        tx_limit=parse_iv(need(tx, "limit_dbc", "tx"), "tx.limit_dbc"),
        tx_raw=parse_table(need(tx, "raw_harmonic_dbc", "tx"), "tx.raw_harmonic_dbc"),
        tx_lpf=parse_table(need(tx, "lpf_rejection_db", "tx"), "tx.lpf_rejection_db"),
        tcxo_ppm=parse_iv(need(raw["receiver"], "tcxo_ppm", "receiver"), "receiver.tcxo_ppm"),
        bands=tuple(parse_band(d, i) for i, d in enumerate(raw.get("band", []))), assumptions=tuple(an.get("assumptions", [])))


def load_toml(path: Path) -> dict:
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise BoardError(f"{path}: {e}") from e


# ---------------------------------------------------------------- physics
def dbm(watts: float) -> float:
    return 10 * math.log10(max(watts, 1e-30) * 1e3)


def trapezoid_dbm(a: float, d: float, n: int, f: float, tr: float) -> float:
    c = 2 * a * d * min(1.0, 1 / (math.pi * n * d)) * min(1.0, 1 / (math.pi * f * tr))
    return dbm((c / math.sqrt(2)) ** 2 / 50)


def line_code_dbm_per_hz(a: float, t: float, f: float, tr: float, power_factor: float) -> float:
    """One-sided PSD envelope (twice the two-sided density) of random NRZ at peak a, scaled by the code's power factor."""
    return dbm(2 * power_factor * a * a * t / 50
               * min(1.0, 1 / (math.pi * f * t)) ** 2 * min(1.0, 1 / (math.pi * f * tr)) ** 2)


def harmonic_level(a: Line, n: int, f: Iv) -> Iv:
    return Iv(trapezoid_dbm(a.amplitude.lo, a.duty, n, f.hi, a.rise.hi),
              trapezoid_dbm(a.amplitude.typ, a.duty, n, f.typ, a.rise.typ),
              trapezoid_dbm(a.amplitude.hi, a.duty, n, f.lo, a.rise.lo))


def clip(f: Iv, span: tuple[float, float]) -> Iv:
    lo, hi = max(f.lo, span[0]), min(f.hi, span[1])
    return Iv(lo, min(max(f.typ, lo), hi), hi)


def intersects(f: Iv, lo: float, hi: float) -> bool:
    return f.lo <= hi and f.hi >= lo


def scale(f: Iv, n: int) -> Iv:
    return Iv(n * f.lo, n * f.typ, n * f.hi)


def min_iv(ivs) -> Iv:
    ivs = list(ivs)
    return Iv(min(i.lo for i in ivs), min(i.typ for i in ivs), min(i.hi for i in ivs))


def max_iv(ivs) -> Iv:
    ivs = list(ivs)
    return Iv(max(i.lo for i in ivs), max(i.typ for i in ivs), max(i.hi for i in ivs))


def plus(a: Iv, b: Iv) -> Iv:
    return Iv(a.lo + b.lo, a.typ + b.typ, a.hi + b.hi)


def minus(level: Iv, loss: Iv) -> Iv:
    """A level minus a loss: the loudest corner takes the smallest loss."""
    return Iv(level.lo - loss.hi, level.typ - loss.typ, level.hi - loss.lo)


def pinned(a: Line, n: int) -> bool:
    """False when the tolerance lets harmonic n overlap its neighbours, so its typical frequency is not known."""
    return n * (a.f0.hi - a.f0.lo) < a.f0.typ


def line_products(a: Line, board: Board) -> list[Product]:
    lo, hi = board.span
    n_lo = max(1, math.ceil(lo / a.f0.hi))
    n_hi = min(a.max_harmonic, math.floor(hi / a.f0.lo))
    out = []
    for n in range(n_lo, n_hi + 1):
        f = scale(a.f0, n)
        if intersects(f, lo, hi):
            fc = clip(f, board.span)
            level = harmonic_level(a, n, fc)
            if level.hi - a.isolation.lo >= board.cutoff:
                out.append(Product(f"{a.name}*{n}", fc, level, False, (a.name,), a.isolation, pinned(a, n), a.states))
    return out


def broadband_products(a: Broadband, board: Board) -> list[Product]:
    out = []
    for ch in board.raw["channel"]:
        w = next(w for w in board.windows if w.channel == ch["id"])
        f = w.center
        pf = a.power_factor
        level = Iv(line_code_dbm_per_hz(a.amplitude.lo, a.symbol_s, f.hi, a.rise.hi, pf.lo),
                   line_code_dbm_per_hz(a.amplitude.typ, a.symbol_s, f.typ, a.rise.typ, pf.typ),
                   line_code_dbm_per_hz(a.amplitude.hi, a.symbol_s, f.lo, a.rise.lo, pf.hi))
        out.append(Product(f"{a.name}@{ch['id']}", f, level, True, (a.name,), a.isolation, True, a.states))
    return out


PRODUCT_GENERATORS = {Line: line_products, Broadband: broadband_products}


def combine(fa: Iv, m: int, fb: Iv, k: int, sign: int) -> Iv:
    """m*fa + sign*k*fb with exact interval endpoints, then the absolute value."""
    a, b = scale(fa, m), scale(fb, k)
    lo, typ, hi = (a.lo + b.lo, a.typ + b.typ, a.hi + b.hi) if sign > 0 else (a.lo - b.hi, a.typ - b.typ, a.hi - b.lo)
    if lo >= 0:
        return Iv(lo, typ, hi)
    if hi <= 0:
        return Iv(-hi, -typ, -lo)
    return Iv(0.0, abs(typ), max(-lo, hi))


def mixing_terms(fa: Iv, m: int, fb: Iv, kmax: int, span: tuple[float, float]):
    """Every (k, sign) with m*fa + sign*k*fb in the span, k in 1..kmax. Solves the k ranges, then filters exactly."""
    s0, s1 = span
    a = scale(fa, m)
    ranges = (((s0 - a.hi) / fb.hi, (s1 - a.lo) / fb.lo, 1),
              ((a.lo - s1) / fb.hi, (a.hi - s0) / fb.lo, -1),
              ((a.lo + s0) / fb.hi, (a.hi + s1) / fb.lo, -1))
    terms = set()
    for k_lo, k_hi, sign in ranges:
        for k in range(max(1, math.floor(k_lo)), min(kmax, math.ceil(k_hi)) + 1):
            f = combine(fa, m, fb, k, sign)
            if intersects(f, *span):
                terms.add((k, sign, f))
    return sorted(terms, key=lambda t: (t[0], -t[1]))


def arrival(a: Line, inp: MixerInput) -> Arrival:
    """Level of harmonic n of a where it arrives at the mixer: source level minus injection (or isolation)."""
    loss = a.isolation if inp.injection is None else inp.injection
    cache: dict[int, Iv] = {}

    def at(n: int) -> Iv:
        if n not in cache:
            cache[n] = minus(harmonic_level(a, n, scale(a.f0, n)), loss)
        return cache[n]
    return at


def harmonic_limit(bound: Callable[[int], float], max_harmonic: int, floor: float) -> int:
    """Highest n whose products can reach the floor. Harmonic levels fall with n, so stop at the first miss."""
    n = 0
    while n < max_harmonic and bound(n + 1) >= floor:
        n += 1
    return n


def product_id(a: Line, m: int, b: Line, k: int, sign: int, mixer: str) -> str:
    if sign > 0:
        pid = f"{a.name}*{m}+{b.name}*{k}"
    elif m * a.f0.typ >= k * b.f0.typ:
        pid = f"{a.name}*{m}-{b.name}*{k}"
    else:
        pid = f"{b.name}*{k}-{a.name}*{m}"
    return f"{pid}[{mixer}]"


def mixer_products(x: Mixer, board: Board) -> list[Product]:
    """Products m*fa +- k*fb of every pair of inputs that coexist in an operating state, made in mixer x."""
    lines = board.by_name
    inputs = [(lines[i.aggressor], i) for i in x.inputs if lines[i.aggressor].enabled]
    floor = board.cutoff + x.output_isolation.lo
    out = []
    for i, (a, ia) in enumerate(inputs):
        for b, ib in inputs[i + 1:]:
            states = a.states & b.states
            if not states:
                continue
            arr_a, arr_b = arrival(a, ia), arrival(b, ib)
            m_max = harmonic_limit(lambda n: x.law.bound(arr_a, n, arr_b), a.max_harmonic, floor)
            k_max = harmonic_limit(lambda n: x.law.bound(arr_b, n, arr_a), b.max_harmonic, floor)
            for m in range(1, m_max + 1):
                for k, sign, f in mixing_terms(a.f0, m, b.f0, k_max, board.span):
                    level = x.law.level(arr_a, m, arr_b, k)
                    if level.hi < floor:
                        continue
                    out.append(Product(product_id(a, m, b, k, sign, x.id), clip(f, board.span), level, False,
                                       (a.name, b.name), x.output_isolation, pinned(a, m) and pinned(b, k), states,
                                       x.id))
    return out


def own_products(board: Board) -> list[Product]:
    """Each enabled aggressor's own harmonics or in-window power, before any mixing."""
    return [p for a in board.aggressors if a.enabled for p in PRODUCT_GENERATORS[type(a)](a, board)]


def products(board: Board) -> list[Product]:
    return own_products(board) + [p for x in board.mixers for p in mixer_products(x, board)]


def distance(f: Iv, c: Iv, pinned: bool) -> Iv:
    """|f - c| over two intervals: nearest, typical, farthest. An unpinned f has no known typical, so typical = nearest."""
    nearest = max(0.0, c.lo - f.hi, f.lo - c.hi)
    return Iv(nearest, abs(f.typ - c.typ) if pinned else nearest, max(abs(f.hi - c.lo), abs(c.hi - f.lo)))


def image_centers(w: Window) -> list[Iv]:
    c, i2 = w.center, scale(w.if_hz, 2)
    return [Iv(c.lo + i2.lo, c.typ + i2.typ, c.hi + i2.hi), Iv(c.lo - i2.hi, c.typ - i2.typ, c.hi - i2.lo)]


def rejection(f: Iv, pinned: bool, w: Window, board: Board) -> tuple[Iv, Iv]:
    direct = distance(f, w.center, pinned)
    images = [distance(f, c, pinned) for c in image_centers(w)]

    def rx(col: str) -> float:
        d = getattr(direct, col)
        via_image = getattr(board.image_rejection, col) + min(w.selectivity.at(getattr(i, col), col) for i in images)
        return min(w.selectivity.at(d, col), via_image)

    saw_typ = board.saw.at(f.typ, "typ") if pinned else board.saw.extreme(f.lo, f.hi, "typ", min)
    saw = Iv(board.saw.extreme(f.lo, f.hi, "lo", min), saw_typ, board.saw.extreme(f.lo, f.hi, "hi", max))
    return direct, Iv(rx("lo") + saw.lo, rx("typ") + saw.typ, rx("hi") + saw.hi)


def status_of(margin: Iv) -> str:
    return "PASS" if margin.lo >= 0 else "AT RISK" if margin.typ >= 0 else "FAIL"


def finding(p: Product, w: Window, board: Board, memo: dict | None = None) -> Finding:
    """memo caches rejection by frequency interval and window: thousands of coincident products share one."""
    bw_db = 10 * math.log10(w.bw) if p.psd else 0.0
    level = Iv(p.level.lo + bw_db, p.level.typ + bw_db, p.level.hi + bw_db)
    key = (p.freq.lo, p.freq.typ, p.freq.hi, p.pinned, w.id)
    memo = {} if memo is None else memo
    if key not in memo:
        memo[key] = rejection(p.freq, p.pinned, w, board)
    offset, rej = memo[key]
    iso, thr = p.isolation, w.threshold
    margin = Iv(thr.lo - (level.hi - iso.lo - rej.lo), thr.typ - (level.typ - iso.typ - rej.typ),
                thr.hi - (level.lo - iso.hi - rej.hi))
    required = Iv(level.lo - rej.hi - thr.hi, level.typ - rej.typ - thr.typ, level.hi - rej.lo - thr.lo)
    receive = any(board.states[s].receive for s in p.states)
    return Finding(p, w, offset, level, rej, margin, required, status_of(margin), receive)


def rx_findings(board: Board) -> list[Finding]:
    memo: dict = {}
    return [finding(p, w, board, memo) for p in products(board) for w in board.windows]


def bands_at(f: Iv, board: Board) -> tuple[dict, ...]:
    return tuple(b for b in board.bands if f.lo <= b["hi_hz"] and f.hi >= b["lo_hz"])


def tx_findings(board: Board) -> list[TxFinding]:
    out = []
    lim, p = board.tx_limit, board.tx_power
    for cid, f0 in board.tx_channels:
        ppm = board.tcxo_ppm.hi * 1e-6
        for n in range(2, board.tx_max_harmonic + 1):
            f = Iv(n * f0 * (1 - ppm), n * f0, n * f0 * (1 + ppm))
            raw = Iv(board.tx_raw.at(n, "lo"), board.tx_raw.at(n, "typ"), board.tx_raw.at(n, "hi"))
            lpf = Iv(board.tx_lpf.extreme(f.lo, f.hi, "lo", min), board.tx_lpf.at(f.typ, "typ"),
                     board.tx_lpf.extreme(f.lo, f.hi, "hi", max))
            dbc = Iv(raw.lo - lpf.hi, raw.typ - lpf.typ, raw.hi - lpf.lo)
            status = "PASS" if dbc.hi <= lim.lo else "AT RISK" if dbc.typ <= lim.typ else "FAIL"
            out.append(TxFinding(f"{cid}*{n}", n, f, bands_at(f, board), raw, lpf, dbc,
                                 Iv(dbc.lo + p.lo, dbc.typ + p.typ, dbc.hi + p.hi), lim, status))
    return out


# ---------------------------------------------------------------- exceptions
def canonical_hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def fingerprint(board: Board, f: Finding | TxFinding) -> str:
    raw = board.raw
    if isinstance(f, TxFinding):
        return canonical_hash({"tx": raw["tx"], "receiver.tcxo_ppm": raw["receiver"]["tcxo_ppm"]})
    by_name = {a["name"]: a for a in raw["aggressor"]}
    return canonical_hash({
        "aggressors": [by_name[n] for n in sorted(f.product.sources)],
        "channel": next(c for c in raw["channel"] if c["id"] == f.window.channel),
        "mode": next(m for m in raw["mode"] if m["id"] == f.window.mode),
        "rejection": raw["rejection"],
        "receiver": raw["receiver"],
        "span_hz": raw["analysis"]["span_hz"],
        "mixer": next((m for m in raw["mixer"] if m["id"] == f.product.mixer), None),
        "states": [s for s in raw["operating_state"] if s["id"] in f.product.states],
    })


EXCEPTION_FIELDS = ("check", "target", "reason", "approver", "date", "fingerprint")


def parse_exceptions(raw: dict) -> list[dict]:
    out = []
    for i, e in enumerate(raw.get("exception", [])):
        for k in EXCEPTION_FIELDS:
            need(e, k, f"exception[{i}]")
        if e["check"] not in ("FP-RX", "FP-TX"):
            raise BoardError(f"exception[{i}]: check must be FP-RX or FP-TX, got {e['check']!r}")
        for k in ("reason", "approver", "date"):
            if not str(e[k]).strip():
                raise BoardError(f"exception[{i}]: '{k}' must not be empty")
        out.append({k: str(e[k]) for k in EXCEPTION_FIELDS})
    return out


def check(board: Board, exceptions: list[dict], findings) -> list[str]:
    """Reasons the board is blocked. Empty means it passes."""
    findings = [f for f in findings if not isinstance(f, Finding) or f.receive]
    by_key = {(e["check"], e["target"]): e for e in exceptions}
    status = {(f.check, f.target): f.status for f in findings}
    problems = []
    for key in by_key:
        if key not in status:
            problems.append(f"{key[0]} {key[1]}: stale exception, the target matches no finding")
        elif status[key] != "FAIL":
            problems.append(f"{key[0]} {key[1]}: stale exception, the finding is now {status[key]}")
    for f in findings:
        if f.status != "FAIL":
            continue
        e = by_key.get((f.check, f.target))
        fp = fingerprint(board, f)
        if e is None:
            problems.append(f"{f.check} {f.target}: FAIL with no exception (fingerprint {fp})")
        elif e["fingerprint"] != fp:
            problems.append(f"{f.check} {f.target}: exception is stale, inputs changed "
                            f"(exception {e['fingerprint'][:12]}, now {fp[:12]})")
    return problems


# ---------------------------------------------------------------- reporting
def mhz(x: float) -> str:
    return f"{x / 1e6:.3f}"


def f_range(f: Iv) -> str:
    return mhz(f.typ) if f.hi - f.lo < 1e3 else f"{mhz(f.lo)}..{mhz(f.hi)}"


def num(x: float) -> str:
    return f"{x:.1f}"


def worst_status(items) -> str:
    return max((i.status for i in items), key=STATUS_ORDER.__getitem__, default="PASS")


def summarize(board: Board, findings: list[Finding]):
    """Per aggressor: (aggressor, receive findings, scoped findings). None when disabled."""
    rows = []
    for a in board.aggressors:
        mine = [f for f in findings if a.name in f.product.sources]
        if not a.enabled:
            rows.append((a, None, None))
        else:
            rows.append((a, [f for f in mine if f.receive], [f for f in mine if not f.receive]))
    return rows


def scoped_states(board: Board, fs: list[Finding]) -> str:
    return ", ".join(sorted({s for f in fs for s in f.product.states}))


def aggressor_table(board: Board, findings: list[Finding]) -> list[str]:
    out = ["| Aggressor | Part | Products listed | Worst product [where made] (window) | Nearest to the channel | Required isolation worst / typ | Budget lo / typ | Margin worst / typ | Status |",
           "|---|---|---|---|---|---|---|---|---|"]
    for a, rx, scoped in summarize(board, findings):
        part = a.part + (" (disabled)" if not a.enabled else "")
        budget = f"{num(a.isolation.lo)} / {num(a.isolation.typ)} dB"
        if rx is None:
            out.append(f"| {a.name} | {part} | not evaluated | | | | {budget} | | disabled |")
            continue
        mine = rx or scoped
        if not mine:
            out.append(f"| {a.name} | {part} | 0 | none can reach the threshold | | none | {budget} | | {ICON['PASS']} PASS |")
            continue
        w = min(mine, key=lambda f: f.margin.lo)
        near = min(mine, key=lambda f: (f.offset.typ, -f.level.typ))
        status = worst_status(mine)
        cell = (f"{ICON[status]} {status}" if rx else
                f"{ICON['SCOPED']} {scoped_states(board, scoped)} only, no receive (would be {status})")
        out.append(
            f"| {a.name} | {part} | {len({f.product.id for f in mine})} | {w.product.id} ({w.window.id}) | "
            f"{near.product.id} at {f_range(near.product.freq)} MHz, {near.offset.typ / 1e3:.0f} kHz | "
            f"{num(w.required.hi)} / {num(max(f.required.typ for f in mine))} dB | {budget} | "
            f"{num(w.margin.lo)} / {num(min(f.margin.typ for f in mine))} dB | {cell} |")
    return out


GROUP_ABOVE = 4


def inband_rows(board: Board, findings: list[Finding]):
    """Products intersecting the in-band range. More than GROUP_ABOVE products from one source, or from one pair in
    one mixer, make one row."""
    by_product: dict[str, list[Finding]] = {}
    for f in findings:
        if intersects(f.product.freq, *board.inband):
            by_product.setdefault(f.product.id, []).append(f)
    groups: dict[object, list[list[Finding]]] = {}
    for pid, fs in by_product.items():
        p = fs[0].product
        groups.setdefault(pid if p.psd else (p.sources, p.mixer), []).append(fs)
    rows = []
    for key, members in groups.items():
        if len(members) > GROUP_ABOVE:
            flat = [f for fs in members for f in fs]
            sources, mixer = key
            if mixer is None:
                ns = sorted(int(fs[0].product.id.rsplit("*", 1)[1]) for fs in members)
                rows.append((f"{sources[0]}*{ns[0]}..{ns[-1]} ({len(members)} harmonics)", flat))
            else:
                rows.append((f"{' x '.join(sources)} in {mixer} ({len(members)} mixing products)", flat))
        else:
            rows += [(fs[0].product.id, fs) for fs in members]
    return sorted(rows, key=lambda r: (not r[1][0].receive, -STATUS_ORDER[worst_status(r[1])],
                                       min(f.margin.lo for f in r[1])))


def inband_table(board: Board, findings: list[Finding]) -> list[str]:
    channels = [c["id"] for c in board.raw["channel"]]
    out = ["| Product [where made] | Frequency MHz | Level where made dBm typ / worst | Isolation to LNA lo dB | "
           + " | ".join(f"Offset to {c} kHz typ (nearest)" for c in channels) + " | Worst margin dB | Status |",
           "|---|---|---|---|" + "---|" * len(channels) + "---|---|"]
    for label, fs in inband_rows(board, findings):
        flo = min(f.product.freq.lo for f in fs)
        fhi = max(f.product.freq.hi for f in fs)
        w = min(fs, key=lambda f: f.margin.lo)
        offs = []
        for c in channels:
            near = min((f for f in fs if f.window.channel == c), key=lambda f: f.offset.lo)
            offs.append(f"{(near.product.freq.typ - near.window.center.typ) / 1e3:+.0f} ({near.offset.lo / 1e3:.0f})")
        unit = " dBm/Hz" if w.product.psd else ""
        level = f"{num(max(f.product.level.typ for f in fs))} / {num(max(f.product.level.hi for f in fs))}{unit}"
        freq = mhz(fs[0].product.freq.typ) if fhi - flo < 1e3 else f"{mhz(flo)}..{mhz(fhi)}"
        status = worst_status(fs)
        cell = (f"{ICON[status]} {status}" if fs[0].receive else
                f"{ICON['SCOPED']} {scoped_states(board, fs)} only (would be {status})")
        out.append(f"| {label} | {freq} | {level} | {num(w.product.isolation.lo)} | " + " | ".join(offs)
                   + f" | {num(w.margin.lo)} | {cell} |")
    return out


def blocking_section(problems: list[str]) -> list[str]:
    if not problems:
        return []
    shown = 12
    more = len(problems) - shown
    tail = [f"- ... and {more} more. Run `freqplan.py --check` for the full list with fingerprints."] if more > 0 else []
    return ["### Blocking findings", "", f"`freqplan.py --check` blocks on {len(problems)} findings.", "",
            *[f"- {p}" for p in problems[:shown]], *tail, ""]


def window_table(board: Board) -> list[str]:
    out = ["| Window | Centre MHz | Half-width kHz (BW/2 + Doppler + TCXO) | IF kHz | Spur threshold at LNA input dBm worst / typ | Note |",
           "|---|---|---|---|---|---|"]
    notes = {c["id"]: c.get("note", "") for c in board.raw["channel"]}
    for w in board.windows:
        out.append(f"| {w.id} | {mhz(w.center.typ)} | {w.half_width / 1e3:.1f} | "
                   f"{w.if_hz.typ / 1e3:g} | {num(w.threshold.lo)} / {num(w.threshold.typ)} | {notes[w.channel]} |")
    return out


def decision_section(board: Board) -> list[str]:
    out = ["## Design decisions", "",
           "The schematic and the firmware must follow these. Each one sets the board.toml fields listed under Fixes, "
           "so changing one of them re-runs this check in CI.", "",
           "| ID | Decision | Why | Source | Fixes | Guard |", "|---|---|---|---|---|---|"]
    out += [f"| {d.id} | {d.statement} | {d.why} | {d.source} | {', '.join(f'`{x}`' for x in d.fixes)} | {d.guard} |"
            for d in board.decisions]
    out += ["", "| Operating state | Radio receives | Description | Reason |", "|---|---|---|---|"]
    out += [f"| {st.id} | {'yes' if st.receive else 'no'} | {st.description} | {st.reason} |"
            for st in board.states.values()]
    return out + [""]


def law_text(x: Mixer) -> str:
    if isinstance(x.law, Switching):
        cl = x.law.conversion_loss
        return f"switching: weaker arriving harmonic minus {num(cl.lo)} / {num(cl.typ)} / {num(cl.hi)} dB conversion loss"
    return (f"intercept: IIP2 {num(x.law.iip2.lo)} / {num(x.law.iip2.typ)} dBm, "
            f"IIP3 {num(x.law.iip3.lo)} / {num(x.law.iip3.typ)} dBm (lo / typ)")


def mixer_section(board: Board, findings: list[Finding]) -> list[str]:
    out = ["## 2. Where mixing products are made", "",
           "Two signals make a mixing product only where they meet in a nonlinear element. "
           "Each element below is declared in board.toml as a mixer, with the signals that reach it. "
           "Harmonic m of one input and harmonic k of another make products at m fa + k fb and |m fa - k fb|. "
           "A pair that meets in no element makes nothing.", "",
           "- **Injection** is how far below its source level a signal arrives at the element. "
           "It is 0 dB for a signal the element makes, drives, or receives at one of its pins.",
           "- **Switching elements** (CMOS logic, chip pins) switch hard, so they act like a switching mixer. "
           "The product comes out at the weaker of the two arriving harmonics minus a conversion loss.",
           "- **The LNA** is a near-linear amplifier. Every signal on the board reaches its input at that signal's "
           "isolation budget. Its products follow from its intercept points: second order P_a + P_b - IIP2, "
           "third order 2 P_a + P_b - 2 IIP3.",
           "- **Output isolation** is the coupling from the element to the LNA input. A product made in the LNA "
           "is already there, so its output isolation is 0 dB.", "",
           "From the LNA input on, a mixing product is judged exactly like a harmonic. "
           "Its id names where it was made, for example `sysclk*3-xtal_mcu*1[rp2354a]`.", "",
           "| Mixer | Element | How it mixes | Output isolation to LNA lo / typ dB | Inputs (injection typ dB) | Products listed |",
           "|---|---|---|---|---|---|"]
    counts: dict[str, set] = {}
    for f in findings:
        if f.product.mixer:
            counts.setdefault(f.product.mixer, set()).add(f.product.id)
    for x in board.mixers:
        inputs = ("every line aggressor, at its isolation budget" if all(i.injection is None for i in x.inputs) else
                  ", ".join(f"{i.aggressor} ({num(i.injection.typ)})" for i in x.inputs))
        out.append(f"| {x.id} | {x.description} | {law_text(x)} | {num(x.output_isolation.lo)} / "
                   f"{num(x.output_isolation.typ)} | {inputs} | {len(counts.get(x.id, ()))} |")
    return out + [""]


def tx_table(txs: list[TxFinding]) -> list[str]:
    out = ["| Harmonic | Frequency MHz | Allocation (47 CFR 2.106) | Safety of life | Raw dBc typ / worst | LPF rejection dB typ / worst | Level dBc typ / worst | Level dBm worst | Limit dBc | Status |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for t in txs:
        band = "; ".join(b["name"] for b in t.bands) or "not in the band table"
        safety = "yes" if any(b["safety"] for b in t.bands) else "no"
        out.append(f"| {t.id} | {mhz(t.freq.typ)} | {band} | {safety} | {num(t.raw.typ)} / {num(t.raw.hi)} | "
                   f"{num(t.lpf.typ)} / {num(t.lpf.lo)} | {num(t.dbc.typ)} / {num(t.dbc.hi)} | {num(t.dbm.hi)} | "
                   f"{num(t.limit.lo)} | {ICON[t.status]} {t.status} |")
    return out


def estimates(board: Board):
    """Every EST input in the data file with the measurement that replaces it."""
    raw, rows = board.raw, []

    def walk(obj, path, ctx_measure):
        if isinstance(obj, dict):
            if isinstance(obj.get("src"), str) and obj["src"].startswith("EST:"):
                if "iv" in obj:
                    value = " / ".join(f"{v:g}" for v in obj["iv"])
                elif "nominal" in obj:
                    value = f"{obj['nominal']:g} +-{obj['ppm']:g} ppm"
                elif "points" in obj:
                    value = f"table, {len(obj['points'])} points"
                else:
                    value = f"{obj['lo_hz'] / 1e6:g}..{obj['hi_hz'] / 1e6:g} MHz" if "lo_hz" in obj else ""
                rows.append((path, value, obj["src"], obj.get("measure") or ctx_measure))
            ctx = obj.get("measure", ctx_measure) if "name" in obj or "id" in obj else ctx_measure
            for k, v in obj.items():
                walk(v, f"{path}.{k}" if path else k, ctx)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                name = (v.get("name") or v.get("id") or v.get("aggressor")) if isinstance(v, dict) else None
                walk(v, f"{path}[{name if name else i}]", ctx_measure)

    walk(raw, "", "")
    return rows


def render_markdown(board: Board, findings: list[Finding], txs: list[TxFinding], problems: list[str]) -> str:
    rx = [f for f in findings if f.receive]
    agg_status = [worst_status(r) for _, r, _ in summarize(board, findings) if r]

    def count(xs, s):
        return sum(1 for x in xs if x == s)

    tx_status = [t.status for t in txs]
    n_fail = count([f.status for f in rx], "FAIL")
    lines = [
        "# Frequency plan check (ticket #16)",
        "",
        f"Aggressors: {ICON['PASS']} {count(agg_status, 'PASS')} {ICON['AT RISK']} {count(agg_status, 'AT RISK')} "
        f"{ICON['FAIL']} {count(agg_status, 'FAIL')}. TX harmonics: {ICON['PASS']} {count(tx_status, 'PASS')} "
        f"{ICON['AT RISK']} {count(tx_status, 'AT RISK')} {ICON['FAIL']} {count(tx_status, 'FAIL')}. "
        f"Receive findings (product x window): {len(rx)}, {n_fail} FAIL. "
        f"Findings in states without receive: {len(findings) - len(rx)}, not blocking. "
        f"CI check: {'blocked, ' + str(len(problems)) + ' unexcepted' if problems else 'passes'}.",
        "",
        "Generated by `freqplan.py` from `board.toml`. Do not edit by hand.",
        "",
        *decision_section(board),
        "## 1. What the layout needs, per aggressor",
        "",
        "Required isolation is the coupling loss from the source to the LNA input that keeps the worst product "
        f"{board.raw['receiver']['protection_db']['iv'][1]:g} dB under the noise floor. Budget is the declared layout "
        "isolation. Margin = budget - required. For a mixing product the budget that applies is the output isolation "
        "of the element that made it (section 2). Products that cannot reach the lowest threshold in their worst "
        f"corner ({num(board.cutoff)} dBm at the LNA input) pass everywhere and are not listed.",
        "",
        *aggressor_table(board, findings),
        "",
        *mixer_section(board, findings),
        f"## 3. Products landing in {mhz(board.inband[0])}..{mhz(board.inband[1])} MHz",
        "",
        *window_table(board),
        "",
        "Offset is product minus channel centre (typical), with the nearest approach over all tolerances in brackets. "
        f"A source with more than {GROUP_ABOVE} harmonics in band, or a pair in one mixer with more than {GROUP_ABOVE} "
        "products, is one row.",
        "",
        *inband_table(board, findings),
        "",
        *blocking_section(problems),
        "## 4. TX harmonics",
        "",
        *tx_table(txs),
        "",
        "## 5. Assumptions and the measurements that replace each estimate",
        "",
        *[f"- {a}" for a in board.assumptions],
        "",
        "| Input | Value | Source | Measurement that replaces it |",
        "|---|---|---|---|",
        *[f"| {p} | {v} | {s} | {m} |" for p, v, s, m in estimates(board)],
        "",
    ]
    return "\n".join(lines)


def to_json(board: Board, findings: list[Finding], txs: list[TxFinding], problems: list[str]) -> str:
    def iv(i: Iv) -> list[float]:
        return [i.lo, i.typ, i.hi]

    return json.dumps({
        "problems": problems,
        "rx": [{"product": f.product.id, "window": f.window.id, "sources": f.product.sources, "mixer": f.product.mixer,
                "receive": f.receive, "freq_hz": iv(f.product.freq),
                "level_dbm": iv(f.level), "offset_hz": iv(f.offset), "rejection_db": iv(f.rejection),
                "isolation_db": iv(f.product.isolation), "margin_db": iv(f.margin), "required_isolation_db": iv(f.required),
                "status": f.status} for f in findings],
        "tx": [{"id": t.id, "freq_hz": iv(t.freq), "bands": [b["name"] for b in t.bands], "dbc": iv(t.dbc),
                "dbm": iv(t.dbm), "limit_dbc": iv(t.limit), "status": t.status} for t in txs],
    }, indent=1)


SVG_COLORS = {"PASS": "#2e7d32", "AT RISK": "#c77700", "FAIL": "#c62828", "SCOPED": "#9e9e9e"}
SVG_LABELS = {"PASS": "PASS", "AT RISK": "AT RISK", "FAIL": "FAIL", "SCOPED": "no receive"}


def render_svg(board: Board, findings: list[Finding]) -> str:
    """Narrow products are stems. A product wider than WIDE_PX pixels (an SMPS comb with an uncertain f_sw) joins one
    range bar per source, drawn at the loudest of its products."""
    W, H, L, R, T, B, WIDE_PX = 900, 440, 64, 16, 40, 48, 3
    lo, hi = board.span
    def x(f: float) -> float:
        return L + (f - lo) / (hi - lo) * (W - L - R)

    per_product: dict[str, list[Finding]] = {}
    for f in findings:
        per_product.setdefault(f.product.id, []).append(f)
    stems: dict[tuple[int, str], float] = {}
    bars: dict[tuple[str, ...], list] = {}
    for fs in per_product.values():
        p, status = fs[0].product, worst_status(fs) if fs[0].receive else "SCOPED"
        y_val = max(f.level.hi for f in fs) - p.isolation.lo
        if x(p.freq.hi) - x(p.freq.lo) > WIDE_PX:
            b = bars.setdefault(p.sources, [p.freq.lo, p.freq.hi, y_val, status])
            b[0], b[1], b[2] = min(b[0], p.freq.lo), max(b[1], p.freq.hi), max(b[2], y_val)
            b[3] = max(b[3], status, key=STATUS_ORDER.__getitem__)
        else:
            key = (round(x(p.freq.typ)), status)
            stems[key] = max(stems.get(key, -1e9), y_val)
    thresholds = {w.mode: w.threshold.lo for w in board.windows}
    values = list(stems.values()) + [b[2] for b in bars.values()] + list(thresholds.values())
    y_lo, y_hi = 10 * math.floor(min(values) / 10) - 20, 10 * math.ceil(max(values) / 10) + 10
    def y(v: float) -> float:
        return T + (y_hi - v) / (y_hi - y_lo) * (H - T - B)

    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="sans-serif" font-size="11">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="{L}" y="22" font-size="13" fill="#111">Products at the LNA input after the isolation budget (worst corner, before SAW and receiver selectivity)</text>',
         f'<rect x="{x(board.inband[0]):.1f}" y="{T}" width="{x(board.inband[1]) - x(board.inband[0]):.1f}" height="{H - T - B}" fill="#1565c0" fill-opacity="0.08"/>']
    for w in board.windows:
        x0, x1 = x(w.center.lo - w.bw / 2), x(w.center.hi + w.bw / 2)
        s.append(f'<rect x="{x0:.1f}" y="{T}" width="{max(2.0, x1 - x0):.1f}" height="{H - T - B}" fill="#1565c0" fill-opacity="0.35"/>')
    for v in range(int(y_lo), int(y_hi) + 1, 20):
        s.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#ddd"/>'
                 f'<text x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end" fill="#333">{v}</text>')
    for f in range(int(lo / 1e6), int(hi / 1e6) + 1, 10):
        s.append(f'<text x="{x(f * 1e6):.1f}" y="{H - B + 16}" text-anchor="middle" fill="#333">{f}</text>')
    s.append(f'<text x="{(L + W - R) / 2}" y="{H - 10}" text-anchor="middle" fill="#333">MHz (light: SAW passband; dark: receive windows; bars: combs with uncertain f_sw)</text>')
    s.append(f'<text x="14" y="{(T + H - B) / 2}" transform="rotate(-90 14 {(T + H - B) / 2})" text-anchor="middle" fill="#333">dBm at LNA input</text>')
    for (px, status), v in sorted(stems.items(), key=lambda kv: STATUS_ORDER[kv[0][1]]):
        s.append(f'<line x1="{px}" x2="{px}" y1="{y(y_lo):.1f}" y2="{y(v):.1f}" stroke="{SVG_COLORS[status]}" stroke-width="1.5"/>')
    for sources, (f_lo, f_hi, v, status) in sorted(bars.items()):
        s.append(f'<rect x="{x(f_lo):.1f}" y="{y(v) - 2:.1f}" width="{x(f_hi) - x(f_lo):.1f}" height="4" fill="{SVG_COLORS[status]}" fill-opacity="0.6"/>'
                 f'<text x="{x(f_lo) + 4:.1f}" y="{y(v) - 5:.1f}" fill="#111">{"+".join(sources)} comb</text>')
    for i, (mode, v) in enumerate(sorted(thresholds.items())):
        s.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#111" stroke-dasharray="5 3"/>'
                 f'<text x="{L + 4 + 260 * i}" y="{y(v) + 13:.1f}" fill="#111">threshold {mode} {v:.1f} dBm</text>')
    for i, (status, color) in enumerate(SVG_COLORS.items()):
        s.append(f'<rect x="{L + 10 + 90 * i}" y="{T + 8}" width="10" height="10" fill="{color}"/>'
                 f'<text x="{L + 24 + 90 * i}" y="{T + 17}" fill="#111">{SVG_LABELS[status]}</text>')
    s.append("</svg>")
    return "\n".join(s) + "\n"


# ---------------------------------------------------------------- CLI
def run(board_path: Path, exceptions_path: Path):
    board = parse_board(load_toml(board_path))
    exceptions = parse_exceptions(load_toml(exceptions_path)) if exceptions_path.exists() else []
    findings, txs = rx_findings(board), tx_findings(board)
    return board, findings, txs, check(board, exceptions, findings + txs)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Frequency plan check for the omni radio stick (ticket #16).")
    ap.add_argument("--board", type=Path, default=HERE / "board.toml")
    ap.add_argument("--exceptions", type=Path, default=HERE / "exceptions.toml")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--svg", type=Path)
    ap.add_argument("--check", action="store_true", help="exit 1 if any FAIL lacks a valid exception")
    args = ap.parse_args(argv)
    try:
        board, findings, txs, problems = run(args.board, args.exceptions)
    except BoardError as e:
        print(f"board error: {e}", file=sys.stderr)
        return 2
    if args.svg:
        args.svg.write_text(render_svg(board, findings))
    if args.check:
        for p in problems:
            print(p)
        print(f"freqplan --check: {'FAIL, ' + str(len(problems)) + ' blocking' if problems else 'ok'}")
        return 1 if problems else 0
    print(to_json(board, findings, txs, problems) if args.json else render_markdown(board, findings, txs, problems), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
