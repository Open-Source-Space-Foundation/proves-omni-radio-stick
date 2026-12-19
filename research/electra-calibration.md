# Electra reception check against V0

**Packet success remains unmeasured for both antennas.** V0 gives positive typical margins at every sampled reception in each target window. The archive contains detections from other receivers, with no verified antenna history, complete transmission log or listening windows. It cannot tell us whether the stick would decode 50% or 90% of eligible packets. [Calibration question][ticket] · [Requirements][prd] · [Reception evidence][records]

| V0 case at the time of each decode | Detections | Station passes | Median margin | Median RSSI difference | Median SNR difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| Monopole, 10°–70° | 3,716 | 1,584 | +9.45 dB | −0.64 dB | **−5.30 dB** |
| Crossed dipole, ≥15° | 2,970 | 1,269 | +6.66 dB | +2.01 dB | **−2.39 dB** |

Differences are measured minus modeled, paired by reception. The samples overlap. Both rows apply hypothetical stick configurations to the same network. The crossed-dipole case includes V0's fade allowance for 90% coverage, so its modeled level is a lower-tail reference. Comparing it with the median of successful decodes cannot validate that quantile.

**Change the range input for historical replay.** Replacing V0's fixed 400 km orbit with propagated range increases modeled power by a median **0.18 dB in October** and **1.03 dB in December**. That moves predicted SNR farther above the measurements in the target windows. The data cannot isolate a power, antenna or receiver-noise correction. Keep V0 unchanged as the baseline. [Flown settings][flight] · [V0 implementation][model]

<details>
<summary>Signal level by instantaneous elevation · 5,194 detections across 800 station-site pairs</summary>

Each cell shows the median over the detections in that bin. Values separated by a slash are **monopole / crossed dipole**. The table above uses medians of paired differences, which can differ from subtracting these column medians.

| Elevation | Detections | Station passes | Reported RSSI, dBm | V0 power, dBm | Reported SNR, dB | V0 SNR, dB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0°–<10° | 1,417 | 811 | −125.75 | −125.86 / −134.23 | −8.25 | −5.30 / −13.68 |
| 10°–<15° | 807 | 526 | −124.00 | −123.56 / −130.27 | −7.25 | −3.01 / −9.71 |
| 15°–<30° | 1,694 | 877 | −122.50 | −121.34 / −126.35 | −6.50 | −0.79 / −5.80 |
| 30°–<50° | 926 | 520 | −120.00 | −119.22 / −120.66 | −5.00 | +1.33 / −0.10 |
| 50°–<70° | 289 | 178 | −118.25 | −120.13 / −116.89 | −3.25 | +0.43 / +3.66 |
| 70°–90° | 61 | 47 | −117.00 | −124.44 / −115.21 | −3.00 | −3.88 / +5.35 |

The archive contains **1,346 distinct received frame events across 2,225 station passes**. Throughout this report a station means a unique pairing of station name and reported coordinates. The 800 pairs contain 798 distinct names. Changes in name or coordinates may split one installation across multiple entries. A station survey should resolve these cases before estimating the distribution of equipment. A pass can enter several bins. The high-elevation bin has only 47 sampled passes, and the actual antennas are unknown. Its stronger RSSI than the monopole forecast cannot establish a shallower overhead null. Near the horizon, selecting only decodes favors strong packets.

The [script](../verification/calibrate_electra.py) calls V0's `dl_margin` at each propagated elevation with typical parameters, one LNA and no PA box. It retains +28.5 dBm provisional bench output, 0.5 dB satellite feed loss, both V0 patterns and fade terms (−3.9 / −8.1 dB), 350 K sky and 125 kHz bandwidth. Predicted SNR equals margin plus the −10 dB threshold. Predicted signal at the antenna reference plane equals SNR plus V0's −120.56 dBm input-referred noise. TinyGS reports radio measurements after an unknown receive chain. RSSI offsets and gains can vary by station.

</details>

<details>
<summary>Uncertainty, sensitivity and a check within the same pass</summary>

For diagnosis, flag any **median difference outside ±3 dB**. This proposed screen corresponds to about a factor of two in power and is comparable to the [V0 worst-case monopole margin][results]. It flags the monopole SNR gap. It cannot certify agreement at an uncalibrated receiver. These 10th–90th percentiles describe scatter conditional on decoding. Frames shared between stations, recurring stations and time-correlated fading preclude treating 5,194 rows as independent trials.

| In each target window | Monopole | Crossed dipole |
| --- | ---: | ---: |
| RSSI difference, p10 to p90 | −8.53 to +13.74 dB | −6.34 to +16.77 dB |
| SNR difference, p10 to p90 | −9.60 to +0.67 dB | −8.87 to +4.29 dB |
| Median of per-pass median SNR differences | −5.70 dB | −2.39 dB |
| Median of per-station median SNR differences | −6.00 dB | −2.81 dB |
| Median SNR difference with TLE within six hours | −5.34 dB (2,940) | −2.44 dB (2,362) |
| Median SNR difference using propagated range | −5.57 dB | −2.60 dB |

