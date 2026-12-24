//! `finish-run [--draft] [--times N] [--fields] < CASE.json > MARKS.json`: draws one finish, for `parity/finishes.py` and timing.
//!
//! CASE is `{"outlines": [[[x, y], ...], ...], "bed": [w, h], "margin"?: mm, "params": {"preset"?, ...}}`; the answer is
//! `{"inks": [{"color", "width", "strokes"}] x 4, "ms": {"total"}}` (the best of N runs).

use axibridge_engine::finish::{run, Params};
use serde_json::{json, Value};
use std::io::Read as _;

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let draft = args.iter().any(|a| a == "--draft");
    let times: usize = args.iter().position(|a| a == "--times").and_then(|i| args.get(i + 1)?.parse().ok()).unwrap_or(1);
    let mut text = String::new();
    std::io::stdin().read_to_string(&mut text).expect("stdin");
    let case: Value = serde_json::from_str(&text).expect("a case as JSON");
    let num = |v: &Value| v.as_f64().unwrap_or(f64::NAN);
    let list = |v: &Value| v.as_array().cloned().unwrap_or_default();
    let outlines: Vec<Vec<(f64, f64)>> = list(&case["outlines"]).iter().map(|r| list(r).iter().map(|p| (num(&p[0]), num(&p[1]))).collect()).collect();
    let bed = if case["bed"].is_array() { (num(&case["bed"][0]), num(&case["bed"][1])) } else { (300.0, 218.0) };
    let recipe = Params::from_json(&case["params"]);
    if args.iter().any(|a| a == "--fields") {
        // The skin at every cell of `step` mm of the bed, row by row: null outside the area computed.
        let step = 2.0;
        let skin = axibridge_engine::finish::grown::skin(&outlines, bed, &recipe).expect("shapes on the bed");
        let rows: Vec<Vec<[f32; 7]>> = (0..(bed.1 / step) as usize)
            .map(|j| (0..(bed.0 / step) as usize).map(|i| skin.at((i as f64 + 0.5) * step, (j as f64 + 0.5) * step)).map(|h| [h.arrive, h.half, h.full, h.f, h.big, h.mid, h.fine]).collect())
            .collect();
        println!("{}", json!(rows));
        return;
    }
    let mut best = f64::INFINITY;
    let mut drawn = None;
    for _ in 0..times.max(1) {
        let t = std::time::Instant::now();
        drawn = Some(run(&outlines, bed, case["margin"].as_f64().unwrap_or(0.0), &recipe.to_json(), draft).unwrap_or_else(|e| {
            eprintln!("{e}");
            std::process::exit(1)
        }));
        best = best.min(t.elapsed().as_secs_f64() * 1000.0);
    }
    let inks: Vec<Value> = drawn.expect("drawn").inks.iter().zip(&recipe.inks).map(|(s, i)| json!({"color": i.color, "width": i.width, "strokes": s})).collect();
    println!("{}", json!({"inks": inks, "ms": {"total": best}}));
}
