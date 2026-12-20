# Receiver setups at TinyGS stations that decoded Electra

**Cached records answer the receiver radio question only. About three in four stations ran an SX1278 and one in four an SX1262. Antenna family is unknown for every station.** Each reception record carries the radio chip that the station's firmware had configured at that moment. No cached record names an antenna, polarization, mount, feedline, LNA or filter. Those fields can only come from station profiles. A 5-profile pilot found free-text antenna notes on 3 of 5, and collection stopped there. [Survey question][ticket] · [Calibration sample][calibration]

![Receiver radio per station and per detection, and antenna family per station](station-survey.svg)

| Receiver radio | Stations | Share of stations | Detections | Share of detections |
| --- | ---: | ---: | ---: | ---: |
| SX1278 | 587 | 73.6% | 4,201 | 80.9% |
| SX1262 | 192 | 24.1% | 897 | 17.3% |
| SX1268 | 3 | 0.4% | 11 | 0.2% |
| SX1276 | 2 | 0.3% | 5 | 0.1% |
| Unknown | 14 | 1.8% | 81 | 1.6% |
| **Total** | **798** | 100% | **5,195** | 100% |

Antenna family, polarization, mount, board, feedline, LNA and filter: **0 of 798 classified**, so 100% unknown.

## Sample

| Count | Value |
| --- | ---: |
| Detail files (verified SCID 3, CRC good, no bit-slip repair) | 1,370 |
| Detections after the calibration filters | 5,195 |
| Detection window | 2026-10-06 to 2026-12-19 |
| Station name and location pairs | 800 |
| Distinct station names | 798 |
| **Eligible stations** (TinyGS user ID and station name) | **798** |
| Matched to a station profile | 0 (5-profile pilot only; collection stopped) |
| Moved more than 1 km during the sample | 1 |
| Accounts | 751 |
| Accounts that run more than one station | 38 (85 stations) |
| Ambiguous: possible renames | 4 pairs (794 stations if all merged) |
| Radio classified / missing | 784 / 14 |
| Antenna classified / missing | 0 / 798 |

The archive held one more detail file than the [calibration sample][calibration] (1,370 against 1,369 files, 5,195 against 5,194 detections). The pair and name counts match the calibration report. 689 stations first appear in October and 109 in December.

**Station identity.** A station is a TinyGS user ID and station name, written `NAME@USERID` as TinyGS does. The user ID is stable across renames and moves. The name is unique within an account. The calibration report's 800 pairs collapse to 798 identities. One identity has two locations 0.1 km apart. The other moved 144 km. Two different accounts never used the same name.

**Ambiguous matches.** Four pairs share an account, lie within 2 km and never decoded at the same time. Each pair may be one installation that was renamed, or two stations that ran at different times. The primary count keeps them separate. Merging all four would remove 4 of 798 stations (0.5%). Accounts with several co-located stations that decoded the same frames count as separate stations. They may still share an antenna or a mast.

**Multiple setups.** In the station columns a station counts once, under the radio of its most recent detection that reported one. One station changed radio during the sample. Classifications from profiles follow the same rule. A record documented at reception time outranks a current profile, which outranks an undated description.

**Reception weighting.** The detection columns count each detection under the radio it reported, so a station that changed radio or sometimes omitted the field is split across rows. The median station has 3 detections and the 90th percentile has 16, with a maximum of 77. SX1278 stations decode more often per station, so the detection share overstates them. Use the station distribution for representative cases.

## What the radio field does and does not show

The `radioChip` value is the radio in the firmware's board template, reported with every packet. It is dated at reception. It is a configuration value, not an inspection of the hardware. A board template set wrong would report the wrong chip. The [TinyGS firmware][chips] maps 1 to SX1278, 2 to SX1276, 5 to SX1268, 6 to SX1262, 8 to SX1280, 10 to LR1121 and 20 to LR2021. The firmware sends nothing about the antenna, feedline, LNA or filter. An unknown radio means the report had no `radioChip` field.

Never infer an antenna from signal strength. Never infer a missing amplifier from an empty field. The survey script treats a field with no classification as unknown and keeps it in every denominator.

