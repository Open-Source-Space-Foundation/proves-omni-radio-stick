//! Budgets for the omni radio stick, generic over point and interval
//! evaluation. Ported from `verify_omni_stick.py`.

use crate::params::OmniParams;
use psm_core::scalar::Scalar;
use psm_core::units::Q;
use psm_rf::{Stage, cascade, free_space_path_loss, interpolate, noise_power, noise_temperature};

/// Electra downlink carrier.
pub const CARRIER_HZ: f64 = 437.4e6;

/// Crossed dipole or eggbeater over a reflector, dBic against elevation (estimate).
const CROSSED_DIPOLE: &[(f64, f64)] = &[
    (0.0, -6.0),
    (10.0, -3.0),
    (30.0, 0.0),
    (60.0, 2.0),
    (90.0, 3.0),
];
/// Quarter-wave ground plane, dBi against elevation (estimate).
const MONOPOLE: &[(f64, f64)] = &[
    (0.0, 0.0),
    (10.0, 0.0),
    (20.0, -0.5),
    (30.0, -1.2),
    (45.0, -3.0),
    (60.0, -6.0),
    (75.0, -11.0),
    (90.0, -25.0),
];

/// Tier 1 is any monopole and counts half the packets; tier 2 is the
/// crossed-dipole kit and counts nine in ten.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Antenna {
    Monopole,
    CrossedDipole,
}

impl Antenna {
    fn gain<S: Scalar>(self, elevation_deg: f64) -> S {
        let table = match self {
            Antenna::Monopole => MONOPOLE,
            Antenna::CrossedDipole => CROSSED_DIPOLE,
        };
        S::constant(interpolate(table, elevation_deg))
    }

