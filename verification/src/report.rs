use psm_core::check::{Check, Outcome, Status};
use psm_core::param::Model;

fn round2(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

fn value(x: f64, unit: &str) -> String {
    if unit == "deg" && x > 90.0 {
        "never".into()
    } else {
        format!("{}", round2(x))
    }
}

fn status(s: Status) -> &'static str {
    match s {
        Status::Pass => "🟢 PASS",
        Status::AtRisk => "🟡 AT RISK",
        Status::Fail => "🔴 FAIL",
    }
}

fn limit<M: Model>(c: &Check<M>) -> String {
    match c.limit_note {
        Some(note) => format!("{} {note}", c.limit),
        None => c.limit.to_string(),
    }
}

/// The V0 results table, byte for byte.
pub fn results_table<M: Model>(rows: &[(Check<M>, Outcome)]) -> String {
    let mut out = String::from(
        "| ID | Check | Typical | Worst case | Limit | Result |\n|---|---|---|---|---|---|\n",
    );
    for (c, o) in rows {
        out += &format!(
            "| {} | {} | {} {} | {} {} | {} | {} |\n",
            c.id,
            c.text,
            value(o.typical, c.unit),
            c.unit,
            value(o.worst, c.unit),
            c.unit,
            limit(c),
            status(o.status),
        );
    }
    out
}

/// What the Rust core adds: the interval enclosure, Monte Carlo spread and
/// yield, and the parameter that moves each result most.
pub fn detail_table<M: Model>(rows: &[(Check<M>, Outcome)]) -> String {
    let mut out = String::from(
        "| ID | Corner range | Interval enclosure | Monte Carlo p05 / p50 / p95 | MC yield | Largest swing |\n|---|---|---|---|---|---|\n",
    );
    for (c, o) in rows {
        let enclosure = o
            .enclosure
            .map(|e| format!("[{:.2}, {:.2}]", e.inf(), e.sup()))
            .unwrap_or_else(|| "search, n/a".into());
        let swing = o
            .sensitivity
            .first()
            .filter(|s| s.swing() > 0.0)
            .map(|s| format!("{} ({:.2} {})", s.param, s.swing(), c.unit))
            .unwrap_or_else(|| "none".into());
        let mc = o.monte_carlo;
        out += &format!(
            "| {} | [{}, {}] {} | {} | {} / {} / {} | {:.1} % | {} |\n",
            c.id,
            value(o.corner_min, c.unit),
            value(o.corner_max, c.unit),
            c.unit,
            enclosure,
            value(mc.p05, c.unit),
            value(mc.p50, c.unit),
            value(mc.p95, c.unit),
            100.0 * mc.yield_,
            swing,
        );
    }
    out
}
