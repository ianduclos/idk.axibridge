//! The kit's channel machinery and the modules that write and read it: `core.Mark`'s `remap` /
//! `resampled` with `interp_channel`, the seed modulators of `modulators_base.py` (`wire`,
//! `constant`, `timing`, `field` with its `noise` preset) and `renderers_base.nib` (each mark a
//! regime stroke from its r, phi, W, M channels, inked by `regime.render` with a nib style hook).
//!
//! `tremor` is not carried (nothing ported reads it); `dance_t` is (prosody hears tempo events in it).

use rayon::prelude::*;
use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::kit::{Ctx, Ink, Mark};
use super::kitpen;
use super::library;
use super::npmath::{self, interp, median, pymod, unwrap};
use super::prosody;
use super::regime;
use super::scipy::{self, Mode};

const PI: f64 = std::f64::consts::PI;

fn f(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    regime::minimum(regime::maximum(x, lo), hi)
}

// ---------------------------------------------------------------------------
// Mark: arclength, remap, resampled
// ---------------------------------------------------------------------------

/// `core.arclength(points)`.
pub fn arclength(p: &[Pt]) -> Vec<f64> {
    regime::arclength(p, false)
}

pub fn length(p: &[Pt]) -> f64 {
    arclength(p).last().copied().unwrap_or(0.0)
}

/// `interp_channel(name, s_new, s_old, v)`.
fn interp_channel(name: &str, s_new: &[f64], s_old: &[f64], v: &[f64]) -> Vec<f64> {
    if v.len() == 1 {
        return vec![v[0]; s_new.len()];
    }
    match name {
        "phi" => {
            let u: Vec<f64> = unwrap(&v.iter().map(|x| 2.0 * x).collect::<Vec<_>>()).into_iter().map(|x| x / 2.0).collect();
            interp(s_new, s_old, &u).into_iter().map(|x| pymod(x, PI)).collect()
        }
        "voice" | "token" | "tok_turn" | "machine" | "mn_specimen" | "neg" | "glyph" | "bold" | "catch" | "acc_rel"
        // voices_handover / voices_passage / voices_rivers
        | "src_corner" | "src_bend" | "src_turn" | "src_length" | "stage" | "section" | "n_sources" | "thread" => {
            // searchsorted(side="right") - 1, clipped; the nearer of j and j + 1
            let n = v.len();
            s_new.iter().map(|&s| {
                let r = s_old.partition_point(|&o| o <= s) as i64;
                let j = (r - 1).clamp(0, n as i64 - 1) as usize;
                let nxt = (j + 1).min(n - 1);
                if (s_old[nxt] - s).abs() < (s - s_old[j]).abs() { v[nxt] } else { v[j] }
            }).collect()
        }
        _ => interp(s_new, s_old, v),
    }
}

/// `Mark.remap(s_new)`: the line and every channel at arc lengths s_new of this mark.
pub fn remap(m: &Mark, s_new: &[f64]) -> Mark {
    let s_old = arclength(&m.points);
    let xs: Vec<f64> = m.points.iter().map(|p| p.0).collect();
    let ys: Vec<f64> = m.points.iter().map(|p| p.1).collect();
    let points: Vec<Pt> = interp(s_new, &s_old, &xs).into_iter().zip(interp(s_new, &s_old, &ys)).collect();
    let ch = m.ch.iter().map(|(k, v)| (k.clone(), interp_channel(k, s_new, &s_old, v))).collect();
    let age = m.age.as_ref().map(|a| interp_channel("age", s_new, &s_old, a));
    Mark { points, age, role: m.role, part: m.part, fit: m.fit, ch, prosody: m.prosody.clone(), meta: m.meta.clone() }
}

/// `Mark.resampled(step)`.
pub fn resampled(m: &Mark, step: f64) -> Mark {
    let s = arclength(&m.points);
    let l = s.last().copied().unwrap_or(0.0);
    if l <= 0.0 || m.points.len() < 2 {
        return m.clone();
    }
    let n = pyfloat::round(l / pyfloat::max(step, 1e-9)).max(2) as usize;
    remap(m, &npmath::linspace(0.0, l, n + 1))
}

/// `_median_channel(marks, name)`.
fn median_channel(marks: &[&Mark], name: &str) -> f64 {
    let vals: Vec<f64> = marks.iter().filter(|m| !m.points.is_empty()).flat_map(|m| m.chan(name)).collect();
    if marks.iter().any(|m| !m.points.is_empty()) { median(&vals) } else { 0.0 }
}

fn live(marks: &[Mark]) -> Vec<usize> {
    (0..marks.len()).filter(|&i| marks[i].points.len() >= 2 && length(&marks[i].points) > 0.0).collect()
}

