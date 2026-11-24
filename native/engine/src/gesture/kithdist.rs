//! Distinct hands under the zoom (`kit/voices_hdist.py`, research commit c712045: `ladder`, `_cross`,
//! `scales`, `hand_zoom`, `_chain`, `fitted_zoom`, `relay_zoom`, the `hdist_zoom` voice), the pieces of
//! `kit/voices_lcorp.py` it calls (`hand_chain`, `resample`, `profile`, `turn_length`, `magnify_lod`,
//! `_len`) and `kit/renderers_lcorp.py` (the `lcorp_ink` renderer). river_zoom's second mode
//! (`line_source: relay`).
//!
//! numpy as written: norms `sqrt(x * x + y * y)`, `np.sum` / `np.mean` pairwise, `cumsum` and
//! `mean(axis=0)` left folds, `np.interp` fused, `np.power` of a float base libm `pow`, `array **
//! python_float` numpy's fast scalar powers, `np.geomspace` = `10 ** linspace(log10 a, log10 b)` with
//! its ends set back (measured: 3,000 of 3,000), the principal axis through `np.cov` (`dsyrk`) and
//! `eigh` (`dsyevd`), `p @ R` as Accelerate's small matmul. `zoom_measures`, `turn_len`, `drawn_mm`
//! and the `hdist` meta only describe the line and are not computed.

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::handdrift::{continuity, generate_tokens_fit, stroke_length, tokens_to_points, Grammar, Tok};
use super::kit::{Ctx, Ink, Mark, Tag};
use super::kitmeasure::mean0;
use super::kitmods::np_pow;
use super::kitnext::matmul_n22;
use super::kitpros::arange;
use super::kitrzoom::{heading_profile, pace_warp, principal_axis, rotate, shrink_fit, thin, zoom_shape};
use super::npmath;
use super::nprandom::Rng;
use super::scipy::{gaussian_filter1d, Mode};

const UNIT: f64 = 1000.0;
const P_FOLLOW: f64 = 0.9;
const END_FIT: f64 = 0.5;

/// `np.clip(x, lo, hi)` of a scalar: `minimum(maximum(x, lo), hi)` (NaN propagates).
fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    if x.is_nan() {
        return x;
    }
    let y = if x < lo { lo } else { x };
    if y > hi { hi } else { y }
}

/// `np.linalg.norm(np.diff(q, axis=0), axis=1)`.
fn norms(q: &[Pt]) -> Vec<f64> {
    q.windows(2).map(|w| {
        let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        (dx * dx + dy * dy).sqrt()
    }).collect()
}

/// `_len(q)`: `float(np.sum(norms))`.
fn len_(q: &[Pt]) -> f64 {
    npmath::sum(&norms(q))
}

fn cumsum_r0(v: &[f64]) -> Vec<f64> {
    let mut out = vec![0.0];
    out.extend(npmath::cumsum(v));
    out
}

fn ptp(v: impl Iterator<Item = f64>) -> f64 {
    let (mut lo, mut hi) = (f64::INFINITY, f64::NEG_INFINITY);
    for x in v {
        lo = lo.min(x);
        hi = hi.max(x);
    }
    hi - lo
}

/// `hand_chain(g, rng, length_R=)`: one long kappa-continuous chain of a hand (points in units).
fn hand_chain(g: &Grammar, rng: &mut Rng, length_r: f64) -> Vec<Pt> {
    let mut toks: Vec<Tok> = Vec::new();
    let mut total = 0.0;
    let ls: Vec<f64> = if g.stroke_lengths.is_empty() { vec![0.2] } else { g.stroke_lengths.clone() };
    while total < length_r && toks.len() < 40000 {
        let lc = pyfloat::min(ls[rng.integers(ls.len() as u64) as usize], length_r - total + 1e-3);
        let mut c = generate_tokens_fit(g, rng, pyfloat::max(lc, 1e-3), P_FOLLOW, END_FIT);
        if c.is_empty() {
            continue;
        }
        if let Some(last) = toks.last() {
            if last.kind.is_seg() && c[0].kind.is_seg() {
                let (_, first) = continuity(last, c[0], true);
                c[0] = first;
            }
        }
        total += stroke_length(&c);
        toks.extend(c);
    }
    tokens_to_points(&toks, UNIT, (0.0, 0.0), 0.0, 1.0)
}

