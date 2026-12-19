"""Fixture experiment for v4-rf-netlist.md. Python 3.10+, standard library only."""
import argparse
import difflib
import json
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import xml.etree.ElementTree as ET

# Board-specific boundaries and pins of interest, deliberately including branches.
# An internal port transition is a reviewed model assumption, never an XML net.
CONFIG = {
    "V3": {
        "watch": "J2.1 C7.1 U3.6 U3.7 U19.3",
        "ground": "L2.2 J2.2 R11.1 R12.1",
        "RX": ("J2.1", ["U3.21"], []),
        "TX": ("U3.21", ["J2.1"], []),
    },
    "LoRa2040": {
        "watch": "J1.1 U2.5 U2.3 U2.1 U2.6 U2.4 U1.12 U5.15 U1.21 U1.22 U1.23 U1.24",
        "ground": "J1.2 U2.2 C1.1 C2.1 C14.1 C15.1 U3.2 U3.5 U3.7 U3.9 U3.10",
        "RX": ("J1.1", ["U1.21", "U1.22"],
               [("U2.5", "U2.3"), ("U3.6", "U3.4"), ("U3.6", "U3.3")]),
        "TX": ("U1.23", ["J1.1"], [("U3.1", "U3.8"), ("U2.1", "U2.5")]),
    },
}


def extract(root, board):
    config = CONFIG[board]
    components = {c.get("ref"): c for c in root.findall("components/comp")}
    nets, functions = {}, {}
    for net in root.findall("nets/net"):
        for node in net:
            pin = node.get("ref") + "." + node.get("pin")
            if pin in nets:
                raise ValueError("Repeated pin " + pin)
            nets[pin] = net.get("name")
            functions[pin] = [node.get("pinfunction", ""), node.get("pintype")]
    watched = {nets[p] for p in config["watch"].split()}
    if "GND" in watched:
        raise ValueError("Signal joined to ground")
    pins = {p for p in nets if nets[p] in watched}
    for p in config["ground"].split():
        if nets[p] != "GND":
            raise ValueError("Lost return " + p)
        pins.add(p)
    groups = {name: sorted(p for p in pins if nets[p] == name) for name in watched}
    parts, bridges = {}, []
    for ref in sorted({p.split(".")[0] for p in pins}):
        c = components[ref]
        props = {p.get("name"): p.get("value", "") for p in c.findall("property")}
        parts[ref] = {
            "value": c.findtext("value"), "footprint": c.findtext("footprint"),
            "description": c.findtext("description"), "dnp": "dnp" in props,
            "identity": {k: props[k] for k in ("MPN", "Part Number", "LCSC Part") if k in props},
        }
        # Candidate two-pin passives only. GND and control branches cannot
        # become shortcuts between signal pins through a common return.
        a, b = ref + ".1", ref + ".2"
        if ref[0] in "RLC" and a in pins and b in pins and not parts[ref]["dnp"]:
            if "GND" not in (nets[a], nets[b]):
                bridges.extend([(a, b), (b, a)])
    result = {"parts": parts, "pins": {p: functions[p] for p in pins}, "nets": groups,
              "ground_subset": sorted(p for p in pins if nets[p] == "GND")}
    for mode in ("RX", "TX"):
        start, ends, internal = config[mode]
        graph = defaultdict(list)
        for a, b in bridges + internal:
            graph[nets[a]].append((a, b))

        def walk(pin, end, visited):
            net = nets[pin]
            if net in visited:
                return
            if net == nets[end]:
                yield [pin, end]
                return
            for entry, exit_pin in graph[net]:
                for rest in walk(exit_pin, end, visited | {net}):
                    yield [pin, entry] + rest

        paths = []
        for end in ends:
            routes = list(walk(start, end, set()))
            if len(routes) != 1:
                raise ValueError(f"{board} {mode} {end} has {len(routes)} candidate routes")
            paths.append(routes[0])
        result[mode] = paths
    return result


def trial(roots, baseline):
    def check(board, xpath, change, name, drift=True):
        root = deepcopy(roots[board])
        element = root.find(xpath)
        if element is None:
            raise ValueError("Missing test target " + xpath)
        change(element)
        try:
            changed = extract(root, board) != baseline[board]
        except (KeyError, ValueError):
            changed = True
        if changed != drift:
            raise RuntimeError("Unexpected result for " + name)
        print("detected" if changed else "ignored", name)

    check("V3", "components/comp[@ref='C7']/value", lambda e: setattr(e, "text", "10pF"), "value change")
    check("V3", "components/comp[@ref='C7']", lambda e: ET.SubElement(e, "property", name="dnp"), "series DNP")
    check("V3", "nets/net[@name='/RF_ANT']", lambda e: e.remove(e.find("node[@ref='L2']")), "lost shunt")
    check("V3", "nets/net[@name='RF1_TX_EN']/node[@ref='U1']", lambda e: e.set("pin", "999"), "control moved")
    check("LoRa2040", "nets/net[@name='Net-(U2-RF1)']/node[@ref='U2']", lambda e: e.set("pin", "99"), "throw disconnected")
    check("LoRa2040", "nets/net[@name='Net-(U1-RFI_P)']/node[@ref='U3']", lambda e: e.set("pin", "99"), "lost RX leg")
    check("V3", "nets/net[@name='/RF_ANT']", lambda e: e.set("code", "999"), "net renumbering", False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v3")
    parser.add_argument("lora")
    parser.add_argument("--dump", action="store_true", help="print candidate snapshot for manual review")
    args = parser.parse_args()
    roots = {"V3": ET.parse(args.v3).getroot(), "LoRa2040": ET.parse(args.lora).getroot()}
    result = {name: extract(root, name) for name, root in roots.items()}
    actual = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.dump:
        print(actual, end="")
    else:
        expected = Path(__file__).with_name("rf-snapshot.json").read_text()
        if expected != actual:
            print("".join(difflib.unified_diff(expected.splitlines(True), actual.splitlines(True),
                                              "reviewed", "candidate")))
            raise SystemExit("Review drift before relying on these routes")
        for name, data in result.items():
            for mode in ("RX", "TX"):
                for path in data[mode]:
                    print(name, mode, " → ".join(path))
        trial(roots, result)
