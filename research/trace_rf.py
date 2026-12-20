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
    "V4": {
        # One anchor per selected net. Includes bias feeds, taps and controls
        # for drift review. Only the LF ports participate in the walk.
        "watch": """
            J2.1 L508.2 U507.2 U507.4 FL501.5 U508.2 U508.7 C547.2
            R533.2 R535.2 C548.2 U501.29
            U501.28 L503.2 L504.1 L504.2 L505.2 R511.2 C517.2 U502.4
            U502.14 U504.1 U504.4 U504.3 U504.6 C530.1 C530.2 C534.1 C534.2
            U507.5 U507.6 U509.4 U511.4 U509.1 U509.3 U509.6 U501.11 U508.6
            U510.1 U510.3 D501.1 U19.3 U19.6 U503.6 U501.1
        """,
        "ground": """
            J2.2 L2.2 C541.2 C542.2 C543.2 C549.2 U508.9
            FL501.1 FL501.3 FL501.4 FL501.6 FL502.1 FL502.3 FL502.4 FL502.6
            R534.2 R536.2 C513.2 C515.2 C516.2 R510.2 R512.2 C518.2 C519.2
            C525.2 C527.2 U504.2 U504.5 R516.2 R518.2 R519.2 R521.2 R523.2 R524.2
            R527.2 R529.2 Q501.2 C539.2 C540.2 U507.1 U507.3 U507.9
            R537.2 R538.2 R546.2 R12.1 C551.2 R542.2 U509.2 U511.3 U510.2
        """,
        "supply": "L510.1 R526.1 R528.1 R532.1 R541.1 R543.1 U507.7 U509.5 U511.5 U510.5",
        "RX": ("J2.1", ["U501.29"],
               [("U507.2", "U507.4"), ("FL501.2", "FL501.5"), ("U508.2", "U508.7")]),
        "TX": ("U501.28", ["J2.1"],
               [("U502.4", "U502.14"), ("U504.1", "U504.4"), ("U507.8", "U507.2")]),
    },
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
    if board == "V4":
        # A net tie across package pads is one port. A parallel LC is
        # one two-terminal network. Verify both branches before collapsing.
        for group in ("U501.27 U501.28", "U502.4 U502.5", "U502.14 U502.15 U502.16",
                      "L504.1 C514.1", "L504.2 C514.2"):
            if len({nets[p] for p in group.split()}) != 1:
                raise ValueError("Split RF group " + group)
        for pin in config["supply"].split():
            if nets[pin] != "+3V3":
                raise ValueError("Lost supply " + pin)
        result["supply_subset"] = sorted(config["supply"].split())
        for ref in ("L504", "C514"):
            if parts[ref]["dnp"] or nets[ref + ".1"] == nets[ref + ".2"]:
                raise ValueError("Broken parallel network at " + ref)
        bridges = [(a, b) for a, b in bridges if not a.startswith("C514.")]
        result["parallel"] = {"L504": "C514"}
    for mode in ("RX", "TX"):
        start, ends, internal = config[mode]
        for a, b in internal:
            if parts[a.split(".")[0]]["dnp"]:
                raise ValueError("Unpopulated transition " + a)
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

    if "V4" in roots:
        def dnp(element):
            ET.SubElement(element, "property", name="dnp")

        def swap_throws(element):
            for node in element.findall("net/node[@ref='U507']"):
                if node.get("pin") in {"4", "8"}:
                    node.set("pin", {"4": "8", "8": "4"}[node.get("pin")])

        check("V4", "nets", swap_throws, "swapped RF1 and RF2")
        check("V4", "components/comp[@ref='R533']", dnp, "removed SAW bypass")
        check("V4", "components/comp[@ref='FL502']",
              lambda e: e.remove(e.find("property[@name='dnp']")), "populated spare SAW")
        check("V4", "components/comp[@ref='U502']", dnp, "PA absent")
        check("V4", "components/comp[@ref='C514']", dnp, "missing notch capacitor")
        check("V4", "components/comp[@ref='C549']/value",
              lambda e: setattr(e, "text", "8pF"), "RX shunt retuned")
        check("V4", "nets/net/node[@ref='U502'][@pin='15']",
              lambda e: e.set("pin", "99"), "lost parallel PA pad")
        check("V4", "nets/net/node[@ref='U509'][@pin='3']",
              lambda e: e.set("pin", "99"), "moved DIO8 gate input")
        check("V4", "nets/net/node[@ref='U504'][@pin='6']",
              lambda e: e.set("pin", "99"), "lost detector tap")
        check("V4", "nets/net[@name='RF_ANT']", lambda e: e.set("code", "999"),
              "net renumbering", False)
        return

    check("V3", "components/comp[@ref='C7']/value", lambda e: setattr(e, "text", "10pF"), "value change")
    check("V3", "components/comp[@ref='C7']", lambda e: ET.SubElement(e, "property", name="dnp"), "series DNP")
    check("V3", "nets/net[@name='/RF_ANT']", lambda e: e.remove(e.find("node[@ref='L2']")), "lost shunt")
    check("V3", "nets/net[@name='RF1_TX_EN']/node[@ref='U1']", lambda e: e.set("pin", "999"), "control moved")
    check("LoRa2040", "nets/net[@name='Net-(U2-RF1)']/node[@ref='U2']", lambda e: e.set("pin", "99"), "throw disconnected")
    check("LoRa2040", "nets/net[@name='Net-(U1-RFI_P)']/node[@ref='U3']", lambda e: e.set("pin", "99"), "lost RX leg")
    check("V3", "nets/net[@name='/RF_ANT']", lambda e: e.set("code", "999"), "net renumbering", False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v3", nargs="?")
    parser.add_argument("lora", nargs="?")
    parser.add_argument("--v4", help="check V4 hierarchical XML independently")
    parser.add_argument("--dump", action="store_true", help="print candidate snapshot for manual review")
    args = parser.parse_args()
    if args.v4 and not (args.v3 or args.lora):
        roots = {"V4": ET.parse(args.v4).getroot()}
        snapshot = "v4-snapshot.json"
    elif args.v3 and args.lora and not args.v4:
        roots = {"V3": ET.parse(args.v3).getroot(), "LoRa2040": ET.parse(args.lora).getroot()}
        snapshot = "rf-snapshot.json"
    else:
        parser.error("supply --v4 XML or both V3 and LoRa2040 XML files")
    result = {name: extract(root, name) for name, root in roots.items()}
    actual = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.dump:
        print(actual, end="")
    else:
        expected = Path(__file__).with_name(snapshot).read_text()
        if expected != actual:
            print("".join(difflib.unified_diff(expected.splitlines(True), actual.splitlines(True),
                                              "reviewed", "candidate")))
            raise SystemExit("Review drift before relying on these routes")
        for name, data in result.items():
            for mode in ("RX", "TX"):
                for path in data[mode]:
                    print(name, mode, " → ".join(path))
            for ref, other in data.get("parallel", {}).items():
                print(name, "parallel network", ref, "∥", other)
        trial(roots, result)
