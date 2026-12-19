"""Compare V0 with decoded TinyGS Electra frames. See research/electra-calibration.md.

Input paths are private. No per-station, per-packet or location output.
"""

import argparse
import base64
import itertools
import json
import math
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

import numpy as np
import verify_omni_stick as v0
from sgp4.api import Satrec
from sgp4.io import verify_checksum
from tinygs_tle import fit_tle as orbit
from tinygs_tle import proves_parse

TYP = {name: p.typ for name, p in v0.PARAMS.items()}
NOISE = v0.noise_dbm(
    TYP["t_sky_k"] + v0.t_of_nf(v0.system_nf(TYP, False, False)), TYP["lora_bw_hz"]
)
FREQ_LIMIT = 0.5 * TYP["lora_offset_frac"] * TYP["lora_bw_hz"]


def load_tles(path):
    lines = [s for s in path.read_text().splitlines() if s.startswith(("1 ", "2 "))]
    if not lines or len(lines) % 2:
        raise ValueError("missing or incomplete elements")
    elements = {}
    for one, two in zip(lines[::2], lines[1::2]):
        if not (one.startswith("1 69795U 98067YL ") and two.startswith("2 69795 ")):
            raise ValueError("unexpected satellite")
        if any(len(line) != 69 or not line[-1].isdigit() for line in (one, two)):
            raise ValueError("malformed TLE")
        verify_checksum(one, two)
        sat = Satrec.twoline2rv(one, two)
        epoch = (sat.jdsatepoch - 2440587.5 + sat.jdsatepochF) * 86400
        elements[epoch] = sat
    return elements


def load_details(directory):
    for path in sorted(directory.glob("*.json")):
        doc = json.loads(path.read_bytes())
        yield doc if "serverTime" in doc else next(iter(doc.values()))


def receptions(packets, counts):
    """Use CRC-protected bytes and a short time cluster to reconcile duplicate IDs."""
    seen = {}
    for pkt in sorted(packets, key=lambda p: p["serverTime"]):
        counts["files"] += 1
        counts["reports"] += len(pkt["stations"])
        data = base64.b64decode(pkt["raw"], validate=True)
        parsed = proves_parse.parse_frame(data)
        if (
            not parsed["crc_ok"]
            or parsed.get("deslipped")
            or parsed["scid"] != 3
            or pkt["crc_error"]
        ):
            counts["bad_frames"] += 1
            continue
        counts["verified"] += 1
        if (pkt["mode"], pkt["sf"], pkt["bw"], pkt["freq"]) != ("LoRa", 8, 125, 437.4):
            counts["off_profile"] += 1
            counts["off_profile_reports"] += len(pkt["stations"])
            continue
        server = pkt["serverTime"] / 1000
        frame = data[4:] if data.startswith(bytes(4)) else data
        if frame not in seen or server - seen[frame][0] > 2:
            seen[frame] = (server, set())
        stamp, stations = seen[frame]
        for s in pkt["stations"]:
            if s.get("test") or s["crc_error"]:
                counts["test_or_crc"] += 1
                continue
            station = s["name"]
            lat, lon = s["location"]
            m = s["receptionParams"]
            if (
                not station
                or not (-90 <= lat <= 90 and -180 <= lon <= 180)
                or (lat == lon == 0)
                or not all(math.isfinite(m[k]) for k in ("rssi", "snr", "frequency_error"))
            ):
                counts["bad_fields"] += 1
                continue
            if station in stations:
                counts["duplicates"] += 1
                continue
            stations.add(station)
            t = (s.get("usec_time") or 0) / 1e6
            if abs(t - server) >= 5:
                t = server
                counts["server_fallback"] += 1
            yield {
                "t": t,
                "frame": (stamp, frame),
                "site": (station, lat, lon),
                "user": s.get("userId"),
                "chip": s.get("radioChip"),
                "tune": s["frequency_offset"] + (s.get("f_doppler") or 0),
                "fe": m["frequency_error"],
                "snr": m["snr"],
                "rssi": m["rssi"],
            }


def geometry(sat, t, site):
    _, lat, lon = site
    jd, fr = 2440587.5 + t // 86400, (t % 86400) / 86400
    error, r, _ = sat.sgp4(jd, fr)
    if error:
        raise ValueError("SGP4 propagation failed")
    base = orbit.geodetic_to_ecef(lat, lon, 0.1)
    up = orbit.geodetic_to_ecef(lat, lon, 1.1) - base
    delta = np.array(r) - orbit.ecef_to_teme(base, jd + fr)
    distance = float(np.linalg.norm(delta))
    el = math.degrees(math.asin(np.dot(delta, orbit.ecef_to_teme(up, jd + fr)) / distance))
    obs = {"jd": jd, "fr": fr, "r_ecef": base}
    doppler = float(orbit.predicted_doppler_hz(sat, [obs])[0])
    if not math.isfinite(doppler):
        raise ValueError("invalid Doppler")
    return el, distance, doppler


def prediction(el, antenna):
    margin = v0.dl_margin(TYP, el, False, False, antenna)
    snr = margin + TYP["lora_snr_sf8_db"]
    return snr + NOISE, snr, margin


