//! axengine: the engine's command-line face, used by the parity harness.
//!
//!   axengine list                      ported module ids, one per line ("effect freehand")
//!   axengine schema                    JSON: every ported module's field declarations
//!   axengine run REQ OUT [ITERS]       run a binary request (see `io`), write the reply;
//!                                      prints {"times_s": [...], "min_s": x} on stdout
//!
//! `run` times the module body only (params are parsed once, before timing),
//! single-threaded, ITERS times (default 1).

use std::time::Instant;

use axibridge_engine::context::EffectContext;
use axibridge_engine::geom::PathDocument;
use axibridge_engine::{io, registry};
use serde_json::{json, Value};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let res = match args.get(1).map(String::as_str) {
        Some("list") => {
            for m in registry::effects() {
                println!("effect {}", m.id);
            }
            for m in registry::sources() {
                println!("source {}", m.id);
            }
            Ok(())
        }
        Some("schema") => {
            let mut out = serde_json::Map::new();
            for m in registry::effects() {
                let f: Vec<Value> = (m.fields)().iter().map(|s| s.to_json()).collect();
                out.insert(format!("effect:{}", m.id), json!(f));
            }
            for m in registry::sources() {
                let f: Vec<Value> = (m.fields)().iter().map(|s| s.to_json()).collect();
                out.insert(format!("source:{}", m.id), json!(f));
            }
            println!("{}", Value::Object(out));
            Ok(())
        }
        Some("run") if args.len() >= 4 => {
            let iters: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(1).max(1);
            run(&args[2], &args[3], iters)
        }
        _ => Err("usage: axengine list | schema | run REQ OUT [ITERS]".to_string()),
    };
    if let Err(e) = res {
        eprintln!("axengine: {e}");
        // exit 2 = the module rejected its params (Python would raise ValidationError)
        std::process::exit(if e.starts_with("params:") { 2 } else { 1 });
    }
}

fn run(req_path: &str, out_path: &str, iters: usize) -> Result<(), String> {
    let buf = std::fs::read(req_path).map_err(|e| e.to_string())?;
    let req = io::read_request(&buf)?;
    let params: Value = serde_json::from_str(&req.params).map_err(|e| format!("params JSON: {e}"))?;
    let mut times = Vec::with_capacity(iters);
    let doc = match req.kind {
        1 => {
            let m = registry::get_effect(&req.module).ok_or_else(|| format!("no effect {:?}", req.module))?;
            let ctx_v: Value = if req.ctx.is_empty() { Value::Null } else {
                serde_json::from_str(&req.ctx).map_err(|e| format!("ctx JSON: {e}"))?
            };
            let ctx = EffectContext::from_json(&ctx_v)?;
            let runner = (m.prepare)(&params).map_err(|e| format!("params: {e}"))?;
            let paths = req.doc.layers.into_iter().next().map(|l| l.paths).unwrap_or_default();
            let mut out = Vec::new();
            for _ in 0..iters {
                let t0 = Instant::now();
                out = runner(&paths, &ctx)?;
                times.push(t0.elapsed().as_secs_f64());
            }
            PathDocument {
                layers: vec![axibridge_engine::Layer { id: 0, name: String::new(), color: String::new(), paths: out }],
                ..Default::default()
            }
        }
        0 => {
            let m = registry::get_source(&req.module).ok_or_else(|| format!("no source {:?}", req.module))?;
            let runner = (m.prepare)(&params).map_err(|e| format!("params: {e}"))?;
            let mut out = PathDocument::default();
            for _ in 0..iters {
                let t0 = Instant::now();
                out = runner()?;
                times.push(t0.elapsed().as_secs_f64());
            }
            out
        }
        k => return Err(format!("unsupported module kind {k}")),
    };
    let mut bytes = Vec::new();
    io::write_doc(&mut bytes, &doc);
    std::fs::write(out_path, bytes).map_err(|e| e.to_string())?;
    let min = times.iter().cloned().fold(f64::INFINITY, f64::min);
    println!("{}", json!({"times_s": times, "min_s": min}));
    Ok(())
}