// ---------------------------------------------------------------------------
// modulators
// ---------------------------------------------------------------------------

/// A modulator spec is not ported when its params pick a branch this file does not have.
pub fn unported_params(id: &str, spec: &Map<String, Value>) -> Option<String> {
    if id == "field" {
        if let Some(p) = spec.get("preset").and_then(Value::as_str) {
            if !["noise", "bands", "radial"].contains(&p) {
                return Some(format!("kit modulator field preset {p:?}"));
            }
        }
    }
    None
}

/// `Part.modulate` for one modulator.
pub fn modulate(ctx: &Ctx, spec: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    match spec["id"].as_str().unwrap() {
        "wire" => Ok(marks.into_iter().map(|mut m| {
            m.ch.insert("r".into(), vec![0.0; m.points.len()]);
            m
        }).collect()),
        "constant" => {
            let mut vals: Vec<(&str, f64)> = Vec::new();
            for k in ["r", "phi", "W", "M"] {
                if let Some(v) = spec[k].as_f64() {
                    vals.push((k, if k == "phi" { pymod(pyfloat::radians(v), PI) } else { v }));
                }
            }
            Ok(marks.into_iter().map(|mut m| {
                for &(k, v) in &vals {
                    m.ch.insert(k.into(), vec![v; m.points.len()]);
                }
                m
            }).collect())
        }
        "timing" => timing(ctx, spec, marks),
        "field" => field(ctx, spec, marks),
        "own_tempo" => super::kitcorpus::own_tempo(spec, marks),
        "prosody" => super::kitpros::prosody(spec, marks),
        "measure_pair" => super::kitmeasure::measure_pair(ctx, spec, marks),
        "measure_shadow" => super::kitmeasure::measure_shadow(spec, marks),
        "measure_next" => super::kitnext::measure_next(ctx, spec, marks),
        "measure_next_rechain" => super::kitnext::measure_next_rechain(ctx, spec, marks),
        "handover" => super::kitmachine::handover(ctx, spec, marks),
        "annotate" => super::kitmachine::annotate(ctx, spec, marks),
        "place" if super::kit::synthesis_kit() => super::synth::place(ctx, spec, marks),
        other => Err(format!("kit modulator {other:?} is not ported")),
    }
}

fn gradient_pts(p: &[Pt]) -> (Vec<f64>, Vec<f64>) {
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    (npmath::gradient(&xs), npmath::gradient(&ys))
}

/// `modulators_base.timing`.
fn timing(ctx: &Ctx, sp: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    let tempo = sp["tempo"].as_str().unwrap();
    let tm = library::load_library_tempo(ctx.lib, tempo)?;
    let lv = live(&marks);
    if lv.is_empty() {
        return Ok(marks);
    }
    let (amount, wrist) = (f(sp, "amount"), sp["wrist_nib"].as_bool().unwrap());
    let w = median_channel(&lv.iter().map(|&i| &marks[i]).collect::<Vec<_>>(), "W");
    let step = pyfloat::max(w / 4.0, 0.05);
    let rs: Vec<Mark> = lv.iter().map(|&i| resampled(&marks[i], step)).collect();
    let lens: Vec<f64> = rs.iter().map(|m| length(&m.points)).collect();
    let ltot = pyfloat::sum(lens.iter().copied());
    let n = pyfloat::round(ltot / step).max(2) as usize;
    let s_grid = npmath::linspace(0.0, ltot, n + 1);
    let pr = prosody::line_profiles_q(&tm, &s_grid, w, f(sp, "mass_width"), f(sp, "pen"), f(sp, "q_mass"),
                                      f(sp, "jitter_gain"));
    let phi_u = prosody::unwrap_pi(&pr.phi);
    let mut out = marks;
    let mut off = 0.0;
    for (k, &i) in lv.iter().enumerate() {
        let a = &rs[k];
        let sg: Vec<f64> = arclength(&a.points).iter().map(|v| v + off).collect();
        let r: Vec<f64> = interp(&sg, &s_grid, &pr.r).into_iter().map(|v| clip(amount * v, 0.0, 2.0)).collect();
        let ms = interp(&sg, &s_grid, &pr.mass);
        let jit = interp(&sg, &s_grid, &pr.jitter);
        let (gx, gy) = gradient_pts(&a.points);
        let pts: Vec<Pt> = (0..a.points.len()).map(|j| {
            let nrm = (gx[j] * gx[j] + gy[j] * gy[j]).sqrt() + 1e-12;
            let (tx, ty) = (gx[j] / nrm, gy[j] / nrm);
            (a.points[j].0 + -ty * jit[j], a.points[j].1 + tx * jit[j])
        }).collect();
        let mut m = a.clone();
        m.points = pts;
        m.ch.insert("r".into(), r);
        m.ch.insert("M".into(), ms);
        m.ch.insert("dance_t".into(), interp(&sg, &s_grid, &pr.t));
        if wrist {
            m.ch.insert("phi".into(), interp(&sg, &s_grid, &phi_u).into_iter().map(|v| pymod(v, PI)).collect());
        }
        out[i] = m;
        off += lens[k];
    }
    Ok(out)
}