/// `resample(q, h)`: uniform by arc length.
fn resample(q: &[Pt], h: f64) -> Vec<Pt> {
    let s = cumsum_r0(&norms(q));
    let last = s[s.len() - 1];
    let n = ((last / h) as i64).max(3) as usize + 1;
    let t = npmath::linspace(0.0, last, n);
    let xs: Vec<f64> = q.iter().map(|p| p.0).collect();
    let ys: Vec<f64> = q.iter().map(|p| p.1).collect();
    npmath::interp(&t, &s, &xs).into_iter().zip(npmath::interp(&t, &s, &ys)).collect()
}

/// `profile(q, grain)`: (resampled points, unwrapped heading per segment, mean step).
fn profile(q: &[Pt], grain: f64) -> (Vec<Pt>, Vec<f64>, f64) {
    let r = resample(q, grain);
    let th = npmath::unwrap(&r.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect::<Vec<_>>());
    let h = npmath::mean(&norms(&r));
    (r, th, h)
}

fn turning(ts: &[f64]) -> f64 {
    npmath::sum(&ts.windows(2).map(|w| (w[1] - w[0]).abs()).collect::<Vec<_>>())
}

/// `turn_length(th, h)` (sigma 2).
fn turn_length(th: &[f64], h: f64) -> f64 {
    let ts = gaussian_filter1d(th, 2.0, Mode::Nearest);
    h * th.len() as f64 / pyfloat::max(turning(&ts) / (std::f64::consts::PI / 2.0), 1e-9)
}

/// `_cross(k, T, level)`.
fn cross(k: &[f64], t: &[f64], level: f64) -> f64 {
    let Some(i) = t.iter().position(|&x| x <= level) else { return k[k.len() - 1] };
    if i == 0 {
        return k[0];
    }
    let (a, b) = (t[i - 1], t[i]);
    let f = (a - level) / pyfloat::max(a - b, 1e-12);
    k[i - 1] + f * (k[i] - k[i - 1])
}

/// `ladder(th, h, lt)`: the rounded `k_fine` (the only value the drawing reads).
fn ladder_k_fine(th: &[f64], h: f64, lt: f64) -> f64 {
    let ks = arange(-5.0, 3.01, 0.25);
    let mut t: Vec<f64> = ks.iter().map(|&k| {
        let s = lt * pyfloat::pow(2.0, k) / h;
        if s >= 0.5 { turning(&gaussian_filter1d(th, s, Mode::Nearest)) } else { turning(th) }
    }).collect();
    let t0 = pyfloat::max(t[0], 1e-12);
    for v in t.iter_mut() {
        *v /= t0;
    }
    pyfloat::round_ndigits(cross(&ks, &t, 1.0 - 0.12), 3)
}

/// The hdist_zoom params `hand_zoom` reads.
struct Kw {
    fine_mm: f64,
    top_mm: f64,
    far_min_mm: f64,
    far_max_mm: f64,
    zoom_max: f64,
    zoom: f64,
    far_turn_mm: f64,
    res_mm: f64,
    reveal: f64,
    angle: f64,
    calib_r: bool,
    r_mm: f64,
    peak_fine_mm: f64,
}

/// The source side of `hand_zoom` (everything before `magnify_lod`): the re-integrated source, its
/// far scale c (mm per unit) and the zoom.
struct Prepared {
    r: Vec<Pt>,
    c: f64,
    z: f64,
    len_r: f64,
}

fn prepare(q: &[Pt], valley: f64, kw: &Kw) -> Prepared {
    let (_, th0, h0) = profile(q, pyfloat::max(len_(q) / 20000.0, 1e-9));
    let lt = turn_length(&th0, h0);
    let (mut r, mut th, h) = profile(q, lt / 32.0);
    let k_fine = ladder_k_fine(&th, h, lt);
    let (mut far, mut z, sv);
    if kw.calib_r {
        far = kw.r_mm * lt / UNIT;
        let finest = far * pyfloat::pow(2.0, k_fine);
        z = clip(kw.peak_fine_mm / pyfloat::max(finest, 1e-9), 1.0, kw.zoom_max);
        sv = valley * UNIT / h;
    } else {
        far = clip(kw.fine_mm / pyfloat::pow(2.0, k_fine), kw.far_min_mm, kw.far_max_mm);
        z = clip(kw.top_mm / far, 1.0, kw.zoom_max);
        sv = valley * lt / h;
    }
    if kw.far_turn_mm > 0.0 {
        far = kw.far_turn_mm;
    }
    if kw.zoom > 0.0 {
        z = kw.zoom;
    }
    if valley > 0.0 {
        let low = gaussian_filter1d(&th, sv, Mode::Nearest);
        let m = npmath::mean(&low);
        th = th.iter().zip(&low).map(|(a, b)| (a - b) + m).collect();
        r = integrate(&th, h);
    }
    let len_r = len_(&r);
    Prepared { r, c: far / lt, z, len_r }
}

