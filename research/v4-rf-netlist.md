# Which RF paths can KiCad prove?

**V4 remains unverified.** The exported netlist can check the order of populated parts between known ports. It cannot supply switch truth tables, establish the purpose of an LC branch, or see inside an RF module. Two public schematics demonstrate where extra information changes the result. Neither is the omni design.

[Download the interactive report](https://raw.githubusercontent.com/Open-Source-Space-Foundation/proves-omni-radio-stick/research/v4-rf-netlist/research/v4-rf-netlist.html) and open it locally. Select the board and direction to see the pin sequence, then expand the net list or the drift trials. [Trace code](trace_rf.py) · [Extracted evidence](rf-snapshot.json) · [Derive the RF chain from a KiCad netlist](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/9)

## Source boundary

On 2026-12-19, the [radio-stick tree at 98f21de](https://github.com/proveskit/proves-radio-stick/tree/98f21dee29b1cbf9f76ed3e1a0cf3188468ff3e4) went through V3. The [merged hardware change](https://github.com/proveskit/proves-radio-stick/pull/1) also identifies V3. The other published heads were [the V3 layout](https://github.com/proveskit/proves-radio-stick/tree/f68d6806f0b8c879b0832e52f4cf7d5b32c186bf) and [the STM32 plan](https://github.com/proveskit/proves-radio-stick/tree/5e4b6219af1e14d083b8c97e058e65cb5f480a92). I found no V4 stick schematic in those refs or their paths in history, tags, releases, local GitHut hardware, GitHub code search, or the default trees of the [station reference](https://github.com/Open-Source-Space-Foundation/proves-ground-station-reference), [GRC](https://github.com/Open-Source-Space-Foundation/ground-radio-controller), omni, and PROVES ground-station repositories. The [omni PRD](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/1) uses V4 for a **sky test** in its verification sequence. That label cannot identify a schematic revision.

To finish, obtain a V4 repository, commit and root schematic with any child sheets, or a revision-identified archive. Verify its title block and assembled variant, export it, identify the actual ports and switch rules, and compare the recovered paths and unresolved branches with the baseline below. A change of reference board needs an explicit scope decision.

## PROVES V3 · a shared antenna port

The [source title block](https://github.com/proveskit/proves-radio-stick/blob/98f21dee29b1cbf9f76ed3e1a0cf3188468ff3e4/proves_radio_stick_V3/proves_radio_stick_V3.kicad_sch#L1-L15) says PROVES Radio Stick V3, rev 3.0, 2026-10-30. KiCad 10.0.1 exported 78 components and 104 nets. The [snapshot](rf-snapshot.json) retains the focused subset including pin functions, part fields and selected ground returns. A dot separates reference and pin.

| Mode | Ordered path | Assumed powered state |
|---|---|---|
| RX | J2.1 → C7.2 → C7.1 → U3.21 ANT | RXEN high, TXEN low |
| TX | U3.21 ANT → C7.1 → C7.2 → J2.1 | RXEN low, TXEN high |

- **Direct observation.** `/RF_ANT` joins J2.1, C7.2 and L2.1. `Net-(U3-ANT)` joins C7.1 and U3.21. L2.2 goes to ground. All five RF signal pins are passive in the export, including the connector’s “In” pin. The [C7 and L2 descriptions](https://github.com/proveskit/proves-radio-stick/blob/98f21dee29b1cbf9f76ed3e1a0cf3188468ff3e4/proves_radio_stick_V3/proves_radio_stick_V3.kicad_sch#L22192-L22284) call the 100 pF series part a DC block and the 120 nH shunt an ESD/DC return. Their connectivity alone could suggest a matching section. Preserve both in circuit analysis, without inventing a tuned match or counting L2 as a series loss.
- **Mode interpretation.** [Ebyte’s pin table](https://www.cdebyte.com/products/E22-400M30S/2) defines active-high receive and transmit enables on U3.6 and U3.7 and the shared antenna on pin 21. The [pin map](https://github.com/proveskit/proves-radio-stick/blob/98f21dee29b1cbf9f76ed3e1a0cf3188468ff3e4/proves_radio_stick_V3/pinmap/pinmap.csv#L10-L11) and export tie them to PA3 (U1.26 via RF1_RX_EN) and PA2 (U1.25 via RF1_TX_EN). R11/R12 each pull down through 10 kΩ. The [schematic note](https://github.com/proveskit/proves-radio-stick/blob/98f21dee29b1cbf9f76ed3e1a0cf3188468ff3e4/proves_radio_stick_V3/proves_radio_stick_V3.kicad_sch#L9816) describes both low at startup. Both high is unresolved and should never be inferred as a permitted route. RF_PWR_EN to U19.3 controls power. It is separate from path selection.
- **Boundary.** U3 is an E22-400M30S module. Stop at ANT. No external route through the module’s internal PA, LNA, matching components or switch is visible. The commanded states above do not prove firmware timing or actual isolation.

## LoRa2040 · a visible switch and integrated match

The independent [LoRa2040 schematic](https://github.com/maholli/lora2040/blob/9aea333fa28cc34e5e3df0f891b31c5ea3c8509e/board/lora2040.kicad_sch) exported 57 components and 79 nets. U1 is an SX1262. U3 is a [Johanson 862–928 MHz matched filter](https://www.johansontechnology.com/docs/4477/IPD-0900FM15K0039001E.pdf) with separate RX and TX ports. This exercises extraction only. Its values and performance cannot be transferred to 437 MHz. The [Infineon BGS12WN6 truth table](https://www.infineon.com/dgdl/Infineon-BGS12WN6-DataSheet-v02_08-EN.pdf?fileId=5546d4626b2d8e69016b89d2b3334727) supplies the missing transitions for powered U2.

| State | Ordered path using those part rules |
|---|---|
| CTRL low · RX | J1.1 → C8.1 → C8.2 → U2.5 common → U2.3 RF1 → U3.6 → {U3.4 → U1.21 RFI_P, U3.3 → U1.22 RFI_N} |
| CTRL high · TX | U1.23 RFO → U3.1 → U3.8 → U2.1 RF2 → U2.5 common → C8.2 → C8.1 → J1.1 |

The [pin evidence](rf-snapshot.json) shows DIO2 (U1.12) through R4 to U2.6 CTRL with C14 to ground. GPIO12 (U5.15) through R3 feeds U2.4 VDD with C15 to ground. Control and power are distinct. The pin named RFIN is the common port in both directions. A name-based direction rule would lose TX. The two RX legs form one differential endpoint. Treating every pin of the filter as mutually connected would invent a bypass.

At RFO, L1 (47 nH) leads to VR_PA (U1.24) with C1 and C2 to ground. Record the bias branch for review and circuit simulation. Its effect cannot be reduced to a series stage by the netlist. U3's part definition establishes its matched-filter role. The 39 pF C8 is in series on both paths, with no unique purpose established by the connectivity.

## Comparison with the hand-written omni chain

| Baseline | What the reference designs establish |
|---|---|
| [V0 RX](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/f344eeb7af80c3e751ce14cc9d4670f071d08c88/verification/verify_omni_stick.py#L165-L195) starts with pigtail, optional external PA bypass, stub + GDT, preselector, T/R switch, limiter, LNA1, SAW, optional LNA2, splitter, then SX1268 for noise. | V3 reaches a module, LoRa2040 reaches a switch, integrated filter and differential radio pins. Neither export validates the proposed omni protection, gain stages, SAW, splitter or losses. External cabling and amplifier variants require a system boundary outside the PCB. |
| [V0 TX](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/f344eeb7af80c3e751ce14cc9d4670f071d08c88/verification/verify_omni_stick.py#L223-L224) subtracts match, switch, preselector and stub losses from SX1268 output at the stick port. | This suggests a radio → match → switch → preselector → stub → connector route with the [PRD diagram](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/1). The scalar sum alone is invariant under reordering. Neither fixture verifies this chain or connector power. |

[Open product decisions](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/20#issuecomment-7876511168) selects **one SX1268** and scheduled modes. The old two-radio splitter assumption needs reconciliation before accepting any generated model. A remaining tap or unused port needs explicit treatment. Do not impose a second radio or automatically delete a physical loss term.

## Minimum information to try

These are alternatives for [Which RF annotations and drift checks will hardware designers maintain?](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/25). Neither trial establishes a universal minimum or settles ownership.

1. **No new fields for the two fixtures.** A reviewed sidecar selects antenna/radio endpoints, active variant, allowed modes and ambiguous groups. A part table keyed by verified part identity maps physical pins, differential pairs, valid transitions and power conditions. This fits the examples, with manual bindings in [the fixture code](trace_rf.py). Some part-number fields are empty. Never infer an unknown part from its footprint alone.
2. **Sparse schematic overrides.** Keep reusable pin rules in the same table. Mark only ambiguous ports or roles, e.g. `RFRole=antenna`, and ambiguous group membership such as `RFGroup=tx_match` with explicit boundary pins in the mapping. Resolve these by sheet path and symbol UUID with refdes for display. Derive order from connectivity. Avoid duplicating an ordered list in symbol fields.

**Drift check candidate.** Pin the KiCad version, source revision, assembly population and reviewed part-rule versions. Compare normalized pin sets, control bindings, values, part identity, DNPs, shunts and per-mode routes to the reviewed snapshot. Show before/after paths. Flag missing or multiple routes, swapped throws, unsupported simultaneous states, unbound ports, unknown parts, dangling overrides, loops and new branches for review. Check group boundaries and any intentional couplers or terminations by hand. Changes in rule semantics also need review even when XML is unchanged. Possible ownership split for discussion is designer review of board intent and model maintainer review of pin rules and tests.

**Experiment scope.** [The script](trace_rf.py) takes explicit anchors and mode-specific internal transitions, traverses populated two-terminal candidates on selected nets and requires exactly one simple path per destination pin. XML alone does not cross a component. It compares a selected snapshot, including net names, so cosmetic renames may trigger review. It does not discover arbitrary boards, validate placement, simulate parasitics or prove control logic. Six independent in-memory changes were detected (C7 value, C7 DNP, missing L2 connection, moved TX control, missing RF1 connection, broken positive RX leg). Renumbering a net code was ignored. These trials check the detector on these fixtures only.

**Bench boundary.** No RF performance estimates are added. Check sequencing and default states with logic traces during reset and transitions. Check matching and isolation with calibrated network measurements at defined ports in each applicable state, connector power into a rated load with a power meter, and receiver noise or sensitivity with calibrated RF input. Connectivity cannot close those gates.

## Reproduce from the research branch

Run from the repository root with Git, curl, Python 3.10+ and KiCad CLI 10.0.1. On macOS the app bundle may require `export KICAD_CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli`. Expected Git blob IDs in order are `dd088af9bc07d91f0dd65a814aa24923a7d8d681` and `f2ddfadaf0fb7a33df6854463501cb39bfe20248`.

```sh
set -eu
work=$(mktemp -d)
curl -fsSL https://raw.githubusercontent.com/proveskit/proves-radio-stick/98f21dee29b1cbf9f76ed3e1a0cf3188468ff3e4/proves_radio_stick_V3/proves_radio_stick_V3.kicad_sch -o "$work/V3.kicad_sch"
curl -fsSL https://raw.githubusercontent.com/maholli/lora2040/9aea333fa28cc34e5e3df0f891b31c5ea3c8509e/board/lora2040.kicad_sch -o "$work/lora.kicad_sch"
kc=${KICAD_CLI:-kicad-cli}
"$kc" version
for board in V3 lora; do
  git hash-object "$work/$board.kicad_sch"
  "$kc" sch export netlist --format kicadxml -o "$work/$board.xml" "$work/$board.kicad_sch"
done
python3 research/trace_rf.py "$work/V3.xml" "$work/lora.xml"
```

Expect five path lines, six detected changes and one ignored renumbering. Use `--dump` to inspect a new candidate separately. Review the differences before replacing any baseline. The HTML embeds the selected paths and nets for offline use.
