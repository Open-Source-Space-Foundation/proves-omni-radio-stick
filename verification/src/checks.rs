//! The V0 requirement checks, in the order of `verification/results.md`.

use crate::model::*;
use crate::params::{Omni, OmniParam, OmniParam::*, OmniParams};
use psm_core::Interval;
use psm_core::check::{Check, Limit};
use psm_core::param::Model;
use psm_core::scalar::Scalar;

const RX: &[OmniParam] = &[
    pigtail_db, stub_db, presel_db, sw_il_db, lim_db, lna_nf_db, lna_g_db, saw_il_db, split_db,
    sx_nf_db,
];
const DL: &[OmniParam] = &[
    pigtail_db,
    stub_db,
    presel_db,
    sw_il_db,
    lim_db,
    lna_nf_db,
    lna_g_db,
    saw_il_db,
    split_db,
    sx_nf_db,
    sat_ptx_dbm,
    t_sky_k,
];
const DL_PA_BOX: &[OmniParam] = &[
    pigtail_db,
    stub_db,
    presel_db,
    sw_il_db,
    lim_db,
    lna_nf_db,
    lna_g_db,
    saw_il_db,
    split_db,
    sx_nf_db,
    sat_ptx_dbm,
    t_sky_k,
    pabox_rx_db,
];
const BLOCKER: &[OmniParam] = &[
    blocker_dbm,
    pigtail_db,
    stub_db,
    presel_db,
    sw_il_db,
    lim_db,
    lna_g_db,
    saw_il_db,
    split_db,
];
const TX_PORT: &[OmniParam] = &[sx_ptx_dbm, tx_match_db, sw_il_db, presel_db, stub_db];
const UPLINK: &[OmniParam] = &[
    sx_ptx_dbm,
    tx_match_db,
    sw_il_db,
    presel_db,
    stub_db,
    pigtail_db,
    sat_nf_db,
];
const POWER: &[OmniParam] = &[
    lna_vdd_ma,
    sx_tx_ma,
    sx_rx_ma,
    w5500_ma,
    mcu_ma,
    misc_3v3_ma,
];
const THERMAL: &[OmniParam] = &[
    lna_vdd_ma,
    sx_tx_ma,
    sx_rx_ma,
    w5500_ma,
    mcu_ma,
    misc_3v3_ma,
    tx_duty,
    poe_eff,
    t_amb_max_c,
    t_solar_k,
    box_kpw,
    sx_ptx_dbm,
    tx_match_db,
    sw_il_db,
    presel_db,
    stub_db,
];
const COST_KIT: &[OmniParam] = &[
    c_board100, c_tx, c_poe, c_box, c_rfmisc, c_injector, c_cable, c_ant_kit,
];
const COST_MONO: &[OmniParam] = &[
    c_board100, c_tx, c_poe, c_box, c_rfmisc, c_injector, c_cable, c_ant_mono,
];
const COST_KIT_10: &[OmniParam] = &[
    c_board100,
    c_tx,
    c_poe,
    c_box,
    c_rfmisc,
    c_injector,
    c_cable,
    c_ant_kit,
    c_board10_extra,
];

const SECOND_LNA: RxConfig = RxConfig {
    second_lna: true,
    pa_box_inline: false,
};
const PA_BOX: RxConfig = RxConfig {
    second_lna: false,
    pa_box_inline: true,
};

fn c<S: Scalar>(x: f64) -> S {
    S::constant(x)
}