    fn fade<S: Scalar>(self, v: &OmniParams<S>) -> S {
        match self {
            Antenna::Monopole => v.fade_lin_q50_db.get(),
            Antenna::CrossedDipole => v.fade_q90_db.get(),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RxConfig {
    /// A second LNA after the SAW, as in the original study.
    pub second_lna: bool,
    /// The 25 W PA box inline, its RX bypass ahead of the stick.
    pub pa_box_inline: bool,
}

pub const BASELINE: RxConfig = RxConfig {
    second_lna: false,
    pa_box_inline: false,
};

fn c<S: Scalar>(x: f64) -> S {
    S::constant(x)
}

/// Antenna connector to one SX1268 input.
pub fn rx_chain<S: Scalar>(v: &OmniParams<S>, cfg: RxConfig) -> Vec<Stage<S>> {
    let mut st = vec![Stage::passive("pigtail", v.pigtail_db)];
    if cfg.pa_box_inline {
        st.push(Stage::passive("PA box RX bypass", v.pabox_rx_db));
    }
    st.extend([
        Stage::passive("stub+GDT", v.stub_db),
        Stage::passive("preselector", v.presel_db),
        Stage::passive("T/R switch", v.sw_il_db),
        Stage::passive("limiter", v.lim_db),
        Stage::active("LNA1", v.lna_g_db, v.lna_nf_db),
        Stage::passive("SAW", v.saw_il_db),
    ]);
    if cfg.second_lna {
        st.push(Stage::active("LNA2", v.lna_g_db, v.lna_nf_db));
    }
    st.push(Stage::passive("splitter", v.split_db));
    st
}

pub fn system_nf<S: Scalar>(v: &OmniParams<S>, cfg: RxConfig) -> S {
    let mut st = rx_chain(v, cfg);
    st.push(Stage::active("SX1268", Q::new(c(0.0)), v.sx_nf_db));
    cascade(&st).noise_figure.get()
}

pub fn chain_gain<S: Scalar>(v: &OmniParams<S>, cfg: RxConfig) -> S {
    cascade(&rx_chain(v, cfg)).gain.get()
}

fn path_loss<S: Scalar>(v: &OmniParams<S>, elevation_deg: f64) -> S {
    free_space_path_loss(elevation_deg, v.orbit_km, CARRIER_HZ).get()
}

pub fn dl_margin<S: Scalar>(
    v: &OmniParams<S>,
    elevation_deg: f64,
    cfg: RxConfig,
    antenna: Antenna,
) -> S {
    let received =
        v.sat_ptx_dbm.get() - v.sat_loss_db.get() + antenna.fade(v) + antenna.gain(elevation_deg)
            - path_loss(v, elevation_deg);
    let t_sys = v.t_sky_k.get() + noise_temperature(Q::new(system_nf(v, cfg))).get();
    received - noise_power(Q::new(t_sys), v.lora_bw_hz).get() - v.lora_snr_sf8_db.get()
}

/// Lowest elevation, in half-degree steps, above which tier 2 always
/// closes. 90.5 means it never closes.
pub fn dl_floor(v: &OmniParams<f64>, cfg: RxConfig) -> f64 {
    let mut floor = 90.5;
    for half in (0..=180).rev() {
        let el = f64::from(half) / 2.0;
        if dl_margin(v, el, cfg, Antenna::CrossedDipole) < 0.0 {
            break;
        }
        floor = el;
    }
    floor
}

/// Worst margin over half-degree steps from `lo_deg` to `hi_deg`.
pub fn dl_min_margin<S: Scalar>(
    v: &OmniParams<S>,
    lo_deg: u32,
    hi_deg: u32,
    antenna: Antenna,
) -> S {
    (2 * lo_deg..=2 * hi_deg)
        .map(|half| dl_margin(v, f64::from(half) / 2.0, BASELINE, antenna))
        .reduce(S::min)
        .expect("non-empty elevation range")
}

/// Barefoot power at the antenna connector.
pub fn stick_port_dbm<S: Scalar>(v: &OmniParams<S>) -> S {
    v.sx_ptx_dbm.get()
        - v.tx_match_db.get()
        - v.sw_il_db.get()
        - v.presel_db.get()
        - v.stub_db.get()
}

pub fn ul_margin<S: Scalar>(v: &OmniParams<S>, elevation_deg: f64, port_dbm: S) -> S {
    let received = port_dbm - v.pigtail_db.get()
        + Antenna::CrossedDipole.gain(elevation_deg)
        + v.fade_q90_db.get()
        - path_loss(v, elevation_deg)
        - v.sat_loss_db.get();
    let t_sat = c::<S>(psm_rf::REFERENCE_TEMPERATURE_K) + noise_temperature(v.sat_nf_db).get();
    received - noise_power(Q::new(t_sat), v.lora_bw_hz).get() - v.lora_snr_sf8_db.get()
}

/// PA box output, linear below compression (estimate).
pub fn pa_out<S: Scalar>(v: &OmniParams<S>) -> S {
    let deficit = (v.pa_drive_req_dbm.get() - stick_port_dbm(v)).max(c(0.0));
    v.pa_out_dbm.get() - deficit
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Run {
    Hundred,
    Ten,
}

pub fn station_cost<S: Scalar>(v: &OmniParams<S>, antenna: Antenna, run: Run) -> S {
    let base = v.c_board100.get()
        + v.c_tx.get()
        + v.c_poe.get()
        + v.c_box.get()
        + v.c_rfmisc.get()
        + v.c_injector.get()
        + v.c_cable.get();
    let with_antenna = base
        + match antenna {
            Antenna::CrossedDipole => v.c_ant_kit.get(),
            Antenna::Monopole => v.c_ant_mono.get(),
        };
    match run {
        Run::Hundred => with_antenna,
        Run::Ten => with_antenna + v.c_board10_extra.get(),
    }
}

/// 3.3 V comes from 5 V through an LDO (worst case).
pub fn load_5v_w<S: Scalar>(v: &OmniParams<S>, tx_duty: S) -> S {
    let i33 = tx_duty * v.sx_tx_ma.get()
        + c::<S>(2.0) * v.sx_rx_ma.get()
        + v.w5500_ma.get()
        + v.mcu_ma.get()
        + v.misc_3v3_ma.get();
    c::<S>(5.0) * (v.lna_vdd_ma.get() / c(1e3)) + c::<S>(5.0) * (i33 / c(1e3))
}

pub fn heat_w<S: Scalar>(v: &OmniParams<S>) -> S {
    let duty = v.tx_duty.get();
    let rf_out_w = duty * stick_port_dbm(v).db_to_linear() / c(1e3);
    load_5v_w(v, duty) / v.poe_eff.get() - rf_out_w
}

pub fn box_temp<S: Scalar>(v: &OmniParams<S>) -> S {
    v.t_amb_max_c.get() + v.t_solar_k.get() + heat_w(v) * v.box_kpw.get()
}

/// Largest system NF that still meets R-DL-2 at typical link inputs.
pub fn nf_budget_db(typical: &OmniParams<f64>, elevation_deg: f64) -> f64 {
    let v = typical;
    let received = v.sat_ptx_dbm.get() - v.sat_loss_db.get()
        + v.fade_q90_db.get()
        + interpolate(CROSSED_DIPOLE, elevation_deg)
        - path_loss(v, elevation_deg);
    let max_noise = received - v.lora_snr_sf8_db.get();
    let t_sys = 10f64.powf(
        (max_noise - 30.0 - psm_rf::BOLTZMANN_DBW_PER_K_HZ - 10.0 * v.lora_bw_hz.get().log10())
            / 10.0,
    );
    10.0 * (1.0 + (t_sys - v.t_sky_k.get()) / psm_rf::REFERENCE_TEMPERATURE_K).log10()
}

/// RP2354A GPIO allocation (it has 30).
pub const GPIO_MAP: &[(&str, u32)] = &[
    ("SPI0 SCK/MOSI/MISO (2x SX1268)", 3),
    ("SX1268 A: NSS, BUSY, DIO1, NRESET", 4),
    ("SX1268 B: NSS, BUSY, DIO1, NRESET", 4),
    ("W5500: SPI1 SCK/MOSI/MISO, CS, INT, RST", 6),
    ("LNA VPD (off during TX)", 1),
    ("TX_EN hardware interlock (license jumper sense)", 1),
    ("PA box JST-SH: PTT, UART TX/RX", 3),
    ("GPS UART RX + PPS (optional)", 2),
    ("Status LEDs", 2),
];
pub const MCU_GPIO: u32 = 30;
