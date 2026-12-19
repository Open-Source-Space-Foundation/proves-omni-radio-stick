# Electra’s flown radio facts

| Model input | Electra baseline | Evidence and remaining gap |
| --- | --- | --- |
| UHF downlink center | **437.400 MHz** | The flight image configures this center, IARU coordinated it, and two July SCID 3 frames decoded there. **437.485 MHz** is an early reception report whose transmit center remains unverified. [Flight config][flight-config] · [IARU coordination][iaru] · [TinyGS July report][tiny-july] · [July frame A][packet-a] · [July frame B][packet-b] |
| Orbit and Doppler | **NORAD 69795**, **1998-067YL** | CelesTrak currently names this object `PROVES-ELECTRA`. SatNOGS **98290** is a temporary record with a placeholder TLE. [CelesTrak catalog][satcat] · [CelesTrak GP][gp] · [SatNOGS satellite record][satnogs] |
| LoRa spreading factor and bandwidth | **SF8, 125 kHz** | Configured on the flown image and corroborated by the two July receptions. [Flight driver][flight-driver] · [Flight safe-mode settings][flight-safe] · [July frame A][packet-a] · [July frame B][packet-b] |
| LoRa coding rate | **4/5 configured** | The flown driver defaults and safe-mode profile agree. TinyGS shows **4/8** for the July receptions because its packet report copies the receiver’s modem settings. The on-air coding rate still needs a PHY-header capture or a dated flight parameter readback. [Flight driver][flight-driver] · [Flight safe-mode settings][flight-safe] · [TinyGS receiver snapshot][tiny-radio] · [TinyGS report fields][tiny-mqtt] |
| Beacon interval | **30 s nominal**, **15 s temporarily reported** | The flight timers yield 30 s and the two July packets are 30.008 s apart. The October report relays a temporary move to 15 s. Current cadence needs dated, deduplicated beacon observations or a flight parameter readback. [Flight safe-mode settings][flight-safe] · [July frame A][packet-a] · [July frame B][packet-b] · [TinyGS October report][tiny-oct] |
| Transmit power | **+23 dBm firmware request**, **+20 dBm chip setting** | The stock SX127x driver caps the PA_BOOST setting at +20 dBm. The PRD records **about 0.7 W (+28.5 dBm) on the bench**. V0 uses the bench output in its link budget with an estimated ±1 dB interval. The measurement reference plane and conditions need the original bench record. [Flight config][flight-config] · [Zephyr PA clamp][zephyr-pa] · [PRD][prd] · [V0 model][v0] |

**Model decision:** Use **437.400 MHz / 69795 / SF8 / 125 kHz / 4/5** for the nominal receive case. Keep **30 s** as the flight baseline and **15 s** as a separate cadence case until calibration can assign an interval to each observation window. Carry the PRD’s bench RF power as a provisional model input, separate from the **+23 dBm** firmware request and the +20 dBm chip setting.

<details>
<summary>Flight image, settings and release history</summary>

The Electra team’s public hop-1 review identifies `5f58e2a` as Electra’s stock-sequence baseline. The public earlier `v1.0.1-david` release has the same 437.400 MHz, 125 kHz and +23 dBm constants. `v2.0.1-david` was published as an Electra OTA candidate for soak testing and upload on November 15. Its config and safe-mode profile have the same nominal radio values. The tag documents a release artifact. A dated flight build ID would establish which image was active at the time of a particular reception. [Team flight-image review][team-review] · [Baseline commit][flight-commit] · [January tag config][jan-config] · [November release][ota-release] · [November config][ota-config] · [November safe-mode settings][ota-safe]

