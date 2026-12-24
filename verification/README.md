# Verification

`verify_omni_stick.py` checks the omni radio stick requirements against component parameters before any PCB work. Each parameter is an interval (min, typical, max) with its source: a datasheet, a measurement, or a labelled estimate. Each check is evaluated at every min/max corner, which gives the worst case over all the stated tolerances.

Run it with Python 3 (standard library only, about 10 s):

    python3 verification/verify_omni_stick.py > verification/results.md

`results.md` is the committed output. PASS means the worst case meets the limit. AT RISK means the typical case meets it and the worst case does not. FAIL means the typical case misses it.

This script is the V0 baseline.

## Rust model

The same 22 checks run on the PROVES system model (`proves-system-model`, private) from this folder's Rust crate. The parameters live in `src/params.rs` with their sources, and the budgets in `src/model.rs` and `src/checks.rs`.

    cd verification
    cargo test                                        # results.md reproduced byte for byte
    cargo run --release                               # the results table
    cargo run --release -- --detail > results-detail.md

`results-detail.md` adds what V0 cannot show: an outward-rounded interval enclosure over the whole parameter box (no monotonicity assumption), a seeded Monte Carlo with triangular (min, typical, max) draws and the share of draws that meet the limit, and the parameter that moves each result most. A test fails when the committed file is out of date.

The crate fetches the private toolkit with the machine's git credentials. The first build compiles GMP and MPFR, about 3 minutes.
