//! poly-speed: how to make the engine's polygon work fast (measurement spike).
//!
//!     poly-speed WORK_DIR OUT_DIR [filter]
//!
//! WORK_DIR holds the captured workloads (py/workloads.py). For each one:
//! the baseline (the engine's own code, single thread) with every GEOS call
//! counted and timed per stage; then every alternative, timed (min of REPS),
//! and compared with the baseline as drawn linework (src/cmp.rs). Writes
//! OUT_DIR/results.json and OUT_DIR/pics/*.json (the worst differences, for
//! py/render.py).

mod alt;
mod altfill;
mod cmp;
mod geosx;

use altfill::Be;
use axibridge_engine::compose::{self, Resolve};
use axibridge_engine::geom::poly::{self, prof, GeomLike};
use axibridge_engine::geom::{Path, Pt};
use axibridge_engine::{io, registry, EffectContext};
use rayon::prelude::*;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::sync::atomic::Ordering;
use std::time::Instant;

const REPS: usize = 5;

fn pool(n: usize) -> rayon::ThreadPool {
    rayon::ThreadPoolBuilder::new().num_threads(n).build().unwrap()
}

/// min wall time in ms over `reps` runs, and the last result
fn tmin<T>(reps: usize, mut f: impl FnMut() -> T) -> (f64, T) {
    let mut best = f64::INFINITY;
    let mut last = None;
    let start = Instant::now();
    for _ in 0..reps {
        let t0 = Instant::now();
        let r = f();
        best = best.min(t0.elapsed().as_secs_f64() * 1000.0);
        last = Some(r);
        // a slow loser (> 20 s spent) is not repeated further
        if start.elapsed().as_secs_f64() > 20.0 {
            break;
        }
    }
    (best, last.unwrap())
}

fn reps_for(base_ms: f64) -> usize {
    if base_ms > 3000.0 { 3 } else { REPS }
}

fn lines(p: &[Path]) -> Vec<Vec<Pt>> {
    p.iter().map(|x| x.points.clone()).collect()
}
fn same_paths(a: &[Path], b: &[Path]) -> bool {
    a.len() == b.len() && a.iter().zip(b).all(|(x, y)| x.filled == y.filled && x.points.len() == y.points.len()
        && x.points.iter().zip(&y.points).all(|(u, v)| u.0.to_bits() == v.0.to_bits() && u.1.to_bits() == v.1.to_bits()))
}

struct Out {
    rows: Vec<Value>,
    pics: Vec<(String, Value)>,
    dir: std::path::PathBuf,
    threads: Vec<usize>,
}

impl Out {
    #[allow(clippy::too_many_arguments)]
    fn row(&mut self, handle: &str, approach: &str, workload: &str, threads: usize, ms: f64, base_ms: f64,
           c: &cmp::Cmp, a: &[Vec<Pt>], b: &[Vec<Pt>]) {
        let r = json!({"handle": handle, "approach": approach, "workload": workload, "threads": threads,
                       "ms": ms, "base_ms": base_ms, "speedup": base_ms / ms, "cmp": c.json()});
        println!("  {handle:4} {approach:44} t={threads:2} {ms:9.2} ms  x{:6.2}  {} d={:.2e} struct={} len {:.1}/{:.1}{}",
                 base_ms / ms, c.verdict(), c.max_d, c.structural(), c.len_a, c.len_b,
                 c.area.map(|(x, y, z)| format!(" area {x:.2}/{y:.2} xor {z:.4}")).unwrap_or_default());
        if c.verdict() == "exceeds" && threads == 1 {
            let key = format!("{handle}-{}", workload.replace([' ', '/', '|'], "_"));
            let rad = (c.max_d * 6.0).clamp(0.3, 15.0);
            let mut w = cmp::window(a, b, c.worst, rad);
            let pts = |v: &Vec<Vec<Pt>>| -> Vec<Vec<[f64; 2]>> { v.iter().map(|p| p.iter().map(|q| [q.0, q.1]).collect()).collect() };
            w["ua"] = json!(pts(&c.ua));
            w["ub"] = json!(pts(&c.ub));
            w["title"] = json!(format!("{handle} {approach} / {workload}: max {:.3} mm, {} unmatched pieces",
                                       c.max_d, c.structural()));
            self.pics.push((key, w));
        }
        self.rows.push(r);
    }
}

// ------------------------------------------------------------------ loading