The range-only sensitivity adds 20 log₁₀(V0 slant range / SGP4 range) to the V0 signal. A separate ±5 s time shift changes elevation by up to 2.01° and Doppler by up to 586 Hz at the 90th percentile of the larger absolute shift per detection. Timing can move rows across bin boundaries. The stress test uses the loader’s clock threshold. Measuring receiver timing error requires a synchronized reference clock.

Across **494 station passes at 292 stations** with at least 60 s between endpoints and the same reported radio chip type and tuning throughout, compare the change from first to last detection. Fixed station biases cancel. Median absolute errors in the RSSI change are **3.34 / 3.59 dB**, and in the SNR change **2.90 / 3.31 dB**. These still include fading, pointing, receiver behavior and selection at both endpoints. A constant gain adjustment would leave these differences unchanged.

</details>

<details>
<summary>Frequency error and Doppler</summary>

The [TinyGS radio][radio] can apply a configured frequency offset and a running Doppler correction. The [packet report][mqtt] gives a separate frequency-error reading. The [OSSF backtest][backtest] uses the negative of that reading for Doppler. Here, on the same 494 passes, median absolute predicted Doppler change is **5.94 kHz**. Median absolute error in that change is **0.52 kHz** using the negative sign (p90 **1.50 kHz**) versus **12.40 kHz** using the opposite sign. This supports the convention in aggregate.

Over all detections the median of `−frequency_error − predicted Doppler` is **−3.02 kHz**. Adding the reported `frequency_offset` and `f_doppler` (zero when absent) gives **−1.22 kHz**. That calculation assumes those settings were applied. Clock error, oscillator trim, receiver estimator bias and the actual transmitter frequency remain mixed. Do not retune the 437.400 MHz baseline from this comparison.

The median absolute receiver reading is **7.19 kHz**. **14 of 5,194** exceed the [R-FQ-1][results] engineering budget of 15.625 kHz (half of BW/4). Those are successful receptions on unrelated receivers. V0 evaluates the stick's uncorrected Doppler plus TCXO allowance, so these readings cannot close or fail its frequency requirement. Inject known offsets across the band, measure sign and scale per chip and firmware version, and log actual tuner settings and synchronized RF timestamps.

</details>

<details>
<summary>Frame identity, exclusions and orbit provenance</summary>

The 2026-12-19 TinyGS detail snapshot includes the [published October sample][backtest] (1,208 files, 4,822 reports) and 161 additional December files (1,586 reports). Use the [team parser][parser] on base64-decoded bytes. All 1,369 passed SCID 3 and frame CRC directly without bit-slip repair. The radio profile filter uses packet-level LoRa, SF8, 125 kHz, 437.400 MHz. The [configured 4/5][flight] is not verified by the receiver's coding-rate field. Cadence plays no part in the counts.

| Sequential filter | Station reports removed | Remaining |
| --- | ---: | ---: |
| Input | — | 6,408 |
| Four packet files at other receiver centers | 27 | 6,381 |
| Test or CRC flag | 1,165 | 5,216 |
| Invalid site or measurement fields | 5 | 5,211 |
| Duplicate station reports or TLE more than 24 h away | 0 | 5,211 |
| Propagated elevation below the horizon | 17 | **5,194** |

Use one reception per station name and identical frame in a two-second cluster anchored at the first server timestamp. This estimated duplicate window is short compared with reported 15 or 30 s intervals. It preserves an identical payload seen again after 30.35 s. Use station time when within five seconds of packet server time. Otherwise use server time (37 fallbacks before the horizon cut). Group by station name and location, splitting on gaps over 15 minutes, longer than a typical visible arc and shorter than the orbital period. These are estimated groupings of detections. Verify with synchronized RF logs, actual antenna coordinates and continuous pass records.

