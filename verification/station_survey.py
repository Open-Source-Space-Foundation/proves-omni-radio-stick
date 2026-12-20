"""Count receiver setups at TinyGS stations that decoded Electra. See research/station-survey.md.

Input paths are private. The JSON on stdout holds only aggregate counts. The optional
crosswalk is private: it names stations and must stay outside the repository.
"""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import calibrate_electra as cal

# TinyGS firmware board_t.L_radio, reported per reception as radioChip.
# https://github.com/tinygs/TinyGS/blob/0890fb1c73dd29e5a88972d1d59348e4c8c7122e/tinyGS/src/Radio/Radio.h#L33-L41
CHIPS = {1: "SX1278", 2: "SX1276", 5: "SX1268", 6: "SX1262", 8: "SX1280", 10: "LR1121", 20: "LR2021"}
UNKNOWN = "unknown"
FIELDS = (
    "radio",
    "board",
    "antenna_family",
    "polarization",
    "mount",
    "feedline",
    "lna",
    "filter",
)
DATED = ("reception", "profile", "undated")
RENAME_KM = 2.0


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def station_key(r):
    """TinyGS's own station handle, NAME@USERID; user IDs arrive as int or str."""
    return f"{r['site'][0]}@{r['user']}"


def stations(rows):
    """One record per TinyGS station identity (user ID and station name)."""
    out = {}
    for r in sorted(rows, key=lambda x: x["t"]):
        name, lat, lon = r["site"]
        key = station_key(r)
        s = out.setdefault(
            key,
            {"key": key, "user": str(r["user"]), "name": name, "sites": set(), "frames": set(), "t": []},
        )
        s["sites"].add((lat, lon))
        s["frames"].add(r["frame"])
        s["t"].append(r["t"])
        s.setdefault("chips", []).append(r["chip"])
    return out


def crosswalk(by_key):
    """Flag moves and same-account entries that may be one renamed installation."""
    moves = {k: max(km(a, b) for a in s["sites"] for b in s["sites"]) for k, s in by_key.items()}
    by_user = defaultdict(list)
    for s in by_key.values():
        by_user[s["user"]].append(s)
    renames = []
    for group in by_user.values():
        for i, a in enumerate(group):
            for b in group[i + 1 :]:
                near = min(km(p, q) for p in a["sites"] for q in b["sites"]) <= RENAME_KM
                apart = max(a["t"]) < min(b["t"]) or max(b["t"]) < min(a["t"])
                shared = a["frames"] & b["frames"]
                if near and apart and not shared:
                    renames.append((a["key"], b["key"]))
    siblings = sum(len(g) for g in by_user.values() if len(g) > 1)
    return moves, renames, siblings


def merged_away(pairs):
    """Entries that disappear when every possible rename joins one installation."""
    parent = {}

    def root(k):
        while parent.get(k, k) != k:
            k = parent[k]
        return k

    gone = 0
    for a, b in pairs:
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[rb] = ra
            gone += 1
    return gone


def load_classes(path):
    """Private CSV: station_key (NAME@USERID), field, value, source, observed (YYYY-MM-DD), dated."""
    found = defaultdict(list)
    if path is None:
        return found
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            if row["field"] not in FIELDS or row["dated"] not in DATED:
                raise ValueError("unknown field or dating")
            datetime.strptime(row["observed"], "%Y-%m-%d")
            if not row["source"] or not row["value"].strip():
                raise ValueError("classification needs a source and a value")
            found[(row["station_key"], row["field"])].append(row)
    return found


def setups(by_key, classes):
    """Per station: each field's value, dating and whether it changed."""
    table = {}
    for key, s in by_key.items():
        rec = {}
        known = [c for c in s["chips"] if c is not None]
        if known:
            rec["radio"] = {
                "value": CHIPS.get(known[-1], f"code {known[-1]}"),
                "dated": "reception",
                "changed": len(set(known)) > 1,
            }
        for field in FIELDS:
            rows = classes.get((key, field))
            if field in rec or not rows:
                continue
            # Prefer records documented at reception time, then the newest observation.
            rows = sorted(rows, key=lambda r: (-DATED.index(r["dated"]), r["observed"]))
            rec[field] = {
                "value": rows[-1]["value"].strip(),
                "dated": rows[-1]["dated"],
                "changed": len({r["value"].strip() for r in rows}) > 1,
            }
        table[key] = rec
    return table