struct Eff {
    module: String,
    params: Value,
    ctx: EffectContext,
    paths: Vec<Path>,
}
fn load_eff(f: &std::path::Path) -> Eff {
    let buf = std::fs::read(f).unwrap();
    let req = io::read_request(&buf).unwrap();
    let params: Value = serde_json::from_str(&req.params).unwrap();
    let cv: Value = if req.ctx.is_empty() { Value::Null } else { serde_json::from_str(&req.ctx).unwrap() };
    Eff { module: req.module, params, ctx: EffectContext::from_json(&cv).unwrap(),
          paths: req.doc.layers.into_iter().next().map(|l| l.paths).unwrap_or_default() }
}

struct Cmp_ {
    project: compose::Project,
    source: HashMap<String, Vec<Path>>,
    dia: HashMap<String, f64>,
}
fn load_cmp(f: &std::path::Path) -> Result<Cmp_, String> {
    let buf = std::fs::read(f).unwrap();
    let mut r = io::Reader::new(&buf);
    if r.bytes(8)? != b"AXCP0001" {
        return Err("bad magic".into());
    }
    let pj: Value = serde_json::from_str(&r.str()?).map_err(|e| e.to_string())?;
    let dj: Value = serde_json::from_str(&r.str()?).map_err(|e| e.to_string())?;
    let dia = dj.as_object().unwrap().iter().filter_map(|(k, v)| v.as_f64().map(|d| (k.clone(), d))).collect();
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
    Ok(Cmp_ { project: compose::Project::from_json(&pj)?, source, dia })
}

fn profile_table(label: &str) -> Vec<Value> {
    let t = prof::take();
    let total: f64 = t.iter().map(|x| x.3).sum();
    println!("  GEOS time in {label}: {:.1} ms", total * 1000.0);
    for (st, op, n, s) in t.iter().take(10) {
        println!("    {st:18} {op:22} {n:8} calls {:9.2} ms", s * 1000.0);
    }
    t.into_iter().map(|(st, op, n, s)| json!({"stage": st, "op": op, "calls": n, "ms": s * 1000.0})).collect()
}

// ------------------------------------------------------------------ synthetic

struct Lcg(u64);
impl Lcg {
    fn f(&mut self) -> f64 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        (self.0 >> 11) as f64 / (1u64 << 53) as f64
    }
    fn u(&mut self, a: f64, b: f64) -> f64 {
        a + (b - a) * self.f()
    }
}
fn ellipse(cx: f64, cy: f64, a: f64, b: f64, n: usize, rot: f64) -> Vec<Pt> {
    let mut v: Vec<Pt> = (0..n).map(|i| {
        let t = 2.0 * std::f64::consts::PI * i as f64 / n as f64;
        let (x, y) = (a * t.cos(), b * t.sin());
        (cx + x * rot.cos() - y * rot.sin(), cy + x * rot.sin() + y * rot.cos())
    }).collect();
    v.push(v[0]);
    v
}
/// 2,000 filled shapes (ellipses, some nested, many overlapping) + a few strokes
fn syn_fills() -> Vec<Path> {
    let mut r = Lcg(7);
    let mut out = Vec::new();
    for _ in 0..2000 {
        let (cx, cy) = (r.u(10.0, 290.0), r.u(10.0, 208.0));
        let (a, b) = (r.u(0.5, 8.0), r.u(0.5, 8.0));
        out.push(Path::new(ellipse(cx, cy, a, b, 48, r.u(0.0, 3.0)), true));
    }
    out
}
/// ~200k vertices of open curves (0.5 mm steps) and a mask from 20 filled occluders
fn syn_clip() -> (Vec<Path>, Vec<Path>) {
    let mut r = Lcg(11);
    let mut recv = Vec::new();
    let mut total = 0;
    while total < 200_000 {
        let (cx, cy) = (r.u(30.0, 270.0), r.u(30.0, 190.0));
        let n = 60 + (r.f() * 340.0) as usize;
        let (fa, fb, ph) = (1.0 + (r.f() * 3.0).floor(), 1.0 + (r.f() * 3.0).floor(), r.u(0.0, 3.0));
        let pts: Vec<Pt> = (0..n).map(|i| {
            let t = i as f64 / (n - 1) as f64;
            (cx + 20.0 * (2.0 * std::f64::consts::PI * fa * t + ph).sin(), cy + 15.0 * (2.0 * std::f64::consts::PI * fb * t).sin())
        }).collect();
        total += n;
        recv.push(Path::open(pts));
    }
    let occ = (0..20).map(|_| {
        let (cx, cy) = (r.u(30.0, 270.0), r.u(30.0, 190.0));
        Path::new(ellipse(cx, cy, r.u(8.0, 30.0), r.u(8.0, 30.0), 256, r.u(0.0, 3.0)), true)
    }).collect();
    (recv, occ)
}

