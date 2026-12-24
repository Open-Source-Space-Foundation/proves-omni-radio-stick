# Frequency plan check

`freqplan.py` answers ticket #16. It lists which harmonics and mixing products of the board's clocks, switching regulators and Ethernet land near the 437 MHz receive channels. It also gives the isolation the layout needs between each source and the LNA input. A second part checks the TX harmonics against a limit and names the US allocation each one lands in.

## What it checks

- **Receive spurs (`FP-RX`).** Each aggressor in `board.toml` produces harmonics `n*f0`. Mixing products come from the mixers described below. Every product inside the analysis span is tested against every receive window, one per channel and LoRa mode. The only receive channel is 437.400 MHz. A product's level at the LNA input is its level where it is made, minus the isolation from there to the LNA input, minus the SAW and receiver rejection at its offset. It must sit `protection_db` below the noise floor in the channel bandwidth. When a source's tolerance lets adjacent harmonics overlap, the typical frequency is unknown, so the typical offset is the nearest one.
- **TX harmonics (`FP-TX`).** For harmonics 2 to `tx.max_harmonic`, the level is the raw PA harmonic minus the low-pass filter rejection. It is compared with `tx.limit_dbc`.

A CW spur inside the LoRa channel is treated as in-band noise after dechirping. That is why the limit is set against the noise floor. The full list of modelling assumptions is in `board.toml` under `analysis.assumptions` and is repeated in `results.md`.

## How mixing products are modelled

Two signals make a mixing product only where they meet in a nonlinear element. Each such element is a `[[mixer]]` in `board.toml`, with the list of signals that reach it. A pair of signals that meets in no element makes no product.

For each pair of inputs to a mixer, harmonic `m` of one and harmonic `k` of the other make products at `m*fa + k*fb` and `|m*fa - k*fb|`. Every `m` and `k` that lands in the analysis span is checked. There is no order cut and no harmonic cap. The trapezoid envelope falls with `n`, so for each aggressor and each mixer pair the search stops at the first harmonic whose best case cannot reach the search floor. Nothing above it can.

Four numbers decide how loud a product is at the LNA input:

| Number | Meaning |
|---|---|
| Source level | The harmonic's level where the signal starts, from the trapezoid model. |
| `injection_db` | How far below its source level the signal arrives at the element. 0 dB for a signal the element makes, drives, or receives at one of its pins. 40 to 60 dB for the buck, which reaches the chips as ripple on the 3.3 V rail. |
| `conversion_loss_db` or the intercepts | How much weaker the product is than its inputs. A switching element (CMOS logic, chip pins) gives the weaker input minus the conversion loss. The LNA gives P_a + P_b - IIP2 for second order and 2 P_a + P_b - 2 IIP3 for third order, from its datasheet IIP3. |
| `output_isolation_db` | The coupling from the element to the LNA input. It reuses that chip's layout budget. It is 0 dB for the LNA, where the product is already at the input. |

The declared mixers are the RP2354A (core, clocks and I/O), the SX1268 (SPI and XTA pins), the W5500 die, and the LNA. Every line aggressor reaches the LNA at its own isolation budget, so every pair meets there at least. A product's id names the element that made it, for example `sysclk*3-xtal_mcu*1[rp2354a]`.

The search floor is `analysis.coherent_headroom_db` (10 dB) below the lowest receive threshold, at the LNA input in the worst corner. A product below the threshold passes alone, but hundreds of them on one coincident line add, so the search goes deeper than the threshold. Weaker products are not listed. This is a cut, and it is measured: on the 438.000 MHz line the worst-corner margin is -35.2 dB with no headroom, -36.6 dB at 10 dB, and -40.0 dB at 40 dB. The typical margin, which decides FAIL, stays at 18.3 dB throughout. A deeper search costs run time (about 2 s at 10 dB, 4 s at 20 dB, 38 s at 40 dB). The board fails to parse outside 0 to 40 dB.

## Coincident lines

Clocks locked to the same crystal put many products on exactly the same frequency. At 438.000 MHz, for example, hundreds of RP2354A products coincide. They add. Pinned products in one window whose typical frequencies agree to 1 Hz and whose intervals overlap are judged together as one line. The worst corner adds their voltages in phase, which is the loudest they can be. The typical case adds their powers. The line's status replaces each member's own status. Unpinned products (combs whose tolerance lets adjacent harmonics overlap) stand alone, because nothing fixes their phase or frequency relative to each other. Products from two different crystals that happen to share a typical frequency are also added in phase, which is conservative.

