# Frequency plan check

`freqplan.py` answers ticket #16. It lists which harmonics and mixing products of the board's clocks, switching regulators and Ethernet land near the 437 MHz receive channels. It also gives the isolation the layout needs between each source and the LNA input. A second part checks the TX harmonics against a limit and names the US allocation each one lands in.

## What it checks

- **Receive spurs (`FP-RX`).** Each aggressor in `board.toml` produces harmonics `n*f0`. Mixing products come from the mixers described below. Every product inside the analysis span is tested against every receive window, one per channel and LoRa mode. The only receive channel is 437.400 MHz. A product's level at the LNA input is its level where it is made, minus the isolation from there to the LNA input, minus the SAW and receiver rejection at its offset. It must sit `protection_db` below the noise floor in the channel bandwidth. When a source's tolerance lets adjacent harmonics overlap, the typical frequency is unknown, so the typical offset is the nearest one.
- **TX harmonics (`FP-TX`).** For harmonics 2 to `tx.max_harmonic`, the level is the raw PA harmonic minus the low-pass filter rejection. It is compared with `tx.limit_dbc`.

A CW spur inside the LoRa channel is treated as in-band noise after dechirping. That is why the limit is set against the noise floor. The full list of modelling assumptions is in `board.toml` under `analysis.assumptions` and is repeated in `results.md`.

## How mixing products are modelled

Two signals make a mixing product only where they meet in a nonlinear element. Each such element is a `[[mixer]]` in `board.toml`, with the list of signals that reach it. A pair of signals that meets in no element makes no product.

For each pair of inputs to a mixer, harmonic `m` of one and harmonic `k` of the other make products at `m*fa + k*fb` and `|m*fa - k*fb|`. Every `m` and `k` that lands in the analysis span is checked. There is no order cut.

Four numbers decide how loud a product is at the LNA input:

| Number | Meaning |
|---|---|
| Source level | The harmonic's level where the signal starts, from the trapezoid model. |
| `injection_db` | How far below its source level the signal arrives at the element. 0 dB for a signal the element makes, drives, or receives at one of its pins. 40 to 60 dB for the buck, which reaches the chips as ripple on the 3.3 V rail. |
| `conversion_loss_db` or the intercepts | How much weaker the product is than its inputs. A switching element (CMOS logic, chip pins) gives the weaker input minus the conversion loss. The LNA gives P_a + P_b - IIP2 for second order and 2 P_a + P_b - 2 IIP3 for third order, from its datasheet IIP3. |
| `output_isolation_db` | The coupling from the element to the LNA input. It reuses that chip's layout budget. It is 0 dB for the LNA, where the product is already at the input. |

The declared mixers are the RP2354A (core, clocks and I/O), the SX1268 (SPI and XTA pins), the W5500 die, and the LNA. Every line aggressor reaches the LNA at its own isolation budget, so every pair meets there at least. A product's id names the element that made it, for example `sysclk*3-xtal_mcu*1[rp2354a]`.

Products whose worst-corner level at the LNA input is below the lowest receive threshold pass in every window. They are not listed. Harmonic levels fall with `n`, so this also bounds how far the search runs.

## Design decisions and operating states

`board.toml` records each design choice the check depends on as a `[[decision]]`: the statement, why, its source, the fields it sets (`fixes`), and what guards it. `results.md` shows them at the top. The schematic and the firmware must follow them. CI runs the check on every commit, so changing a divider or a part re-runs it. `f_allowed_hz` on an aggressor rejects a frequency outside the part's limits when the board is parsed.

An `[[operating_state]]` says whether the radio receives. An aggressor can list the states it exists in. A product exists in the states its aggressors share. A finding in a state without receive is reported, marked with its state, and does not block CI. A state without receive needs a `reason`. Today only the free-running buck (`boot`) is in such a state, by decision D5.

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

`results.md` starts with the design decisions. Section 1 answers "what does the layout need". For each aggressor it gives the required isolation from that source to the LNA input, the declared budget, and the margin between them. Section 2 lists the mixers. Section 3 lists every product inside 430 to 440 MHz. Section 4 lists the TX harmonics. Section 5 lists each estimate and the measurement that replaces it.

## Inputs

All numbers live in `board.toml`. Each interval has a source string that starts with `DS:`, `EST:`, `MEAS:` or `SPEC:`. Each `EST:` names the measurement that replaces it. The script rejects a board file that breaks either rule. When a bench measurement arrives, replace the interval, change its source to `MEAS:`, and regenerate.

## Adding an exception

CI blocks on any FAIL without a valid exception. To accept one:

1. Run `freqplan.py --check`. It prints each blocking finding with its check ID, target and fingerprint.
2. Add an `[[exception]]` entry to `exceptions.toml` with `check`, `target`, `reason`, `approver`, `date` and `fingerprint`. The schema is at the top of that file.
3. Run `--check` again. It should pass.

`reason`, `approver` and `date` must not be empty. An exception whose target matches no finding, or matches a finding that is no longer FAIL, is stale and blocks `--check` until someone removes it.

The fingerprint is a hash of every declaration the finding depends on: its aggressors, its channel and mode, the rejection tables, the receiver noise inputs, the analysis span, the operating states it exists in, and the mixer that made it (for a mixing product). If any of them changes, the exception no longer matches and `--check` fails until someone approves it again. Exceptions do not expire with time.