/// `np.vstack([[0, 0], np.cumsum(ds * column_stack([cos th, sin th]), axis=0)])`.
fn integrate(th: &[f64], ds: f64) -> Vec<Pt> {
    let mut out = Vec::with_capacity(th.len() + 1);
    out.push((0.0, 0.0));
    let (mut cx, mut cy) = (0.0, 0.0);
    for (i, &t) in th.iter().enumerate() {
        let (sx, sy) = (ds * pyfloat::cos(t), ds * pyfloat::sin(t));
        cx = if i == 0 { sx } else { cx + sx };
        cy = if i == 0 { sy } else { cy + sy };
        out.push((cx, cy));
    }
    out
}

struct Zoomed {
    points: Vec<Pt>,
    zoom: Vec<f64>,
    u_share: Vec<f64>,
    length_mm: f64,
}

/// `np.geomspace(a, b, num)`.
fn geomspace(a: f64, b: f64, num: usize) -> Vec<f64> {
    // libm's log10, kept out of reach of LLVM's constant folding (`a` is the literal 0.5 here)
    let lg = |x: f64| std::hint::black_box(x).log10();
    let mut y: Vec<f64> = npmath::linspace(lg(a), lg(b), num).into_iter().map(|e| pyfloat::pow(10.0, e)).collect();
    y[0] = a;
    if num > 1 {
        y[num - 1] = b;
    }
    y
}

/// `magnify_lod(r, g, zoom=, c=, res_mm=, pace=, max_mm=, angle=, start=, share=, step_mm=, reveal=)`,
/// with `hand_zoom`'s `u_share`.
#[allow(clippy::too_many_arguments)]
fn magnify_lod(pr: &Prepared, g: &[f64], res_mm: f64, pace: f64, max_mm: f64, angle: f64, start: f64, share: f64,
               step_mm: f64, reveal: f64) -> Result<Zoomed, String> {
    let (r, c) = (&pr.r, pr.c);
    let (um, th, ltot) = heading_profile(r);
    let h = ltot / (r.len().max(2) - 1) as f64;
    let zoom = pyfloat::max(pr.z, 1.0);
    let u0 = start * ltot;
    let mut uu = pyfloat::max(pyfloat::min(share * ltot, ltot - u0 - 2.0 * h), 10.0 * h);
    let gt = pace_warp(g, zoom, pace, 20000);
    let inv: Vec<f64> = gt.iter().map(|&v| 1.0 / pyfloat::pow(zoom, v)).collect();
    let f1 = npmath::mean(&inv);
    let mut length_mm = c * uu / f1;
    if length_mm > max_mm {
        uu *= max_mm / length_mm;
        length_mm = max_mm;
    }
    let ds0 = pyfloat::min(step_mm, c * h / 3.0);
    let n = (pyfloat::round(length_mm / ds0).max(64) + 1) as usize;
    let ds = length_mm / (n - 1) as f64;
    let zt: Vec<f64> = npmath::interp(&npmath::linspace(0.0, 1.0, n), &npmath::linspace(0.0, 1.0, gt.len()), &gt).into_iter()
        .map(|v| pyfloat::pow(zoom, v)).collect();
    let fc = cumsum_r0(&zt.windows(2).map(|w| 0.5 * (1.0 / w[1] + 1.0 / w[0])).collect::<Vec<_>>());
    let fl = fc[fc.len() - 1];
    let u: Vec<f64> = fc.iter().map(|&f| u0 + uu * f / fl).collect();
    let ums: Vec<f64> = u.windows(2).map(|w| 0.5 * (w[1] + w[0])).collect();
    let zm: Vec<f64> = zt.windows(2).map(|w| 0.5 * (w[1] + w[0])).collect();
    let sig: Vec<f64> = zm.iter().map(|&z| res_mm / (c * np_pow(z, reveal)) / h).collect();
    let smax = pyfloat::max(sig.iter().copied().fold(f64::NEG_INFINITY, |a, b| if b > a || b.is_nan() { b } else { a }), 1.0);
    let mut levels = vec![0.0];
    levels.extend(geomspace(0.5, smax * 1.001, 14));
    let nl = levels.len();
    let stack: Vec<Vec<f64>> = levels.iter().map(|&s| {
        if s == 0.0 { npmath::interp(&ums, &um, &th) } else { npmath::interp(&ums, &um, &gaussian_filter1d(&th, s, Mode::Nearest)) }
    }).collect();
    let idx = npmath::interp(&sig, &levels, &(0..nl).map(|i| i as f64).collect::<Vec<_>>());
    let theta: Vec<f64> = (0..ums.len()).map(|j| {
        let i0 = (idx[j].floor() as i64).clamp(0, nl as i64 - 1) as usize;
        let i1 = (i0 + 1).min(nl - 1);
        let f = idx[j] - i0 as f64;
        stack[i0][j] * (1.0 - f) + stack[i1][j] * f
    }).collect();
    let pts = integrate(&theta, ds);
    let cen = mean0(&pts);
    let ev = principal_axis(&pts.iter().map(|p| (p.0 - cen.0, p.1 - cen.1)).collect::<Vec<_>>())?;
    let pts = rotate(&pts, cen, angle - pyfloat::degrees(ev.1.atan2(ev.0)));
    let keep = thin(n, ds, &u, step_mm, h / 2.0);
    let lr = pyfloat::max(pr.len_r, 1e-9);
    Ok(Zoomed { points: keep.iter().map(|&i| pts[i]).collect(), zoom: keep.iter().map(|&i| zt[i]).collect(),
                u_share: keep.iter().map(|&i| u[i] / lr).collect(), length_mm })
}