Each verdict has one target id. A line with two or more products is `line@<typical Hz>@<window>`, for example `line@438000000Hz@437.400/SF7-BW500`. A pinned product alone on its frequency keeps its own id, `<product>@<window>`. Unpinned products and broadband line codes always keep their own id. When a product joins a line, an exception written for the product alone goes stale, and `--check` names the line it now belongs to.

## Design decisions and operating states

`board.toml` records each design choice the check depends on as a `[[decision]]`: the statement, why, its source, what guards it, and the values it `requires`. `results.md` shows them at the top. The schematic and the firmware must follow them.

Each entry in `requires` is a path into `board.toml` and one test, for example `{ path = "aggressor[spi_sx].f0_hz.nominal", equals = 15e6 }`. A path is `key` or `key[name]` segments joined by dots. `[name]` picks the one list entry whose `name`, `id` or `aggressor` matches. The tests are `equals`, `contains` (text) and `length` (list). The board fails to parse when a path is malformed, does not resolve, or holds a different value. To change a required value, change the decision with it. `f_allowed_hz` on an aggressor also rejects a frequency outside the part's limits.

An `[[operating_state]]` says whether the radio receives. An aggressor can list the states it exists in. A product exists in the states its aggressors share. A finding in a state without receive is reported, marked with its state, and does not block CI. Such a state needs a `reason` and names the `decision` that makes it true. That decision lists in `scopes` every aggressor allowed to live only in states without receive. Any other aggressor placed only there fails to parse. Today only the free-running buck (`boot`) is scoped, by decision D5.

## Evaluation scope (decision D0)

Some fields decide whether a product is judged at all: the operating states and whether each receives, the states each aggressor lives in, whether it is enabled and its kind, the inputs of each mixer, the LoRa modes and their bandwidths, the law of each mixer, the analysis span, and each decision's `scopes`. Editing them can remove a FAIL without changing any level. Splitting the receive state, disabling an aggressor or dropping a mixer input all do. Decision D0 pins the sha256 digest of exactly these fields (`{ path = "evaluation_scope", sha256 = "..." }`), and the board fails to parse without it. The guarantee is this: an edit cannot silence a finding through these fields without changing D0 in the same change. It does not judge whether the edit is right. The reviewer does, and `results.md` draws the scope out as tables under "Evaluation scope", so the change shows in the diff. For a deliberate change, run `freqplan.py --print-scope-digest` and put the printed digest in D0. Levels and budgets are not in the scope. The decisions that set them guard them with `requires`.

## Approval

`approved_by`, `approved_on` and `approved_fingerprint` record who signed a decision and what they signed. Only the approver fills them in, never an agent (#25). The fingerprint is a hash of the decision's statement, why, requires and scopes. `--check` and `results.md` show it as "Content fingerprint" for each pending decision, and the approver copies it. When that content changes later, the fingerprint no longer matches. The decision then counts as pending again and is marked "approval lapsed: content changed". An unapproved decision does not block CI. `--check` and `results.md` list it under "Pending approval", and a scoping decision shows the findings it keeps from blocking.

## Run it

Python 3.11 or later, standard library only.

    python3 verification/freqplan/freqplan.py                 # markdown report to stdout
    python3 verification/freqplan/freqplan.py --json          # every finding, machine-readable
    python3 verification/freqplan/freqplan.py --check         # exit 1 if a FAIL has no valid exception
    python3 verification/freqplan/freqplan.py --print-scope-digest   # the digest D0 must require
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

`reason`, `approver` and `date` must not be empty. An exception whose target matches no verdict, names a product that is now judged on a coincident line, or matches a verdict that is no longer FAIL, is stale and blocks `--check` until someone removes it.

The fingerprint is a hash of every declaration the finding depends on: its aggressors, its channel and mode, the rejection tables, the receiver noise inputs, the analysis span, the operating states it exists in, and the mixer that made it (for a mixing product). If any of them changes, the exception no longer matches and `--check` fails until someone approves it again. Exceptions do not expire with time.
