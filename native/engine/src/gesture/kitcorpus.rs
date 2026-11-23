//! Voices from corpora (`kit/voices_corpus.py`, research commit c712045): the `dance` voice (a
//! frozen `dance_trail`'s end-effector trails, cut into phrases at whole-body stillness, with the
//! dance's own clock as channels) and the `own_tempo` modulator (regimes from those channels).
//!
//! The trails are float32 in the library; numpy converts them to float64 (exactly) before any
//! arithmetic, as here. `scipy.ndimage.maximum_filter1d(mode="nearest")` is an exact running max.

use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock};

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::kit::{fitted, Ctx, Mark};
use super::kitnib::{self, arclength};
use super::library::FrozenLibrary;
use super::npmath;
use super::npz::{read_npz, Array};
use super::regime::{maximum, minimum};

const EFFECTORS: [&str; 5] = ["lhand", "rhand", "lfoot", "rfoot", "head"];

fn effector_set(name: &str) -> &'static [&'static str] {
    match name {
        "all" => &EFFECTORS,
        "hands" => &["lhand", "rhand"],
        "feet" => &["lfoot", "rfoot"],
        "hands+head" => &["lhand", "rhand", "head"],
        "lhand" => &["lhand"],
        "rhand" => &["rhand"],
        _ => &["head"],
    }
}

/// A decoded `dance_trail` entry (`_load_dance_trail`).
pub struct Trail {
    pub fps: f64,
    pub arrays: HashMap<String, Array>,
}

fn trail_memo() -> &'static Mutex<HashMap<String, Arc<Trail>>> {
    static M: OnceLock<Mutex<HashMap<String, Arc<Trail>>>> = OnceLock::new();
    M.get_or_init(Default::default)
}

/// `ctx.use("dance_trail", id)`: through the policy gate, read once per process.
pub fn load_trail(lib: &FrozenLibrary, id: &str) -> Result<Arc<Trail>, String> {
    let e = lib.entry("dance_trail", id)?;
    lib.check_generate(&e)?;
    let key = format!("{}|{id}|{}", lib.root.display(), lib.hash_of("dance_trail", id).unwrap_or_default());
    if let Some(t) = trail_memo().lock().unwrap().get(&key) {
        return Ok(t.clone());
    }
    let file = e["files"]["trail"].as_str().ok_or("dance_trail entry: files.trail")?;
    let arrays = read_npz(&lib.folder("dance_trail", id).join(file))?;
    let fps = e["provenance"]["fps"].as_f64().ok_or("dance_trail entry: provenance.fps")?;
    let t = Arc::new(Trail { fps, arrays });
    Ok(trail_memo().lock().unwrap().entry(key).or_insert(t).clone())
}

/// `phrase_cuts(energy, fps)`: local minima below the 0.3 quantile, at least 1.2 s apart, the
/// lowest kept first; sorted frame indices.
fn phrase_cuts(e: &[f64], fps: f64) -> Vec<usize> {
    if e.len() < 3 {
        return Vec::new();
    }
    let thr = npmath::quantile(e, 0.3);
    let mut loc: Vec<usize> = (1..e.len() - 1).filter(|&i| e[i] <= e[i - 1] && e[i] <= e[i + 1] && e[i] < thr).collect();
    let gap = (1.2 * fps) as i64;
    // np.lexsort((loc, e[loc])): by energy, ties by index (loc is ascending: a stable sort)
    loc.sort_by(|&a, &b| e[a].partial_cmp(&e[b]).unwrap());
    let mut keep: Vec<usize> = Vec::new();
    for i in loc {
        if keep.iter().all(|&k| (i as i64 - k as i64).abs() >= gap) {
            keep.push(i);
        }
    }
    keep.sort();
    keep
}

