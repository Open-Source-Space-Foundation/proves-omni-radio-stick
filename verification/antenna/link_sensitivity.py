#!/usr/bin/env python3
"""R-DL-1 / R-DL-2 for every NEC antenna variant, plus the V0 estimates for comparison.

    python3 verification/antenna/link_sensitivity.py           # markdown table
    python3 verification/antenna/link_sensitivity.py --json

Swaps the tier's link table in verify_omni_stick.py and re-evaluates the
checks with the same interval corners. Standard library only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import verify_omni_stick as V

# V0 estimates (f344eeb): pattern + separate fade, kept only for this comparison.
V0 = {
    "mono": [(e, g - 3.9) for e, g in [(0, 0), (10, 0), (20, -0.5), (30, -1.2), (45, -3), (60, -6), (75, -11), (90, -25)]],
    "cp": [(e, g - 8.1) for e, g in [(0, -6), (10, -3), (30, 0), (60, 2), (90, 3)]],
}
CHECK = {"mono": "R-DL-1", "cp": "R-DL-2"}


def evaluate(tier: str, table, model_err: bool = True) -> dict:
    """Evaluate the tier's check with `table`; model_err=False pins ant_model_db at 0 (as V0 had)."""
    saved_t, saved_p = V.ANT[tier], V.PARAMS["ant_model_db"]
    V.ANT[tier] = table
    if not model_err:
        V.PARAMS["ant_model_db"] = V.P(0.0, 0.0, 0.0, "dB", "pinned for the V0 comparison")
    try:
        check = next(c for c in V.CHECKS if c.rid == CHECK[tier])
        return V.evaluate(check)
    finally:
        V.ANT[tier], V.PARAMS["ant_model_db"] = saved_t, saved_p


def rows():
    out = []
    for tier in ("mono", "cp"):
        out.append({"variant": f"V0 estimate ({tier})", "tier": tier, **evaluate(tier, V0[tier], model_err=False)})
        key = V.ANT_VARIANT[tier][1]
        for name, s in V._PATTERNS.items():
            if s["tier"] == tier and "check" not in s["tags"]:
                r = evaluate(tier, list(zip(s["el"], s[key], strict=True)))
                out.append({"variant": name, "tier": tier, "note": s["note"], "typ_install": name == V.ANT_VARIANT[tier][0], **r})
    return out


def main():
    rs = rows()
    if "--json" in sys.argv:
        print(json.dumps(rs, indent=1))
        return
    print("| Variant | Check | Typical | Worst case | Limit | Result |")
    print("|---|---|---|---|---|---|")
    for r in rs:
        star = " (link model)" if r.get("typ_install") else ""
        print(f"| {r['variant']}{star} | {r['id']} | {r['typ']:g} {r['unit']} | {r['worst']:g} {r['unit']} | {r['limit']} | {r['status']} |")


if __name__ == "__main__":
    main()
