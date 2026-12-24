//! The Rust port must reproduce the V0 results before anything new is added,
//! and the committed detail table must match what the model computes now.

use omni_verification::checks::checks;
use omni_verification::report::{detail_table, results_table};

fn rows() -> Vec<(
    psm_core::check::Check<omni_verification::params::Omni>,
    psm_core::check::Outcome,
)> {
    checks()
        .into_iter()
        .map(|c| {
            let o = c.evaluate();
            (c, o)
        })
        .collect()
}

#[test]
fn reproduces_v0_results_md_byte_for_byte() {
    let expected = include_str!("../results.md");
    assert_eq!(results_table(&rows()), expected);
}

#[test]
fn committed_detail_table_is_current() {
    let expected = include_str!("../results-detail.md");
    assert_eq!(
        detail_table(&rows()),
        expected,
        "regenerate with: cargo run --release -- --detail > results-detail.md"
    );
}

#[test]
fn every_enclosure_holds_its_corner_range() {
    for (c, o) in rows() {
        if let Some(e) = o.enclosure {
            assert!(
                e.contains(o.corner_min) && e.contains(o.corner_max),
                "{}: {:?} misses [{}, {}]",
                c.id,
                e,
                o.corner_min,
                o.corner_max
            );
        }
    }
}
