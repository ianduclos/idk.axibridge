//! `territory-run`: the Territory engine on recipes, for `parity/territory.py` and timing.
//!
//!   territory-run RECIPES_JSON OUT_BIN
//!
//! RECIPES_JSON is a list of recipes (`{"seed", dials..., "fill"}`); OUT_BIN gets, per recipe,
//! u64 stroke count, per stroke u64 point count and the points as f64 x, y (little endian),
//! and stdout one line per recipe: `{"strokes", "points", "ms"}`.

use std::io::Write;

use axibridge_engine::territory::{run, Recipe};
use serde_json::Value;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 {
        eprintln!("usage: territory-run RECIPES_JSON OUT_BIN");
        std::process::exit(2);
    }
    let text = std::fs::read_to_string(&args[1]).expect("recipes");
    let recipes: Value = serde_json::from_str(&text).expect("recipes JSON");
    let mut out = std::io::BufWriter::new(std::fs::File::create(&args[2]).expect("out"));
    for r in recipes.as_array().expect("a list") {
        let recipe = Recipe::from_json(r);
        let t = std::time::Instant::now();
        let strokes = run(&recipe);
        let ms = t.elapsed().as_secs_f64() * 1000.0;
        out.write_all(&(strokes.len() as u64).to_le_bytes()).unwrap();
        let mut points = 0;
        for s in &strokes {
            out.write_all(&(s.len() as u64).to_le_bytes()).unwrap();
            for p in s {
                out.write_all(&p[0].to_le_bytes()).unwrap();
                out.write_all(&p[1].to_le_bytes()).unwrap();
            }
            points += s.len();
        }
        println!("{}", serde_json::json!({"strokes": strokes.len(), "points": points, "ms": ms}));
    }
}