The baseline driver uses the fixed frequency and requested power from the flight config, with SF8, 125 kHz and 4/5 as defaults. It reads runtime settings for spreading factor, coding rate and TX bandwidth when configuring transmit. The safe-mode profile explicitly restores those three defaults. The optional flight fast profile uses SF7 and changes **RX bandwidth** to 500 kHz. A dated TX configuration or a captured fast-mode transmission would establish the downlink bandwidth for that profile. [Flight config][flight-config] · [Driver defaults][flight-driver] · [Driver TX parameter application][flight-driver-tx] · [Flight safe-mode settings][flight-safe] · [Flight fast profile][flight-fast]

</details>

<details>
<summary>Why 437.400 MHz and what TinyGS actually decoded</summary>

The July newsletter identifies 437.485 MHz as the frequency of an initial unknown-signal report and relays a team identification. The same article links two archived captures. Both show a 437.400 MHz receiver center and have small per-reception frequency errors, with absolute reported errors at or below 5.4 kHz. Both raw frames decode to spacecraft ID 3 and pass the team parser’s frame CRC check. Their historical TinyGS label is `HUCSat`, so the frame header supplies the attribution. The decoding method is to strip the four-byte radio prefix, read the first two CCSDS header bytes as a big-endian word, then extract its 10-bit SCID. A receiving operator independently identified a July 437.400 MHz LoRa frame as Electra from this header. The OSSF TinyGS tracker also uses 437.400 MHz as Electra’s center. [TinyGS July report][tiny-july] · [July frame A][packet-a] · [July frame B][packet-b] · [Team frame parser][scid-parse] · [Receiving operator’s report and screenshot][lst-rx] · [OSSF tracker configuration][tle-config]

| July 5, 2026 capture | UTC server time | Frame ID | TinyGS RX metadata |
| --- | --- | --- | --- |
| [Frame A][packet-a] | 22:22:09.424 | Electra SCID 3 | 437.400 MHz / SF8 / 125 kHz / 4/8 |
| [Frame B][packet-b] | 22:21:39.416 | Electra SCID 3 | 437.400 MHz / SF8 / 125 kHz / 4/8 |

TinyGS copies the active receiver settings into the packet snapshot, then sends the snapshot’s `cr` field. The displayed 4/8 therefore records a receiver setting. To test the separate 437.485 MHz report, use timestamped, frequency-calibrated IQ tied to an SCID 3 frame, remove station tuning error and Doppler, and estimate the carrier center. Decode the PHY header from the same capture to test the coding-rate setting. [TinyGS receiver setup][tiny-setup] · [TinyGS receiver snapshot][tiny-radio] · [TinyGS report fields][tiny-mqtt]

</details>

<details>
<summary>Catalog identity and the old object labels</summary>

On 2026-12-19, CelesTrak’s SATCAT and current GP product both returned `PROVES-ELECTRA`, catalog number 69795 and designator `1998-067YL`. The GP epoch was `2026-12-19T07:30:51.760512` UTC. The October newsletter reports that David asked TinyGS to switch to 69795 after the object label changed from YK to YL. The team’s public tracker uses 69795, and its December update checks Doppler-derived fits against CelesTrak. Query by 69795 and check GP epoch at pass time. [CelesTrak SATCAT][satcat] · [CelesTrak GP][gp] · [TinyGS October report][tiny-oct] · [OSSF tracker configuration][tle-config] · [Team December orbit analysis][tle-backtest]

The SatNOGS page labels 98290 **Temporary NORAD ID** and labels its elements **Placeholder NORAD TLE**. Its transmitter entry gives 437.400 MHz and cites IARU coordination, while its database entry still lacks a followed NORAD ID. CelesTrak’s SATCAT query for 98290 returned no record. Preserve 98290 as a lookup key when joining historical SatNOGS observations. [SatNOGS satellite record][satnogs] · [SatNOGS transmitter API][satnogs-tx] · [CelesTrak check for 98290][satcat-temp]

</details>

<details>
<summary>Cadence and RF power measurements needed for calibration</summary>

