# Verification

`verify_omni_stick.py` checks the omni radio stick requirements against component parameters before any PCB work. Each parameter is an interval (min, typical, max) with its source: a datasheet, a measurement, or a labelled estimate. Each check is evaluated at every min/max corner, which gives the worst case over all the stated tolerances.

Run it with Python 3 (standard library only, about 10 s):

    python3 verification/verify_omni_stick.py > verification/results.md

`results.md` is the committed output. PASS means the worst case meets the limit. AT RISK means the typical case meets it and the worst case does not. FAIL means the typical case misses it.

This script is the V0 baseline. The executable system model will replace it.

`freqplan/` holds the frequency plan check for ticket #16. It finds the clock, switcher and Ethernet harmonics and mixing products near the receive channels, gives the layout isolation each source needs, and checks the TX harmonics. Its inputs live in `freqplan/board.toml`. CI runs it on every commit. See `freqplan/README.md`.
