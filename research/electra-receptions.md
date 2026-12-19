# Electra reception records to calibrate against

**TinyGS can calibrate signal and tuning measurements on decoded packets. SatNOGS can characterize attempted observations and available recordings. The records checked cannot establish packet success versus elevation for either antenna tier.** Both tiers need time-stamped transmissions paired with records of when a known receiver and antenna were listening. [Research question][ticket] · [PRD downlink requirements][prd]

| Evidence | TinyGS Electra packet details | SatNOGS Electra observations |
| --- | --- | --- |
| Reception records checked | Published backtest reports **1,208 packets and 4,822 station receptions**. An aggregate spot check verified **154 station receptions across 32 detail files**. [Backtest][backtest] | **425 observations, zero demodulated packets** in the checked catalog query, including 9 observations marked good. [Observations API][observations] |
| Per-packet RSSI and SNR | Both populated on **154/154** sampled station receptions. Values come from the receiving radio. [TinyGS firmware][firmware] | No per-packet RSSI or SNR in the observation or demodulation serializer. Waterfalls and audio are separate artifacts. [Network serializers][serializers] |
| Per-packet frequency error | Radio `frequency_error` populated on **154/154** sampled receptions. TinyGS's calculated Doppler is a separate quantity. [Firmware][firmware] · [TLE creator][tle-readme] | No per-packet frequency-error field. The configured observation frequency is available and can help interpret a recording. [Network serializers][serializers] |
| Time and elevation | Receiver `usec_time` populated on **154/154**. Server time provides a cross-check. Recompute elevation against a date-appropriate orbit and station location. [TLE loader][loader] | Scheduled start/end, TLE used and pass maximum elevation in **425/425**. Per-packet elevation needs a packet time and a valid orbit. [Observations API][observations] · [Network serializers][serializers] |
| Station location | Lat/lon populated on **154/154**. Confirm altitude and whether coordinates represent the antenna site before precise propagation. [TinyGS firmware][firmware] · [TLE loader][loader] | Lat/lon/altitude fields populated on **425/425**, with **8** reporting `0,0` coordinates that need validation. The API looks up the linked station's current location. [Observations API][observations] · [Network serializers][serializers] |
| Antenna type | No antenna-type field in the reception report or on the **154** sampled rows. A newsletter documents one antenna and a community guide gives a build, with no packet-by-packet antenna history. [TinyGS firmware][firmware] · [October newsletter][october] · [Ground-plane guide][antenna-guide] | The station API lists antenna types and frequency ranges. All **12** station records spot-checked had an antenna entry. Establish which antenna was connected at the time of each observation independently. [Stations API][stations] · [Network serializers][serializers] |
| Packet-success denominator | Needs actual transmissions and receiver uptime, tuning and configuration through each pass. [TLE creator][tle-readme] | Observation windows and statuses provide attempt context. They do not enumerate packets transmitted while each receiver was listening. [Observations API][observations] · [Network serializers][serializers] |

<details>
<summary>TinyGS retrieval, historical coverage and the October count</summary>

1. Open the [Electra satellite page][tinygs-electra] in the normal TinyGS web app. Its `/v4/packets` response supplies a rolling window of up to 50 latest packets. The public OSSF `tinygs_fetch.py` captures that response via Playwright and `proves_track.py` maintains a deduplicated log. Fetch detail for each packet ID through the app's `/v3/packet/<id>` response. The OSSF detail batch targets missing IDs at one page per minute, at most 25 per run. The October backtest has the stronger historical coverage for this question. [List capture][fetch] · [Detail capture][detail] · [TLE creator][tle-readme]
2. A plain GET of the three July packet detail routes and the list API returned `MISSING_CLIENT_TIMESTAMP`. The flown radio investigation retrieved **two of the July packet details through the web app**, with **four station receptions** across those packets. Both frames decode to spacecraft ID 3 and appear under HUCSat. Both report a receiver configuration of 437.400 MHz, SF8 and 125 kHz bandwidth. The aggregate archive check separately sampled 32 detail files spaced across packet IDs and counted field coverage across the station records in each file. [July newsletter][july] · [July packet A][july-packet-a] · [July packet B][july-packet-b] · [Electra’s flown radio facts][flown-radio] · [Detail capture][detail]
3. The OSSF backtest reports **1,208 packets and 4,822 station receptions from October 6–28, 2026** in its detail dataset. Subsequent list-only snapshots in that backtest lack per-station frequency error. The backtest dated December 12 reports its latest Electra detection on December 9 at 15:41 UTC. Treat those as dataset bounds and the backtest's last reported detection. Its own-station Doppler curves use simulated observations. [Backtest][backtest]
4. The October newsletter describes **28 Electra packets** in the antenna update. It separately reports **1,072 confirmed and 372 telemetry** after three days without identifying both totals as Electra. Use 28 as the self-reported Electra count for that update. The write-up supplies neither a matching transmission count nor a complete receiver listening window. The July newsletter links team-confirmed Electra receptions associated with a reported 437.485 MHz signal. [October newsletter][october] · [July newsletter][july] · [Electra’s flown radio facts][flown-radio]

