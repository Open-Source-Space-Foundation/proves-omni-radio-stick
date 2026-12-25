# Verification

`verify_omni_stick.py` checks the omni radio stick requirements against component parameters before any PCB work. Each parameter is an interval (min, typical, max) with its source: a datasheet, a measurement, a simulation, or a labelled estimate. Each check is evaluated at every min/max corner, which gives the worst case over all the stated tolerances.

Run it with Python 3 (standard library only, about 10 s):

    python3 verification/verify_omni_stick.py > verification/results.md

`results.md` is the committed output. PASS means the worst case meets the limit. AT RISK means the typical case meets it and the worst case does not. FAIL means the typical case misses it.

This script is the V0 baseline. The executable system model will replace it.

## Antenna patterns

`antenna/` holds NEC2 wire models of both antenna tiers. The link checks read their reduced tables from `antenna/patterns.json`.

    python3 verification/antenna/patterns.py            # needs nec2c (apt install nec2c); writes out/ and patterns.json
    python3 verification/antenna/patterns.py --check    # fails if patterns.json is stale
    python3 verification/antenna/link_sensitivity.py    # R-DL-1 / R-DL-2 for every antenna variant, and the V0 estimates
    python3 -m unittest verification/antenna/test_antenna.py

- `models.py`: geometry and NEC decks. Tier 1 is a quarter-wave ground plane with four drooping radials. Tier 2 is a self-phased full-turn quadrifilar helix (QFH) on 4 in PVC, one coax feed through a feed-board L-match. Its dimensions are the physical build; the wire model scales them by the PVC and radome loading that openEMS measured (#29). The crossed-dipole kit, a hybrid-fed QFH, a Lindenblad and the kit plus a vertical stay as comparison variants.
- `patterns.py`: runs nec2c and reduces each far field to elevation tables. The link tables fold in polarisation: Electra is modelled as a half-wave dipole with a random orientation per packet, so no separate fade term is applied. Single-feed variants count their mismatch loss into 50 ohm, after the model's feed-board match if it has one.
- `out/*.nec`: the input decks. The full far-field CSVs are rebuilt locally and not committed.

The simulated patterns are estimates until a calibrated pattern measurement of each antenna on its mast replaces them (R-ANT-1). `ant_model_db` in the verifier carries the model error until then.
