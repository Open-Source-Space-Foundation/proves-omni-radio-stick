"""NEC2 wire models of the two omni-stick antenna tiers.

Each model is a list of NEC cards built from named geometry parameters, so a
reviewer can change one number and rerun. Units are metres and MHz.

Tier 1: quarter-wave ground plane (TinyGS DIY style), four drooping radials.
Tier 2: crossed-dipole kit, two half-wave dipoles in quadrature over a square
        wire-mesh reflector (the kit in PRD #1).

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
    model: Monopole | CrossedDipole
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


def deck(v: Variant, f_mhz: float = F_MHZ, el_step: float = 1.0, az_step: float = 5.0) -> str:
    """Full NEC2 input deck for nec2c."""
    m = v.model
    cards, feeds = _monopole(m) if isinstance(m, Monopole) else _crossed_dipole(m)
    over_ground = m.height_m > 0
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

# The variant set. "typ" is the installation the link check uses; the rest bound it.
VARIANTS: list[Variant] = [
    Variant("mono_free", "mono", MONO, "quarter-wave GP, free space", ("free",)),
    Variant("mono_mast3m_pvc", "mono", replace(MONO, height_m=MAST_H), "GP 3 m over average ground, PVC mast", ("typ",)),
    Variant("mono_mast3m_metal", "mono", replace(MONO, height_m=MAST_H, mast="metal"), "GP 3 m over average ground, bonded metal mast", ("install",)),
    Variant("mono_mast6m_pvc", "mono", replace(MONO, height_m=6.0), "GP 6 m over average ground, PVC mast", ("install",)),
    Variant("cp_free", "cp", CP, "crossed-dipole kit, free space", ("free",)),
    Variant("cp_mast3m", "cp", replace(CP, height_m=MAST_H), "kit 3 m over average ground", ("typ",)),
    Variant("cp_flat", "cp", replace(CP, droop_deg=0.0), "kit with flat (undrooped) dipoles, free space", ("design",)),
    Variant("cp_droop45", "cp", replace(CP, droop_deg=45.0), "kit with 45 deg droop, free space", ("design",)),
    Variant("cp_big_reflector", "cp", replace(CP, reflector_m=1.05), "kit with 1.05 m reflector, free space", ("design",)),
    Variant("cp_feed_err", "cp", replace(CP, phase_deg=-80.0, amp_ratio=10 ** (-1 / 20)), "kit, hub error 10 deg / 1 dB, free space", ("feed",)),
    Variant("cp_lhcp", "cp", replace(CP, phase_deg=90.0), "kit with quadrature reversed (LHCP), convention check", ("check",)),
]
