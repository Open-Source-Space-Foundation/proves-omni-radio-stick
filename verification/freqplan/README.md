# Frequency plan check

`freqplan.py` answers ticket #16. It lists which harmonics and mixing products of the board's clocks, switching regulators and Ethernet land near the 437 MHz receive channels. It also gives the isolation the layout needs between each source and the LNA input. A second part checks the TX harmonics against a limit and names the US allocation each one lands in.

## What it checks

- **Receive spurs (`FP-RX`).** Each aggressor in `board.toml` produces harmonics `n*f0`. Each pair of aggressors flagged `mix = true` produces two-tone products `|m*fa +- k*fb|` for every harmonic pair up to each aggressor's `max_harmonic`. There is no total-order cut. The conversion loss depends on the pair: `same_die` when the two `dies` lists share a die, `cross_chip` otherwise. The SMPS combs do not mix. Every product inside the analysis span is tested against every receive window, one per channel and LoRa mode. A product's level at the LNA input is its source level minus the declared isolation budget, then minus the SAW and receiver rejection at its offset. It must sit `protection_db` below the noise floor in the channel bandwidth. When a source's tolerance lets adjacent harmonics overlap, the typical frequency is unknown, so the typical offset is the nearest one.
- **TX harmonics (`FP-TX`).** For harmonics 2 to `tx.max_harmonic`, the level is the raw PA harmonic minus the low-pass filter rejection. It is compared with `tx.limit_dbc`.

A CW spur inside the LoRa channel is treated as in-band noise after dechirping. That is why the limit is set against the noise floor. The full list of modelling assumptions is in `board.toml` under `analysis.assumptions` and is repeated in `results.md`.

## Run it

Python 3.11 or later, standard library only.

    python3 verification/freqplan/freqplan.py                 # markdown report to stdout
    python3 verification/freqplan/freqplan.py --json          # every finding, machine-readable
    python3 verification/freqplan/freqplan.py --check         # exit 1 if a FAIL has no valid exception
    python3 verification/freqplan/freqplan.py --svg verification/freqplan/spectrum.svg > verification/freqplan/results.md
    python3 -m unittest discover -s verification/freqplan -v

`results.md` and `spectrum.svg` are committed. CI regenerates them on every commit and fails if they differ from the committed files. After changing `board.toml` or the script, run the regenerate command above and commit the outputs with the change.

## How to read it

Every number is an interval: lo, typical, hi. The worst corner takes the highest level, the lowest isolation, the lowest rejection, the lowest noise floor and the nearest frequency.

- PASS means the worst corner meets the limit.
- AT RISK means the typical case meets it and the worst corner does not.
- FAIL means the typical case misses it.

Section 1 of `results.md` answers "what does the layout need". For each aggressor it gives the required isolation from that source to the LNA input, the declared budget, and the margin between them. Section 2 lists every product inside 430 to 440 MHz. Section 3 lists the TX harmonics. Section 4 lists each estimate and the measurement that replaces it.

## Inputs

All numbers live in `board.toml`. Each interval has a source string that starts with `DS:`, `EST:`, `MEAS:` or `SPEC:`. Each `EST:` names the measurement that replaces it. The script rejects a board file that breaks either rule. When a bench measurement arrives, replace the interval, change its source to `MEAS:`, and regenerate.

## Adding an exception

CI blocks on any FAIL without a valid exception. To accept one:

1. Run `freqplan.py --check`. It prints each blocking finding with its check ID, target and fingerprint.
2. Add an `[[exception]]` entry to `exceptions.toml` with `check`, `target`, `reason`, `approver`, `date` and `fingerprint`. The schema is at the top of that file.
3. Run `--check` again. It should pass.

`reason`, `approver` and `date` must not be empty. An exception whose target matches no finding, or matches a finding that is no longer FAIL, is stale and blocks `--check` until someone removes it.

The fingerprint is a hash of every declaration the finding depends on: its aggressors, its channel and mode, the rejection tables, the receiver noise inputs and the analysis span (and the mixing section for a mixing product). If any of them changes, the exception no longer matches and `--check` fails until someone approves it again. Exceptions do not expire with time.