fn r_dl_1<S: Scalar>(v: &OmniParams<S>) -> S {
    dl_min_margin(v, 10, 70, Antenna::Monopole)
}
fn r_dl_2(v: &OmniParams<f64>) -> f64 {
    dl_floor(v, BASELINE)
}
fn r_dl_2b(v: &OmniParams<f64>) -> f64 {
    dl_floor(v, PA_BOX)
}
fn r_rx_1<S: Scalar>(v: &OmniParams<S>) -> S {
    system_nf(v, BASELINE)
}
fn r_rx_1alt<S: Scalar>(v: &OmniParams<S>) -> S {
    system_nf(v, SECOND_LNA)
}
fn r_rx_2<S: Scalar>(v: &OmniParams<S>) -> S {
    v.blocker_dbm.get() + chain_gain(v, BASELINE)
}
fn r_rx_2alt<S: Scalar>(v: &OmniParams<S>) -> S {
    v.blocker_dbm.get() + chain_gain(v, SECOND_LNA)
}
fn r_tx_3<S: Scalar>(v: &OmniParams<S>) -> S {
    v.sx_ptx_dbm.get() - v.tx_match_db.get() - v.sw_iso_db.get()
}
fn r_tx_4<S: Scalar>(v: &OmniParams<S>) -> S {
    v.sx_ptx_dbm.get() - v.tx_match_db.get() - v.sw_iso_db.get() - v.lim_db.get() + v.lna_g_db.get()
}
fn r_ul_1<S: Scalar>(v: &OmniParams<S>) -> S {
    ul_margin(v, 20.0, pa_out(v))
}
fn r_ul_2<S: Scalar>(v: &OmniParams<S>) -> S {
    ul_margin(v, 60.0, stick_port_dbm(v))
}
fn r_fq_1<S: Scalar>(v: &OmniParams<S>) -> S {
    let doppler = c::<S>(7.67e3) / c(3e8) * c(CARRIER_HZ);
    let reference = v.tcxo_ppm.get() * c(1e-6) * c(CARRIER_HZ);
    c::<S>(100.0) * (doppler + reference) / (v.lora_offset_frac.get() * v.lora_bw_hz.get())
}
fn r_pw_1<S: Scalar>(v: &OmniParams<S>) -> S {
    c::<S>(100.0) * load_5v_w(v, c(1.0)) / v.poe_out_w.get()
}
fn r_co_1<S: Scalar>(v: &OmniParams<S>) -> S {
    station_cost(v, Antenna::CrossedDipole, Run::Hundred)
}
fn r_co_1a<S: Scalar>(v: &OmniParams<S>) -> S {
    station_cost(v, Antenna::Monopole, Run::Hundred)
}
fn r_co_1alt<S: Scalar>(v: &OmniParams<S>) -> S {
    station_cost(v, Antenna::CrossedDipole, Run::Ten)
}
fn r_sw_1<S: Scalar>(v: &OmniParams<S>) -> S {
    c::<S>(100.0) * (v.grc_text_kb.get() + v.growth_flash_kb.get()) / v.mcu_flash_kb.get()
}
fn r_sw_2<S: Scalar>(v: &OmniParams<S>) -> S {
    c::<S>(100.0) * (v.grc_bss_kb.get() + v.growth_ram_kb.get()) / v.mcu_ram_kb.get()
}
fn r_sw_3<S: Scalar>(_: &OmniParams<S>) -> S {
    c(f64::from(GPIO_MAP.iter().map(|(_, n)| n).sum::<u32>()))
}

macro_rules! check {
    ($id:literal, $text:literal, $unit:literal, $f:ident, $params:expr, $limit:expr) => {
        Check::<Omni> {
            id: $id,
            text: $text,
            unit: $unit,
            params: $params,
            limit: $limit,
            limit_note: None,
            point: $f::<f64>,
            enclosure: Some($f::<Interval>),
        }
    };
}

/// R-DL-2 asks tier 2 to close above this elevation.
const TIER2_FLOOR_DEG: f64 = 15.0;

pub fn nf_budget() -> f64 {
    let typical = Omni::point(|id| Omni::bounds(id).typ);
    (nf_budget_db(&typical, TIER2_FLOOR_DEG) * 100.0).round() / 100.0
}