fn hand_zoom(pr: &Prepared, g: &[f64], kw: &Kw, pace: f64, drawn_mm: f64, start: f64) -> Result<Zoomed, String> {
    magnify_lod(pr, g, kw.res_mm, pace, drawn_mm, kw.angle, start, 1.0 - start, pyfloat::min(0.12, kw.res_mm / 3.0), kw.reveal)
}

/// `fitted_zoom(ctx, gram, g, ...)`: one hand, the drawn length and course set for the box.
#[allow(clippy::too_many_arguments)]
fn fitted_zoom(ctx: &Ctx, gram: &Grammar, g: &[f64], valley: f64, pace: f64, drawn_mm: f64, fill: f64, width_fill: f64,
               kw: &Kw) -> Result<Zoomed, String> {
    let bx = ctx.box_;
    let mut memo: Vec<(f64, Vec<Pt>)> = Vec::new();
    let mut chain = |length_r: f64| -> Vec<Pt> {
        if let Some((_, q)) = memo.iter().find(|(l, _)| *l == length_r) {
            return q.clone();
        }
        let q = hand_chain(gram, &mut Rng::from_int(ctx.seed as u128), length_r);
        memo.push((length_r, q.clone()));
        q
    };
    let vs: Vec<f64> = if valley > 0.0 && width_fill > 0.0 { vec![valley, valley * 0.6, valley * 0.36] } else { vec![valley] };
    let mut best: Option<(f64, Zoomed)> = None;
    for v in vs {
        let (mut length_r, mut target) = (30.0, drawn_mm);
        let mut r = None;
        for attempt in 0..8 {
            let q = chain(length_r);
            let z = hand_zoom(&prepare(&q, v, kw), g, kw, pace, target, 0.0)?;
            if z.length_mm < 0.99 * target && length_r < 1600.0 {
                length_r *= 2.0;
                r = Some(z);
                continue;
            }
            if fill > 0.0 && attempt < 7 {
                let (_, k, _) = shrink_fit(&z.points, bx, true);
                if (k / fill - 1.0).abs() > 0.08 && target == drawn_mm {
                    target = clip(target * k / fill, 200.0, 12000.0);
                    r = Some(z);
                    continue;
                }
            }
            r = Some(z);
            break;
        }
        let r = r.unwrap();
        let (pts, _, _) = shrink_fit(&r.points, bx, true);
        let wf = ptp(pts.iter().map(|p| p.0)) / pyfloat::max(bx[2], 1e-9);
        let wf_r = pyfloat::round_ndigits(wf, 3);
        let better = match &best { None => true, Some((b, _)) => wf > b + 1e-9 };
        let done = wf >= width_fill;
        if better {
            best = Some((wf_r, r));
        }
        if done {
            break;
        }
    }
    Ok(best.unwrap().1)
}

