"""Compare V4 XML population with the committed JLC exports, by designator."""
import argparse
import csv
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


def read_rows(directory, kind):
    values = {}
    counts = Counter()
    with (directory / f"{kind}-proves_radio_stick_V4.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            refs = row["Designator"].split(",")
            if int(row.get("Quantity", 1)) != len(refs):
                raise ValueError(f"{kind} quantity mismatch for {refs}")
            for ref in refs:
                value = row["Val" if kind == "CPL" else "Comment"]
                if values.setdefault(ref, value) != value:
                    raise ValueError(f"{kind} conflicting values for {ref}")
                counts[ref] += 1
    duplicates = {r: n for r, n in counts.items() if n > 1}
    print(kind, len(values), "unique designators, repeated rows by reference", duplicates)
    return values, duplicates


def check(xml, directory):
    components = ET.parse(xml).findall("components/comp")
    # V4's bare probe pads and mounting holes have no assembly placements.
    fitted = {c.get("ref"): c.findtext("value") for c in components
              if not c.get("ref").startswith(("TP", "H"))
              and c.find("property[@name='dnp']") is None}
    consigned = {"FL501", "L507", "U501", "U502"}
    for kind in ("CPL", "BOM", "CONSIGN"):
        values, duplicates = read_rows(directory, kind)
        expected = fitted if kind != "CONSIGN" else {r: fitted[r] for r in consigned}
        if values != expected:
            raise ValueError(f"{kind} population drift: {sorted(values.items() ^ expected.items())}")
        # Record the known order-file defect separately from RF connectivity.
        if duplicates != ({} if kind == "CPL" else dict.fromkeys(consigned, 2)):
            raise ValueError(f"{kind} duplicate counts changed, review order files")
    print("Unique values agree. WARNING: duplicate BOM and CONSIGN entries require review before ordering.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml")
    parser.add_argument("production_files", type=Path)
    args = parser.parse_args()
    check(args.xml, args.production_files)