def distribution(values, total):
    counts = Counter(values)
    counts[UNKNOWN] += total - sum(counts.values())
    return {
        v: {"n": n, "pct": round(100 * n / total, 1)}
        for v, n in sorted(counts.items(), key=lambda kv: (kv[0] == UNKNOWN, -kv[1], kv[0]))
        if n
    }


def summarize(rows, classes):
    by_key = stations(rows)
    moves, renames, siblings = crosswalk(by_key)
    stray = {key for key, _ in classes} - by_key.keys()
    if stray:
        raise ValueError(f"{len(stray)} classified station keys are not in the sample")
    table = setups(by_key, classes)
    total = len(by_key)
    detections = Counter()
    for r in rows:
        detections[station_key(r)] += 1
    result = {
        "window": [
            datetime.fromtimestamp(min(r["t"] for r in rows), UTC).strftime("%Y-%m-%d"),
            datetime.fromtimestamp(max(r["t"] for r in rows), UTC).strftime("%Y-%m-%d"),
        ],
        "detections": len(rows),
        "site_pairs": len({r["site"] for r in rows}),
        "names": len({r["site"][0] for r in rows}),
        "stations": total,
        "accounts": len({s["user"] for s in by_key.values()}),
        "same_account_entries": siblings,
        "moved_over_1km": sum(d > 1 for d in moves.values()),
        "possible_renames": len(renames),
        "stations_if_renames_merged": total - merged_away(renames),
        "detections_per_station": dict(
            zip(("p10", "median", "p90"), cal.quantiles(detections.values()), strict=True),
            max=max(detections.values()),
        ),
        "fields": {},
        "reception_weighted": {},
        "combinations": {},
    }
    for field in FIELDS:
        got = {k: v[field] for k, v in table.items() if field in v}
        result["fields"][field] = {
            "classified": len(got),
            "changed": sum(v["changed"] for v in got.values()),
            "dated": dict(Counter(v["dated"] for v in got.values())),
            "stations": distribution([v["value"] for v in got.values()], total),
        }
        if field == "radio":
            # Each detection carries its own chip, so weight by that, not the station's latest.
            weighted = [CHIPS.get(r["chip"], f"code {r['chip']}") for r in rows if r["chip"] is not None]
        else:
            weighted = [got[k]["value"] for k, n in detections.items() if k in got for _ in range(n)]
        result["reception_weighted"][field] = distribution(weighted, len(rows))
    pair = [
        f"{v.get('radio', {}).get('value', UNKNOWN)} + {v.get('antenna_family', {}).get('value', UNKNOWN)}"
        for v in table.values()
    ]
    result["combinations"]["radio+antenna_family"] = distribution(pair, total)
    return result, by_key, moves, renames


def write_crosswalk(path, by_key, moves, renames):
    merged = {b: a for a, b in renames}
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["station_key", "user_id", "name", "sites", "max_move_km", "possible_rename_of", "first", "last"])
        for key, s in sorted(by_key.items()):
            w.writerow(
                [
                    key,
                    s["user"],
                    s["name"],
                    ";".join(f"{lat:.4f},{lon:.4f}" for lat, lon in sorted(s["sites"])),
                    round(moves[key], 2),
                    merged.get(key, ""),
                    datetime.fromtimestamp(min(s["t"]), UTC).isoformat(timespec="seconds"),
                    datetime.fromtimestamp(max(s["t"]), UTC).isoformat(timespec="seconds"),
                ]
            )


def sample(details, tles, until_ms=None):
    packets = cal.load_details(details)
    if until_ms is not None:
        packets = (p for p in packets if p["serverTime"] <= until_ms)
    counts = Counter()
    rows = list(cal.score(cal.receptions(packets, counts), tles, counts))
    if not rows:
        raise ValueError("no usable receptions")
    return rows, counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("details", type=Path)
    parser.add_argument("tles", type=Path)
    parser.add_argument("--until-ms", type=int, help="drop packets after this TinyGS serverTime")
    parser.add_argument("--classes", type=Path, help="private classification CSV")
    parser.add_argument("--crosswalk", type=Path, help="private station crosswalk CSV to write")
    args = parser.parse_args()
    try:
        rows, counts = sample(args.details, cal.load_tles(args.tles), args.until_ms)
        result, by_key, moves, renames = summarize(rows, load_classes(args.classes))
    except (ValueError, OSError) as e:
        parser.error(f"check packet details, elements, classifications and coverage: {e}")
    result["filters"] = counts
    if args.crosswalk:
        write_crosswalk(args.crosswalk, by_key, moves, renames)
    print(json.dumps(result, indent=2, allow_nan=False))
