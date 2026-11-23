//! `gspeed`: timing and profiling for the Gesture Studies speed experiment (RESULTS-gspeed.md).
//!
//!   gspeed CASES_JSON OUT_BIN [--reps N] [--only TEXT]   time every case (min of N runs, default 1:
//!                                                        a rerun hits the clothoid fit memo)
//!   gspeed --loop CASES_JSON STUDY SECONDS               draw the study's cases in turn (attach `sample`)
//!
//! CASES_JSON is `parity/gspeed_cases.py`'s list (`{"label", "params", "warm", ...}`; a warm case
//! is drawn once, untimed and not written). OUT_BIN is
//! `gesture-run`'s format (u8 status, then u64 length + document for a drawing), from the last run
//! of each case. stdout: one JSON line per case: label, status, wall and CPU ms (min over the runs;
//! CPU is the whole process's, so a parallel fast mode shows both what it costs and how long one
//! waits). The mode is the environment's: the fast mode unless `AXENGINE_GFAST=0`.

use std::io::Write;

use axibridge_engine::gesture::{self, Outcome};
use axibridge_engine::io::write_doc;
use serde_json::{json, Value};

#[repr(C)]
struct Timespec {
    sec: i64,
    nsec: i64,
}

extern "C" {
    fn clock_gettime(clk: u32, tp: *mut Timespec) -> i32;
}

/// CLOCK_PROCESS_CPUTIME_ID (macOS 12, Linux 2).
fn cpu_s() -> f64 {
    let id = if cfg!(target_os = "macos") { 12 } else { 2 };
    let mut t = Timespec { sec: 0, nsec: 0 };
    unsafe { clock_gettime(id, &mut t) };
    t.sec as f64 + t.nsec as f64 * 1e-9
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let data = gesture::Data::locate();
    if args.len() >= 5 && args[1] == "--loop" {
        let cases: Value = serde_json::from_str(&std::fs::read_to_string(&args[2]).expect("cases")).expect("JSON");
        // every timed case of the study, in turn (one case again and again would hit the fit memo)
        let cs: Vec<&Value> = cases.as_array().unwrap().iter()
            .filter(|c| c["study"].as_str() == Some(args[3].as_str()) && c["warm"].as_bool() != Some(true)).collect();
        assert!(!cs.is_empty(), "no case of study {}", args[3]);
        let secs: f64 = args[4].parse().unwrap();
        let t = std::time::Instant::now();
        let mut n = 0;
        while t.elapsed().as_secs_f64() < secs {
            let _ = gesture::generate(&cs[n % cs.len()]["params"], &data);
            n += 1;
        }
        println!("{}", json!({"runs": n, "ms": t.elapsed().as_secs_f64() * 1000.0 / n as f64}));
        return;
    }
    if args.len() < 3 {
        eprintln!("usage: gspeed CASES_JSON OUT_BIN [--reps N] [--only TEXT] | --loop CASES_JSON STUDY SECONDS");
        std::process::exit(2);
    }
    let reps: usize = args.iter().position(|a| a == "--reps").map(|i| args[i + 1].parse().unwrap()).unwrap_or(1);
    let only = args.iter().position(|a| a == "--only").map(|i| args[i + 1].clone());
    let cases: Value = serde_json::from_str(&std::fs::read_to_string(&args[1]).expect("cases")).expect("cases JSON");
    let mut out = std::io::BufWriter::new(std::fs::File::create(&args[2]).expect("out"));
    for c in cases.as_array().expect("a list") {
        let label = c["label"].as_str().unwrap_or("");
        if only.as_deref().is_some_and(|o| !label.contains(o)) {
            continue;
        }
        if c["warm"].as_bool() == Some(true) {
            // untimed, not written: loads what an open bench already holds (gspeed_cases.py)
            let _ = gesture::generate(&c["params"], &data);
            continue;
        }
        let (mut best, mut best_cpu) = (f64::INFINITY, f64::INFINITY);
        let mut res = None;
        for _ in 0..reps.max(1) {
            // a timed case draws cold: the fast mode's render memo is for dial edits (`--edits` cases
            // keep it: their base draw is untimed and the edit is what is timed)
            if c["edit"].is_null() {
                gesture::gfast::memo_clear();
            }
            let (t, c0) = (std::time::Instant::now(), cpu_s());
            let r = gesture::generate(&c["params"], &data);
            best = best.min(t.elapsed().as_secs_f64() * 1000.0);
            best_cpu = best_cpu.min((cpu_s() - c0) * 1000.0);
            res = Some(r);
        }
        let line = |status: &str, extra: Value| {
            let mut j = json!({"label": label, "status": status, "ms": best, "cpu_ms": best_cpu});
            if let (Value::Object(m), Value::Object(e)) = (&mut j, extra) {
                m.extend(e);
            }
            println!("{j}");
        };
        match res.unwrap() {
            Ok(Outcome::Drawn(doc)) => {
                let mut b = Vec::new();
                write_doc(&mut b, &doc);
                out.write_all(&[0u8]).unwrap();
                out.write_all(&(b.len() as u64).to_le_bytes()).unwrap();
                out.write_all(&b).unwrap();
                line("drawn", json!({}));
            }
            Ok(Outcome::NotPorted(why)) => {
                out.write_all(&[1u8]).unwrap();
                line("not_ported", json!({"why": why}));
            }
            Err(e) => {
                out.write_all(&[2u8]).unwrap();
                line("error", json!({"error": e}));
            }
        }
    }
}