// ------------------------------------------------------------------ families

fn mask_rings(mask: &poly::Geom) -> Vec<Vec<Pt>> {
    geosx::rings_of(mask)
}

/// line clipping against a mask, every approach
fn bench_clip(o: &mut Out, wl: &str, recs: &[(Vec<Path>, poly::Geom)]) {
    println!("[clip] {wl}: {} calls, {} paths, {} vertices", recs.len(), recs.iter().map(|r| r.0.len()).sum::<usize>(),
             recs.iter().map(|r| r.0.iter().map(|p| p.points.len()).sum::<usize>()).sum::<usize>());
    let (base_ms, base) = tmin(REPS, || recs.iter().flat_map(|(p, m)| compose::clip_paths(p, &mut m.clone()).unwrap())
        .collect::<Vec<_>>());
    let bl = lines(&base);
    let cmpo = |o: &mut Out, h: &str, a: &str, t: usize, ms: f64, got: &[Path]| {
        let gl = lines(got);
        let mut c = cmp::compare(&bl, &gl, false);
        if !c.identical && same_paths(&base, got) {
            c.identical = true;
        }
        o.row(h, a, wl, t, ms, base_ms, &c, &bl, &gl);
    };
    let c0 = cmp::compare(&bl, &bl, false);
    o.row("L0", "GEOS baseline (engine clip_paths)", wl, 1, base_ms, base_ms, &c0, &bl, &bl);
    for &n in &o.threads.clone() {
        let pl = pool(n);
        let (ms, got) = tmin(REPS, || pl.install(|| recs.iter().flat_map(|(p, m)| geosx::clip_par(p, m)).collect::<Vec<_>>()));
        cmpo(o, "L1", "GEOS parallel (per path, context per thread)", n, ms, &got);
    }
    let all = *o.threads.last().unwrap();
    for n in [1, all] {
        let pl = pool(n);
        let (ms, got) = tmin(REPS, || pl.install(|| recs.iter().flat_map(|(p, m)| geosx::clip_subset(p, m)).collect::<Vec<_>>()));
        cmpo(o, "L2", "GEOS subtract only nearby mask parts", n, ms, &got);
    }
    let (ms, got) = tmin(REPS, || recs.iter().flat_map(|(p, m)| geosx::clip_batch(p, &mut m.clone())).collect::<Vec<_>>());
    cmpo(o, "L3", "GEOS one MultiLineString difference", 1, ms, &got);
    // pure Rust: the same bbox prefilter, then the library's line clip
    type Clipper = fn(&[alt::C], &alt::Reg) -> Vec<alt::C>;
    let libs: [(&str, &str, Clipper); 2] = [("L4", "i_overlay clip_by (string clip)", alt::io_clip_out),
                                            ("L5", "Clipper2 (clipper2-rust) open-path difference", alt::cl::clip_out)];
    for (h, name, f) in libs {
        for n in [1, all] {
            let pl = pool(n);
            let (ms, got) = tmin(REPS, || pl.install(|| {
                let mut out = Vec::new();
                for (paths, m) in recs {
                    let reg: alt::Reg = mask_rings(m).iter().map(|r| alt::to_c(r)).collect();
                    let mb = m.bounds();
                    let mut hit: Vec<alt::C> = Vec::new();
                    let mut dots = None;
                    for p in paths {
                        let b = bb(&p.points);
                        if b.2 < mb.0 || b.0 > mb.2 || b.3 < mb.1 || b.1 > mb.3 { out.push(p.clone()); }
                        else if p.points.len() == 1 {
                            // a dot is a point-in-polygon test, whatever the library
                            let (em, sc) = dots.get_or_insert_with(|| { let em = alt::EdgeMask::new(&mask_rings(m), 0.5); let sc = em.scratch(); (em, sc) });
                            if !em.covers(p.points[0], sc) { out.push(p.clone()); }
                        } else { hit.push(alt::open_c(&p.points)); }
                    }
                    let chunk = (hit.len() / rayon::current_num_threads()).max(1);
                    let res: Vec<Vec<alt::C>> = if n == 1 { vec![f(&hit, &reg)] } else { hit.par_chunks(chunk).map(|c| f(c, &reg)).collect() };
                    for c in res.into_iter().flatten() {
                        if c.len() >= 2 {
                            out.push(Path::open(c.iter().map(|q| (q[0], q[1])).collect()));
                        }
                    }
                }
                out
            }));
            cmpo(o, h, name, n, ms, &got);
        }
    }
    for n in [1, all] {
        let pl = pool(n);
        let (ms, got) = tmin(REPS, || pl.install(|| {
            let mut out = Vec::new();
            for (paths, m) in recs {
                let mp = alt::geox::mask_mp(&geosx::polys_of(m));
                let ls: Vec<Vec<Pt>> = paths.iter().filter(|p| p.points.len() >= 2).map(|p| p.points.clone()).collect();
                let dots: Vec<&Path> = paths.iter().filter(|p| p.points.len() == 1).collect();
                if !dots.is_empty() {
                    let em = alt::EdgeMask::new(&mask_rings(m), 0.5);
                    let mut sc = em.scratch();
                    out.extend(dots.into_iter().filter(|p| !em.covers(p.points[0], &mut sc)).cloned());
                }
                let chunk = (ls.len() / rayon::current_num_threads()).max(1);
                let res: Vec<Vec<Vec<Pt>>> = ls.par_chunks(chunk).map(|c| alt::geox::clip_out(c, &mp)).collect();
                out.extend(res.into_iter().flatten().filter(|c| c.len() >= 2).map(Path::open));
            }
            out
        }));
        cmpo(o, "L6", "geo BooleanOps::clip (i_overlay 4.5 inside)", n, ms, &got);
    }
    for n in [1, all] {
        let pl = pool(n);
        let (ms, got) = tmin(REPS, || pl.install(|| {
            let mut out = Vec::new();
            for (paths, m) in recs {
                let em = alt::EdgeMask::new(&mask_rings(m), 0.5);
                let chunk = (paths.len() / (rayon::current_num_threads() * 4)).max(1);
                let res: Vec<Vec<Path>> = paths.par_chunks(chunk).map_init(|| em.scratch(), |s, c| {
                    let mut v = Vec::new();
                    for p in c {
                        if p.points.len() == 1 {
                            if !em.covers(p.points[0], s) {
                                v.push(p.clone());
                            }
                            continue;
                        }
                        match em.clip(&p.points, s) {
                            None => v.push(p.clone()),
                            Some(pieces) => for pc in pieces {
                                let d = compose::dedupe(&pc);
                                if d.len() >= 2 {
                                    let f = p.filled && axibridge_engine::geom::is_closed(&d);
                                    v.push(Path::new(d, f));
                                }
                            },
                        }
                    }
                    v
                }).collect();
                out.extend(res.into_iter().flatten());
            }
            out
        }));
        cmpo(o, "L7", "purpose-built: edge grid + crossings + ray cast", n, ms, &got);
    }
}