The nominal downlink gate takes 300 ticks at 10 Hz and the telemetry packetizer takes 30 ticks at 1 Hz. Both counters include zero, so the respective programmed dividers are 299 and 29. Those are configured intervals. The July frames are 30.008 s apart, on virtual channels 33 and 32 respectively. This is evidence of downlink frame spacing. The team’s October report gives the temporary 15 s beacon case. To confirm cadence for a given pass, deduplicate stations receiving the same frame, identify beacons, then compare frame sequence numbers and elapsed times over several passes. Check counter semantics and logged mode changes before attributing a gap to a missed frame. A periodic transmission opportunity does not establish that a packet went on air. [Flight timers][flight-safe] · [Flight rate groups][flight-clocks] · [Telemetry scheduling][flight-topology] · [Telemetry counter][rate-delay] · [Downlink counter][com-delay] · [Beacon packet definition][beacon] · [TinyGS October report][tiny-oct]

The +23 dBm value is the firmware request. The v5d build enables the SX127x driver and selects PA_BOOST. The pinned Zephyr driver hands the request to the chip driver, which clamps that path to a nominal +20 dBm setting before programming the PA. The board’s RF output and radiated power require separate measurements. Use a calibrated conducted test of flight-equivalent hardware at 437.400 MHz with the same setting, supply and temperature. Record the RF reference plane, attenuation and meter uncertainty. In the link model, apply feed loss and antenna gain separately when converting conducted output to EIRP. The existing ±1 dB range is an estimate until a test record supplies uncertainty and operating conditions. [Flight config][flight-config] · [v5d radio selection][v5d-radio] · [v5d device tree include][v5d-dts] · [PA_BOOST selection][v5-tree] · [Zephyr revision][zephyr-pin] · [Zephyr TX setup][zephyr-tx] · [Zephyr PA clamp][zephyr-pa] · [PRD bench report][prd] · [V0 power and feed-loss parameters][v0]

</details>