/// The `dance` voice.
pub fn dance(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let trail = v["trail"].as_str().unwrap();
    let (t0, seconds) = (v["t0"].as_f64().unwrap(), v["seconds"].as_f64().unwrap());
    let tr = load_trail(ctx.lib, trail)?;
    let get = |k: &str| tr.arrays.get(k).ok_or_else(|| format!("dance trail {trail}: no {k}"));
    let fps = tr.fps;
    let energy = &get("energy")?.data;
    let n = energy.len() as i64;
    let a0 = pyfloat::round(t0 * fps).min((n - 3).max(0)).max(0);
    let a1 = (a0 + pyfloat::round(seconds * fps).max(3)).min(n);
    let (a0u, a1u) = (a0 as usize, a1.max(a0) as usize);
    let cuts = if v["cut"].as_str() == Some("phrase") { phrase_cuts(&energy[a0u..a1u], fps) } else { Vec::new() };
    let mut bounds = vec![0i64];
    bounds.extend(cuts.iter().map(|&c| c as i64));
    bounds.push(a1 - a0 - 1);
    let t_all: Vec<f64> = (0..(a1 - a0).max(0)).map(|j| j as f64 / fps).collect();
    let mut polys: Vec<Vec<Pt>> = Vec::new();
    let mut chans: Vec<[Vec<f64>; 3]> = Vec::new();
    for name in effector_set(v["effectors"].as_str().unwrap()) {
        let xy = &get(&format!("{name}_xy"))?.data;
        let vel = &get(&format!("{name}_v"))?.data;
        let acc = &get(&format!("{name}_a"))?.data;
        for w in bounds.windows(2) {
            let (b0, b1) = (w[0], w[1]);
            if b1 - b0 < 3 {
                continue;
            }
            let idx: Vec<usize> = (b0 as usize..=b1 as usize).map(|j| j + a0u).collect();
            // _dedupe: points closer than 0.0008 to the last kept one dropped; speed folds by min,
            // acceleration by max, time keeps the first
            let pt = |j: usize| (xy[2 * j], xy[2 * j + 1]);
            let mut keep = vec![0usize];
            for (k, &j) in idx.iter().enumerate().skip(1) {
                let (p, q) = (pt(j), pt(idx[*keep.last().unwrap()]));
                if npmath::hypot(p.0 - q.0, p.1 - q.1) >= 0.0008 {
                    keep.push(k);
                }
            }
            if keep.len() < 3 {
                continue;
            }
            let mut q = Vec::new();
            let (mut tt, mut vv, mut aa) = (Vec::new(), Vec::new(), Vec::new());
            for (u, &k) in keep.iter().enumerate() {
                let end = keep.get(u + 1).copied().unwrap_or(idx.len());
                q.push(pt(idx[k]));
                tt.push(t_all[idx[k] - a0u] + t0);
                vv.push(idx[k..end].iter().map(|&j| vel[j]).fold(f64::NAN, |m, x| if m.is_nan() { x } else { minimum(m, x) }));
                aa.push(idx[k..end].iter().map(|&j| acc[j]).fold(f64::NAN, |m, x| if m.is_nan() { x } else { maximum(m, x) }));
            }
            polys.push(q);
            chans.push([tt, vv, aa]);
        }
    }
    if polys.is_empty() {
        return Err(format!("dance trail {trail:?}: nothing in [{t0}, {}) s", t0 + seconds));
    }
    // drop specks: lines shorter than 4 % of the longest bbox side
    let mut lo = (f64::INFINITY, f64::INFINITY);
    let mut hi = (f64::NEG_INFINITY, f64::NEG_INFINITY);
    for &(x, y) in polys.iter().flatten() {
        lo = (lo.0.min(x), lo.1.min(y));
        hi = (hi.0.max(x), hi.1.max(y));
    }
    let r = npmath::hypot(hi.0 - lo.0, hi.1 - lo.1);
    let mut keep: Vec<usize> = (0..polys.len()).filter(|&j| {
        let d: Vec<f64> = polys[j].windows(2).map(|w| npmath::hypot(w[1].0 - w[0].0, w[1].1 - w[0].1)).collect();
        npmath::sum(&d) >= 0.04 * r
    }).collect();
    if keep.is_empty() {
        keep.push(0);
    }
    let lines = keep.iter().map(|&j| (polys[j].clone(), None, None)).collect();
    let mut marks = fitted(lines, ctx.box_);
    let voices = std::sync::Arc::new(vec![format!("dance:{trail}")]);
    for (m, &j) in marks.iter_mut().zip(&keep) {
        let [tt, vv, aa] = chans[j].clone();
        m.ch.insert("dance_t".into(), tt);
        m.ch.insert("dance_speed".into(), vv);
        m.ch.insert("dance_acc".into(), aa);
        m.meta.voices = Some(voices.clone());
    }
    Ok(marks)
}

fn clip01(x: f64) -> f64 {
    minimum(maximum(x, 0.0), 1.0)
}

fn smoothstep(x: f64) -> f64 {
    let x = clip01(x);
    x * x * (3.0 - 2.0 * x)
}

/// `maximum_filter1d(a, size, mode="nearest")` for an odd size: the max over [i - d, i + d], ends clamped.
fn maximum_filter1d(a: &[f64], d: usize) -> Vec<f64> {
    let n = a.len();
    (0..n).map(|i| {
        let lo = i.saturating_sub(d);
        let hi = (i + d).min(n - 1);
        a[lo..=hi].iter().copied().fold(f64::NEG_INFINITY, f64::max)
    }).collect()
}

