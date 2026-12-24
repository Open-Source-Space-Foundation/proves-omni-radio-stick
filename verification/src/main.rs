use omni_verification::checks::checks;
use omni_verification::report::{detail_table, results_table};

fn main() {
    let rows: Vec<_> = checks()
        .into_iter()
        .map(|c| {
            let o = c.evaluate();
            (c, o)
        })
        .collect();
    if std::env::args().any(|a| a == "--detail") {
        print!("{}", detail_table(&rows));
    } else {
        print!("{}", results_table(&rows));
    }
}
