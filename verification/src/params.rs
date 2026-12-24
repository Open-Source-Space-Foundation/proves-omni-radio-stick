//! Omni radio stick parameters, carried over from the V0 check
//! (`verify_omni_stick.py`). Each bound names its source.

use psm_core::units::*;

psm_core::params! {
    pub model Omni, struct OmniParams, enum OmniParam {
        orbit_km: Kilometer = (400.0, 400.0, 400.0), Estimate("ISS deploy altitude, now lower (lower helps)");
        sat_ptx_dbm: Dbm = (27.5, 28.5, 29.5), Measured("Electra RFM98PW on bench power meter 0.7 W, +/-1 dB meter (EST)");
        sat_loss_db: Db = (0.5, 0.5, 0.5), Estimate("satellite feed loss");
        sat_nf_db: Db = (6.0, 7.0, 8.0), Reported("Electra team says RX NF ~7 dB");
        fade_q90_db: Db = (-8.1, -8.1, -8.1), Estimate("Monte Carlo, tumbling dipole vs CP ground antenna, 90% of packets");
        fade_lin_q50_db: Db = (-3.9, -3.9, -3.9), Estimate("Monte Carlo, tumbling dipole vs linear ground antenna, 50% of packets");
        t_sky_k: Kelvin = (250.0, 350.0, 450.0), Estimate("suburban rooftop, ITU-R P.372 man-made noise");
        lora_snr_sf8_db: Db = (-10.0, -10.0, -10.0), Datasheet("Semtech SF8 demod SNR");
        lora_bw_hz: Hertz = (125000.0, 125000.0, 125000.0), Standard("Electra downlink, PCR LoRaCfg");
        pigtail_db: Db = (0.1, 0.2, 0.3), Estimate("0.3 m LMR-195 antenna jumper");
        stub_db: Db = (0.05, 0.1, 0.15), Estimate("shorted lambda/4 stub + GDT");
        presel_db: Db = (0.4, 0.5, 0.8), Estimate("helical / high-Q LC 430-440 MHz, to be designed");
        sw_il_db: Db = (0.2, 0.2, 0.4), Datasheet("QPC1022 IL 5 MHz-1 GHz 0.2 typ / 0.4 max");
        sw_iso_db: Db = (35.0, 39.0, 39.0), Datasheet("QPC1022 isolation 200 MHz-1 GHz 39 typ (min EST)");
        lim_db: Db = (0.1, 0.15, 0.3), Estimate("back-to-back PIN/Schottky limiter");
        pabox_rx_db: Db = (0.9, 1.1, 1.4), Estimate("25 W PA box RX bypass J3->J2 (ARCHITECTURE.md, 1.1 dB est)");
        lna_nf_db: Db = (0.38, 0.45, 0.75), Datasheet("TQP3M9036 NF 0.38 @600 MHz typ, 0.75 max @900");
        lna_g_db: Db = (18.2, 22.5, 25.0), Datasheet("18.2 min @900, 22.5 typ @600; 25 max at 437 (EST)");
        lna_absmax_in_dbm: Dbm = (22.0, 22.0, 22.0), Datasheet("TQP3M9036 abs max RF input");
        lna_vdd_ma: MilliAmp = (68.0, 68.0, 90.0), Datasheet("TQP3M9036 IDD 68 typ / 90 max @5 V");
        saw_il_db: Db = (1.9, 1.9, 3.0), Datasheet("SF2446E IL 1.9 typ / 3.0 max");
        saw_max_in_dbm: Dbm = (10.0, 10.0, 10.0), Datasheet("SF2446E max input power");
        split_db: Db = (3.3, 3.5, 3.8), Estimate("2-way Wilkinson/LC splitter incl. 3.01 dB split");
        sx_nf_db: Db = (6.0, 6.5, 8.0), DatasheetDerived("-124 dBm @SF7/125 boosted -> NF 6.5; range EST");
        sx_max_op_dbm: Dbm = (0.0, 0.0, 0.0), Datasheet("SX1268 max input for operation (Table 3-3)");
        sx_ptx_dbm: Dbm = (20.5, 22.0, 22.0), Datasheet("+22 dBm max @490 MHz; 437 MHz match EST -1.5 dB");
        sx_tx_ma: MilliAmp = (107.0, 107.0, 118.0), Datasheet("SX1268 IDDTX 107 mA @+22 dBm DC-DC; max EST");
        sx_rx_ma: MilliAmp = (5.3, 5.3, 6.5), Datasheet("SX1268 RX boosted 5.3 mA");
        tx_duty: Ratio = (0.0, 0.1, 0.3), Estimate("share of time transmitting, averaged over 10 min (thermal only)");
        tx_match_db: Db = (0.5, 0.8, 1.2), Estimate("SX1268 TX match + harmonic LPF");
        pa_drive_req_dbm: Dbm = (30.0, 30.0, 30.0), OwnDesign("PA box ARCHITECTURE.md, J2 drive +30 dBm");
        pa_out_dbm: Dbm = (44.0, 44.0, 44.0), OwnDesign("PA box 25 W at J3");
        blocker_dbm: Dbm = (-40.0, -30.0, -25.0), Estimate("433.92 MHz key fob / LMR handheld ~10 m from mast, in SAW passband");
        tcxo_ppm: Ppm = (0.5, 0.5, 2.0), Datasheet("0.5 ppm TCXO + aging/temperature (max EST)");
        lora_offset_frac: BandwidthFraction = (0.25, 0.25, 0.25), Datasheet("SX126x LoRa tolerates ~BW/4 offset");
        poe_out_w: Watt = (9.0, 9.0, 9.0), Datasheet("Silvertel Ag9905MT 9 W max at 5 V");
        poe_eff: Ratio = (0.75, 0.83, 0.83), Datasheet("Ag9905M 83% peak; low-load EST 75%");
        w5500_ma: MilliAmp = (128.0, 132.0, 160.0), Datasheet("W5500 128-132 mA @100M; max EST");
        mcu_ma: MilliAmp = (20.0, 40.0, 100.0), Estimate("RP2354A at 150 MHz, both cores");
        misc_3v3_ma: MilliAmp = (10.0, 30.0, 50.0), Estimate("TCXO 2 mA, LEDs, optional GPS 25 mA");
        t_amb_max_c: Celsius = (40.0, 45.0, 50.0), Estimate("hot-day rooftop air");
        t_solar_k: Kelvin = (5.0, 15.0, 25.0), Estimate("solar heating of a sealed box, white+shield 5 K, dark 25 K");
        box_kpw: KelvinPerWatt = (5.0, 8.0, 12.0), Estimate("~150x100x70 mm sealed polycarbonate box, natural convection");
        t_part_max_c: Celsius = (85.0, 85.0, 85.0), Datasheet("SX1268, W5500, RP2354A rated -40..85 C ambient");
        grc_text_kb: KiloByte = (87.0, 87.0, 87.0), Measured("GRC Rust spike 87,076 B text (V2 RP2350)");
        grc_bss_kb: KiloByte = (14.0, 14.0, 14.0), Measured("GRC Rust spike 13,776 B bss");
        growth_flash_kb: KiloByte = (100.0, 160.0, 260.0), Estimate("2nd radio, embassy-net/smoltcp, SGP4, bootloader");
        growth_ram_kb: KiloByte = (30.0, 50.0, 90.0), Estimate("stack 8 KB, net buffers, packet queues");
        mcu_flash_kb: KiloByte = (2048.0, 2048.0, 2048.0), Datasheet("RP2354A 2 MB stacked flash");
        mcu_ram_kb: KiloByte = (520.0, 520.0, 520.0), Datasheet("RP2354A 520 KB SRAM");
        c_board100: Usd = (18.0, 21.0, 26.0), Estimate("Electra study, RX board turnkey at JLC @100 excl. PoE module");
        c_board10_extra: Usd = (15.0, 18.0, 22.0), Estimate("Electra study, @10 vs @100 (JLC setup, stencil, extended-part fees)");
        c_tx: Usd = (2.0, 3.0, 5.0), Estimate("QPC1022, TX match, interlock, JST-SH");
        c_poe: Usd = (8.65, 9.0, 10.0), Quote("Ag9905-LPB / LP $8.65-8.75 @100 at Mouser; MT (85 C) price unchecked, EST");
        c_box: Usd = (6.0, 9.0, 14.0), Estimate("IP65 polycarbonate box + white sun shield");
        c_rfmisc: Usd = (5.0, 7.0, 10.0), Estimate("bulkhead, pigtail, cable glands");
        c_injector: Usd = (10.0, 14.0, 20.0), Estimate("802.3af PoE injector");
        c_cable: Usd = (8.0, 10.0, 15.0), Estimate("15 m outdoor Cat6");
        c_ant_mono: Usd = (3.0, 5.0, 8.0), Estimate("DIY quarter-wave ground plane (TinyGS style)");
        c_ant_kit: Usd = (10.0, 15.0, 22.0), Estimate("crossed-dipole kit: JLC hub PCB, 4 elements, reflector, connector");
    }
}