/// The `own_tempo` modulator.
pub fn own_tempo(sp: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    let f = |k: &str| sp[k].as_f64().unwrap();
    let (amount, still, nib) = (f("amount"), f("still"), f("nib"));
    let (min_pause_s, merge_s, bead_mm, mass_width) = (f("min_pause_s"), f("merge_s"), f("bead_mm"), f("mass_width"));
    let live: Vec<usize> = (0..marks.len()).filter(|&j| {
        let m = &marks[j];
        m.ch.contains_key("dance_speed") && m.points.len() >= 2 && kitnib::length(&m.points) > 0.0
    }).collect();
    if live.is_empty() {
        return Ok(marks);
    }
    let (mut v_ref, mut a_ref) = (f("v_ref"), f("a_ref"));
    if sp["norm"].as_str() == Some("self") {
        let vs: Vec<f64> = live.iter().flat_map(|&j| marks[j].ch["dance_speed"].iter().copied()).collect();
        v_ref = npmath::percentile(&vs, 90.0);
        a_ref = if live.iter().all(|&j| marks[j].ch.contains_key("dance_acc")) {
            let a: Vec<f64> = live.iter().flat_map(|&j| marks[j].ch["dance_acc"].iter().copied()).collect();
            npmath::percentile(&a, 90.0)
        } else {
            1.0
        };
    }
    let step = 0.25;
    let mut out = marks.clone();
    for &j in &live {
        let m = &marks[j];
        let s = arclength(&m.points);
        let q = kitnib::resampled(m, step);
        let sq = arclength(&q.points);
        let mut vmin = q.ch["dance_speed"].clone();
        let mv = &m.ch["dance_speed"];
        for (k, &sv) in s.iter().enumerate() {
            let b = sq.partition_point(|&x| x < sv).min(sq.len() - 1);
            vmin[b] = minimum(vmin[b], mv[k]);
        }
        let acc = q.ch.get("dance_acc").cloned().unwrap_or_else(|| vec![0.0; q.points.len()]);
        let vd = pyfloat::max(v_ref, 1e-9);
        let ad = pyfloat::max(a_ref, 1e-9);
        let vn: Vec<f64> = vmin.iter().map(|v| v / vd).collect();
        let an: Vec<f64> = acc.iter().map(|a| a / ad).collect();
        let mut mass: Vec<f64> = vn.iter().map(|&v| smoothstep((still - v) / (0.6 * still))).collect();
        if sp["beads"].as_str() == Some("pauses") {
            let mut peak = vec![0.0; mass.len()];
            let idx: Vec<usize> = (0..vn.len()).filter(|&k| vn[k] < still).collect();
            let tq: Vec<f64> = match q.ch.get("dance_t") {
                Some(t) => t.clone(),
                None => (0..q.points.len()).map(|k| k as f64 * 0.01).collect(),
            };
            if !idx.is_empty() {
                let mut runs: Vec<Vec<usize>> = vec![vec![idx[0]]];
                for w in idx.windows(2) {
                    if w[1] - w[0] > 1 {
                        runs.push(vec![w[1]]);
                    } else {
                        runs.last_mut().unwrap().push(w[1]);
                    }
                }
                let mut merged: Vec<Vec<usize>> = vec![runs[0].clone()];
                for run in &runs[1..] {
                    let last = *merged.last().unwrap().last().unwrap();
                    if tq[run[0]] - tq[last] < merge_s {
                        merged.last_mut().unwrap().extend_from_slice(run);
                    } else {
                        merged.push(run.clone());
                    }
                }
                for run in &merged {
                    let dur = tq[(run[run.len() - 1] + 1).min(tq.len() - 1)] - tq[run[0]];
                    if dur < min_pause_s {
                        continue;
                    }
                    let mut best = 0;
                    for (k, &r) in run.iter().enumerate() {
                        if vn[r] < vn[run[best]] {
                            best = k;
                        }
                    }
                    let jj = run[best];
                    peak[jj] = mass[jj];
                }
            }
            mass = peak;
        }
        let d = pyfloat::round(bead_mm / step);
        if d > 0 {
            mass = maximum_filter1d(&mass, d as usize);
        }
        let r: Vec<f64> = (0..mass.len()).map(|k| {
            let nb = nib * smoothstep((an[k] - 0.3) / 0.45) * (1.0 - smoothstep((vn[k] - 0.75) / 0.35));
            minimum(maximum(amount * (2.0 * mass[k] + nb * (1.0 - mass[k])), 0.0), 2.0)
        }).collect();
        let mut o = q.clone();
        o.ch.insert("M".into(), vec![mass_width; r.len()]);
        o.ch.insert("r".into(), r);
        out[j] = o;
    }
    Ok(out)
}
