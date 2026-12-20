# Verification

`verify_omni_stick.py` checks the omni radio stick requirements against component parameters before any PCB work. Each parameter is an interval (min, typical, max) with its source: a datasheet, a measurement, or a labelled estimate. Each check is evaluated at every min/max corner, which gives the worst case over all the stated tolerances.

Run it with Python 3 (standard library only, about 10 s):

    python3 verification/verify_omni_stick.py > verification/results.md

`results.md` is the committed output. PASS means the worst case meets the limit. AT RISK means the typical case meets it and the worst case does not. FAIL means the typical case misses it.

This script is the V0 baseline. The executable system model will replace it.

`station_survey.py` counts receiver setups at the TinyGS stations that decoded Electra, one count per station, with unknowns in the denominator. `render_survey.py` draws its output as `research/station-survey.svg`. Both read private TinyGS records, so only aggregates are committed. See `research/station-survey.md`.
