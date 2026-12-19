| ID | Check | Typical | Worst case | Limit | Result |
|---|---|---|---|---|---|
| R-DL-1 | Tier 1, monopole: worst margin for half of Electra's packets, 10 to 70 deg | 6.22 dB | 2.75 dB | >= 0 | 🟢 PASS |
| R-DL-2 | Tier 2, crossed-dipole kit: 90% of packets decode above this elevation | 12 deg | 19.5 deg | <= 15 | 🟡 AT RISK |
| R-DL-2b | Tier 2 with the 25 W PA box inline (its RX bypass ahead of the LNA) | 14 deg | 22 deg | <= 15 | 🟡 AT RISK |
| R-RX-1 | System noise figure at the antenna connector (baseline) | 1.91 dB | 4.07 dB | <= 3.61 (derived from R-DL-2) | 🟡 AT RISK |
| R-RX-1alt | System NF with a 2nd gain stage after the SAW (study's original chain) | 1.62 dB | 2.8 dB | <= 3.61 (derived from R-DL-2) | 🟢 PASS |
| R-RX-2 | In-band blocker at SX1268 input stays below its 0 dBm operating max (baseline) | -14.05 dBm | -6.05 dBm | <= 0 | 🟢 PASS |
| R-RX-2alt | Same blocker with a 2nd gain stage | 8.45 dBm | 18.95 dBm | <= 0 | 🔴 FAIL |
| R-TX-3 | Own TX leaking through the T/R switch into the LNA (10 dB below its +22 dBm abs max) | -17.8 dBm | -13.5 dBm | <= 12 | 🟢 PASS |
| R-TX-4 | SAW input during own TX with the LNA left on (SAW max +10 dBm) | 4.55 dBm | 11.4 dBm | <= 10 | 🟡 AT RISK |
| R-TX-1 | Barefoot TX power at the antenna connector | 20.4 dBm | 17.95 dBm | >= 19 | 🟡 AT RISK |
| R-IF-1 | Drive delivered to the 25 W PA box J2 (needs +30 dBm) | 20.4 dBm | 17.95 dBm | >= 29.5 | 🔴 FAIL |
| R-UL-1 | Uplink margin at 20 deg, 90% packets, crossed-dipole kit, through the PA box | 4.98 dB | 1.43 dB | >= 6 | 🔴 FAIL |
| R-UL-2 | Barefoot uplink margin at 60 deg, crossed-dipole kit (high passes, bench, close range) | 1.13 dB | -2.42 dB | >= 0 | 🟡 AT RISK |
| R-FQ-1 | Worst frequency error at the receiver as a share of LoRa's BW/4 tolerance (no Doppler correction) | 36.48 % | 38.58 % | <= 50 | 🟢 PASS |
| R-PW-1 | Worst-case 5 V load as a share of the 9 W PoE module | 21.53 % | 29.5 % | <= 80 | 🟢 PASS |
| R-EN-1 | Air inside the sealed mast box on a hot sunny day (parts rated 85 C, keep 10 K margin) | 73.95 C | 110.65 C | <= 75 | 🟡 AT RISK |
| R-CO-1 | Station cost, tier 2 (crossed-dipole kit), run of 100 | 88 $ | 122 $ | <= 100 | 🟡 AT RISK |
| R-CO-1a | Station cost, tier 1 (monopole), run of 100 | 78 $ | 108 $ | <= 100 | 🟡 AT RISK |
| R-CO-1alt | Station cost, tier 2, if built 10 at a time | 106 $ | 144 $ | <= 100 | 🔴 FAIL |
| R-SW-1 | MCU flash used (GRC + growth) | 12.06 % | 16.94 % | <= 50 | 🟢 PASS |
| R-SW-2 | MCU RAM used (GRC + growth) | 12.31 % | 20 % | <= 50 | 🟢 PASS |
| R-SW-3 | MCU GPIO used of 30 | 26 pins | 26 pins | <= 27 | 🟢 PASS |
