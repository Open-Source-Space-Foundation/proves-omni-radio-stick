# Which RF paths can KiCad prove?

**V4 has one identifiable receive chain and one transmit chain at 437 MHz** given the fitted variant, defined radio ports and switch rules below. KiCad supplies wiring and component fields. Direction, active port pairs and the purpose of a network still require design information. This resolves the missing-reference question in [Omni #9](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/9). The single-SX1268 Omni remains a separate design.

[Offline interactive report](v4-rf-netlist.html) · [V4 pin evidence](v4-snapshot.json) · [Trace and drift checks](trace_rf.py) · [Assembly check](check_v4_population.py)

## V4 · discrete LR2021 front end

KiCad CLI 10.0.8 exported **218 components and 185 nets** from the [root](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/proves_radio_stick_V4.kicad_sch#L1-L16) including the [RF sheet](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/rf.kicad_sch#L1-L15), both rev 4.0 at `6cebccf`. Root comment 3 still names the old Ebyte module. U501 and the assembly data identify the LR2021. Scope is the LF port at J2. J501 serves the separate 2.4 GHz experiment.

**Population.** The [CPL](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/jlcpcb/production_files/CPL-proves_radio_stick_V4.csv) and [BOM](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/jlcpcb/production_files/BOM-proves_radio_stick_V4.csv) agree with the XML on 197 unique fitted designators and values after excluding bare probe pads, holes and DNPs. **Order-file warning** — FL501, L507, U501 and U502 each occur twice in the BOM and [consignment list](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/jlcpcb/production_files/CONSIGN-proves_radio_stick_V4.csv), once in the CPL. Count each once for topology. Reconcile the duplicates before ordering. This establishes the intended population only.

### Ordered paths

| Mode | Series path in signal order, with grouped stages |
|---|---|
| RX | J2.1 → L509 → L508 → U507 ANT 2 → RF1 4 → FL501 2→5 → C544 → U508 2→7 → C547 → R533 → R535 → C548 → L511 → U501.29 RFI_LF |
| TX | U501.27/28 RFO_LF → L503 → C512 → (L504 ∥ C514) → L505 → R511 → C517 → L506 → U502 4/5→14/15/16 → C526 → U504 1→4 → U507 RF2 8 → ANT 2 → L508 → L509 → J2.1 |

A dot separates reference and pin. The [snapshot](v4-snapshot.json) shows the individual pins. It uses .28, .4 and .14 as representatives of electrically common package pads and L504 for the parallel pair. The checker verifies these ties before walking. Without grouping the parallel LC, two graph walks describe the same physical stage.

- **Common network.** From J2 the low-pass ladder has C543, L509, C542, L508, C541 (6.8 pF, 22 nH, 12 pF, 22 nH, 6.8 pF). The capacitors shunt to ground. L2 is a 120 nH shunt identified as an ESD/DC return in the [switch notes](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/rf.kicad_sch#L29842). Its intended role cannot be inferred from a shunt symbol.
- **RX.** The [first SAW](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/rf.kicad_sch#L29875) precedes the TQP3M9036 LNA. L510 feeds its output from +3V3. R533 (0 Ω) bypasses the unpopulated second SAW FL502. The nominal 10 dB pad uses R534/R535/R536 (100/75/100 Ω). The input match is C548 series 39 pF, C549 shunt 4.7 pF, L511 series 47 nH.
- **TX.** The [radio match](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/rf.kicad_sch#L29754) includes shunts C513/C515 and the parallel notch L504 (8.2 nH) with C514 (3.9 pF). L502 is a bias feed. C516 is DNP. The fitted R510/R511/R512 pad (294/18/294 Ω) is nominally 3 dB, superseding the early 6 dB description in [decisions 6, 25 and 40](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/DECISIONS.md). At the [PA](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/rf.kicad_sch#L29809), L506 is a 0 Ω link despite its prefix, C518/C519/C527 are DNP, C525 is a 15 pF shunt and L507 feeds PA_VCC. A TP501–TP503 bypass requires physical rework. The [coupler](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/rf.kicad_sch#L29820) sends samples via pins 6 and 3 to U505 and U506. These branches stay out of the through path.
- **Unresolved.** The schematic labels match values as starting points. Neither the netlist nor a pad value establishes actual gain, match, loss, harmonic rejection, stability or leakage at 437 MHz. Check vendor pin tables and RF measurements before reusing the rules.

### Powered switch interpretation

The [schematic control notes](https://github.com/proveskit/proves-radio-stick/blob/6cebccfd4bc08f5ae48f6898517d3fae31a10a5a/proves_radio_stick_V4/rf.kicad_sch#L29842-L29886) and decisions 20 and 29 supply the logic interpretation. The XML binds U507.7 to +3V3 and U507.6 EN to the R528/R529 divider. Assume valid supplies and EN high. U509 combines RF1_TX_EN, DIO8 and RF_TOT_OK. Q501 inverts its PA_EN output at CTRL. U511 gates PA power separately using only RF1_TX_EN and RF_TOT_OK, with upstream RF_VCC required.

| Condition | Switch | Consequence |
|---|---|---|
| RX, PA_EN low, DIO7 low | CTRL high, ANT ↔ RF1 | LNA enabled via R531 |
| TX request and timer OK, DIO8 low | CTRL high, ANT ↔ RF1 | PA supply can be on before the switch changes |
| TX request and timer OK, DIO8 high | CTRL low, ANT ↔ RF2 | PA path selected. Intended TX also requires LNA shutdown |
| Reset or timeout with valid switch supply | PA_EN low, ANT ↔ RF1 | RX selection alone does not enable the LNA. R532 pulls shutdown high when DIO7 floats |
| EN low or invalid supply | No route assumed | Do not infer a usable path or safe isolation |

Test transitions, including the pre-bias interval and timer trip. Connectivity cannot prove timing, valid firmware states or safe operation. These are V4 rules only.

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
| [V0 RX](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/f344eeb7af80c3e751ce14cc9d4670f071d08c88/verification/verify_omni_stick.py#L165-L195) starts with pigtail, optional external PA bypass, stub + GDT, preselector, T/R switch, limiter, LNA1, SAW, optional LNA2, splitter, then SX1268 for noise. | V4 has a common LPF, switch, SAW **before** a single LNA, bypassed spare SAW and pad. No corresponding limiter, splitter or stub/GDT stage was identified on this route. Recompute noise and blocking for Omni’s chosen order. External cabling and amplifier variants require a system boundary outside the PCB. |
| [V0 TX](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/f344eeb7af80c3e751ce14cc9d4670f071d08c88/verification/verify_omni_stick.py#L223-L224) subtracts match, switch, preselector and stub losses from SX1268 output at the stick port. | This suggests a radio → match → switch → preselector → stub → connector route with the [PRD diagram](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/1). The scalar sum alone is invariant under reordering. V4 adds an onboard PA, coupler and pads and uses a shared LPF. Its LR2021 match and output budget do not establish SX1268 connector power. |

[Open product decisions](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/20#issuecomment-7876511168) selects **one SX1268** and scheduled modes. The old two-radio splitter assumption needs reconciliation before accepting any generated model. A remaining tap or unused port needs explicit treatment. Do not impose a second radio or automatically delete a physical loss term.

## Minimum information to try

These are alternatives for [Which RF annotations and drift checks will hardware designers maintain?](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/25). Neither trial establishes a universal minimum or settles ownership.

1. **No new fields for the three fixtures.** A reviewed sidecar selects antenna/radio endpoints, active variant, allowed modes and ambiguous groups. A part table keyed by verified part identity maps physical pins, differential pairs, valid transitions and power conditions. This fits the examples, with manual bindings in [the fixture code](trace_rf.py). For V4, bind the LF port, tied package pads, L504 ∥ C514, R533/FL502 variant and Q501 inversion explicitly. Some part-number fields are empty. Never infer an unknown part from its footprint alone.
2. **Sparse schematic overrides.** Keep reusable pin rules in the same table. Mark only ambiguous ports or roles, e.g. `RFRole=antenna`, and ambiguous group membership such as `RFGroup=tx_match` with explicit boundary pins in the mapping. Resolve these by sheet path and symbol UUID with refdes for display. Derive order from connectivity. Avoid duplicating an ordered list in symbol fields.

**Drift check candidate.** Pin the KiCad version, source revision, assembly population and reviewed part-rule versions. Compare normalized pin sets, control bindings, values, part identity, DNPs, shunts and per-mode routes to the reviewed snapshot. Show before/after paths. Flag missing or multiple routes, swapped throws, unsupported simultaneous states, unbound ports, unknown parts, dangling overrides, loops and new branches for review. Check group boundaries and any intentional couplers or terminations by hand. Changes in rule semantics also need review even when XML is unchanged. Possible ownership split for discussion is designer review of board intent and model maintainer review of pin rules and tests.

**Experiment scope.** [The script](trace_rf.py) takes explicit anchors and mode-specific internal transitions, traverses populated two-terminal candidates on selected nets and requires exactly one simple path per destination pin. XML alone does not cross a component. It compares a selected snapshot, including net names, so cosmetic renames may trigger review. It does not discover arbitrary boards, validate placement, simulate parasitics or prove control logic. V4 tracks 45 nets and 107 parts plus selected ground and supply pins. It detected nine independent mutations covering swapped throws, open bypass, fitted spare filter, absent PA, broken notch, retuned RX shunt, split PA pads, moved DIO8 input and lost detector tap. Net renumbering was ignored. The earlier fixtures detected six changes (C7 value, C7 DNP, missing L2 connection, moved TX control, missing RF1 connection, broken positive RX leg). Renumbering a net code was ignored. These trials check the detector on these fixtures only.

**Bench boundary.** No RF performance estimates are added. Check sequencing and default states with logic traces during reset and transitions. Check matching and isolation with calibrated network measurements at defined ports in each applicable state, connector power into a rated load with a power meter, and receiver noise or sensitivity with calibrated RF input. Connectivity cannot close those gates.

## Reproduce V4

Run from this repository with Git, Python 3.10+ and KiCad CLI 10.0.8. Supply a clean checkout of the pinned commit or fetch it as below. Export the root to preserve cross-sheet connectivity.

```sh
set -eu
work=$(mktemp -d)
git init -q "$work/stick"
git -C "$work/stick" fetch --depth=1 https://github.com/proveskit/proves-radio-stick.git 6cebccfd4bc08f5ae48f6898517d3fae31a10a5a
git -C "$work/stick" checkout -q --detach FETCH_HEAD
v4="$work/stick/proves_radio_stick_V4"
kc=${KICAD_CLI:-kicad-cli}
"$kc" version
"$kc" sch export netlist --format kicadxml -o "$work/v4.xml" "$v4/proves_radio_stick_V4.kicad_sch"
python3 research/check_v4_population.py "$work/v4.xml" "$v4/jlcpcb/production_files"
python3 research/trace_rf.py --v4 "$work/v4.xml"
```

Expect the duplicate warning above, both routes, the parallel network, nine detections and one ignored renumbering. The population check flags changes to the known duplicate counts for review, including a correction. Use `--dump` only to inspect a candidate snapshot. A matching snapshot checks selected connections and fields, without parsing the design notes or proving the part rules.

## Reproduce earlier comparisons

Run from the repository root with Git, curl, Python 3.10+ and KiCad CLI 10.0.1 (also checked on 10.0.8). On macOS the app bundle may require `export KICAD_CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli`. Expected Git blob IDs in order are `dd088af9bc07d91f0dd65a814aa24923a7d8d681` and `f2ddfadaf0fb7a33df6854463501cb39bfe20248`.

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