fn bb(pts: &[Pt]) -> (f64, f64, f64, f64) {
    pts.iter().fold((f64::MAX, f64::MAX, f64::MIN, f64::MIN), |b, p| (b.0.min(p.0), b.1.min(p.1), b.2.max(p.0), b.3.max(p.1)))
}

/// occluder / region masks, every approach
fn bench_mask(o: &mut Out, wl: &str, recs: &[(Vec<Path>, f64, f64)]) {
    println!("[mask] {wl}: {} masks, {} paths", recs.len(), recs.iter().map(|r| r.0.len()).sum::<usize>());
    let rings_all = |ms: &[Option<poly::Geom>]| -> Vec<Vec<Pt>> { ms.iter().flatten().flat_map(geosx::rings_of).collect() };
    let (base_ms, base) = tmin(reps_for(0.0), || recs.iter().map(|(p, d, m)| compose::build_mask(p, *d, *m).unwrap()).collect::<Vec<_>>());
    let bl = rings_all(&base);
    o.row("M0", "GEOS baseline (engine build_mask)", wl, 1, base_ms, base_ms, &cmp::compare(&bl, &bl, true), &bl, &bl);
    let all = *o.threads.last().unwrap();
    let variants: [(&str, &str, geosx::MaskOpts); 3] = [
        ("M1", "GEOS parallel per-path + depth loop", geosx::MaskOpts { prefilter: false, runs: false, tree: false }),
        ("M2", "GEOS + bbox reject before covers", geosx::MaskOpts { prefilter: true, runs: false, tree: false }),
        ("M3", "GEOS + reject + run-batched unions + tree union", geosx::MaskOpts { prefilter: true, runs: true, tree: true }),
    ];
    for (h, name, opts) in &variants {
        let ts: Vec<usize> = if *h == "M1" { o.threads.clone() } else { vec![1, all] };
        for n in ts {
            let pl = pool(n);
            let (ms, got) = tmin(REPS, || pl.install(|| recs.iter().map(|(p, d, m)| geosx::build_mask(p, *d, *m, opts)).collect::<Vec<_>>()));
            let gl = rings_all(&got);
            o.row(h, name, wl, n, ms, base_ms, &cmp::compare(&bl, &gl, true), &bl, &gl);
        }
    }
    for (h, name, be) in [("M4", "i_overlay (depth-rule fill, stroke, union)", Be::IOverlay),
                          ("M5", "Clipper2 (depth-rule fill, InflatePaths, union)", Be::Clipper)] {
        for n in [1, all] {
            let pl = pool(n);
            let (ms, got) = tmin(REPS, || pl.install(|| recs.iter().map(|(paths, d, m)| {
                let half = d.max(0.01) / 2.0;
                let fills: alt::Reg = paths.iter().filter(|p| p.filled && p.is_closed()).map(|p| alt::to_c(&p.points)).collect();
                let strokes: Vec<Vec<Pt>> = paths.iter().filter(|p| !(p.filled && p.is_closed()) && !p.points.is_empty())
                    .map(|p| p.points.clone()).collect();
                let mut reg = if fills.is_empty() { alt::Reg::new() } else { altfill::fill_mask(be, &fills) };
                if !strokes.is_empty() {
                    let s = altfill::stroke_par(be, &strokes, half, 16);
                    reg = if reg.is_empty() { s } else { altfill::union(be, &reg, &s) };
                }
                if *m != 0.0 && !reg.is_empty() {
                    reg = altfill::offset(be, &reg, *m, poly::Join::Round, 16).into_iter().flatten().collect();
                }
                alt::reg_rings(&reg)
            }).collect::<Vec<_>>()));
            let gl: Vec<Vec<Pt>> = got.into_iter().flatten().collect();
            o.row(h, name, wl, n, ms, base_ms, &cmp::compare(&bl, &gl, true), &bl, &gl);
        }
    }
}

