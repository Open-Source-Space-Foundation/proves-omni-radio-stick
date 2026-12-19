# PROVES omni radio stick

A masthead LoRa ground station board for PROVES satellites at 437 MHz. One box at the top of the mast holds the filter, low-noise amplifier, two SX1268 radios and an RP2354A, powered and linked by one Ethernet cable. It works with a simple quarter-wave monopole, or with the crossed-dipole kit that ships with it. Transmit is off unless a licensed amateur operator enables it.

Status: requirements and pre-layout verification. There is no schematic or PCB yet.

## Layout

- `verification/`: requirements, component parameters and the checks that run against them.
- Hardware design files will be added once the verification gates pass.

The product requirements and the plan live in this repo's issues.

## Licence

Hardware: CERN-OHL-W v2. See `LICENSE`.