def score(rows, tles, counts):
    for row in rows:
        t = row["t"]
        epoch = min(tles, key=lambda ep: (abs(t - ep), ep))
        age = abs(epoch - t) / 3600
        if age > 24:
            counts["stale"] += 1
            continue
        sat = tles[epoch]
        el, distance, doppler = geometry(sat, t, row["site"])
        if el < 0:
            counts["below_horizon"] += 1
            continue
        row.update(
            el=el,
            km=distance,
            age_h=age,
            epoch=epoch,
            doppler=doppler,
            month=datetime.fromtimestamp(t, UTC).strftime("%Y-%m"),
            delta_db=20 * math.log10(v0.slant_km(el, TYP["orbit_km"]) / distance),
            raw_hz=-row["fe"] - doppler,
            tuned_hz=row["tune"] - row["fe"] - doppler,
        )
        shifted = [geometry(sat, t + dt, row["site"]) for dt in (-5, 5)]
        row["time_deg"] = max(abs(x[0] - el) for x in shifted)
        row["time_hz"] = max(abs(x[2] - doppler) for x in shifted)
        for ant in v0.ANT:
            power, snr, margin = prediction(el, ant)
            row[ant + "_margin"] = margin
            row[ant + "_power"] = power
            row[ant + "_snr"] = snr
            row[ant + "_dr"] = row["rssi"] - power
            row[ant + "_ds"] = row["snr"] - snr
        yield row


def group_passes(rows):
    """Group before slicing by elevation, so a pass can cross several bins."""
    groups = defaultdict(list)
    latest = {}
    for row in sorted(rows, key=lambda x: x["t"]):
        site, t = row["site"], row["t"]
        if site not in latest or t - latest[site]["t"] > 900:
            key = len(groups)
        else:
            key = latest[site]["pass"]
        row["pass"] = key
        groups[key].append(row)
        latest[site] = row
    return groups


def quantiles(values):
    return np.round(np.percentile(list(values), [10, 50, 90]), 3).tolist()


def summary(rows):
    if not rows:
        return {"n": 0}
    fields = (
        "el",
        "km",
        "age_h",
        "rssi",
        "snr",
        "delta_db",
        "time_deg",
        "time_hz",
        "raw_hz",
        "tuned_hz",
        "fe",
        "doppler",
    )
    result = {
        "n": len(rows),
        "stations": len({r["site"] for r in rows}),
        "frames": len({r["frame"] for r in rows}),
        "passes": len({r["pass"] for r in rows}),
        "epochs": len({r["epoch"] for r in rows}),
        "max_age_h": round(max(r["age_h"] for r in rows), 3),
        "abs_fe": quantiles(abs(r["fe"]) for r in rows),
        "apparent_floor": quantiles(r["rssi"] - r["snr"] for r in rows),
        "within_6h": sum(r["age_h"] <= 6 for r in rows),
        "over_budget": sum(abs(r["fe"]) > FREQ_LIMIT for r in rows),
    }
    for field in fields:
        result[field] = quantiles(r[field] for r in rows)
    for ant in v0.ANT:
        result[ant + "_nonnegative"] = sum(r[ant + "_margin"] >= 0 for r in rows)
        for field in ("power", "snr", "margin", "dr", "ds"):
            k = ant + "_" + field
            result[k] = quantiles(r[k] for r in rows)
        for field in ("dr", "ds"):
            k = ant + "_" + field
            result[k + "_actual_range"] = quantiles(r[k] - r["delta_db"] for r in rows)
            if result["within_6h"]:
                result[k + "_fresh"] = quantiles(r[k] for r in rows if r["age_h"] <= 6)
            passes = defaultdict(list)
            stations = defaultdict(list)
            for r in rows:
                passes[r["pass"]].append(r[k])
                stations[r["site"]].append(r[k])
            result[k + "_pass"] = quantiles(map(median, passes.values()))
            result[k + "_station"] = quantiles(map(median, stations.values()))
    return result


def contrasts(groups):
    """Endpoint differences within a station pass, cancelling a constant bias."""
    pairs = [
        (p[0], p[-1])
        for p in groups.values()
        if p[-1]["t"] - p[0]["t"] >= 60
        and p[0]["chip"] is not None
        and len({(r["chip"], r["tune"]) for r in p}) == 1
    ]
    if not pairs:
        return {"n": 0}
    result = {"n": len(pairs), "stations": len({a["site"] for a, _ in pairs})}
    for k in ("raw_hz", "doppler", "mono_dr", "mono_ds", "cp_dr", "cp_ds"):
        result[k] = quantiles(abs(b[k] - a[k]) for a, b in pairs)
    result["reverse_sign_hz"] = quantiles(
        abs((b["fe"] - a["fe"]) - (b["doppler"] - a["doppler"])) for a, b in pairs
    )
    return result


def analyze(packets, tles):
    counts = Counter()
    rows = list(score(receptions(packets, counts), tles, counts))
    if not rows:
        raise ValueError("no usable receptions")
    groups = group_passes(rows)
    cuts = (0, 10, 15, 30, 50, 70, 91)
    bins = {
        f"{lo}-{hi}": summary([r for r in rows if lo <= r["el"] < hi])
        for lo, hi in itertools.pairwise(cuts)
    }
    months = {
        m: summary([r for r in rows if r["month"] == m]) for m in sorted({r["month"] for r in rows})
    }
    return {
        "counts": counts,
        "available_epochs": len(tles),
        "noise_dbm": NOISE,
        "all": summary(rows),
        "months": months,
        "bins": bins,
        "contrasts": contrasts(groups),
        "tier1": summary([r for r in rows if 10 <= r["el"] <= 70]),
        "tier2": summary([r for r in rows if r["el"] >= 15]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("details", type=Path)
    parser.add_argument("tles", type=Path)
    args = parser.parse_args()
    try:
        result = analyze(load_details(args.details), load_tles(args.tles))
    except (ValueError, TypeError, OSError, KeyError, IndexError, AttributeError):
        parser.error("check packet details, elements and coverage")
    print(json.dumps(result, indent=2, allow_nan=False))