Use NORAD **69795**, designator **1998-067YL**, from [CelesTrak][cat] via [archived public elements][mirror]. Verify TLE checksums, deduplicate by epoch and use the nearest epoch in either direction for retrospective analysis. The 24 h cap keeps well inside the multi-day degradation seen in the [backtest][backtest]. Of 50 available epochs, 36 were used. Median separation was 3.97 h and maximum 20.57 h. Use SGP4, WGS84 station positions with estimated 100 m altitude and the [team's Earth rotation and range-rate calculations][orbit]. Elevation uses the local geodetic vertical. No orbit was fitted to these observations. The retained windows are October 6–28 (4,803 reports) and December 9–19 (391), with incomplete coverage within each.

</details>

<details>
<summary>How to measure packet success and decide which inputs to replace</summary>

V0 tests a margin at a chosen fade percentile. It has no calibrated function mapping a margin to the probability of decoding an individual frame. The [SatNOGS survey][records] found observation windows but zero demodulated packets. Neither observation status, 15 or 30 s scheduling, nor the union of network detections identifies transmissions missed everywhere.

1. Log every confirmed on-air transmission with UTC, mode, frame identity and a verified counter. Capture concurrent receiver uptime, actual tuning and modem configuration, usable horizon, antenna and feed changes, CRC failures and misses on co-located tier 1 and 2 hardware. Match once per eligible transmission and listening station. Retain both instantaneous and maximum pass elevation. Report downtime and out-of-mode exclusions separately.
2. Measure conducted TX power at a defined plane, feed losses and installed antenna patterns. Measure receiver gain and noise with a calibrated source and Y-factor test, site noise with the actual antenna, and packet error versus SNR and frequency offset on each flight mode. A 1 dB power change moves RSSI and SNR together by 1 dB. The archive's differing RSSI and SNR gaps cannot be resolved by transmitter power alone.
3. For a future probability model, compare its mean prediction with decoded / eligible transmissions on held-out passes in each tier and elevation bin. Propose **±5 percentage points** as a calibration tolerance because it is half of the tighter tier's 10-point miss budget. Require a 95% interval for the difference wholly within that band, accounting for station and pass clustering. Assess the **50% and 90% minima** separately with one-sided lower confidence bounds. The proposed tolerance never relaxes those requirements.

</details>

<details>
<summary>Reproduce the calibration and synthetic tests</summary>

From the repository root, use Python 3.12, Git and GitHub CLI. Keep inputs and output outside the checkout. The [tests](../verification/test_calibrate_electra.py) need only the public code and dependencies. The full run requires authorized TinyGS packet-detail JSON, one plain or URL-wrapped packet per file, from the snapshot above. The [detail collector][collector] documents the format. The aggregate counts above let another analyst check their selection. The public rolling feed cannot reproduce the historical sample by itself.

```sh
set -eu
umask 077
work=$(mktemp -d)
python3 -m venv "$work/env"
. "$work/env/bin/activate"
python -m pip install numpy==2.3.5 scipy==1.17.0 sgp4==2.27
git clone -q https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator "$work/creator"
git -C "$work/creator" checkout -q 34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5
export PYTHONPATH="$work/creator" PYTHONDONTWRITEBYTECODE=1
python -m unittest discover -s verification -p 'test_calibrate_electra.py'

mirror=repos/jtmiclat/celestrak-historical
pin=ba7b74c762a0a92a978c253b691e838c087f05f8
file=raw-data/tle-data.txt
gh api "$mirror/commits?sha=$pin&path=$file&since=2026-10-04T00:00:00Z&per_page=100" \
  --paginate --jq '.[] | select((.commit.committer.date < "2026-10-30") or
    (.commit.committer.date >= "2026-12-07")) | .sha' > "$work/ids"
while read -r sha; do
  gh api "$mirror/contents/$file?ref=$sha" -H 'Accept: application/vnd.github.raw+json' > "$work/catalog"
  tr -d '\r' < "$work/catalog" | awk '/^[12] 69795/ {print}'
done < "$work/ids" > "$work/electra.tle"
python verification/calibrate_electra.py "${DETAILS:?set DETAILS to the authorized directory}" \
  "$work/electra.tle" > "$work/summary.json"
```

The command selects 62 public snapshots. Summary arrays are p10, median and p90. `dr` and `ds` are paired RSSI and SNR residuals in dB. `contrasts` reports absolute errors in pass endpoint changes. Review small groups before sharing any results from another dataset.

</details>

[ticket]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/8
[prd]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/1
[flight]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/e7c0d09935c48484827b17ac47223b9f542f6915/research/electra-radio.md
[records]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/d0bea4e4bd1a2956aaeb588b25b1fff140b4a1d5/research/electra-receptions.md
[model]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/f344eeb7af80c3e751ce14cc9d4670f071d08c88/verification/verify_omni_stick.py#L135-L225
[results]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/f344eeb7af80c3e751ce14cc9d4670f071d08c88/verification/results.md
[parser]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/tinygs_tle/proves_parse.py#L58-L115
[orbit]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/tinygs_tle/fit_tle.py#L66-L211
[collector]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/tinygs_tle/tinygs_packet_detail.py
[backtest]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/backtest/README.md
[radio]: https://github.com/tinygs/TinyGS/blob/0890fb1c73dd29e5a88972d1d59348e4c8c7122e/tinyGS/src/Radio/Radio.cpp#L157-L173
[mqtt]: https://github.com/tinygs/TinyGS/blob/0890fb1c73dd29e5a88972d1d59348e4c8c7122e/tinyGS/src/Mqtt/MQTT_Client.cpp#L272-L312
[cat]: https://celestrak.org/satcat/records.php?CATNR=69795&FORMAT=JSON
[mirror]: https://github.com/jtmiclat/celestrak-historical/tree/ba7b74c762a0a92a978c253b691e838c087f05f8
