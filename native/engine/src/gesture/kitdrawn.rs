//! A chart drawn by a hand: `grammar.restyle` (`kit/_research/grammar.py`, research commit c712045)
//! and `voices_machine_diagram.py`'s `hand_drawn`, `chart_roles`, `straight_flags`.
//!
//! restyle keeps a polyline's coarse shape (the clothoid fit re-integrated, `clothoid.rs`) and
//! replaces its fine turning with a same-length stroke from the hand's chain. Every line of a chart
//! shares one generator, so a line's token draws depend on every earlier line's base length.

use std::sync::Arc;

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::clothoid;
use super::handdrift::{self, Grammar};
use super::kit::{Ctx, Tag};
use super::kitmachine;
use super::npmath;
use super::nprandom::Rng;
use super::scipy::{gaussian_filter1d, Mode};

fn seg_len_sum(p: &[Pt]) -> f64 {
    let d: Vec<f64> = p.windows(2).map(|w| {
        let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        (dx * dx + dy * dy).sqrt()
    }).collect();
    npmath::sum(&d)
}

fn headings(p: &[Pt]) -> Vec<f64> {
    npmath::unwrap(&p.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect::<Vec<_>>())
}

/// `grammar.restyle(points, g, rng, ref_length=r, coarse_frac=, amount=, step=)` (detail_frac 0.015).
pub fn restyle(pts: &[Pt], g: &Grammar, rng: &mut Rng, r: f64, coarse_frac: f64, amount: f64, step: f64) -> Result<Vec<Pt>, String> {
    let base = clothoid::restyle_base(pts, coarse_frac, step)?;
    let t = seg_len_sum(&base);
    let th_b = headings(&base);
    let toks = handdrift::generate_tokens_plain(g, rng, t / r);
    let rp = handdrift::tokens_to_points(&toks, r, (0.0, 0.0), 0.0, step);
    let rp = clothoid::resample(&rp, step);
    let mut th_r = headings(&rp);
    let m = th_b.len();
    if th_r.len() < m {
        let fill = th_r.last().copied().unwrap_or(0.0);
        th_r.resize(m, fill);
    }
    th_r.truncate(m);
    let sd = pyfloat::max(0.015 * r, step) / step;
    let lo = gaussian_filter1d(&th_r, sd, Mode::Nearest);
    let th: Vec<f64> = (0..m).map(|i| th_b[i] + amount * (th_r[i] - lo[i])).collect();
    let ls = npmath::linspace(0.0, t, m + 1);
    let seg: Vec<f64> = ls.windows(2).map(|w| w[1] - w[0]).collect();
    let mut new = vec![base[0]];
    let (mut cx, mut cy) = (0.0, 0.0);
    for i in 0..m {
        let (sx, sy) = (pyfloat::cos(th[i]) * seg[i], pyfloat::sin(th[i]) * seg[i]);
        cx = if i == 0 { sx } else { cx + sx };
        cy = if i == 0 { sy } else { cy + sy };
        new.push((base[0].0 + cx, base[0].1 + cy));
    }
    let nn = new.len();
    let w = npmath::linspace(0.0, 1.0, nn);
    let (d0, d1) = ((pts[0].0 - new[0].0, pts[0].1 - new[0].1), {
        let (a, b) = (pts[pts.len() - 1], new[nn - 1]);
        (a.0 - b.0, a.1 - b.1)
    });
    Ok(new.iter().zip(&w).map(|(&p, &wi)| (p.0 + (1.0 - wi) * d0.0 + wi * d1.0, p.1 + (1.0 - wi) * d0.1 + wi * d1.1)).collect())
}

/// `hand_drawn(polys, g, rng, amount=, keep=, straight=)` (min_len 1.5).
pub fn hand_drawn(polys: Vec<Vec<Pt>>, g: &Grammar, rng: &mut Rng, amount: f64, keep: f64, straight: Option<&[bool]>)
                  -> Result<Vec<Vec<Pt>>, String> {
    if polys.is_empty() {
        return Ok(polys);
    }
    let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
    for p in polys.iter().flatten() {
        lo = (lo.0.min(p.0), lo.1.min(p.1));
        hi = (hi.0.max(p.0), hi.1.max(p.1));
    }
    let mut diag = (hi.0 - lo.0).hypot(hi.1 - lo.1);
    if diag == 0.0 {
        diag = 1.0;
    }
    let k = 1000.0 / diag;
    let r = 1000.0 / 0.9;
    if super::gfast::on() {
        super::gfast::prefetch_fits(&polys, lo, k, keep);
    }
    let mut out = Vec::with_capacity(polys.len());
    for (i, p) in polys.into_iter().enumerate() {
        if seg_len_sum(&p) < 1.5 {
            out.push(p);
            continue;
        }
        let q: Vec<Pt> = p.iter().map(|v| ((v.0 - lo.0) * k, (v.1 - lo.1) * k)).collect();
        let q = kitmachine::resample(&q, 1.0);
        if q.len() < 6 {
            out.push(p);
            continue;
        }
        let st = restyle(&q, g, rng, r, keep, amount, 1.0)?;
        if straight.is_some_and(|s| s[i]) {
            out.push(p);
        } else {
            out.push(st.into_iter().map(|v| (v.0 / k + lo.0, v.1 / k + lo.1)).collect());
        }
    }
    Ok(out)
}