/// `regime_field.smoothstep` (numpy's clip lets NaN through).
fn smoothstep(x: f64) -> f64 {
    let x = if x >= 0.0 || x.is_nan() { x } else { 0.0 };
    let x = if x <= 1.0 || x.is_nan() { x } else { 1.0 };
    x * x * (3.0 - 2.0 * x)
}

/// `regime_field._noise_1d(seed, n, sigma)`: smoothed standard normals, zero mean, unit sd.
fn noise_1d(seed: [i64; 2], n: usize, sigma: f64) -> Vec<f64> {
    use super::nprandom::{Rng, SeedItem};
    let mut rng = Rng::from_items(&[SeedItem::Int(seed[0] as u128), SeedItem::Int(seed[1] as u128)]);
    let k = sigma as usize;
    let raw: Vec<f64> = (0..n + 6 * k + 4).map(|_| rng.standard_normal()).collect();
    let x = scipy::gaussian_filter1d(&raw, sigma, Mode::Nearest)[3 * k + 2..3 * k + 2 + n].to_vec();
    let m = npmath::mean(&x);
    let sq: Vec<f64> = x.iter().map(|v| (v - m) * (v - m)).collect();
    let sd = (npmath::sum(&sq) / n as f64).sqrt();
    let d = pyfloat::max(sd, 1e-12);
    x.iter().map(|v| (v - m) / d).collect()
}

/// A field preset, evaluated at unit sheet coordinates (`Field.__call__`: u clipped to [0, 1], the
/// preset, NaN to 0, clipped to [0, R_MAX]).
enum Preset {
    Grid(Vec<f64>, usize, usize),
    /// `regime_field.bands()` (along y, edges 0.3 / 0.55 / 0.8, values 0 / 1.2 / 0.2 / 1.8, bleed and
    /// wobble 0.03): each front's wobble
    Bands(Vec<Vec<f64>>),
    /// `regime_field.radial()` (centre (0.5, 0.45), radii 0.12 / 0.3, values 2 / 1 / 0, bleed 0.05)
    Radial(f64),
}

impl Preset {
    fn new(preset: &str, seed: i64, aspect: f64, scale: f64) -> Preset {
        match preset {
            "bands" => Preset::Bands((0..3).map(|i| noise_1d([seed, i], 256, 20.0).into_iter().map(|v| v * 0.03).collect()).collect()),
            // radial draws one uniform phase for its lobes (none here) from its own generator
            "radial" => Preset::Radial(aspect),
            _ => {
                let (g, r, c) = prosody::noise_fronts_s(seed, aspect, scale);
                Preset::Grid(g, r, c)
            }
        }
    }

    /// r at the points (mm) of a sheet fw x fh.
    fn at(&self, pts: &[Pt], fw: f64, fh: f64) -> Vec<f64> {
        let fin = |v: f64| clip(if v.is_nan() { 0.0 } else { v }, 0.0, 2.0);
        match self {
            Preset::Grid(grid, rows, cols) => {
                let ys: Vec<f64> = pts.iter().map(|p| p.1 / fh * *rows as f64 - 0.5).collect();
                let xs: Vec<f64> = pts.iter().map(|p| p.0 / fw * *cols as f64 - 0.5).collect();
                // GridField: the grid clipped to [0, R_MAX] (noise_fronts already is), then Field.__call__
                scipy::map_coordinates_linear_nearest(grid, *rows, *cols, &ys, &xs).into_iter().map(fin).collect()
            }
            Preset::Bands(wob) => {
                let t = npmath::linspace(0.0, 1.0, 256);
                let u: Vec<Pt> = pts.iter().map(|p| (clip(p.0 / fw, 0.0, 1.0), clip(p.1 / fh, 0.0, 1.0))).collect();
                let o: Vec<f64> = u.iter().map(|p| p.0).collect();
                let edges = [0.3, 0.55, 0.8];
                let values = [0.0f64, 1.2, 0.2, 1.8];
                let mut out = vec![values[0]; u.len()];
                for i in 0..3 {
                    let w = npmath::interp(&o, &t, &wob[i]);
                    let dv = values[i + 1] - values[i];
                    for (j, x) in out.iter_mut().enumerate() {
                        let ee = edges[i] + w[j];
                        *x += dv * smoothstep((u[j].1 - ee) / 0.03 + 0.5);
                    }
                }
                out.into_iter().map(fin).collect()
            }
            Preset::Radial(aspect) => pts.iter().map(|p| {
                let (ux, uy) = (clip(p.0 / fw, 0.0, 1.0), clip(p.1 / fh, 0.0, 1.0));
                let d = npmath::hypot(ux - 0.5, (uy - 0.45) * aspect);
                let mut out = 2.0;
                for (e, dv) in [(0.12, 1.0 - 2.0), (0.3, 0.0 - 1.0)] {
                    out += dv * smoothstep((d - e) / 0.05 + 0.5);
                }
                fin(out)
            }).collect(),
        }
    }
}