pub fn checks() -> Vec<Check<Omni>> {
    use Limit::*;
    let nf = nf_budget();
    let derived = Some("(derived from R-DL-2)");
    vec![
        check!(
            "R-DL-1",
            "Tier 1, monopole: worst margin for half of Electra's packets, 10 to 70 deg",
            "dB",
            r_dl_1,
            DL,
            AtLeast(0.0)
        ),
        Check {
            id: "R-DL-2",
            text: "Tier 2, crossed-dipole kit: 90% of packets decode above this elevation",
            unit: "deg",
            params: DL,
            limit: AtMost(15.0),
            limit_note: None,
            point: r_dl_2,
            enclosure: None,
        },
        Check {
            id: "R-DL-2b",
            text: "Tier 2 with the 25 W PA box inline (its RX bypass ahead of the LNA)",
            unit: "deg",
            params: DL_PA_BOX,
            limit: AtMost(15.0),
            limit_note: None,
            point: r_dl_2b,
            enclosure: None,
        },
        Check {
            limit_note: derived,
            ..check!(
                "R-RX-1",
                "System noise figure at the antenna connector (baseline)",
                "dB",
                r_rx_1,
                RX,
                AtMost(nf)
            )
        },
        Check {
            limit_note: derived,
            ..check!(
                "R-RX-1alt",
                "System NF with a 2nd gain stage after the SAW (study's original chain)",
                "dB",
                r_rx_1alt,
                RX,
                AtMost(nf)
            )
        },
        check!(
            "R-RX-2",
            "In-band blocker at SX1268 input stays below its 0 dBm operating max (baseline)",
            "dBm",
            r_rx_2,
            BLOCKER,
            AtMost(0.0)
        ),
        check!(
            "R-RX-2alt",
            "Same blocker with a 2nd gain stage",
            "dBm",
            r_rx_2alt,
            BLOCKER,
            AtMost(0.0)
        ),
        check!(
            "R-TX-3",
            "Own TX leaking through the T/R switch into the LNA (10 dB below its +22 dBm abs max)",
            "dBm",
            r_tx_3,
            &[sx_ptx_dbm, tx_match_db, sw_iso_db],
            AtMost(12.0)
        ),
        check!(
            "R-TX-4",
            "SAW input during own TX with the LNA left on (SAW max +10 dBm)",
            "dBm",
            r_tx_4,
            &[sx_ptx_dbm, tx_match_db, sw_iso_db, lim_db, lna_g_db],
            AtMost(10.0)
        ),
        check!(
            "R-TX-1",
            "Barefoot TX power at the antenna connector",
            "dBm",
            stick_port_dbm,
            TX_PORT,
            AtLeast(19.0)
        ),
        check!(
            "R-IF-1",
            "Drive delivered to the 25 W PA box J2 (needs +30 dBm)",
            "dBm",
            stick_port_dbm,
            TX_PORT,
            AtLeast(29.5)
        ),
        check!(
            "R-UL-1",
            "Uplink margin at 20 deg, 90% packets, crossed-dipole kit, through the PA box",
            "dB",
            r_ul_1,
            UPLINK,
            AtLeast(6.0)
        ),
        check!(
            "R-UL-2",
            "Barefoot uplink margin at 60 deg, crossed-dipole kit (high passes, bench, close range)",
            "dB",
            r_ul_2,
            UPLINK,
            AtLeast(0.0)
        ),
        check!(
            "R-FQ-1",
            "Worst frequency error at the receiver as a share of LoRa's BW/4 tolerance (no Doppler correction)",
            "%",
            r_fq_1,
            &[tcxo_ppm],
            AtMost(50.0)
        ),
        check!(
            "R-PW-1",
            "Worst-case 5 V load as a share of the 9 W PoE module",
            "%",
            r_pw_1,
            POWER,
            AtMost(80.0)
        ),
        check!(
            "R-EN-1",
            "Air inside the sealed mast box on a hot sunny day (parts rated 85 C, keep 10 K margin)",
            "C",
            box_temp,
            THERMAL,
            AtMost(75.0)
        ),
        check!(
            "R-CO-1",
            "Station cost, tier 2 (crossed-dipole kit), run of 100",
            "$",
            r_co_1,
            COST_KIT,
            AtMost(100.0)
        ),
        check!(
            "R-CO-1a",
            "Station cost, tier 1 (monopole), run of 100",
            "$",
            r_co_1a,
            COST_MONO,
            AtMost(100.0)
        ),
        check!(
            "R-CO-1alt",
            "Station cost, tier 2, if built 10 at a time",
            "$",
            r_co_1alt,
            COST_KIT_10,
            AtMost(100.0)
        ),
        check!(
            "R-SW-1",
            "MCU flash used (GRC + growth)",
            "%",
            r_sw_1,
            &[growth_flash_kb],
            AtMost(50.0)
        ),
        check!(
            "R-SW-2",
            "MCU RAM used (GRC + growth)",
            "%",
            r_sw_2,
            &[growth_ram_kb],
            AtMost(50.0)
        ),
        check!(
            "R-SW-3",
            "MCU GPIO used of 30",
            "pins",
            r_sw_3,
            &[],
            AtMost(f64::from(MCU_GPIO - 3))
        ),
    ]
}
