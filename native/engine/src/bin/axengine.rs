//! axengine: the engine's command-line face, used by the parity harness.
//!
//!   axengine list                      ported module ids, one per line ("effect freehand")
//!   axengine schema                    JSON: every ported module's field declarations
//!   axengine run REQ OUT [ITERS]       run a binary request (see `io`), write the reply;
//!                                      prints {"times_s": [...], "min_s": x} on stdout
//!
//!   axengine image SPEC OUT           the image foundation alone (parity/image.py):
//!                                      SPEC is JSON, see `image_cmd`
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
        Some("image") if args.len() >= 4 => image_cmd(&args[2], &args[3]),
        _ => Err("usage: axengine list | schema | run REQ OUT [ITERS] | image SPEC OUT".to_string()),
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
    if !req.assets_dir.is_empty() {
        axibridge_engine::image::assets::store().load_dir(std::path::Path::new(&req.assets_dir))?;
    }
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

/// The image foundation on its own, for unit-level parity against PIL.
///
/// SPEC (JSON):
///   {"input": {"file": PATH} | {"raw": PATH, "mode": "L", "w": W, "h": H},
///    "ops": [["convert", "L"], ["transpose", 2], ["resize", W, H],
///            ["gaussian_blur", R], ["box_blur", R, N], ["band", I]]}
///     -> OUT: the image bytes; stdout {"mode", "w", "h"}
///   {"assets_dir": DIR, "call": ["grayscale", NAME, BLUR, ROT, [W, H] | null]
///                             | ["alpha", NAME, ROT, SIZE]
///                             | ["channel", NAME, CH, BG, BLUR, ROT, SIZE]
///                             | ["resolve_frame", NAME, FRAME]}
///     -> OUT: the plane as little-endian f64; stdout {"w", "h"} or {"none": true}
///   {"round": [X, ...], "ndigits": N} -> stdout [round(X, N), ...] as f64 bits
fn image_cmd(spec_path: &str, out_path: &str) -> Result<(), String> {
    use axibridge_engine::image::{assets, decode, pil, Image, Mode};
    let spec: Value = serde_json::from_str(&std::fs::read_to_string(spec_path).map_err(|e| e.to_string())?)
        .map_err(|e| e.to_string())?;
    let num = |v: &Value| v.as_f64().ok_or_else(|| format!("not a number: {v}"));
    let size = |v: &Value| -> Result<Option<(usize, usize)>, String> {
        Ok(match v.as_array() {
            Some(a) => Some((num(&a[0])? as usize, num(&a[1])? as usize)),
            None => None,
        })
    };
    if let Some(xs) = spec.get("round") {
        let nd = spec["ndigits"].as_u64().unwrap_or(0) as usize;
        let out: Vec<String> = xs.as_array().ok_or("round: list")?.iter()
            .map(|x| Ok(axibridge_engine::pyfloat::round_ndigits(num(x)?, nd).to_bits().to_string()))
            .collect::<Result<_, String>>()?;
        println!("[{}]", out.join(","));
        return Ok(());
    }
    if let Some(call) = spec.get("call") {
        let st = assets::store();
        st.load_dir(std::path::Path::new(spec["assets_dir"].as_str().ok_or("assets_dir")?))?;
        let c = call.as_array().ok_or("call: list")?;
        let name = c[1].as_str().ok_or("name")?;
        let plane = match c[0].as_str() {
            Some("grayscale") => st.grayscale(name, num(&c[2])?, num(&c[3])? as i64, size(&c[4])?)?,
            Some("alpha") => st.alpha(name, num(&c[2])? as i64, size(&c[3])?)?,
            Some("channel") => st.channel(name, c[2].as_str().ok_or("channel")?, num(&c[3])?, num(&c[4])?,
                                          num(&c[5])? as i64, size(&c[6])?)?,
            Some("resolve_frame") => {
                println!("{}", json!({"name": st.resolve_frame(name, num(&c[2])?)}));
                return Ok(());
            }
            other => return Err(format!("unknown call {other:?}")),
        };
        match plane {
            None => println!("{}", json!({"none": true})),
            Some(p) => {
                let mut b = Vec::with_capacity(p.v.len() * 8);
                for v in &p.v {
                    b.extend_from_slice(&v.to_le_bytes());
                }
                std::fs::write(out_path, b).map_err(|e| e.to_string())?;
                println!("{}", json!({"w": p.w, "h": p.h}));
            }
        }
        return Ok(());
    }
    let inp = &spec["input"];
    let mut img = if let Some(f) = inp.get("file").and_then(Value::as_str) {
        decode::open(&std::fs::read(f).map_err(|e| e.to_string())?)?
    } else {
        let mode = Mode::from_name(inp["mode"].as_str().ok_or("mode")?).ok_or("bad mode")?;
        let data = std::fs::read(inp["raw"].as_str().ok_or("raw")?).map_err(|e| e.to_string())?;
        Image::new(mode, num(&inp["w"])? as usize, num(&inp["h"])? as usize, data)
    };
    for op in spec["ops"].as_array().ok_or("ops: list")? {
        let o = op.as_array().ok_or("op: list")?;
        img = match o[0].as_str() {
            Some("convert") => match o[1].as_str() {
                Some("L") => pil::convert_l(&img),
                Some("RGB") => pil::convert_rgb(&img),
                m => return Err(format!("convert {m:?}")),
            },
            Some("transpose") => pil::transpose(&img, pil::Transpose::from_index(num(&o[1])? as i64).ok_or("t")?),
            Some("resize") => pil::resize_lanczos(&img, (num(&o[1])? as usize, num(&o[2])? as usize))?,
            Some("gaussian_blur") => pil::gaussian_blur(&img, num(&o[1])?),
            Some("gaussian_blur_xy") => pil::gaussian_blur_xy(&img, num(&o[1])?, num(&o[2])?, num(&o[3])? as i32),
            Some("box_blur") => pil::box_blur(&img, num(&o[1])?, num(&o[2])? as u32),
            Some("band") => img.band(num(&o[1])? as usize),
            other => return Err(format!("unknown op {other:?}")),
        };
    }
    std::fs::write(out_path, &img.data).map_err(|e| e.to_string())?;
    println!("{}", json!({"mode": img.mode.name(), "w": img.w, "h": img.h}));
    Ok(())
}