## Coverage of the wider network

The cached packet lists hold **45,823 distinct Electra packets with 418,099 station reports** from 2026-10-06 to 2026-12-19. Only **1,370 packets (3.0%)** have the detail record that names the stations. The station sample is therefore a small, October-heavy subset of the stations that decoded Electra. A station that decodes Electra often is more likely to appear in any subset, so the sample probably favors frequent reporters (inferred, not measured). It may not represent the wider TinyGS network.

No Electra frames turned up in the cached lists for Maia, Taygeta, Alcyone or HuCSat-1. Packet lists carry no station identity, so they cannot add stations. Frames filed under other satellites are not cached, and finding them would need new list loads. No expanded sample was built.

## Representative setups for the link model

**Receiver.** Model two receiver classes, **SX127x (SX1278)** for about 74% of stations and **SX126x (SX1262 and SX1268)** for about 24%. The 1.8% unknown can move either share by at most 1.8 points. Measure sensitivity, noise figure and RSSI offset per class before using these classes to calibrate V0's receiver noise.

**Antenna.** No recommendation yet. Every antenna, polarization, mount, feedline, LNA and filter assumption in the V0 replay still needs dated station records or direct measurement. The [calibration][calibration] residuals cannot be split between antenna and receiver until this field exists.

This survey cannot establish packet success rates. That needs transmission and listening logs.

## Collecting the profile fields

Station profiles are the only remaining source for the antenna fields. The collector runs on the Borrego scraper runner because the cloud cannot reach TinyGS. [tinygs-tle-creator #4][collector-pr], #6 and #7 add the collector. [proves-electra-ops #394][dispatch-pr] adds a `stations` dispatch input that respects the pass guard and the shared back-off. The collector runs one worker, loads at most one page a minute and 25 a day, and stores only the station's setup fields. It drops location, IP address and Wi-Fi signal.

**Pilot, 2026-12-20.** Five profiles loaded anonymously with no access challenge. The station endpoint has a free-text `antenna` field and a free-text `description`, each filled on 3 of 5 stations, and photos on 2 of 5. It has no structured field for board, polarization, mount, feedline, LNA or filter, and nothing dates the equipment. Any classification would therefore come from owner text, dated `profile`.

**Decision.** Michael chose to stop after the pilot. No batches run, so every antenna field stays unknown in this report. To resume, dispatch `inputs[stations]` (at most 25 a day), classify the `antenna` and `description` text into the private classification file, and rerun the script below.

## Reproduce

Run this from the repository root with Python 3.12. Keep inputs and outputs outside the checkout. Set up the virtual environment, `PYTHONPATH` and the Electra elements exactly as in the [calibration report][calibration]. Then run:

```sh
python verification/station_survey.py "$DETAILS" "$work/electra.tle" \
  --crosswalk "$PRIVATE/crosswalk.csv" [--classes "$PRIVATE/classes.csv"] > "$work/survey.json"
python verification/render_survey.py "$work/survey.json" research/station-survey.svg
python -m unittest discover -s verification -p 'test_station_survey.py'
```

`DETAILS` is the authorized detail archive, which here is the `electra/details` directory of the private archive branch as of 2026-12-19. `--until-ms` limits the sample to packets at or before a TinyGS server time. The classification file is a CSV with the columns `station_key, field, value, source, observed, dated`. `field` is one of `radio, board, antenna_family, polarization, mount, feedline, lna, filter`, and `station_key` is `NAME@USERID`, and a key outside the sample is refused. `dated` is one of `reception, profile, undated`. Every row needs a source and a date. Only the aggregate JSON and the chart are published. The crosswalk, the classifications and raw profiles hold names, account IDs and coordinates, so they stay private.

[ticket]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/24
[calibration]: electra-calibration.md
[chips]: https://github.com/tinygs/TinyGS/blob/0890fb1c73dd29e5a88972d1d59348e4c8c7122e/tinyGS/src/Radio/Radio.h#L33-L41
[collector-pr]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/pull/4
[dispatch-pr]: https://github.com/Open-Source-Space-Foundation/proves-electra-ops/pull/394