/// `chart_roles(polys, label_h)`.
pub fn chart_roles(polys: &[Vec<Pt>], label_h: f64) -> Vec<&'static str> {
    polys.iter().map(|p| {
        let l = seg_len_sum(p);
        let chord = if p.len() >= 2 {
            let (a, b) = (p[p.len() - 1], p[0]);
            accel::norm(&[a.0 - b.0, a.1 - b.1])
        } else {
            0.0
        };
        let ext = if p.is_empty() {
            0.0
        } else {
            let ptp = |f: &dyn Fn(&Pt) -> f64| {
                let (mn, mx) = p.iter().fold((f64::INFINITY, f64::NEG_INFINITY), |(a, b), q| (a.min(f(q)), b.max(f(q))));
                mx - mn
            };
            ptp(&|q| q.0).max(ptp(&|q| q.1))
        };
        if p.len() >= 2 && l > 1.25 * label_h && chord >= l * (1.0 - 1e-9) {
            "rule"
        } else if p.len() <= 10 && ext <= 1.15 * label_h {
            "text"
        } else {
            "trace"
        }
    }).collect()
}

/// `straight_flags(polys, label_h, keep_straight, share, rng)`; None = every line hand-drawn.
pub fn straight_flags(polys: &[Vec<Pt>], label_h: f64, keep_straight: &str, share: f64, rng: &mut Rng) -> Option<Vec<bool>> {
    if keep_straight == "none" && share <= 0.0 {
        return None;
    }
    let mut roles = chart_roles(polys, label_h);
    if keep_straight.starts_with("frame") {
        let lens: Vec<f64> = polys.iter().zip(&roles).map(|(p, &r)| if r == "rule" { seg_len_sum(p) } else { 0.0 }).collect();
        let top = lens.iter().copied().fold(None, |m: Option<f64>, x| Some(m.map_or(x, |m| pyfloat::max(m, x)))).unwrap_or(0.0);
        roles = roles.iter().zip(&lens).map(|(&r, &ln)| if r == "rule" && top > 0.0 && ln >= 0.9 * top { "frame" } else { r }).collect();
    }
    let keep: &[&str] = match keep_straight {
        "rules" => &["rule"],
        "text" => &["text"],
        "rules+text" => &["rule", "text"],
        "frame" => &["frame"],
        "frame+text" => &["frame", "text"],
        _ => &[],
    };
    let u: Vec<f64> = (0..polys.len()).map(|_| rng.random()).collect();
    Some(roles.iter().zip(&u).map(|(r, &ui)| keep.contains(r) || (share > 0.0 && ui < share)).collect())
}

/// A modulator's `drawn_by` step: (flags from ctx.rng("straight") when `straight` is given), then
/// `hand_drawn` through `ctx.rng("drawn_by", hand)`.
pub fn drawn_by(ctx: &Ctx, sp: &Map<String, Value>, polys: Vec<Vec<Pt>>, label_h: f64, with_straight: bool)
                -> Result<Vec<Vec<Pt>>, String> {
    let Some(hand) = sp.get("drawn_by").and_then(Value::as_str) else { return Ok(polys) };
    if hand.is_empty() {
        return Ok(polys);
    }
    let flags = if with_straight {
        let ks = sp.get("straight").and_then(Value::as_str).unwrap_or("none");
        let share = sp.get("straight_share").and_then(Value::as_f64).unwrap_or(0.0);
        straight_flags(&polys, label_h, ks, share, &mut ctx.rng(&[Tag::Str("straight")]))
    } else {
        None
    };
    let g: Arc<Grammar> = ctx.use_hand(hand)?;
    let mut rng = ctx.rng(&[Tag::Str("drawn_by"), Tag::Str(hand)]);
    hand_drawn(polys, &g, &mut rng, sp["amount"].as_f64().unwrap(), sp["keep"].as_f64().unwrap(), flags.as_deref())
}