For reprocessing, verify the frame identity using decoded spacecraft ID and integrity checks. The OSSF tracker accounts for Electra frames filed under other PROVES satellites. Retain a separate reception per station and recovered transmission, mark CRC failures, and reconcile duplicates without collapsing genuine repeat transmissions. Distinguish the receiver's residual `frequency_error` in Hz from reported `doppler`, predicted orbit Doppler and oscillator bias. The published fitter only prefers `usec_time` when it agrees with the server timestamp within about five seconds, and its 100 m station altitude is an **estimate** replaceable with the antenna site's measured altitude. [TLE creator][tle-readme] · [Electra pass parsing][pass-parser] · [TLE loader][loader]

</details>

<details>
<summary>SatNOGS query, counts and audio limits</summary>

1. Filter SatNOGS Network observations by `norad_cat_id=98290` and `end=2026-12-19T22:20:00Z`, follow the `Link` header's `rel="next"` cursor to exhaustion, and deduplicate by observation `id`. The filter uses the network field `norad_cat_id`. The SatNOGS DB lists PROVES-Electra under 98290 and a LoRa 125 kHz transmitter at a listed 437.400 MHz. A cross-check query for 69795 returned zero SatNOGS Network observations under the same cutoff. The catalog selection locates this dataset. Resolve the physical orbit and frequency separately before matching measurements. [Satellite record][satnogs-satellite] · [Transmitter API][transmitter] · [Observations API][observations] · [Alternate-ID check][satnogs-alias] · [Filter source][satnogs-filter]
2. The query yielded **17 pages, 425 unique rows at 51 stations**, with observation starts July 5 to December 19, 2026 UTC. All rows listed a 437.400 MHz observation frequency. Status totals were **9 good, 243 bad, 119 unknown and 54 failed**. There were **371 waterfalls, 210 Ogg payload links and 0 `demoddata` entries**, including zero in the nine good observations. The DB telemetry API separately required authentication. These checks apply to this catalog selection and cutoff. [Observations API][observations] · [DB telemetry API][db-telemetry] · [Network serializers][serializers]
3. Station antenna and frequency ranges can be joined via `ground_station` and `/api/stations/<id>/`. The sample used the first 12 distinct stations in descending observation time. `max_altitude` is an observation-level value. Files can be inspected for signal presence or frequency traces where appropriate, but deriving calibrated RSSI, SNR or per-packet times from recordings requires a validated recording chain and decoder. [Stations API][stations] · [Network serializers][serializers]

</details>

<details>
<summary>What the evidence can calibrate and what to measure for the two tiers</summary>

