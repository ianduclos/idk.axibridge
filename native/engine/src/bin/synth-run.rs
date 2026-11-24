//! `synth-run`: Synthesis in Rust on a list of params, for `parity/rssyn.py` and timing.
//!
//!   synth-run CASES_JSON OUT_BIN [REPEAT]
//!
//! CASES_JSON is a list of `synthesis` params. OUT_BIN gets, per case, a u8 status (0 drawn, 1 not
//! ported, 2 error) and, for a drawing, u64 length + the document in `io.rs`'s doc encoding. stdout: one
//! JSON line per case: `{"status", "ms", "why"? | "error"? | "styles", "extra", "score"}`. REPEAT (default
//! 1) draws each case that many times and reports the fastest.

use std::io::Write;

use axibridge_engine::gesture::{self, synth};
use axibridge_engine::io::write_doc;
use serde_json::{json, Value};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let cases: Value = serde_json::from_str(&std::fs::read_to_string(&args[1]).expect("cases")).expect("cases JSON");
    let repeat: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(1).max(1);
    let data = gesture::Data::locate();
    let mut out = std::io::BufWriter::new(std::fs::File::create(&args[2]).expect("out"));
    for c in cases.as_array().expect("a list") {
        let mut best = f64::INFINITY;
        let mut res = None;
        for _ in 0..repeat {
            let t = std::time::Instant::now();
            let r = synth::generate(c, &data);
            best = best.min(t.elapsed().as_secs_f64() * 1000.0);
            res = Some(r);
        }
        match res.unwrap() {
            Ok(synth::Outcome::Drawn(d)) => {
                let mut b = Vec::new();
                write_doc(&mut b, &d.doc);
                out.write_all(&[0u8]).unwrap();
                out.write_all(&(b.len() as u64).to_le_bytes()).unwrap();
                out.write_all(&b).unwrap();
                println!("{}", json!({"status": "drawn", "ms": best, "styles": d.styles, "extra": d.extra, "score": d.score}));
            }
            Ok(synth::Outcome::NotPorted(why)) => {
                out.write_all(&[1u8]).unwrap();
                println!("{}", json!({"status": "not_ported", "ms": best, "why": why}));
            }
            Err(e) => {
                out.write_all(&[2u8]).unwrap();
                println!("{}", json!({"status": "error", "ms": best, "error": e}));
            }
        }
        out.flush().unwrap();
        std::io::stdout().flush().unwrap();
    }
}
