//! axengine: the engine's command-line face, used by the parity harness.
//!
//!   axengine list                      ported module ids, one per line ("effect freehand")
//!   axengine schema                    JSON: every ported module's field declarations
//!   axengine run REQ OUT [ITERS]       run a binary request (see `io`), write the reply;
//!                                      prints {"times_s": [...], "min_s": x} on stdout
//!
//!   axengine image SPEC OUT           the image foundation alone (parity/image.py):
//!                                      SPEC is JSON, see `image_cmd`
//!   axengine poly SPEC OUT            GEOS operations alone (parity/poly.py): see `poly_cmd`
//!   axengine compose REQ OUT [ITERS [given] [fast]]  resolve a whole project (parity/compose.py): see `compose_cmd`
//!   axengine resolve DIR [--t T] --out FILE [--sources FILE] [--pens PENS_JSON] [--iters N]
//!                    [--fast] [--threads N] [--keep-retraces] [--edit LAYER:STEP:PARAM:V1,V2,..]
//!                                      load a project folder and resolve it: see `resolve_cmd`
//!   axengine stress DIR N [--fast] [--threads N]   resolve N times uncached; are the bytes always the same?
//!   axengine tolcmp REF GOT REPORT PICS  compare two resolved files as drawn linework (parity --fast)
//!   axengine svg FILE OUT              the snapshot SVG reader alone (parity/svgread.py)
//!   axengine process ID PARAMS_FILE [ITERS]  a time-axis source's step report (the door's
//!                                      `extra.process`; homeostat, second_reading); prints {"report": ..., "min_s": x}
//!
//!   axengine fmfield SPEC OUT          the fast marching experiment's solver alone (parity/rsfm.py):
//!                                      SPEC JSON {speed, w, h, seeds, queue, iters, levels?}; speed is
//!                                      raw little-endian f64; OUT gets the travel times the same way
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
        Some("poly") if args.len() >= 4 => poly_cmd(&args[2], &args[3]),
        Some("compose") if args.len() >= 4 => {
            let iters: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(1).max(1);
            let flags: Vec<&str> = args.iter().skip(5).map(String::as_str).collect();
            compose_cmd(&args[2], &args[3], iters, flags.contains(&"given"), flags.contains(&"fast"))
        }
        Some("resolve") if args.len() >= 3 => resolve_cmd(&args[2..]),
        Some("stress") if args.len() >= 4 => stress_cmd(&args[2..]),
        Some("tolcmp") if args.len() >= 6 => tolcmp_cmd(&args[2], &args[3], &args[4], &args[5]),
        Some("svg") if args.len() >= 4 => svg_cmd(&args[2], &args[3]),
        Some("fmfield") if args.len() >= 4 => fmfield_cmd(&args[2], &args[3]),
        Some("process") if args.len() >= 4 => {
            let iters: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(1).max(1);
            process_cmd(&args[2], &args[3], iters)
        }
        _ => Err("usage: axengine list | schema | run REQ OUT [ITERS] | image SPEC OUT | poly SPEC OUT | compose REQ OUT [ITERS] | resolve DIR [--t T] --out FILE | svg FILE OUT".to_string()),
    };
    if let Err(e) = res {
        eprintln!("axengine: {e}");
        // exit 2 = the module rejected its params (Python would raise ValidationError)
        std::process::exit(if e.starts_with("params:") { 2 } else { 1 });
    }
}