| Quantity | Current evidence | Replacement measurement for missing or estimated inputs |
| --- | --- | --- |
| Signal versus elevation among decoded frames | Use time, station coordinates and a verified epoch-appropriate TLE to recompute elevation and range. RSSI/SNR residuals can check the receive model where station configurations are known. Detection-only rows preferentially sample stronger signals near threshold. | Record side-by-side calibrated RSSI/SNR and receiver noise floor, known antenna/cable configurations, and a high-sensitivity reference receiver for shared transmission times. [TLE loader][loader] · [PRD][prd] |
| Frequency offset and time alignment | TinyGS reports receiver frequency error on archived detections. GRC previously omitted the frequency offset on both board generations. The merged receiver change added `freq_error_hz` and an on-change `LastFreqError` telemetry channel, released in v2.2.0. The change reports unit tests and no hardware-in-the-loop check. | Verify offset sign and scale against a known RF input, especially for the undocumented SX126x register. Verify deployed versions and capture synchronized per-frame logs on the receivers under test. [Measure Electra’s Doppler at GRC stations][grc] · [Report received packet frequency error][grc-pr] · [GRC v2.2.0 release notes][grc-release] |
| Transmitted and missed packets | Cadence, gaps between received packets and modeled 15-second or other constant-cadence windows give an **estimated** opportunity count. The October newsletter describes 15 seconds as a temporary setting. Deduplicated network detections and observation jobs do not count transmissions heard by nobody. | Log actual on-air transmissions with UTC, identity, mode and known counter semantics. If only a high-sensitivity reference receiver is available, label its detections as an **estimated denominator** until checked against a transmitter log or measured reference completeness. [October newsletter][october] · [Electra pass parsing][pass-parser] |
| Tier 1 and Tier 2 downlink success | Historical records provide reception examples and conditional RF checks. They do not resolve the ≥50% monopole or ≥90% crossed-dipole requirement. | Observe concurrent passes with a documented quarter-wave monopole and the actual crossed-dipole kit. Log receiver uptime, tuning/modem and antenna changes, missed or failed decodes, both receivers' synchronized time, and the usable horizon. [PRD][prd] |

For each antenna tier and elevation bin, count each verified transmission once per station that was online, in the target mode and listening during that transmission. Divide decoded eligible transmissions by all eligible transmissions, including misses. Omit known downtime and wrong-mode intervals from the denominator and report how much was excluded. Report numerator, denominator, number of passes, and uncertainty by tier and elevation, accounting for correlated packets within a pass. Preserve instantaneous elevation and pass maximum separately so the 10°–70° and above-15° acceptance cuts can be applied consistently. [PRD][prd]

</details>

[ticket]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/4
[flown-radio]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/3
[prd]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/1
[tinygs-electra]: https://app.tinygs.com/satellite/PROVES_Electra
[july]: https://tinygs.com/newsletters/2026-07-12-weekly-newsletter/
[july-packet-a]: https://app.tinygs.com/packet/019f345f-f125-7451-9855-401dc05fd83b
[july-packet-b]: https://app.tinygs.com/packet/019f345f-76e4-7728-a9b6-87bef0693ef7
[october]: https://tinygs.com/newsletters/2026-10-04-weekly-newsletter/
[antenna-guide]: https://tinygs.com/tutorials/diy-433mhz-ground-plane-antenna
[firmware]: https://github.com/tinygs/TinyGS/blob/0890fb1c73dd29e5a88972d1d59348e4c8c7122e/tinyGS/src/Mqtt/MQTT_Client.cpp#L272-L312
[tle-readme]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/README.md
[backtest]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/backtest/README.md#L37-L77
[fetch]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/tinygs_tle/tinygs_fetch.py
[detail]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/tinygs_tle/tinygs_packet_detail.py
[loader]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/tinygs_tle/fit_tle.py#L160-L211
[pass-parser]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/tinygs_tle/electra_ops.py#L690-L704
[satnogs-satellite]: https://db.satnogs.org/satellite/IBOX-6518-0668-0404-1283
[transmitter]: https://db.satnogs.org/api/transmitters/?satellite__norad_cat_id=98290
[observations]: https://network.satnogs.org/api/observations/?norad_cat_id=98290&end=2026-12-19T22%3A20%3A00Z
[satnogs-alias]: https://network.satnogs.org/api/observations/?norad_cat_id=69795&end=2026-12-19T22%3A20%3A00Z
[stations]: https://network.satnogs.org/api/stations/
[db-telemetry]: https://db.satnogs.org/api/telemetry/?satellite=98290
[satnogs-filter]: https://gitlab.com/librespacefoundation/satnogs/satnogs-network/-/blob/134c5074d32f94a7e780a570cd4a1a8db0006dc4/network/api/filters.py#L60-75
[serializers]: https://gitlab.com/librespacefoundation/satnogs/satnogs-network/-/blob/134c5074d32f94a7e780a570cd4a1a8db0006dc4/network/api/serializers.py
[grc]: https://github.com/Open-Source-Space-Foundation/ground-radio-controller/issues/117
[grc-pr]: https://github.com/Open-Source-Space-Foundation/ground-radio-controller/pull/118
[grc-release]: https://github.com/Open-Source-Space-Foundation/ground-radio-controller/releases/tag/v2.2.0