/// `relay_zoom(ctx, grams, ...)`: hands in turn, each whole and at its own scales.
fn relay_zoom(ctx: &Ctx, grams: &[std::sync::Arc<Grammar>], valley: f64, pace: f64, drawn_mm: f64, kw: &Kw)
              -> Result<(Zoomed, Vec<f64>), String> {
    let n = grams.len();
    let (mut pts_all, mut z_all, mut u_all, mut vc): (Vec<Pt>, Vec<f64>, Vec<f64>, Vec<f64>) = Default::default();
    let (mut pos, mut head) = ((0.0, 0.0), 0.0);
    for (i, gram) in grams.iter().enumerate() {
        let q = hand_chain(gram, &mut Rng::from_int((ctx.seed * 7 + i as i64) as u128), 120.0);
        let gi = zoom_shape("push", 4000, &mut ctx.rng(&[Tag::Str("relay"), Tag::Int(i as u64)]), 1)?;
        let ws = npmath::linspace(0.0, std::f64::consts::PI, gi.len());
        let gi: Vec<f64> = gi.iter().zip(&ws).map(|(a, w)| a * pyfloat::sin(*w).sqrt()).collect();
        let pr = prepare(&q, valley, kw);
        let mut best: Option<(f64, Zoomed, Vec<Pt>)> = None;
        for st in npmath::linspace(0.0, 0.6, 7) {
            let r = hand_zoom(&pr, &gi, kw, pace, drawn_mm / n as f64, st)?;
            let p = &r.points;
            let d0 = { let a = p[3.min(p.len() - 1)]; (a.0 - p[0].0, a.1 - p[0].1) };
            let p0 = p[0];
            let shifted: Vec<Pt> = p.iter().map(|q| (q.0 - p0.0, q.1 - p0.1)).collect();
            let a = head - d0.1.atan2(d0.0);
            let (c_, s_) = (pyfloat::cos(a), pyfloat::sin(a));
            let p: Vec<Pt> = matmul_n22(&shifted, [c_, s_, -s_, c_]).into_iter().map(|q| (q.0 + pos.0, q.1 + pos.1)).collect();
            let score = (p[p.len() - 1].0 - p[0].0) / pyfloat::max(ptp(p.iter().map(|q| q.1)), 1.0);
            if best.as_ref().is_none_or(|b| score > b.0) {
                best = Some((score, r, p));
            }
        }
        let (_, r, p) = best.unwrap();
        let skip = usize::from(!pts_all.is_empty());
        let p = &p[skip..];
        pts_all.extend_from_slice(p);
        z_all.extend_from_slice(&r.zoom[skip..]);
        u_all.extend(r.u_share[skip..].iter().map(|&u| (i as f64 + clip(u, 0.0, 1.0)) / n as f64));
        vc.extend(std::iter::repeat_n(i as f64, p.len()));
        let (l, l4) = (p[p.len() - 1], p[p.len() - 4]);
        head = (l.1 - l4.1).atan2(l.0 - l4.0);
        pos = l;
    }
    let cen = mean0(&pts_all);
    let ev = principal_axis(&pts_all.iter().map(|p| (p.0 - cen.0, p.1 - cen.1)).collect::<Vec<_>>())?;
    let pts = rotate(&pts_all, cen, kw.angle - pyfloat::degrees(ev.1.atan2(ev.0)));
    Ok((Zoomed { points: pts, zoom: z_all, u_share: u_all, length_mm: 0.0 }, vc))
}