/// the compositor's channel merges (unary_union of accumulated masks)
fn bench_merge(o: &mut Out, wl: &str, recs: &[Vec<poly::Geom>]) {
    println!("[merge] {wl}: {} merges", recs.len());
    let rings_all = |v: &[Vec<Vec<Pt>>]| -> Vec<Vec<Pt>> { v.iter().flatten().cloned().collect() };
    let (base_ms, base) = tmin(3, || recs.iter().map(|m| geosx::rings_of(&poly::unary_union(m.iter()).unwrap())).collect::<Vec<_>>());
    let bl = rings_all(&base);
    o.row("U0", "GEOS baseline unary_union", wl, 1, base_ms, base_ms, &cmp::compare(&bl, &bl, true), &bl, &bl);
    let regs: Vec<Vec<alt::Reg>> = recs.iter().map(|m| m.iter().map(|g| geosx::rings_of(g).iter().map(|r| alt::to_c(r)).collect()).collect()).collect();
    for (h, name, be) in [("U1", "i_overlay union", Be::IOverlay), ("U2", "Clipper2 union", Be::Clipper)] {
        let (ms, got) = tmin(3, || regs.iter().map(|m| {
            let mut acc = m[0].clone();
            for x in &m[1..] { acc = altfill::union(be, &acc, x); }
            alt::reg_rings(&acc)
        }).collect::<Vec<_>>());
        let gl = rings_all(&got);
        o.row(h, name, wl, 1, ms, base_ms, &cmp::compare(&bl, &gl, true), &bl, &gl);
    }
    let (ms, got) = tmin(3, || recs.iter().map(|m| if m.len() == 1 { geosx::rings_of(&m[0]) }
                                              else { geosx::rings_of(&poly::unary_union(m.iter()).unwrap()) }).collect::<Vec<_>>());
    let gl = rings_all(&got);
    println!("  ({} of {} merges have a single input)", recs.iter().filter(|m| m.len() == 1).count(), recs.len());
    o.row("U3", "GEOS, skip unary_union of a single mask", wl, 1, ms, base_ms, &cmp::compare(&bl, &gl, true), &bl, &gl);
    // the merge is only ever consumed by clip_paths: (line - A) - B == line - (A u B)
    let total_vertices: usize = recs.iter().flatten().map(|g| geosx::rings_of(g).iter().map(|r| r.len()).sum::<usize>()).sum();
    println!("  (merge inputs: {total_vertices} mask vertices in total)");
}

