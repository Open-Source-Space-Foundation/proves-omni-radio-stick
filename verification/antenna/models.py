"""NEC2 wire models of the two omni-stick antenna tiers.

Each model is a list of NEC cards built from named geometry parameters, so a
reviewer can change one number and rerun. Units are metres and MHz.

Tier 1: quarter-wave ground plane (TinyGS DIY style), four drooping radials.
Tier 2: full-turn self-phased quadrifilar helix on 4 in PVC, one coax feed.
        The crossed-dipole kit of PRD #1 stays as a comparison variant.

Coordinates: z up, x east. Elevation = 90 deg - NEC theta. phi is NEC phi.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

F_MHZ = 437.4
GROUND_AVG = (13.0, 0.005)  # ITU-R P.527 average land: eps_r, sigma S/m


@dataclass(frozen=True)
class Monopole:
    vert_m: float = 0.154      # tuned to X ~ 0 at 437.4 MHz with these radials
    radial_m: float = 0.175
    droop_deg: float = 45.0
    n_radials: int = 4
    wire_r_m: float = 0.001    # 2 mm copper wire
    seg: int = 11
    height_m: float = 0.0      # feed height above ground; 0 = free space
    mast: str = "none"         # "none" (PVC) or "metal" (25 mm tube bonded to the radial hub, down to ground)


@dataclass(frozen=True)
class CrossedDipole:
    dipole_m: float = 0.31     # tip-to-tip, X ~ 0 at 437.4 MHz
    spacing_m: float = 0.17    # feed height above the reflector (~lambda/4)
    droop_deg: float = 30.0
    rod_r_m: float = 0.003     # 6 mm aluminium rod
    gap_m: float = 0.01        # feed gap half-width at the hub
    layer_m: float = 0.01      # vertical offset between the two dipoles (hub PCB layers)
    seg: int = 21
    reflector_m: float = 0.75  # square side; 0 = no reflector
    mesh_m: float = 0.075      # mesh pitch (~lambda/9)
    mesh_r_m: float = 0.001
    phase_deg: float = -90.0   # dipole B drive phase relative to A; -90 = RHCP up
    amp_ratio: float = 1.0     # |V_B| / |V_A|
    height_m: float = 0.0      # reflector height above ground; 0 = free space


@dataclass(frozen=True)
class Variant:
    name: str
    tier: str                  # "mono" or "cp"
    model: Monopole | CrossedDipole | Lindenblad | Qfh | SelfPhasedQfh | KitVertical
    note: str
    tags: tuple[str, ...] = field(default_factory=tuple)


def _gw(tag, seg, a, b, r):
    return f"GW {tag} {seg} {a[0]:.5f} {a[1]:.5f} {a[2]:.5f} {b[0]:.5f} {b[1]:.5f} {b[2]:.5f} {r:.5f}"


def _monopole(m: Monopole):
    z = m.height_m
    cards = [_gw(1, m.seg, (0, 0, z), (0, 0, z + m.vert_m), m.wire_r_m)]
    c, s = math.cos(math.radians(m.droop_deg)), math.sin(math.radians(m.droop_deg))
    for k in range(m.n_radials):
        p = 2 * math.pi * k / m.n_radials + math.pi / 4
        end = (m.radial_m * c * math.cos(p), m.radial_m * c * math.sin(p), z - m.radial_m * s)
        cards.append(_gw(2 + k, m.seg, (0, 0, z), end, m.wire_r_m))
    if m.mast == "metal":
        if z <= 0:
            raise ValueError("a metal mast needs height_m > 0")
        cards.append(_gw(50, max(3, round(z / 0.04)), (0, 0, 0), (0, 0, z), 0.0125))
    return cards, [(1, 1, complex(1, 0))]


def _crossed_dipole(d: CrossedDipole):
    cards, tag = [], 1
    c, s = math.cos(math.radians(d.droop_deg)), math.sin(math.radians(d.droop_deg))
    arm = d.dipole_m / 2 - d.gap_m
    n_arm = (d.seg - 1) // 2
    feeds = []
    for k, (ux, uy) in enumerate(((1, 0), (0, 1))):
        z = d.height_m + d.spacing_m + k * d.layer_m
        g = d.gap_m
        cards.append(_gw(tag, 1, (-g * ux, -g * uy, z), (g * ux, g * uy, z), d.rod_r_m))
        feeds.append(tag)
        for sign in (1, -1):
            a = (sign * g * ux, sign * g * uy, z)
            b = (sign * (g + arm * c) * ux, sign * (g + arm * c) * uy, z - arm * s)
            cards.append(_gw(tag + (1 if sign > 0 else 2), n_arm, a, b, d.rod_r_m))
        tag += 3
    if d.reflector_m > 0:
        n = round(d.reflector_m / d.mesh_m)
        h = d.reflector_m / 2
        z = d.height_m
        for i in range(n + 1):
            x = -h + i * d.reflector_m / n
            cards.append(_gw(tag, n, (x, -h, z), (x, h, z), d.mesh_r_m))
            cards.append(_gw(tag + 1, n, (-h, x, z), (h, x, z), d.mesh_r_m))
            tag += 2
    ph = math.radians(d.phase_deg)
    vb = d.amp_ratio * complex(math.cos(ph), math.sin(ph))
    return cards, [(feeds[0], 1, complex(1, 0)), (feeds[1], 1, vb)]


@dataclass(frozen=True)
class Lindenblad:
    dipole_m: float = 0.31     # each of four dipoles, tip to tip
    radius_m: float = 0.10     # dipole centres on this circle
    tilt_deg: float = 30.0     # tilt out of the horizontal, about the radial axis
    rod_r_m: float = 0.003
    seg: int = 21
    height_m: float = 0.0


@dataclass(frozen=True)
class Qfh:
    """Half-turn quadrifilar helix, both bifilar loops fed by ideal quadrature sources."""

    diameter_m: float = 0.0925  # loop length ~1 lambda with height/diameter 2.2
    helix_h_m: float = 0.2035
    twist: int = 1              # +1 or -1: helix hand
    phase_deg: float = -90.0    # loop B drive phase relative to loop A
    wire_r_m: float = 0.002
    n_helix: int = 16           # straight pieces per half turn
    loop_gap_m: float = 0.005   # loop B radials sit this far above loop A's
    height_m: float = 0.0


@dataclass(frozen=True)
class SelfPhasedQfh:
    """Self-phased QFH, one coax feed at the top: a tall and a short bifilar loop in parallel.

    Both loops wrap the same pipe. The tall loop runs inductive and the short one
    capacitive, which gives the 90 deg split without a hybrid. Tops are level at
    the feed; bottoms are shorted. Dimensions are the physical build; the wire model
    grows them by load_scale, because the PVC pipe, feed boards and radome make the
    helix act electrically larger (openEMS, issue #29).
    """

    diameter_m: float = 0.1073  # trace centre on 4 in PVC
    helix_h_m: float = 0.42     # mean loop height
    split: float = 0.075        # tall loop = (1 + split) x H, short = (1 - split) x H
    turns: float = 1.0
    twist: int = -1             # helix hand; with the short loop at 0 deg this beams up
    wire_r_m: float = 0.0015    # 6 mm flex trace (r = w / 4)
    n_helix: int = 32
    feed_len_m: float = 0.011
    load_scale: float = 1.1     # openEMS: PVC + FR4 end boards + 30 mm sleeve pull resonance 9.1% low
    shunt_pf: float = 2.7       # feed-board L-match: C across the helix terminals, then
    series_nh: float = 18.0     # L in series to the coax
    height_m: float = 0.0


@dataclass(frozen=True)
class KitVertical:
    """The crossed-dipole kit plus a quarter-wave vertical on the reflector, under the hub."""

    kit: CrossedDipole = field(default_factory=CrossedDipole)
    vert_m: float = 0.155
    vert_amp: float = 1.0
    vert_phase_deg: float = 0.0


def _lindenblad(d: Lindenblad):
    cards, feeds = [], []
    c, s = math.cos(math.radians(d.tilt_deg)), math.sin(math.radians(d.tilt_deg))
    for k in range(4):
        p = k * math.pi / 2
        cx, cy, cz = d.radius_m * math.cos(p), d.radius_m * math.sin(p), d.height_m
        ux, uy, uz = -math.sin(p) * c, math.cos(p) * c, s
        h = d.dipole_m / 2
        a = (cx - h * ux, cy - h * uy, cz - h * uz)
        b = (cx + h * ux, cy + h * uy, cz + h * uz)
        cards.append(_gw(k + 1, d.seg, a, b, d.rod_r_m))
        feeds.append((k + 1, d.seg // 2 + 1, complex(1, 0)))
    return cards, feeds


def _qfh(q: Qfh):
    cards, feeds, tag = [], [], 1
    r = q.diameter_m / 2
    for loop, phi0 in enumerate((0.0, math.pi / 2)):
        z0 = q.height_m + loop * q.loop_gap_m
        tops = []
        for start in (phi0, phi0 + math.pi):
            pts = [
                (r * math.cos(start + q.twist * math.pi * i / q.n_helix),
                 r * math.sin(start + q.twist * math.pi * i / q.n_helix),
                 z0 + q.helix_h_m * i / q.n_helix)
                for i in range(q.n_helix + 1)
            ]
            for a, b in zip(pts, pts[1:], strict=False):
                cards.append(_gw(tag, 1, a, b, q.wire_r_m))
                tag += 1
            tops.append(pts[-1])
        bottom_a = (r * math.cos(phi0), r * math.sin(phi0), z0)
        bottom_b = (-bottom_a[0], -bottom_a[1], z0)
        cards.append(_gw(tag, 5, tops[0], tops[1], q.wire_r_m))
        cards.append(_gw(tag + 1, 5, bottom_a, bottom_b, q.wire_r_m))
        ph = math.radians(q.phase_deg * loop)
        feeds.append((tag + 1, 3, complex(math.cos(ph), math.sin(ph))))
        tag += 2
    return cards, feeds


def _qfh_self_phased(q: SelfPhasedQfh):
    k = q.load_scale
    cards, tag = [], 1
    ztop = q.height_m + k * (q.helix_h_m * (1 + q.split) + 0.022)
    terminals = ((0, 0, ztop), (0, 0, ztop - k * q.feed_len_m))
    r = k * q.diameter_m / 2
    sweep = q.twist * 2 * math.pi * q.turns
    for phi0, scale in ((0.0, 1 - q.split), (math.pi / 2, 1 + q.split)):
        h = k * q.helix_h_m * scale
        z0 = ztop - k * q.feed_len_m / 2 - h
        for start, terminal in zip((phi0, phi0 + math.pi), terminals, strict=True):
            pts = [
                (r * math.cos(start + sweep * i / q.n_helix),
                 r * math.sin(start + sweep * i / q.n_helix),
                 z0 + h * i / q.n_helix)
                for i in range(q.n_helix + 1)
            ]
            for a, b in zip(pts, pts[1:], strict=False):
                cards.append(_gw(tag, 1, a, b, k * q.wire_r_m))
                tag += 1
            cards.append(_gw(tag, 5, pts[-1], terminal, k * q.wire_r_m))
            tag += 1
        bottom = (r * math.cos(phi0), r * math.sin(phi0), z0)
        cards.append(_gw(tag, 7, bottom, (-bottom[0], -bottom[1], z0), k * q.wire_r_m))
        tag += 1
    cards.append(_gw(tag, 1, *terminals, k * q.wire_r_m))
    return cards, [(tag, 1, 1 + 0j)]


def matched(m, z: complex, f_mhz: float = F_MHZ) -> complex:
    """Impedance the coax sees through the model's feed-board L-match, if it has one."""
    if not isinstance(m, SelfPhasedQfh):
        return z
    w = 2 * math.pi * f_mhz * 1e6
    zp = 1 / (1 / z + 1j * w * m.shunt_pf * 1e-12)
    return zp + 1j * w * m.series_nh * 1e-9


def _kit_vertical(kv: KitVertical):
    cards, feeds = _crossed_dipole(kv.kit)
    z = kv.kit.height_m
    cards.append(_gw(900, 9, (0, 0, z), (0, 0, z + kv.vert_m), 0.002))
    ph = math.radians(kv.vert_phase_deg)
    return cards, [*feeds, (900, 1, kv.vert_amp * complex(math.cos(ph), math.sin(ph)))]


BUILDERS = {Monopole: _monopole, CrossedDipole: _crossed_dipole, Lindenblad: _lindenblad, Qfh: _qfh, SelfPhasedQfh: _qfh_self_phased, KitVertical: _kit_vertical}


def _height(m) -> float:
    return m.kit.height_m if isinstance(m, KitVertical) else m.height_m


def deck(v: Variant, f_mhz: float = F_MHZ, el_step: float = 1.0, az_step: float = 5.0) -> str:
    """Full NEC2 input deck for nec2c."""
    m = v.model
    cards, feeds = BUILDERS[type(m)](m)
    over_ground = _height(m) > 0
    lines = [f"CM {v.name}: {v.note}", "CE", *cards, f"GE {1 if over_ground else 0}"]
    if over_ground:
        lines.append(f"GN 2 0 0 0 {GROUND_AVG[0]} {GROUND_AVG[1]}")
    lines.append(f"FR 0 1 0 0 {f_mhz} 0")
    for tag, seg, val in feeds:
        lines.append(f"EX 0 {tag} {seg} 0 {val.real:.6f} {val.imag:.6f}")
    n_th = round(90 / el_step) + 1
    n_ph = round(360 / az_step)
    lines.append(f"RP 0 {n_th} {n_ph} 1000 0 0 {el_step} {az_step} 0 0")
    lines.append("EN")
    return "\n".join(lines) + "\n"


MONO = Monopole()
CP = CrossedDipole()
MAST_H = 3.0
# Half-turn QFH, height/diameter 2.2, loop ~1.05 lambda (near resonance with ideal feeds).
# twist -1 with -90 deg puts the main lobe up; the mirrored pair gives the same link.
QFH = Qfh(diameter_m=0.097, helix_h_m=0.2134, twist=-1, phase_deg=-90.0)
# Tier 2 antenna: full-turn self-phased QFH on 4 in PVC. The full turn holds the 15 deg coverage
# limit through PVC, wall and rain tolerances, where a half turn on the same pipe does not (#29).
# Artwork is 337 x 470 mm: two JLC flex panels (234 x 490 mm max), traces lap-joined at the seams.
QFH_SP = SelfPhasedQfh()

# The variant set. "typ" is the installation the link check uses; the rest bound it.
VARIANTS: list[Variant] = [
    Variant("mono_free", "mono", MONO, "quarter-wave GP, free space", ("free",)),
    Variant("mono_mast3m_pvc", "mono", replace(MONO, height_m=MAST_H), "GP 3 m over average ground, PVC mast", ("typ",)),
    Variant("mono_mast3m_metal", "mono", replace(MONO, height_m=MAST_H, mast="metal"), "GP 3 m over average ground, bonded metal mast", ("install",)),
    Variant("mono_mast6m_pvc", "mono", replace(MONO, height_m=6.0), "GP 6 m over average ground, PVC mast", ("install",)),
    Variant("cp_free", "cp", CP, "crossed-dipole kit, free space", ("free",)),
    Variant("cp_mast3m", "cp", replace(CP, height_m=MAST_H), "kit 3 m over average ground", ("kit",)),
    Variant("cp_flat", "cp", replace(CP, droop_deg=0.0), "kit with flat (undrooped) dipoles, free space", ("design",)),
    Variant("cp_droop45", "cp", replace(CP, droop_deg=45.0), "kit with 45 deg droop, free space", ("design",)),
    Variant("cp_big_reflector", "cp", replace(CP, reflector_m=1.05), "kit with 1.05 m reflector, free space", ("design",)),
    Variant("cp_feed_err", "cp", replace(CP, phase_deg=-80.0, amp_ratio=10 ** (-1 / 20)), "kit, hub error 10 deg / 1 dB, free space", ("feed",)),
    Variant("qfh_free", "cp", QFH_SP, "self-phased QFH, one coax feed, free space", ("free",)),
    Variant("qfh_mast3m", "cp", replace(QFH_SP, height_m=MAST_H), "self-phased QFH 3 m over average ground", ("typ",)),
    Variant("qfh_short2pct", "cp", replace(QFH_SP, load_scale=QFH_SP.load_scale * 0.98, height_m=MAST_H),
            "self-phased QFH acting 2% small (short traces or low-eps pipe), on the mast", ("build",)),
    Variant("alt_qfh", "cp", QFH, "half-turn QFH, ideal quadrature feed, free space", ("alt",)),
    Variant("alt_qfh_mast3m", "cp", replace(QFH, height_m=MAST_H), "QFH 3 m over average ground", ("alt",)),
    Variant("alt_lindenblad", "cp", Lindenblad(), "Lindenblad, four 30 deg tilted dipoles, free space", ("alt",)),
    Variant("alt_kit_vertical", "cp", KitVertical(vert_amp=0.5, vert_phase_deg=90.0), "kit + quarter-wave vertical at half drive, free space", ("alt",)),
    Variant("cp_lhcp", "cp", replace(CP, phase_deg=90.0), "kit with quadrature reversed (LHCP), convention check", ("check",)),
]