[flight-commit]: https://github.com/Open-Source-Space-Foundation/david-cubesat/commit/5f58e2a3c41f8317d84913fb4ba1db61002f982a
[flight-config]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/FprimeZephyrReference/project/config/LoRaCfg.hpp#L6-L10
[flight-safe]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/sequences/radio_enter_safe.seq#L2-L7
[flight-fast]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/sequences/radio-fast.seq#L3-L15
[flight-driver]: https://github.com/Open-Source-Space-Foundation/fprime-zephyr/blob/44a4aa2f9954af68b4082b5f6e49c0b8ba9a433c/fprime-zephyr/Drv/LoRa/LoRa.cpp#L12-L21
[flight-driver-tx]: https://github.com/Open-Source-Space-Foundation/fprime-zephyr/blob/44a4aa2f9954af68b4082b5f6e49c0b8ba9a433c/fprime-zephyr/Drv/LoRa/LoRa.cpp#L61-L81
[flight-clocks]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/FprimeZephyrReference/ReferenceDeployment/Top/ReferenceDeploymentTopology.cpp#L40-L52
[flight-topology]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/FprimeZephyrReference/ReferenceDeployment/Top/topology.fpp#L250-L268
[com-delay]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/FprimeZephyrReference/Components/ComDelay/ComDelay.cpp#L47-L69
[rate-delay]: https://github.com/Open-Source-Space-Foundation/fprime-extras/blob/982139f94ed833a5b3b97bab903b97e05f385b26/FprimeExtras/Utilities/RateDelay/RateDelay.cpp#L23-L38
[beacon]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/FprimeZephyrReference/ReferenceDeployment/Top/ReferenceDeploymentPackets.fppi#L12
[team-review]: https://github.com/Open-Source-Space-Foundation/david-cubesat/pull/4
[jan-config]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/ed377ca2641ccac5784e43e9cc6a6ffbe61ec423/FprimeZephyrReference/project/config/LoRaCfg.hpp#L6-L10
[ota-release]: https://github.com/Open-Source-Space-Foundation/david-cubesat/releases/tag/v2.0.1-david
[ota-config]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/3b07756996b3623ea3bdad5ac984f97a455ec85a/PROVESFlightControllerReference/project/config/LoRaCfg.hpp#L6-L12
[ota-safe]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/3b07756996b3623ea3bdad5ac984f97a455ec85a/sequences/radio_enter_safe_OTA.seq#L2-L7
[scid-parse]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/tinygs_tle/proves_parse.py#L64-L107
[tle-config]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/blob/34fd2f1b8f8e7a29504ff9bb348c3d1eef8ec5c5/deploy/satellites.tsv#L10
[tle-backtest]: https://github.com/Open-Source-Space-Foundation/tinygs-tle-creator/pull/3
[tiny-setup]: https://github.com/tinygs/tinyGS/blob/0890fb1c73dd29e5a88972d1d59348e4c8c7122e/tinyGS/src/Radio/Radio.cpp#L157-L173
[tiny-radio]: https://github.com/tinygs/tinyGS/blob/0890fb1c73dd29e5a88972d1d59348e4c8c7122e/tinyGS/src/Radio/Radio.cpp#L519-L520
[tiny-mqtt]: https://github.com/tinygs/tinyGS/blob/0890fb1c73dd29e5a88972d1d59348e4c8c7122e/tinyGS/src/Mqtt/MQTT_Client.cpp#L281-L293
[tiny-july]: https://tinygs.com/newsletters/2026-07-12-weekly-newsletter/
[tiny-oct]: https://tinygs.com/newsletters/2026-10-04-weekly-newsletter/
[packet-a]: https://app.tinygs.com/packet/019f345f-f125-7451-9855-401dc05fd83b
[packet-b]: https://app.tinygs.com/packet/019f345f-76e4-7728-a9b6-87bef0693ef7
[lst-rx]: https://community.libre.space/t/iss-deployment-maybe-nrcsd30-2026-06-02/14957/14
[iaru]: https://iaru.amsat-uk.org/finished_detail.php?serialnum=1060
[satnogs]: https://db.satnogs.org/satellite/IBOX-6518-0668-0404-1283/
[satnogs-tx]: https://db.satnogs.org/api/transmitters/?satellite__norad_cat_id=98290
[satcat]: https://celestrak.org/satcat/records.php?CATNR=69795&FORMAT=JSON
[gp]: https://celestrak.org/NORAD/elements/gp.php?CATNR=69795&FORMAT=JSON
[satcat-temp]: https://celestrak.org/satcat/records.php?CATNR=98290&FORMAT=JSON
[prd]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/1
[v0]: https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/blob/f344eeb7af80c3e751ce14cc9d4670f071d08c88/verification/verify_omni_stick.py#L35-L45
[v5d-radio]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/boards/bronco_space/proves_flight_control_board_v5d/proves_flight_control_board_v5d_rp2350a_m33_defconfig#L34-L36
[v5d-dts]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/boards/bronco_space/proves_flight_control_board_v5d/proves_flight_control_board_v5d_rp2350a_m33.dts#L19
[v5-tree]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/boards/bronco_space/proves_flight_control_board_v5/proves_flight_control_board_v5.dtsi#L149-L156
[zephyr-pin]: https://github.com/Open-Source-Space-Foundation/david-cubesat/blob/5f58e2a3c41f8317d84913fb4ba1db61002f982a/west.yml#L17-L21
[zephyr-tx]: https://github.com/zephyrproject-rtos/zephyr/blob/3568e1b6d5cdd51a6b964a2a1d6d29200fea2056/drivers/lora/loramac_node/sx12xx_common.c#L345-L354
[zephyr-pa]: https://github.com/zephyrproject-rtos/zephyr/blob/3568e1b6d5cdd51a6b964a2a1d6d29200fea2056/drivers/lora/loramac_node/sx127x.c#L461-L473