fn bench_effect(o: &mut Out, wl: &str, e: &Eff) {
    let nv: usize = e.paths.iter().map(|p| p.points.len()).sum();
    println!("[{}] {wl}: {} paths, {nv} vertices, params {}", e.module, e.paths.len(), e.params);
    // profile
    prof::ON.store(true, Ordering::Relaxed);
    let t0 = Instant::now();
    let _ = registry::run_effect(&e.module, &e.params, &e.paths, &e.ctx).unwrap();
    let pms = t0.elapsed().as_secs_f64() * 1000.0;
    prof::ON.store(false, Ordering::Relaxed);
    let pt = profile_table(&format!("{wl} (profiled run {pms:.1} ms)"));
    let probe = tmin(1, || registry::run_effect(&e.module, &e.params, &e.paths, &e.ctx).unwrap()).0;
    let (base_ms, base) = tmin(reps_for(probe), || registry::run_effect(&e.module, &e.params, &e.paths, &e.ctx).unwrap());
    o.rows.push(json!({"profile": wl, "module": e.module, "vertices": nv, "base_ms": base_ms, "ops": pt}));
    let reps = reps_for(base_ms);
    let all = *o.threads.last().unwrap();
    let filled = e.module != "offset_fill" && !(e.module == "fat_tube" && !e.params.get("solid").and_then(|v| v.as_bool()).unwrap_or(false));
    let bl = lines(&base);
    o.row("E0", &format!("{} GEOS baseline (engine port)", e.module), wl, 1, base_ms, base_ms, &cmp::compare(&bl, &bl, false), &bl, &bl);
    let rowp = |o: &mut Out, h: &str, a: &str, n: usize, ms: f64, got: Vec<Vec<Pt>>| {
        let c = cmp::compare(&bl, &got, filled);
        o.row(h, a, wl, n, ms, base_ms, &c, &bl, &got);
    };
    let page = e.ctx.page.unwrap_or((0.0, 0.0, compose::BED_WIDTH, compose::BED_HEIGHT));
    let f = |k: &str, d: f64| e.params.get(k).and_then(|v| v.as_f64()).unwrap_or(d);
    match e.module.as_str() {
        "invert" => {
            let (mg, sw) = (f("margin", 0.0), f("stroke_width", 0.5));
            let vs: [(&str, &str, geosx::InvOpts); 4] = [
                ("I1", "GEOS parallel per-path + depth loop", geosx::InvOpts { prefilter: false, tree: false, multibuf: false }),
                ("I2", "GEOS + bbox reject before contains", geosx::InvOpts { prefilter: true, tree: false, multibuf: false }),
                ("I3", "GEOS + reject + parallel tree union", geosx::InvOpts { prefilter: true, tree: true, multibuf: false }),
                ("I4", "GEOS + reject + one MultiLineString buffer", geosx::InvOpts { prefilter: true, tree: false, multibuf: true }),
            ];
            for (h, name, op) in &vs {
                let ts = if *h == "I1" { o.threads.clone() } else { vec![1, all] };
                for n in ts {
                    let pl = pool(n);
                    let (ms, got) = tmin(reps, || pl.install(|| geosx::invert(&e.paths, mg, sw, page, op)));
                    rowp(o, h, name, n, ms, got);
                }
            }
            for (h, name, be) in [("I5", "i_overlay", Be::IOverlay), ("I6", "Clipper2", Be::Clipper)] {
                for n in [1, all] {
                    let pl = pool(n);
                    let (ms, got) = tmin(reps, || pl.install(|| altfill::invert(be, &e.paths, mg, sw, page)));
                    rowp(o, h, name, n, ms, got);
                }
            }
        }
        "fat_tube" => {
            let (w, solid, sm) = (f("width", 5.0), e.params.get("solid").and_then(|v| v.as_bool()).unwrap_or(false), f("smooth", 8.0) as i32);
            for n in o.threads.clone() {
                let pl = pool(n);
                let (ms, got) = tmin(reps, || pl.install(|| geosx::fat_tube(&e.paths, w, solid, sm, false)));
                rowp(o, "T1", "GEOS parallel per path", n, ms, got);
            }
            if solid {
                for n in [1, all] {
                    let pl = pool(n);
                    let (ms, got) = tmin(reps, || pl.install(|| geosx::fat_tube(&e.paths, w, solid, sm, true)));
                    rowp(o, "T2", "GEOS parallel + tree union", n, ms, got);
                }
            }
            for (h, name, be) in [("T3", "i_overlay stroke", Be::IOverlay), ("T4", "Clipper2 InflatePaths", Be::Clipper)] {
                for n in [1, all] {
                    let pl = pool(n);
                    let (ms, got) = tmin(reps, || pl.install(|| altfill::fat_tube(be, &e.paths, w, solid, sm)));
                    rowp(o, h, name, n, ms, got);
                }
            }
        }
        "offset_fill" => {
            let p = geosx::of_params(&e.params);
            for n in o.threads.clone() {
                let pl = pool(n);
                let (ms, got) = tmin(reps, || pl.install(|| geosx::offset_fill(&e.paths, &p)));
                if same_paths(&base, &got) {
                    let mut c = cmp::compare(&bl, &bl, false);
                    c.identical = true;
                    o.row("O1", "GEOS levels in parallel", wl, n, ms, base_ms, &c, &bl, &bl);
                } else {
                    rowp(o, "O1", "GEOS levels in parallel", n, ms, lines(&got));
                }
            }
            let pt = geosx::OfParams { tree_xor: true, ..geosx::of_params(&e.params) };
            for n in [1, all] {
                let pl = pool(n);
                let (ms, got) = tmin(reps, || pl.install(|| geosx::offset_fill(&e.paths, &pt)));
                rowp(o, "O4", "GEOS parallel levels + tree XOR fold", n, ms, lines(&got));
            }
            for (h, name, be) in [("O2", "i_overlay outline offset", Be::IOverlay), ("O3", "Clipper2 InflatePaths", Be::Clipper)] {
                for n in [1, all] {
                    let pl = pool(n);
                    let (ms, got) = tmin(reps, || pl.install(|| altfill::offset_fill(be, &e.paths, &p)));
                    rowp(o, h, name, n, ms, lines(&got));
                }
            }
        }
        _ => {}
    }
}