/// `modulators_base.field` with the `noise` (`regime_field.noise_fronts` as a GridField), `bands` and
/// `radial` presets.
fn field(ctx: &Ctx, sp: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    let [fw, fh] = ctx.frame;
    let seed = ctx.sheet_seed + sp["seed_offset"].as_i64().unwrap();
    let preset = Preset::new(sp["preset"].as_str().unwrap_or("noise"), seed, fh / fw, f(sp, "scale"));
    let lv = live(&marks);
    if lv.is_empty() {
        return Ok(marks);
    }
    let w0 = median_channel(&lv.iter().map(|&i| &marks[i]).collect::<Vec<_>>(), "W");
    let step = pyfloat::max(w0 / 4.0, 0.05);
    let sm = sp["smooth"].as_f64().unwrap_or(w0);
    let amount = f(sp, "amount");
    let mut out = marks;
    for &i in &lv {
        let mut q = resampled(&out[i], step);
        let mut r = preset.at(&q.points, fw, fh);
        if sm > 0.0 && r.len() > 2 {
            r = scipy::gaussian_filter1d(&r, sm / step, Mode::Nearest);
        }
        q.ch.insert("r".into(), r.into_iter().map(|v| clip(amount * v, 0.0, 2.0)).collect());
        out[i] = q;
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// the nib renderer
// ---------------------------------------------------------------------------

/// `np.allclose(a, b, atol=1e-9)`.
fn allclose9(a: Pt, b: Pt) -> bool {
    let c = |x: f64, y: f64| (x - y).abs() <= 1e-9 + 1e-5 * y.abs();
    c(a.0, b.0) && c(a.1, b.1)
}

/// `renderers_base.nib`.
pub fn nib(r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let style = r["style"].as_str().unwrap();
    let pen = f(r, "pen");
    let per: Vec<Result<Vec<Ink>, String>> = marks.par_iter().filter(|m| m.points.len() >= 2).map(|m| {
        let key = super::gfast::on().then(|| super::gfast::nib_key(style, pen, m));
        if let Some(v) = key.and_then(super::gfast::memo_get) {
            return Ok(v);
        }
        let out = nib_mark(style, pen, m)?;
        if let Some(k) = key {
            super::gfast::memo_put(k, &out);
        }
        Ok(out)
    }).collect();
    let mut out = Vec::new();
    for p in per {
        out.extend(p?);
    }
    Ok(out)
}

/// One mark of [`nib`].
fn nib_mark(style: &str, pen: f64, m: &Mark) -> Result<Vec<Ink>, String> {
    {
        let st = regime::make(m.points.clone(), m.chan("r"), m.chan("phi"), m.chan("W"), Some(m.chan("M")));
        let t0 = std::time::Instant::now();
        let (paths, parts) = regime::render_kit(std::slice::from_ref(&st), pen)?;
        kitpen::tick("regime.render", t0);
        let Some(parts) = parts else { return Ok(vec![]) };
        let paths = kitpen::style(style, std::slice::from_ref(&st), pen, paths, &parts)?;
        let t0 = std::time::Instant::now();
        let mut out = Vec::new();
        let mut outline: Option<kitpen::Outline> = None;
        for p in paths {
            if p.len() < 2 {
                continue;
            }
            let closed = p.len() >= 4 && allclose9(p[0], p[p.len() - 1]);
            let filled = closed && outline.get_or_insert_with(|| kitpen::Outline::new(&parts.g, pen)).on_outline(&p);
            out.push(Ink { points: p, closed, filled, pen, part: 0, role: m.meta.vrole, name: None });
        }
        kitpen::tick("closed / on_outline", t0);
        Ok(out)
    }
}