/// The `hdist_zoom` voice.
pub fn hdist_zoom(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let f = |k: &str| v[k].as_f64().unwrap();
    let st = |k: &str| v[k].as_str().unwrap();
    let calib_r = st("calib") == "R";
    let valley = if calib_r { f("valley_R") } else { f("valley") };
    let kw = Kw { fine_mm: f("fine_mm"), top_mm: f("top_mm"), far_min_mm: f("far_min_mm"), far_max_mm: f("far_max_mm"),
                  zoom_max: f("zoom_max"), zoom: f("zoom"), far_turn_mm: f("far_turn_mm"), res_mm: f("res_mm"),
                  reveal: f("reveal"), angle: f("angle"), calib_r, r_mm: f("R_mm"), peak_fine_mm: f("peak_fine_mm") };
    let (r, voice) = if st("source") == "relay" {
        let grams = v["hands"].as_array().unwrap().iter().map(|h| ctx.use_hand(h.as_str().unwrap())).collect::<Result<Vec<_>, _>>()?;
        let (r, vc) = relay_zoom(ctx, &grams, valley, f("pace"), f("drawn_mm"), &kw)?;
        (r, Some(vc))
    } else {
        let gram = ctx.use_hand(st("hand"))?;
        let schedule = st("schedule");
        let g = zoom_shape(schedule, 4000, &mut ctx.rng(&[Tag::Str("schedule"), Tag::Str(schedule)]), v["recur"].as_i64().unwrap())?;
        (fitted_zoom(ctx, &gram, &g, valley, f("pace"), f("drawn_mm"), f("fill"), f("span"), &kw)?, None)
    };
    let (pts, k, off) = shrink_fit(&r.points, ctx.box_, true);
    let n = pts.len();
    let mut m = Mark::new(pts);
    m.ch.insert("zoom".into(), r.zoom);
    m.ch.insert("u_src".into(), r.u_share.iter().map(|&u| clip(u, 0.0, 1.0)).collect());
    m.ch.insert("voice".into(), voice.unwrap_or_else(|| vec![0.0; n]));
    m.fit = Some((k, off));
    // meta "voices": the relay's hands, else the one hand
    m.meta.voices = Some(std::sync::Arc::new(if st("source") == "relay" {
        v["hands"].as_array().unwrap().iter().map(|h| h.as_str().unwrap().to_string()).collect()
    } else {
        vec![st("hand").to_string()]
    }));
    Ok(vec![m])
}

/// A Flexoki pen name as a static string (an unknown name is kept as given).
fn pen_name(name: &str) -> &'static str {
    match super::kitfound::FLEXOKI.iter().find(|(k, _)| *k == name) {
        Some((k, _)) => k,
        None => Box::leak(name.to_string().into_boxed_str()),
    }
}

/// The `lcorp_ink` renderer: constant width, coloured by voice or part, runs split where the colour changes.
pub fn lcorp_ink(r: &Map<String, Value>, marks: &[&Mark]) -> Vec<Ink> {
    let pen = r["pen"].as_f64().unwrap();
    let by = r["by"].as_str().unwrap();
    let min_run = r["min_run"].as_f64().unwrap();
    let mut names: Vec<&str> = r["inks"].as_str().unwrap().split(',').map(str::trim).filter(|s| !s.is_empty()).collect();
    if names.is_empty() {
        names.push("black");
    }
    let ink = |points: Vec<Pt>, name: &str, m: &Mark| Ink { points, closed: false, filled: false, pen, part: 0, role: m.meta.vrole,
                                                           name: Some(pen_name(name)) };
    let mut out = Vec::new();
    for m in marks {
        if by == "part" {
            out.push(ink(m.points.clone(), names[m.part % names.len()], m));
            continue;
        }
        let v = if by == "voice" { m.ch.get("voice") } else { None };
        let Some(v) = v else {
            out.push(ink(m.points.clone(), names[0], m));
            continue;
        };
        let v: Vec<i64> = v.iter().map(|x| x.round_ties_even() as i64).collect();
        let s = cumsum_r0(&norms(&m.points));
        let mut cuts = vec![0];
        cuts.extend((1..v.len()).filter(|&i| v[i] != v[i - 1]));
        cuts.push(v.len().saturating_sub(1));
        let mut runs: Vec<(usize, usize, i64)> = Vec::new();
        let mut a = 0;
        for &b in &cuts[1..] {
            if (b as i64) - (a as i64) < 1 {
                continue;
            }
            if !runs.is_empty() && s[b] - s[a] < min_run {
                runs.last_mut().unwrap().1 = b;
            } else {
                runs.push((a, b, v[a]));
            }
            a = b;
        }
        for (a, b, k) in runs {
            out.push(ink(m.points[a..=b].to_vec(), names[k.rem_euclid(names.len() as i64) as usize], m));
        }
    }
    out
}