fn process_cmd(id: &str, params_path: &str, iters: usize) -> Result<(), String> {
    let text = std::fs::read_to_string(params_path).map_err(|e| e.to_string())?;
    let params: Value = serde_json::from_str(&text).map_err(|e| e.to_string())?;
    let mut best = f64::INFINITY;
    let mut report = Value::Null;
    for _ in 0..iters {
        let t = Instant::now();
        report = registry::process_report(id, &params).ok_or_else(|| format!("no process report for {id:?}"))??;
        best = best.min(t.elapsed().as_secs_f64());
    }
    println!("{}", json!({"report": report, "min_s": best}));
    Ok(())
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

/// GEOS operations on their own, for operation-level parity against shapely.
///
/// SPEC (JSON): {"cases": [[STEP, ...], ...]}. Each case is a little register
/// program: every STEP pushes one value, the case's result is the last one.
///   ["polygon", PTS] | ["polygon_holes", PTS, [PTS...]] | ["line", PTS]
///   | ["point", X, Y] | ["box", X0, Y0, X1, Y1]
///   | ["buffer", I, D, QUAD_SEGS, CAP 1..3, JOIN 1..3, MITRE] | ["buffer_method", I, D] (`g.buffer(d)`)
///   | ["union" | "difference" | "intersection" | "symmetric_difference", I, J] | ["unary_union", [I...]]
///   | ["simplify" | "simplify_dp", I, TOL] (preserve_topology True / False)
///   | ["prepare", I] (in place; pushes true) | ["covers" | "contains" | "intersects", I, J]
///   | ["is_valid" | "is_empty" | "area" | "length", I] | ["repr_point", I]
///   | ["project", I, J] | ["interpolate", I, T] | ["part", I, K] | ["ring", I, K] (0 = exterior)
///   | ["bounds", I] | ["build_mask", [[PTS, FILLED]...], DIAMETER, MARGIN] (`compose.build_mask`; None = false)
/// OUT: JSON list, per case {"wkb": hex} | {"bool": b} | {"f64": [bits...]} | {"err": msg}
fn poly_cmd(spec_path: &str, out_path: &str) -> Result<(), String> {
    use axibridge_engine::geom::poly::{self, Buffer, Cap, Geom, GeomLike, GeomOps, Join};
    enum V { G(Geom), B(bool), F(Vec<f64>) }
    let spec: Value = serde_json::from_str(&std::fs::read_to_string(spec_path).map_err(|e| e.to_string())?)
        .map_err(|e| e.to_string())?;
    let num = |v: &Value| v.as_f64().ok_or_else(|| format!("not a number: {v}"));
    let pts = |v: &Value| -> Result<Vec<(f64, f64)>, String> {
        v.as_array().ok_or("pts")?.iter().map(|p| Ok((num(&p[0])?, num(&p[1])?))).collect()
    };
    let run_case = |steps: &Vec<Value>| -> Result<V, String> {
        let mut regs: Vec<V> = Vec::new();
        for st in steps {
            let s = st.as_array().ok_or("step")?;
            let op = s[0].as_str().ok_or("op")?;
            let ix = |k: usize| -> Result<usize, String> { Ok(num(&s[k])? as usize) };
            macro_rules! g { ($i:expr) => { match &regs[$i] { V::G(g) => g, _ => return Err("not a geometry".into()) } } }
            let v = match op {
                "polygon" => V::G(Geom::polygon(&pts(&s[1])?)?),
                "polygon_holes" => {
                    let holes = s[2].as_array().ok_or("holes")?.iter().map(&pts).collect::<Result<Vec<_>, _>>()?;
                    V::G(Geom::polygon_with_holes(&pts(&s[1])?, &holes)?)
                }
                "line" => V::G(Geom::line_string(&pts(&s[1])?)?),
                "build_mask" => {
                    let mut paths = Vec::new();
                    for pf in s[1].as_array().ok_or("paths")? {
                        paths.push(axibridge_engine::Path::new(pts(&pf[0])?, pf[1].as_bool().unwrap_or(false)));
                    }
                    match axibridge_engine::compose::build_mask(&paths, num(&s[2])?, num(&s[3])?)? {
                        Some(m) => V::G(m),
                        None => V::B(false),
                    }
                }
                "point" => V::G(Geom::point(num(&s[1])?, num(&s[2])?)),
                "box" => V::G(Geom::rect(num(&s[1])?, num(&s[2])?, num(&s[3])?, num(&s[4])?)),
                "buffer" => {
                    let cap = match num(&s[4])? as i64 { 1 => Cap::Round, 2 => Cap::Flat, _ => Cap::Square };
                    let join = match num(&s[5])? as i64 { 1 => Join::Round, 2 => Join::Mitre, _ => Join::Bevel };
                    let b = Buffer { quad_segs: num(&s[3])? as i32, cap, join, mitre_limit: num(&s[6])?, single_sided: false };
                    V::G(g!(ix(1)?).buffer(num(&s[2])?, &b)?)
                }
                "buffer_method" => V::G(g!(ix(1)?).buffer(num(&s[2])?, &Buffer::METHOD)?),
                "union" => V::G(g!(ix(1)?).union(g!(ix(2)?))?),
                "difference" => V::G(g!(ix(1)?).difference(g!(ix(2)?))?),
                "intersection" => V::G(g!(ix(1)?).intersection(g!(ix(2)?))?),
                "symmetric_difference" => V::G(g!(ix(1)?).symmetric_difference(g!(ix(2)?))?),
                "simplify" => V::G(g!(ix(1)?).simplify(num(&s[2])?)?),
                "simplify_dp" => V::G(g!(ix(1)?).simplify_dp(num(&s[2])?)?),
                "unary_union" => {
                    let mut gs = Vec::new();
                    for i in s[1].as_array().ok_or("list")? {
                        gs.push(g!(num(i)? as usize));
                    }
                    V::G(poly::unary_union(gs)?)
                }
                "prepare" => {
                    let i = ix(1)?;
                    if let V::G(g) = &mut regs[i] { g.prepare(); }
                    V::B(true)
                }
                "covers" => V::B(g!(ix(1)?).covers(g!(ix(2)?))?),
                "contains" => V::B(g!(ix(1)?).contains(g!(ix(2)?))?),
                "intersects" => V::B(g!(ix(1)?).intersects(g!(ix(2)?))?),
                "is_valid" => V::B(g!(ix(1)?).is_valid()?),
                "is_empty" => V::B(g!(ix(1)?).is_empty()),
                "area" => V::F(vec![g!(ix(1)?).area()]),
                "length" => V::F(vec![g!(ix(1)?).length()]),
                "bounds" => { let b = g!(ix(1)?).bounds(); V::F(vec![b.0, b.1, b.2, b.3]) }
                "repr_point" => V::G(g!(ix(1)?).representative_point()?),
                "project" => V::F(vec![g!(ix(1)?).project(g!(ix(2)?))?]),
                "interpolate" => V::G(g!(ix(1)?).interpolate_normalized(num(&s[2])?)?),
                "part" => V::G(g!(ix(1)?).parts()[ix(2)?].to_owned_geom()),
                "ring" => {
                    let gg = g!(ix(1)?);
                    let k = ix(2)?;
                    V::G(if k == 0 { gg.exterior().to_owned_geom() } else { gg.interiors()[k - 1].to_owned_geom() })
                }
                other => return Err(format!("unknown op {other:?}")),
            };
            regs.push(v);
        }
        regs.pop().ok_or_else(|| "empty case".to_string())
    };
    let mut out = Vec::new();
    for case in spec["cases"].as_array().ok_or("cases")? {
        let r = match run_case(case.as_array().ok_or("case")?) {
            Ok(V::G(g)) => json!({"wkb": g.wkb().iter().map(|b| format!("{b:02x}")).collect::<String>()}),
            Ok(V::B(b)) => json!({"bool": b}),
            Ok(V::F(v)) => json!({"f64": v.iter().map(|x| x.to_bits().to_string()).collect::<Vec<_>>()}),
            Err(e) => json!({"err": e}),
        };
        out.push(r);
    }
    std::fs::write(out_path, Value::Array(out).to_string()).map_err(|e| e.to_string())?;
    println!("{}", json!({"geos": poly::geos_version()}));
    Ok(())
}

/// A whole-project resolve (`compose::resolve_project`), timed ITERS times;
/// a trailing `given` treats generator layers' geometry as supplied (only
/// effects and tweens can block: compositor-only parity).
///
/// REQ: b"AXCP0001" | str project JSON (`Project.model_dump(mode="json")`)
///      | str pen diameters JSON ({pen_id: mm}) | u32 n | n * (str layer id, paths)
///      | optional str assets dir.   (`io` encodings)
/// OUT: u32 n | n * (str layer id, paths), in Python's dict order.
/// stdout: {"unsupported": [ids]} (OUT not written) or {"times_s", "min_s"}.
fn compose_cmd(req_path: &str, out_path: &str, iters: usize, given: bool, fast: bool) -> Result<(), String> {
    use axibridge_engine::compose::{self, Resolve};
    use std::collections::HashMap;
    let buf = std::fs::read(req_path).map_err(|e| e.to_string())?;
    let mut r = io::Reader::new(&buf);
    if r.bytes(8)? != b"AXCP0001" {
        return Err("bad magic".into());
    }
    let pj: Value = serde_json::from_str(&r.str()?).map_err(|e| format!("project JSON: {e}"))?;
    let dj: Value = serde_json::from_str(&r.str()?).map_err(|e| format!("pens JSON: {e}"))?;
    let diameters: HashMap<String, f64> = dj.as_object().ok_or("pens: object")?.iter()
        .filter_map(|(k, v)| v.as_f64().map(|d| (k.clone(), d))).collect();
    let n = r.u32()? as usize;
    let mut source = HashMap::new();
    for _ in 0..n {
        let id = r.str()?;
        source.insert(id, io::read_paths(&mut r)?);
    }
    let assets = r.str().unwrap_or_default();
    if !assets.is_empty() {
        axibridge_engine::image::assets::store().load_dir(std::path::Path::new(&assets))?;
    }
    let project = compose::Project::from_json(&pj)?;
    let mut times = Vec::new();
    let mut last = None;
    for _ in 0..iters {
        let t0 = Instant::now();
        let opts = if fast { compose::ResolveOptions::fast() } else { compose::ResolveOptions::default() };
        let res = compose::resolve_project_with(&project, &source, &diameters, given, &opts)?;
        times.push(t0.elapsed().as_secs_f64());
        match res {
            Resolve::Unsupported(ids) => {
                println!("{}", json!({"unsupported": ids}));
                return Ok(());
            }
            Resolve::Done(layers) => last = Some(layers),
        }
    }
    let layers = last.unwrap();
    let mut out = Vec::new();
    out.extend_from_slice(&(layers.len() as u32).to_le_bytes());
    for (id, paths) in &layers {
        out.extend_from_slice(&(id.len() as u32).to_le_bytes());
        out.extend_from_slice(id.as_bytes());
        io::write_paths(&mut out, paths);
    }
    std::fs::write(out_path, out).map_err(|e| e.to_string())?;
    let min = times.iter().cloned().fold(f64::INFINITY, f64::min);
    println!("{}", json!({"times_s": times, "min_s": min}));
    Ok(())
}

fn write_layers(out: &mut Vec<u8>, layers: &[(String, Vec<axibridge_engine::Path>)]) {
    out.extend_from_slice(&(layers.len() as u32).to_le_bytes());
    for (id, paths) in layers {
        out.extend_from_slice(&(id.len() as u32).to_le_bytes());
        out.extend_from_slice(id.as_bytes());
        io::write_paths(out, paths);
    }
}

/// Load a project folder and resolve it (`Session.resolved(master_t)`), from
/// the folder alone.
///
///   DIR                 the project folder (read only)
///   --out FILE          resolved geometry: u32 n | n * (str layer id, paths), Python's dict order
///   --sources FILE      also write the loaded source geometry per layer (same encoding, layer order)
///   --t T               master t; only None (the default) is supported yet: a project with
///                       anything T would move (a follow_master tween, a frame_follow generator) is
///                       reported unsupported
///   --pens FILE         a machine pen library (`pens.json`) merged over the project's pens
///   --iters N           resolve N times (load once more per iteration), report the minimum
///
/// stdout: `unsupported: <ids>` (exit 3, OUT not written), or
/// {"load_s", "resolve_s", "total_s", "times_s"} where each time is min over iterations.
fn resolve_cmd(args: &[String]) -> Result<(), String> {
    use axibridge_engine::compose::{Resolve, ResolveOptions, Resolver};
    use axibridge_engine::context::Exactness;
    use axibridge_engine::project;
    let mut dir = None;
    let (mut out, mut sources, mut pens, mut t, mut edit) = (None, None, None, None, None);
    let mut iters = 1usize;
    let mut opts = ResolveOptions::default();
    let mut i = 0;
    while i < args.len() {
        let a = args[i].as_str();
        let mut val = || -> Result<String, String> {
            i += 1;
            args.get(i).cloned().ok_or_else(|| format!("{a} needs a value"))
        };
        match a {
            "--out" => out = Some(val()?),
            "--sources" => sources = Some(val()?),
            "--pens" => pens = Some(val()?),
            "--t" => t = Some(val()?.parse::<f64>().map_err(|e| format!("--t: {e}"))?),
            "--iters" => iters = val()?.parse::<usize>().map_err(|e| format!("--iters: {e}"))?.max(1),
            "--fast" => opts.exactness = Exactness::Fast,
            "--threads" => opts.threads = val()?.parse::<usize>().map_err(|e| format!("--threads: {e}"))?,
            "--keep-retraces" => opts.keep_retraces = true,
            "--edit" => edit = Some(val()?),
            _ if dir.is_none() && !a.starts_with("--") => dir = Some(a.to_string()),
            _ => return Err(format!("resolve: unexpected argument {a:?}")),
        }
        i += 1;
    }
    let dir = std::path::PathBuf::from(dir.ok_or("resolve: no project folder")?);
    let out = out.ok_or("resolve: --out FILE is required")?;
    let pens_json: Option<Value> = match &pens {
        Some(p) => Some(serde_json::from_str(&std::fs::read_to_string(p).map_err(|e| e.to_string())?)
            .map_err(|e| format!("pens: {e}"))?),
        None => None,
    };
    let (mut best_load, mut best_res, mut best_total) = (f64::INFINITY, f64::INFINITY, f64::INFINITY);
    let mut result = None;
    let mut loaded_keep = None;
    for _ in 0..iters {
        // a cold run each time: the asset store's caches are emptied by the reload,
        // and a fresh Resolver holds no cache
        let t0 = Instant::now();
        let mut lp = project::load(&dir)?;
        if let Some(pj) = &pens_json {
            lp.merge_pen_library(pj);
        }
        match &lp.assets_dir {
            Some(a) => axibridge_engine::image::assets::store().load_dir(a)?,
            None => axibridge_engine::image::assets::store().replace_all(Vec::new()),
        }
        let mut r = Resolver::new(opts.clone())?;
        let t1 = Instant::now();
        let res = lp.resolve_with(&mut r, t)?;
        let t2 = Instant::now();
        best_load = best_load.min((t1 - t0).as_secs_f64());
        best_res = best_res.min((t2 - t1).as_secs_f64());
        best_total = best_total.min((t2 - t0).as_secs_f64());
        if let Resolve::Unsupported(ids) = &res {
            println!("unsupported: {}", ids.join(", "));
            if let Some(s) = &sources {
                write_sources(s, &lp)?;
            }
            std::process::exit(3);
        }
        result = Some(res);
        loaded_keep = Some((lp, r));
    }
    let Some(Resolve::Done(layers)) = result else { unreachable!() };
    let mut buf = Vec::new();
    write_layers(&mut buf, &layers);
    std::fs::write(&out, buf).map_err(|e| e.to_string())?;
    let (mut lp, mut r) = loaded_keep.unwrap();
    if let Some(s) = &sources {
        write_sources(s, &lp)?;
    }
    let mut info = json!({"load_s": best_load, "resolve_s": best_res, "total_s": best_total,
                          "threads": opts.threads, "exactness": format!("{:?}", opts.exactness)});
    if let Some(spec) = edit {
        // after the resolve above (its caches warm), change ONE effect
        // parameter of ONE layer to each value in turn and time the next
        // resolve; each result is checked against an uncached resolve
        let parts: Vec<&str> = spec.splitn(4, ':').collect();
        if parts.len() != 4 {
            return Err("--edit LAYER:STEP:PARAM:V1,V2,...".into());
        }
        let step: usize = parts[1].parse().map_err(|e| format!("--edit step: {e}"))?;
        let li = lp.project.layers.iter().position(|l| l.id == parts[0]).ok_or("--edit: no such layer")?;
        let mut times = Vec::new();
        let mut identical = true;
        for v in parts[3].split(',') {
            let val: Value = serde_json::from_str(v).map_err(|e| format!("--edit value: {e}"))?;
            let st = lp.project.layers[li].effects.get_mut(step).ok_or("--edit: no such step")?;
            st.params.as_object_mut().ok_or("--edit: params not an object")?.insert(parts[2].to_string(), val);
            let t0 = Instant::now();
            let res = lp.resolve_with(&mut r, t)?;
            times.push(t0.elapsed().as_secs_f64());
            let mut fresh = Resolver::new(opts.clone())?;
            let want = lp.resolve_with(&mut fresh, t)?;
            identical &= match (res, want) {
                (Resolve::Done(a), Resolve::Done(b)) => same_layers(&a, &b),
                _ => false,
            };
        }
        let st = r.stats();
        info["edit_s"] = json!(times.iter().cloned().fold(f64::INFINITY, f64::min));
        info["edit_times_s"] = json!(times);
        info["edit_identical_to_uncached"] = json!(identical);
        info["cache"] = json!({"entries": st.entries, "bytes": st.bytes, "evicted": st.evicted,
            "shaped": [st.shaped.hits, st.shaped.misses], "masks": [st.masks.hits, st.masks.misses],
            "unions": [st.unions.hits, st.unions.misses], "clips": [st.clips.hits, st.clips.misses], "tweens": [st.tweens.hits, st.tweens.misses]});
    }
    println!("{info}");
    Ok(())
}

fn same_layers(a: &[(String, Vec<axibridge_engine::Path>)], b: &[(String, Vec<axibridge_engine::Path>)]) -> bool {
    let (mut x, mut y) = (Vec::new(), Vec::new());
    write_layers(&mut x, a);
    write_layers(&mut y, b);
    x == y
}

/// Resolve a project N times, uncached (a fresh Resolver each time), and
/// report how many distinct outputs (by bytes) came out: 1 = deterministic.
fn stress_cmd(args: &[String]) -> Result<(), String> {
    use axibridge_engine::compose::{Resolve, ResolveOptions, Resolver};
    use axibridge_engine::context::Exactness;
    let dir = std::path::PathBuf::from(&args[0]);
    let n: usize = args[1].parse().map_err(|e| format!("N: {e}"))?;
    let mut opts = ResolveOptions::default();
    let mut i = 2;
    while i < args.len() {
        match args[i].as_str() {
            "--fast" => opts.exactness = Exactness::Fast,
            "--threads" => {
                i += 1;
                opts.threads = args.get(i).and_then(|v| v.parse().ok()).ok_or("--threads N")?;
            }
            a => return Err(format!("stress: unexpected argument {a:?}")),
        }
        i += 1;
    }
    let lp = axibridge_engine::project::load(&dir)?;
    match &lp.assets_dir {
        Some(a) => axibridge_engine::image::assets::store().load_dir(a)?,
        None => axibridge_engine::image::assets::store().replace_all(Vec::new()),
    }
    let mut seen: Vec<Vec<u8>> = Vec::new();
    let mut counts: Vec<usize> = Vec::new();
    let t0 = Instant::now();
    for _ in 0..n {
        let mut r = Resolver::new(opts.clone())?;
        let Resolve::Done(layers) = lp.resolve_with(&mut r, None)? else { return Err("unsupported".into()) };
        let mut b = Vec::new();
        write_layers(&mut b, &layers);
        match seen.iter().position(|x| *x == b) {
            Some(k) => counts[k] += 1,
            None => {
                seen.push(b);
                counts.push(1);
            }
        }
    }
    println!("{}", json!({"runs": n, "distinct_outputs": seen.len(), "counts": counts,
                          "bytes": seen.first().map(|b| b.len()), "seconds": t0.elapsed().as_secs_f64()}));
    Ok(())
}

fn read_layers(path: &str) -> Result<Vec<(String, Vec<axibridge_engine::Path>)>, String> {
    let buf = std::fs::read(path).map_err(|e| format!("{path}: {e}"))?;
    let mut r = io::Reader::new(&buf);
    let n = r.u32()? as usize;
    let mut out = Vec::with_capacity(n);
    for _ in 0..n {
        let id = r.str()?;
        out.push((id, io::read_paths(&mut r)?));
    }
    Ok(out)
}

/// Compare two resolved files (the `--out` encoding) layer by layer as drawn
/// linework (`tolerance::compare`): REPORT gets one JSON row per layer;
/// every layer over 0.01 mm or with a structural difference also gets a
/// picture window (PICS/<n>-<layer>.json, rendered by parity/fast.py).
fn tolcmp_cmd(ref_path: &str, got_path: &str, report: &str, pics: &str) -> Result<(), String> {
    use axibridge_engine::tolerance;
    let a = read_layers(ref_path)?;
    let b = read_layers(got_path)?;
    let bm: std::collections::HashMap<&str, &Vec<axibridge_engine::Path>> = b.iter().map(|(k, v)| (k.as_str(), v)).collect();
    let mut rows = Vec::new();
    let order_same = a.iter().map(|x| &x.0).eq(b.iter().map(|x| &x.0));
    for (k, (id, pa)) in a.iter().enumerate() {
        let empty = Vec::new();
        let pb = bm.get(id.as_str()).copied().unwrap_or(&empty);
        let la: Vec<Vec<_>> = pa.iter().map(|p| p.points.clone()).collect();
        let lb: Vec<Vec<_>> = pb.iter().map(|p| p.points.clone()).collect();
        let fa: Vec<Vec<_>> = pa.iter().filter(|p| p.filled).map(|p| p.points.clone()).collect();
        let fb: Vec<Vec<_>> = pb.iter().filter(|p| p.filled).map(|p| p.points.clone()).collect();
        let c = tolerance::compare(&la, &lb, &fa, &fb);
        let mut row = c.json();
        row["layer"] = json!(id);
        row["present"] = json!(bm.contains_key(id.as_str()));
        if !c.identical && (c.max_d > 0.01 || c.structural() > 0) {
            let rad = (c.max_d * 6.0).clamp(0.3, 15.0);
            let mut w = tolerance::window(&la, &lb, c.worst, rad);
            let pts = |v: &Vec<Vec<axibridge_engine::Pt>>| -> Vec<Vec<[f64; 2]>> {
                v.iter().map(|p| p.iter().map(|q| [q.0, q.1]).collect()).collect()
            };
            w["ua"] = json!(pts(&c.ua));
            w["ub"] = json!(pts(&c.ub));
            w["title"] = json!(format!("layer {id}: max {:.4} mm, {} unmatched pieces{}", c.max_d, c.structural(),
                                       if c.area_lost() { ", filled area lost/gained" } else { "" }));
            let f = std::path::Path::new(pics).join(format!("{k:02}-{id}.json"));
            std::fs::create_dir_all(pics).map_err(|e| e.to_string())?;
            std::fs::write(&f, w.to_string()).map_err(|e| e.to_string())?;
            row["picture"] = json!(f.to_string_lossy());
        }
        rows.push(row);
    }
    let extra: Vec<&String> = b.iter().map(|x| &x.0).filter(|id| !a.iter().any(|y| &y.0 == *id)).collect();
    std::fs::write(report, serde_json::to_string_pretty(&json!({"layers": rows, "order_same": order_same,
                                                                 "extra_layers": extra})).unwrap())
        .map_err(|e| e.to_string())?;
    Ok(())
}

fn write_sources(path: &str, lp: &axibridge_engine::project::LoadedProject) -> Result<(), String> {
    let mut layers = Vec::new();
    for l in &lp.project.layers {
        if let Some(g) = lp.geometry.get(&l.id) {
            layers.push((l.id.clone(), g.clone()));
        }
    }
    let mut buf = Vec::new();
    write_layers(&mut buf, &layers);
    std::fs::write(path, buf).map_err(|e| e.to_string())
}

/// The SVG reader alone: OUT = u32 n | n * (str layer id as decimal, paths);
/// a refused file prints {"err": why}.
fn svg_cmd(file: &str, out: &str) -> Result<(), String> {
    let text = std::fs::read_to_string(file).map_err(|e| e.to_string())?;
    match axibridge_engine::svg::read_svg(&text) {
        Ok(layers) => {
            let l: Vec<(String, Vec<axibridge_engine::Path>)> =
                layers.into_iter().map(|(id, p)| (id.to_string(), p)).collect();
            let mut buf = Vec::new();
            write_layers(&mut buf, &l);
            std::fs::write(out, buf).map_err(|e| e.to_string())?;
            println!("{}", json!({"layers": l.len()}));
        }
        Err(e) => println!("{}", json!({"err": e})),
    }
    Ok(())
}

/// `fmfield SPEC OUT`: solve one speed field (raw f64, row-major) from flat-index
/// seeds; time the solve and, given `levels` (a count), the contour tracing.
fn fmfield_cmd(spec_path: &str, out_path: &str) -> Result<(), String> {
    use axibridge_engine::fm;
    let spec: Value = serde_json::from_str(&std::fs::read_to_string(spec_path).map_err(|e| e.to_string())?)
        .map_err(|e| e.to_string())?;
    let w = spec["w"].as_u64().ok_or("w")? as usize;
    let h = spec["h"].as_u64().ok_or("h")? as usize;
    let raw = std::fs::read(spec["speed"].as_str().ok_or("speed")?).map_err(|e| e.to_string())?;
    let speed: Vec<f64> = raw.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect();
    if speed.len() != w * h {
        return Err(format!("speed has {} samples, want {}", speed.len(), w * h));
    }
    let seeds: Vec<usize> = spec["seeds"].as_array().ok_or("seeds")?.iter().filter_map(Value::as_u64).map(|v| v as usize).collect();
    let queue = fm::Queue::parse(spec["queue"].as_str().unwrap_or("heap"))?;
    let iters = spec["iters"].as_u64().unwrap_or(3).max(1) as usize;
    let mut solve = Vec::new();
    let mut times = Vec::new();
    for _ in 0..iters {
        let t0 = Instant::now();
        times = fm::travel_time(&speed, w, h, &seeds, queue);
        solve.push(t0.elapsed().as_secs_f64());
    }
    let mut trace = Vec::new();
    let mut n_lines = 0usize;
    if let Some(count) = spec["levels"].as_i64() {
        for _ in 0..iters {
            let t0 = Instant::now();
            let lv = fm::levels_for(&times, count);
            let out = fm::iso_levels(&times, w, h, &lv);
            trace.push(t0.elapsed().as_secs_f64());
            n_lines = out.iter().map(Vec::len).sum();
        }
    }
    let bytes: Vec<u8> = times.iter().flat_map(|t| t.to_le_bytes()).collect();
    std::fs::write(out_path, bytes).map_err(|e| e.to_string())?;
    let minf = |v: &[f64]| v.iter().copied().fold(f64::INFINITY, f64::min);
    println!("{}", json!({"solve_s": minf(&solve), "trace_s": if trace.is_empty() { Value::Null } else { json!(minf(&trace)) }, "lines": n_lines}));
    Ok(())
}