fn bench_compose(o: &mut Out, name: &str, c: &Cmp_, clip_recs: &mut Vec<(String, Vec<(Vec<Path>, poly::Geom)>)>,
                 mask_recs: &mut Vec<(String, Vec<(Vec<Path>, f64, f64)>)>) {
    // profiled run with the recorder on
    compose::spike::REC.with(|r| { let mut r = r.borrow_mut(); r.on = true; r.masks.clear(); r.clips.clear(); r.effects.clear(); });
    prof::ON.store(true, Ordering::Relaxed);
    let t0 = Instant::now();
    let res = compose::resolve_project(&c.project, &c.source, &c.dia, true);
    let pms = t0.elapsed().as_secs_f64() * 1000.0;
    prof::ON.store(false, Ordering::Relaxed);
    let (masks, clips, effects, merges) = compose::spike::REC.with(|r| {
        let mut r = r.borrow_mut();
        r.on = false;
        (std::mem::take(&mut r.masks), std::mem::take(&mut r.clips), std::mem::take(&mut r.effects), std::mem::take(&mut r.merges))
    });
    match res {
        Ok(Resolve::Done(_)) => {}
        Ok(Resolve::Unsupported(ids)) => {
            prof::take();
            println!("[compose] {name}: unsupported {ids:?}");
            o.rows.push(json!({"compose": name, "unsupported": ids}));
            return;
        }
        Err(e) => {
            prof::take();
            println!("[compose] {name}: error {e}");
            return;
        }
    }
    println!("[compose] {name}");
    let pt = profile_table(&format!("{name} (profiled resolve {pms:.1} ms)"));
    let (base_ms, _) = tmin(reps_for(pms), || compose::resolve_project(&c.project, &c.source, &c.dia, true).unwrap());
    // per-record timings for the caching estimate
    let mask_ms: Vec<(String, f64)> = masks.iter().map(|(k, p, d, m)| (k.clone(), tmin(3, || compose::build_mask(p, *d, *m).unwrap()).0)).collect();
    let clip_ms: Vec<(String, f64)> = clips.iter().map(|(k, p, m)| (k.clone(), tmin(3, || compose::clip_paths(p, &mut m.clone()).unwrap()).0)).collect();
    println!("  resolve {base_ms:.1} ms; {} masks {:.1} ms, {} clips {:.1} ms, effects {:.1} ms", masks.len(),
             mask_ms.iter().map(|x| x.1).sum::<f64>(), clips.len(), clip_ms.iter().map(|x| x.1).sum::<f64>(),
             effects.iter().map(|x| x.1 * 1000.0).sum::<f64>());
    o.rows.push(json!({"compose": name, "base_ms": base_ms, "ops": pt,
                       "masks": mask_ms, "clips": clip_ms,
                       "effects": effects.iter().map(|(k, t)| (k.clone(), t * 1000.0)).collect::<Vec<_>>()}));
    let mtot: usize = merges.iter().map(|m| m.len()).sum();
    if mtot > 0 && merges.iter().map(|m| tmin(1, || poly::unary_union(m.iter()).unwrap()).0).sum::<f64>() >= 2.0 {
        bench_merge(o, name, &merges);
    }
    let cr: Vec<(Vec<Path>, poly::Geom)> = clips.into_iter().map(|(_, p, g)| (p, g)).collect();
    let mr: Vec<(Vec<Path>, f64, f64)> = masks.into_iter().map(|(_, p, d, m)| (p, d, m)).collect();
    if !cr.is_empty() {
        clip_recs.push((name.to_string(), cr));
    }
    if !mr.is_empty() {
        mask_recs.push((name.to_string(), mr));
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let work = std::path::PathBuf::from(&args[1]);
    let outd = std::path::PathBuf::from(&args[2]);
    let filter = args.get(3).cloned().unwrap_or_default();
    std::fs::create_dir_all(outd.join("pics")).unwrap();
    let ncpu = std::thread::available_parallelism().map(|n| n.get()).unwrap_or(8);
    let mut threads = vec![1, 2, 4, 8];
    threads.retain(|&t| t < ncpu);
    threads.push(ncpu);
    let mut o = Out { rows: vec![], pics: vec![], dir: outd.clone(), threads };
    println!("GEOS {}; threads {:?}", poly::geos_version(), o.threads);
    let mut files: Vec<_> = std::fs::read_dir(&work).unwrap().map(|e| e.unwrap().path())
        .filter(|p| p.extension().map(|x| x == "req").unwrap_or(false)).collect();
    files.sort();
    let want = |n: &str| filter.is_empty() || filter.split(',').any(|f| n.contains(f));

    // compositor: profile every project, keep its masks and clips
    let mut clip_recs = Vec::new();
    let mut mask_recs = Vec::new();
    for f in &files {
        let n = f.file_stem().unwrap().to_string_lossy().to_string();
        if !n.starts_with("cmp-") || !want(&n) {
            continue;
        }
        match load_cmp(f) {
            Ok(c) => bench_compose(&mut o, &n[4..], &c, &mut clip_recs, &mut mask_recs),
            Err(e) => println!("[compose] {n}: {e}"),
        }
    }
    // synthetic compositor stress
    if want("syn-mask") {
        mask_recs.push(("synthetic 2000 filled shapes".into(), vec![(syn_fills(), 0.5, 0.0)]));
    }
    if want("syn-clip") {
        let (recv, occ) = syn_clip();
        let m = compose::build_mask(&occ, 0.5, 0.0).unwrap().unwrap();
        clip_recs.push(("synthetic 200k vertices vs 20 occluders".into(), vec![(recv, m)]));
    }
    for (name, recs) in &clip_recs {
        let tot: f64 = recs.iter().map(|(p, m)| tmin(1, || compose::clip_paths(p, &mut m.clone()).unwrap()).0).sum();
        if tot >= 2.0 || name.starts_with("synthetic") {
            bench_clip(&mut o, name, recs);
        }
    }
    for (name, recs) in &mask_recs {
        let tot: f64 = recs.iter().map(|(p, d, m)| tmin(1, || compose::build_mask(p, *d, *m).unwrap()).0).sum();
        if tot >= 2.0 || name.starts_with("synthetic") {
            bench_mask(&mut o, name, recs);
        }
    }
    // effects
    for f in &files {
        let n = f.file_stem().unwrap().to_string_lossy().to_string();
        if !(n.starts_with("eff-") || n.starts_with("syn-")) || !want(&n) {
            continue;
        }
        let e = load_eff(f);
        if !["invert", "offset_fill", "fat_tube"].contains(&e.module.as_str()) {
            continue;
        }
        bench_effect(&mut o, &n, &e);
    }
    for (k, v) in &o.pics {
        std::fs::write(o.dir.join("pics").join(format!("{k}.json")), v.to_string()).unwrap();
    }
    let name = if filter.is_empty() { "results.json".to_string() } else { format!("results-{}.json", filter.replace(',', "_")) };
    std::fs::write(o.dir.join(name), serde_json::to_string_pretty(&o.rows).unwrap()).unwrap();
}
