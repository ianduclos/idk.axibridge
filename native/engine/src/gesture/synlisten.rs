//! `_synthesis/kit/relations_listen.py`: listen's vocabulary as score relations. The grow relations
//! `imitate`, `exaggerate`, `translate`, `refuse` (spliced into the listener's own line), `echo`, `calm`,
//! `nest`, `bind` (small later layers) and the contact relation `mask` (the void).
//!
//! The geometry is the listen arranger's (`kitlisten.rs`: headings, integrate, the splice, amplify, ruled,
//! meander, in_hand, pick_gesture, detour), as the Python imports it from `arrangers_listen`; what differs
//! is ported here: the writer's box (`_fit_tails`, `_settle`, `_inside` against `[x, y, w, h]`), the
//! ground read at play time (`whole_lines`: pieces sharing a `mid` rejoined in `mid_s0` order; `_raster`
//! densifying coarse lines; `_crowd`), and the pieces made with fresh meta (`_piece`).

use std::collections::HashMap;
use std::sync::Arc;

use serde_json::{json, Map, Value};

use crate::geom::poly::Geom;
use crate::geom::Pt;
use crate::pyfloat;

use super::kit::{Mark, Meta, Tag};
use super::kitfound::{arclen, resample};
use super::kitlisten::{amplify, chord_normal, detour, headings, in_hand, integrate, meander, pick_gesture, pick_p, push0,
                       ruled, similar_to, u, STEP};
use super::kitmeasure::mean0;
use super::kitnib::{arclength, length, remap, resampled};
use super::kitrzoom::rotate;
use super::nprandom::Rng;
use super::synrel::{cut, fp};
use super::synth::{ev, sget, with_meta, RCtx, RelOut, M};
use super::{accel, npmath, scipy};

pub const PORTED: &[&str] = &["imitate", "exaggerate", "translate", "refuse", "echo", "calm", "nest", "bind", "mask"];
const UNPLACED: &str = "unplaced";

pub fn call(kind: &str, rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    match kind {
        "imitate" | "exaggerate" | "translate" => listen(kind, rctx, src, dst, p),
        "refuse" => refuse(rctx, src, dst, p),
        "echo" => echo(rctx, src, dst, p),
        "calm" => calm(rctx, src, dst, p),
        "nest" => nest(rctx, src, dst, p),
        "bind" => bind(rctx, src, dst, p),
        "mask" => mask(rctx, dst, p),
        other => Err(format!("{}relation {other:?}", super::synth::NOT_PORTED)),
    }
}

fn pair(p: &Map<String, Value>, k: &str) -> (f64, f64) {
    let a = p[k].as_array().unwrap();
    (a[0].as_f64().unwrap(), a[1].as_f64().unwrap())
}

fn sp<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap()
}

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

fn add(a: Pt, b: Pt) -> Pt {
    (a.0 + b.0, a.1 + b.1)
}

// ---------------------------------------------------------------------------
// reading the ground
// ---------------------------------------------------------------------------

/// `_bounds(rctx, box)`: (x0, y0, x1, y1).
fn bounds_of(rctx: &RCtx, p: &Map<String, Value>) -> [f64; 4] {
    match p.get("box").and_then(Value::as_array) {
        Some(b) => {
            let v: Vec<f64> = b.iter().map(|x| x.as_f64().unwrap()).collect();
            [v[0], v[1], v[0] + v[2], v[1] + v[3]]
        }
        None => [0.0, 0.0, rctx.frame[0], rctx.frame[1]],
    }
}

fn inside(p: &[Pt], b: [f64; 4], m: f64) -> bool {
    p.iter().all(|q| q.0 >= b[0] + m) && p.iter().all(|q| q.0 <= b[2] - m) && p.iter().all(|q| q.1 >= b[1] + m)
        && p.iter().all(|q| q.1 <= b[3] - m)
}

/// `_fit_tails(line, i0, i1, B, m)`.
fn fit_tails(line: &[Pt], i0: usize, i1: usize, b: [f64; 4], m: f64) -> Option<Vec<Pt>> {
    if !inside(&line[i0..=i1], b, m) {
        return None;
    }
    let mut out = line.to_vec();
    for (lo, hi, anchor) in [(0, i0, line[i0]), (i1 + 1, line.len(), line[i1])] {
        if lo >= hi {
            continue;
        }
        let seg = &line[lo..hi];
        let mut done = false;
        for f in [1.0, 0.85, 0.7, 0.58, 0.48, 0.4, 0.33] {
            let q: Vec<Pt> = seg.iter().map(|&p| (anchor.0 + (p.0 - anchor.0) * f, anchor.1 + (p.1 - anchor.1) * f)).collect();
            if inside(&q, b, m) {
                out[lo..hi].copy_from_slice(&q);
                done = true;
                break;
            }
        }
        if !done {
            return None;
        }
    }
    Some(out)
}

fn bbox(g: &[Pt]) -> (Pt, Pt) {
    let mut lo = g[0];
    let mut hi = g[0];
    for &(x, y) in &g[1..] {
        lo = (if x < lo.0 { x } else { lo.0 }, if y < lo.1 { y } else { lo.1 });
        hi = (if x > hi.0 { x } else { hi.0 }, if y > hi.1 { y } else { hi.1 });
    }
    (lo, hi)
}

/// `_settle(line, B, m)`.
fn settle(line: &[Pt], b: [f64; 4], m: f64) -> Vec<Pt> {
    let (lo, hi) = bbox(line);
    let k = pyfloat::min(pyfloat::min(1.0, (b[2] - b[0] - 2.0 * m) / pyfloat::max(hi.0 - lo.0, 1e-9)),
                         (b[3] - b[1] - 2.0 * m) / pyfloat::max(hi.1 - lo.1, 1e-9));
    let mid = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
    let line: Vec<Pt> = line.iter().map(|&p| ((p.0 - mid.0) * k + mid.0, (p.1 - mid.1) * k + mid.1)).collect();
    let (lo, hi) = bbox(&line);
    let c0 = |v: f64| if v >= 0.0 || v.is_nan() { v } else { 0.0 };
    let shift = (c0((b[0] + m) - lo.0) - c0(hi.0 - (b[2] - m)), c0((b[1] + m) - lo.1) - c0(hi.1 - (b[3] - m)));
    line.iter().map(|&p| add(p, shift)).collect()
}

/// `whole_lines(marks)`: each drawn line rebuilt whole (pieces sharing a `mid` joined in `mid_s0` order),
/// resampled at STEP, with the index of its first piece; in order of first appearance.
fn whole_lines(marks: &[M]) -> Vec<(Mark, usize)> {
    let mut groups: HashMap<String, Vec<(f64, usize)>> = HashMap::new();
    let mut order: Vec<String> = Vec::new();
    for (i, m) in marks.iter().enumerate() {
        if m.points.len() < 2 {
            continue;
        }
        let key = match sget(m, "mid") {
            Some(Value::String(s)) if !s.is_empty() => s.clone(),
            Some(v) if !v.is_null() && v != &Value::Bool(false) && v.as_f64() != Some(0.0) => v.to_string(),
            _ => format!("#{i}"),
        };
        if !groups.contains_key(&key) {
            groups.insert(key.clone(), Vec::new());
            order.push(key.clone());
        }
        groups.get_mut(&key).unwrap().push((super::synth::mid_s0(m), i));
    }
    let mut out = Vec::new();
    for key in order {
        let mut ps = groups.remove(&key).unwrap();
        ps.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        let names: Vec<String> = {
            let mut it = ps.iter().map(|&(_, i)| marks[i].channel_names());
            let first = it.next().unwrap();
            let rest: Vec<Vec<String>> = it.collect();
            first.into_iter().filter(|n| rest.iter().all(|r| r.contains(n))).collect()
        };
        let pts: Vec<Pt> = ps.iter().flat_map(|&(_, i)| marks[i].points.iter().copied()).collect();
        let chs: Vec<(String, Vec<f64>)> = names.iter().map(|n| (n.clone(), ps.iter().flat_map(|&(_, i)| marks[i].chan(n)).collect())).collect();
        let keep: Vec<bool> = (0..pts.len()).map(|k| k == 0 || {
            let (dx, dy) = (pts[k].0 - pts[k - 1].0, pts[k].1 - pts[k - 1].1);
            (dx * dx + dy * dy).sqrt() > 1e-9
        }).collect();
        if keep.iter().filter(|&&b| b).count() < 2 {
            continue;
        }
        let first = &marks[ps[0].1];
        let mut full = (**first).clone();
        full.points = pts.iter().zip(&keep).filter(|(_, k)| **k).map(|(p, _)| *p).collect();
        full.ch.clear();
        full.age = None;
        for (n, v) in chs {
            let v: Vec<f64> = v.into_iter().zip(&keep).filter(|(_, k)| **k).map(|(x, _)| x).collect();
            if n == "age" {
                full.age = Some(v);
            } else {
                full.ch.insert(n, v);
            }
        }
        if length(&full.points) <= STEP {
            continue;
        }
        out.push((resampled(&full, STEP), ps[0].1));
    }
    out
}

/// `longest_line(marks)`: (the longest whole line, index of its first piece).
fn longest_line(marks: &[M]) -> Option<(Mark, usize)> {
    let ls = whole_lines(marks);
    let mut best: Option<(f64, usize)> = None;
    for (j, (m, _)) in ls.iter().enumerate() {
        let l = pyfloat::round_ndigits(length(&m.points), 6);
        if best.is_none_or(|b| l > b.0) {
            best = Some((l, j));
        }
    }
    best.map(|(_, j)| ls[j].clone())
}

fn ground_lines(rctx: &RCtx, skip: &[&str]) -> Vec<Vec<Pt>> {
    let mut out = Vec::new();
    for lid in &rctx.ground.order {
        if skip.contains(&lid.as_str()) {
            continue;
        }
        for m in rctx.ground.get(lid) {
            if m.points.len() >= 2 && sget(m, "of_role").and_then(Value::as_str) != Some("unseen") {
                out.push(m.points.clone());
            }
        }
    }
    out
}

/// An occupancy grid (row-major, ny x nx).
struct Occ {
    occ: Vec<bool>,
    ny: usize,
    nx: usize,
}

impl Occ {
    fn at(&self, q: Pt, cell: f64) -> bool {
        let ix = ((q.0 / cell) as i64).clamp(0, self.nx as i64 - 1) as usize;
        let iy = ((q.1 / cell) as i64).clamp(0, self.ny as i64 - 1) as usize;
        self.occ[iy * self.nx + ix]
    }

    fn share(&self, q: &[Pt], cell: f64) -> f64 {
        q.iter().filter(|&&p| self.at(p, cell)).count() as f64 / q.len() as f64
    }

    fn dilated(self, it: usize) -> Occ {
        let occ = scipy::binary_dilation_cross(&self.occ, self.ny, self.nx, it);
        Occ { occ, ..self }
    }

    fn edt(&self, cell: f64) -> Vec<f64> {
        let free: Vec<bool> = self.occ.iter().map(|&b| !b).collect();
        scipy::distance_transform_edt(&free, self.ny, self.nx).into_iter().map(|d| d * cell).collect()
    }
}

/// `_raster(lines, frame, cell)`.
fn raster(lines: &[Vec<Pt>], frame: [f64; 2], cell: f64) -> Occ {
    let (nx, ny) = ((frame[0] / cell).ceil() as usize, (frame[1] / cell).ceil() as usize);
    let mut g = Occ { occ: vec![false; nx * ny], ny, nx };
    let st = pyfloat::min(STEP, cell / 2.0);
    for l in lines {
        let dense;
        let q: &[Pt] = if l.len() >= 2 && l.windows(2).map(|w| {
            let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
            (dx * dx + dy * dy).sqrt()
        }).fold(f64::NEG_INFINITY, |a, b| if b > a || b.is_nan() { b } else { a }) > st {
            dense = resample(l, st);
            &dense
        } else {
            l
        };
        for &p in q {
            let ix = ((p.0 / cell) as i64).clamp(0, nx as i64 - 1) as usize;
            let iy = ((p.1 / cell) as i64).clamp(0, ny as i64 - 1) as usize;
            g.occ[iy * nx + ix] = true;
        }
    }
    g
}

fn main_colour(marks: &[M]) -> Option<String> {
    for m in marks {
        let own = sget(m, "own_pen").is_some_and(super::synth_truthy);
        if !own {
            if let Some(c) = sget(m, "colour").filter(|v| super::synth_truthy(v)) {
                return Some(c.as_str().map(str::to_string).unwrap_or_else(|| c.to_string()));
            }
        }
    }
    None
}

fn heard_colour(heard: &str, src: &[M], dst: &[M]) -> Option<String> {
    if heard.is_empty() {
        return None;
    }
    let c = if heard == "src" { main_colour(src) } else { Some(heard.to_string()) };
    let own = main_colour(dst);
    match c {
        Some(c) if Some(&c) != own.as_ref() => Some(c),
        _ => None,
    }
}

/// `_piece(base, pts, s_lo, s_hi, meta)`: new points carrying base's channels, fresh meta.
fn piece(base: &Mark, pts: &[Pt], s_lo: f64, s_hi: f64, meta: Vec<(&str, Value)>) -> M {
    let l = length(&base.points);
    let s_new: Vec<f64> = npmath::linspace(s_lo, s_hi, pts.len()).into_iter().map(|v| if v < 0.0 { 0.0 } else if v > l { l } else { v }).collect();
    let m = remap(base, &s_new);
    let mut out = Mark::new(pts.to_vec());
    out.ch = m.ch;
    out.age = m.age;
    out.meta = Meta::default();
    let kv: Vec<(&str, Option<Value>)> = meta.into_iter().map(|(k, v)| (k, Some(v))).collect();
    Arc::new(with_meta(out, &kv))
}

fn unplaced(why: &str, dst: &[M]) -> RelOut {
    let mut e = ev(UNPLACED);
    e.insert("why".into(), Value::from(why));
    e.insert("had".into(), Value::from(dst.len()));
    RelOut { dst: Some(Vec::new()), src: None, events: vec![e] }
}

fn src_ref(e: &mut Map<String, Value>, first: usize, i0: usize, i1: usize) {
    e.insert("mark_src".into(), Value::from(first));
    e.insert("s_src".into(), json!([i0 as f64 * STEP, i1 as f64 * STEP]));
}

fn pt(p: Pt) -> Value {
    json!([p.0, p.1])
}

// ---------------------------------------------------------------------------
// spliced listeners
// ---------------------------------------------------------------------------

/// `_borrow(kind, g, own, rng, ...)`.
fn borrow(kind: &str, g: &[Pt], own: &[Pt], rng: &mut Rng, p: &Map<String, Value>) -> Result<Vec<Pt>, String> {
    if kind == "imitate" {
        let th = headings(g);
        let noise: Vec<f64> = (0..th.len()).map(|_| rng.normal(0.0, 0.05)).collect();
        let sm = scipy::gaussian_filter1d(&noise, 6.0, scipy::Mode::Reflect);
        let t: Vec<f64> = th.iter().zip(&sm).map(|(a, b)| a + b).collect();
        return Ok(integrate(&t, g[0], STEP));
    }
    if kind == "exaggerate" {
        let (g0, g1) = pair(p, "gain");
        let (s0, s1) = pair(p, "scale");
        let ga = u(rng, g0, g1);
        let sc = u(rng, s0, s1);
        return Ok(amplify(g, ga, sc));
    }
    let style = match sp(p, "style") {
        "auto" => ["ruled", "meander", "hand"][pick_p(rng, &[0.25, 0.4, 0.35])],
        s => s,
    };
    match style {
        "ruled" => {
            let t = u(rng, 1.2, 2.2);
            ruled(g, t)
        }
        "meander" => {
            let (a, b, c) = (u(rng, 0.8, 1.2), u(rng, 5.0, 9.0), u(rng, 5.0, 9.0));
            Ok(meander(g, a, b, c))
        }
        _ => {
            let (a, b) = (u(rng, 5.0, 8.0), u(rng, 1.6, 2.2));
            Ok(in_hand(g, own, a, b))
        }
    }
}

/// `_coverage_cost(q, j0, j1, occ, flow, diag)`.
fn coverage_cost(q: &[Pt], j0: usize, j1: usize, occ: &Occ, flow: Pt, diag: f64) -> f64 {
    let tails: Vec<Pt> = if j0 > 0 || j1 < q.len() { q[..j0].iter().chain(&q[j1..]).copied().collect() } else { q.to_vec() };
    let on = occ.share(&tails, 3.0);
    let mid = ((q[j0].0 + q[j1].0) / 2.0, (q[j0].1 + q[j1].1) / 2.0);
    let tm = mean0(&tails);
    let drift = accel::dot(&[tm.0 - mid.0, tm.1 - mid.1], &[flow.0, flow.1]) / diag;
    on - 0.8 * drift
}

fn listen(kind: &str, rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let mut rng = rctx.rng(&[Tag::Str(kind)]);
    let [w, h] = rctx.frame;
    let b = bounds_of(rctx, p);
    let margin = fp(p, "margin");
    let full = longest_line(src);
    let own_m = longest_line(dst);
    let (Some((full, first)), Some((own_m, _))) = (full.clone(), own_m.clone()) else {
        return Ok(unplaced(if full.is_none() { "no source line" } else { "no own line" }, dst));
    };
    let s_line = &full.points;
    let crowd = raster(&ground_lines(rctx, &[rctx.src, rctx.dst]), rctx.frame, 3.0).dilated(2);
    let cf = |q: &[Pt]| crowd.share(q, 3.0);
    let (l0, l1) = pair(p, "len_mm");
    let Some((i0, i1)) = pick_gesture(&mut rng, s_line, l0, l1, false, Some(&cf)) else {
        return Ok(unplaced("no gesture with character on the source", dst));
    };
    let g = s_line[i0..=i1].to_vec();
    let occ = raster(&ground_lines(rctx, &[rctx.dst]), [w, h], 3.0).dilated(1);
    let n = chord_normal(&g);
    let (g0, g1) = pair(p, "gap_mm");
    let gap = u(&mut rng, g0, g1);
    let fa = pyfloat::radians(fp(p, "flow_deg"));
    let flow = (pyfloat::cos(fa), pyfloat::sin(fa));
    let diag = pyfloat::hypot(w, h);
    let own0 = own_m.points.clone();
    let gm = mean0(&g);
    let gmid = ((g[0].0 + g[g.len() - 1].0) / 2.0, (g[0].1 + g[g.len() - 1].1) / 2.0);
    let mut best: Option<(f64, Vec<Pt>, usize, usize, usize, f64)> = None;
    for trial in 0..3 {
        let own: Vec<Pt> = if trial == 1 { own0.iter().rev().copied().collect() } else { own0.clone() };
        let ins = borrow(kind, &g, &own, &mut rng, p)?;
        let (tho, thi) = (headings(&own), headings(&ins));
        if tho.len() < 4 || thi.len() < 2 {
            continue;
        }
        let kfs = [u(&mut rng, 0.15, 0.4), u(&mut rng, 0.6, 0.85)];
        for kf in kfs {
            let k = pyfloat::int(tho.len() as f64 * kf) as usize;
            let th_ins: Vec<f64> = thi.iter().map(|&t| (t - thi[0]) + tho[k]).collect();
            let last = th_ins[th_ins.len() - 1];
            let mut th: Vec<f64> = tho[..k].to_vec();
            th.extend_from_slice(&th_ins);
            th.extend(tho[k..].iter().map(|&t| (t - tho[k]) + last));
            let line = integrate(&th, (0.0, 0.0), STEP);
            let (j0, j1) = (k, k + th_ins.len());
            let line = rotate(&line, line[j0], -pyfloat::degrees(tho[k] - thi[0]));
            for sgn in [1.0, -1.0] {
                let off = ((n.0 * sgn) * gap, (n.1 * sgn) * gap);
                let q: Vec<Pt> = if kind == "exaggerate" {
                    let lm = mean0(&line[j0..=j1]);
                    line.iter().map(|&z| add(add(sub(z, lm), gm), off)).collect()
                } else {
                    let lmid = ((line[j0].0 + line[j1].0) / 2.0, (line[j0].1 + line[j1].1) / 2.0);
                    line.iter().map(|&z| add(add(sub(z, lmid), gmid), off)).collect()
                };
                let Some(q) = fit_tails(&q, j0, j1, b, margin) else { continue };
                let cost = coverage_cost(&q, j0, j1, &occ, flow, diag) + 0.05 * rng.random();
                if best.as_ref().is_none_or(|bb| cost < bb.0) {
                    best = Some((cost, q, j0, j1, trial, sgn));
                }
            }
        }
    }
    let Some((_, placed, j0, j1, trial, sgn)) = best else {
        return Ok(unplaced("nowhere beside the source on the paper", dst));
    };
    let sq = arclen(&placed);
    let l = sq[sq.len() - 1];
    let base_len = length(&own_m.points);
    let colour = heard_colour(sp(p, "heard"), src, dst);
    let lid = rctx.dst;
    let part = |a: usize, bb: usize, heard: bool| -> M {
        let mut meta = vec![("mid", Value::from(format!("{lid}:0"))), ("mid_s0", Value::from(sq[a])), ("listen", Value::from(kind))];
        if heard {
            meta.push(("own_pen", json!({"colour": colour.clone().unwrap()})));
            meta.push(("heard", Value::Bool(true)));
        }
        piece(&own_m, &placed[a..=bb], sq[a] / l * base_len, sq[bb] / l * base_len, meta)
    };
    let out: Vec<M> = if colour.is_none() {
        vec![part(0, placed.len() - 1, false)]
    } else {
        [(0, j0, false), (j0, j1, true), (j1, placed.len() - 1, false)].into_iter().filter(|(a, bb, _)| bb >= a && bb - a >= 1)
            .map(|(a, bb, hh)| part(a, bb, hh)).collect()
    };
    let mut e = ev(kind);
    e.insert("at".into(), pt(placed[(j0 + j1) / 2]));
    e.insert("s".into(), json!([sq[j0], sq[j1]]));
    src_ref(&mut e, first, i0, i1);
    e.insert("gap_mm".into(), Value::from(pyfloat::round_ndigits(gap, 2)));
    e.insert("side".into(), Value::from(sgn as i64));
    e.insert("own".into(), Value::from(["as drawn", "reversed", "as drawn"][trial]));
    e.insert("heard_pen".into(), colour.map(Value::from).unwrap_or(Value::Null));
    Ok(RelOut { dst: Some(out), src: None, events: vec![e] })
}

fn refuse(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let mut rng = rctx.rng(&[Tag::Str("refuse")]);
    let b = bounds_of(rctx, p);
    let margin = fp(p, "margin");
    let (h0, h1) = pair(p, "halo");
    let r = u(&mut rng, h0, h1);
    let full = longest_line(src);
    let own_m = longest_line(dst);
    let (Some((full, _)), Some((own_m, _))) = (full.clone(), own_m.clone()) else {
        return Ok(unplaced(if full.is_none() { "no source line" } else { "no own line" }, dst));
    };
    let own = own_m.points.clone();
    let s_line = &full.points;
    let others: Vec<Vec<Pt>> = src.iter().filter(|m| m.points.len() > 1).map(|m| m.points.clone()).collect();
    let colour = heard_colour(sp(p, "heard"), src, dst);
    for attempt in 0..6 {
        let pp = s_line[rng.integers(s_line.len() as u64) as usize];
        let (n0, n1) = (rng.normal(0.0, 6.0), rng.normal(0.0, 6.0));
        let c = (pp.0 + n0, pp.1 + n1);
        let ang = u(&mut rng, 0.0, 360.0);
        let q = rotate(&own, mean0(&own), ang);
        let qm = mean0(&q);
        let q = settle(&q.iter().map(|&z| add(sub(z, qm), c)).collect::<Vec<_>>(), b, margin);
        let (out, wh) = detour(&q, &others, r)?;
        let Some(out) = out else { continue };
        if wh.is_empty() || !inside(&out, b, 2.0) {
            continue;
        }
        let sa = arclen(&out);
        let l = sa[sa.len() - 1];
        let base_len = length(&own_m.points);
        let mut cuts: Vec<usize> = vec![0, out.len() - 1];
        for &(_, s0, s1) in &wh {
            for v in [s0, s1] {
                cuts.push(sa.partition_point(|&x| x < v).min(out.len() - 1));
            }
        }
        cuts.sort_unstable();
        cuts.dedup();
        let lid = rctx.dst;
        let mut marks = Vec::new();
        for wv in cuts.windows(2) {
            let (a, bb) = (wv[0], wv[1]);
            if bb < a + 1 {
                continue;
            }
            let mid = sa[(a + bb) / 2];
            let heard = wh.iter().any(|&(_, s0, s1)| s0 <= mid && mid <= s1);
            let mut meta = vec![("mid", Value::from(format!("{lid}:0"))), ("mid_s0", Value::from(sa[a])), ("listen", Value::from("refuse"))];
            if heard {
                if let Some(c) = &colour {
                    meta.push(("own_pen", json!({"colour": c})));
                    meta.push(("heard", Value::Bool(true)));
                }
            }
            marks.push(piece(&own_m, &out[a..=bb], sa[a] / l * base_len, sa[bb] / l * base_len, meta));
        }
        if colour.is_none() {
            marks = vec![piece(&own_m, &out, 0.0, base_len, vec![("mid", Value::from(format!("{lid}:0"))), ("mid_s0", Value::from(0.0)),
                                                                   ("listen", Value::from("refuse"))])];
        }
        let events = wh.iter().map(|&(a, s0, s1)| {
            let mut e = ev("refuse");
            e.insert("at".into(), json!([a.0, a.1]));
            e.insert("s".into(), json!([s0, s1]));
            e.insert("halo_mm".into(), Value::from(pyfloat::round_ndigits(r, 2)));
            e.insert("detours".into(), Value::from(wh.len()));
            e.insert("attempt".into(), Value::from(attempt));
            e
        }).collect();
        return Ok(RelOut { dst: Some(marks), src: None, events });
    }
    Ok(unplaced("no crossing placement whose detours resolve", dst))
}

// ---------------------------------------------------------------------------
// later small layers
// ---------------------------------------------------------------------------

/// `_echo_spot(rctx, gc, B, rng, dist)`.
fn echo_spot(rctx: &RCtx, gc: Pt, b: [f64; 4], rng: &mut Rng, dist: (f64, f64)) -> Option<Pt> {
    let cell = 2.0;
    let occ = raster(&ground_lines(rctx, &[rctx.dst]), rctx.frame, cell);
    let d = occ.edt(cell);
    let (ny, nx) = (occ.ny, occ.nx);
    let mut best = (f64::NEG_INFINITY, 0usize);
    for j in 0..ny * nx {
        let (yy, xx) = (j / nx, j % nx);
        let (cx, cy) = ((xx as f64 + 0.5) * cell, (yy as f64 + 0.5) * cell);
        let m4 = |a: f64, b2: f64| if a <= b2 || a.is_nan() { a } else { b2 };
        let edge = m4(m4(m4(cx - b[0], cy - b[1]), b[2] - cx), b[3] - cy);
        let dd = npmath::hypot(cx - gc.0, cy - gc.1);
        let ok = dd > dist.0 && dd < dist.1 && edge > 16.0 && d[j] > 6.0 && d[j] < 16.0;
        let r = rng.random();
        let sc = if ok { d[j] + r * 3.0 } else { -1.0 };
        if sc > best.0 {
            best = (sc, j);
        }
    }
    if best.0 < 0.0 {
        return None;
    }
    let j = best.1;
    Some((((j % nx) as f64 + 0.5) * cell, ((j / nx) as f64 + 0.5) * cell))
}

fn echo(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let mut rng = rctx.rng(&[Tag::Str("echo")]);
    let b = bounds_of(rctx, p);
    let margin = fp(p, "margin");
    let Some((full, first)) = longest_line(src) else { return Ok(unplaced("no source line", dst)) };
    let s_line = &full.points;
    let (l0, l1) = pair(p, "len_mm");
    let Some((a, bb)) = pick_gesture(&mut rng, s_line, l0, l1, false, None) else {
        return Ok(unplaced("no gesture with character on the source", dst));
    };
    let g = &s_line[a..=bb];
    let gc = mean0(g);
    let Some(spot) = echo_spot(rctx, gc, b, &mut rng, pair(p, "dist_mm")) else {
        return Ok(unplaced("no fringe to land on (never a lone mark in the blank)", dst));
    };
    let reps = [1, 2, 3][pick_p(&mut rng, &[0.25, 0.45, 0.3])];
    let (lo, hi) = bbox(g);
    let ptp = |lo: Pt, hi: Pt| { let (a, b2) = (hi.0 - lo.0, hi.1 - lo.1); if b2 > a { b2 } else { a } };
    let size = pyfloat::max(ptp(lo, hi), 1e-9);
    let lo_k = pyfloat::min(28.0 / size, 1.0);
    let x = u(&mut rng, 0.75, 1.0);
    let k0 = { let v = if x < lo_k { lo_k } else { x }; if v > 1.0 { 1.0 } else { v } };
    let ang = u(&mut rng, -25.0, 25.0);
    let s0 = pyfloat::cos(pyfloat::radians(u(&mut rng, 0.0, 360.0)));
    let one = 1.0 - pyfloat::pow(s0, 2.0);
    let sgn = [-1.0, 1.0][rng.integers(2) as usize];
    let step_dir = (s0, (if 0.0 > one { 0.0 } else { one }).sqrt() * sgn);
    let (mut pos, mut k) = (spot, k0);
    let mut lines: Vec<Vec<Pt>> = Vec::new();
    for _ in 0..reps {
        let z: Vec<Pt> = g.iter().map(|&q| ((q.0 - gc.0) * k, (q.1 - gc.1) * k)).collect();
        let q: Vec<Pt> = rotate(&z, (0.0, 0.0), ang).into_iter().map(|q| add(q, pos)).collect();
        if !inside(&q, b, margin) {
            break;
        }
        let (ql, qh) = bbox(&q);
        let st = ptp(ql, qh) * 0.75 + 3.0;
        lines.push(q);
        pos = (pos.0 + step_dir.0 * st, pos.1 + step_dir.1 * st);
        k *= u(&mut rng, 0.7, 0.82);
        if k * size < 20.0 {
            break;
        }
    }
    if lines.is_empty() {
        return Ok(unplaced("the echo would leave the paper", dst));
    }
    let (s0, s1) = (a as f64 * STEP, bb as f64 * STEP);
    let lid = rctx.dst;
    let out: Vec<M> = lines.iter().enumerate().map(|(j, q)| piece(&full, q, s0, s1, vec![("mid", Value::from(format!("{lid}:{j}"))),
                                                                                         ("mid_s0", Value::from(0.0)), ("listen", Value::from("echo"))])).collect();
    let mut e = ev("echo");
    e.insert("at".into(), pt(mean0(&lines[0])));
    e.insert("s".into(), json!([0.0, arclen(&lines[0]).last().copied().unwrap_or(0.0)]));
    src_ref(&mut e, first, a, bb);
    e.insert("repeats".into(), Value::from(lines.len()));
    Ok(RelOut { dst: Some(out), src: None, events: vec![e] })
}

fn calm(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let mut rng = rctx.rng(&[Tag::Str("calm")]);
    let b = bounds_of(rctx, p);
    let margin = fp(p, "margin");
    let Some((full, first)) = longest_line(src) else { return Ok(unplaced("no source line", dst)) };
    let s_line = &full.points;
    let (l0, l1) = pair(p, "len_mm");
    let Some((a, bb)) = pick_gesture(&mut rng, s_line, l0, l1, true, None) else {
        return Ok(unplaced("no open gesture on the source", dst));
    };
    let g = &s_line[a..=bb];
    let (g0, g1) = pair(p, "gain");
    let gain = u(&mut rng, g0, g1);
    let q = push0(g, gain, 1.0);
    let q = resample(&similar_to(&q, g[0], g[g.len() - 1]), STEP);
    if !inside(&q, b, margin) {
        return Ok(unplaced("the calm line would leave the paper", dst));
    }
    let m = piece(&full, &q, a as f64 * STEP, bb as f64 * STEP, vec![("mid", Value::from(format!("{}:0", rctx.dst))), ("mid_s0", Value::from(0.0)),
                                                                     ("listen", Value::from("calm"))]);
    let mut e = ev("calm");
    e.insert("at".into(), pt(q[q.len() / 2]));
    e.insert("s".into(), json!([0.0, arclen(&q).last().copied().unwrap_or(0.0)]));
    src_ref(&mut e, first, a, bb);
    Ok(RelOut { dst: Some(vec![m]), src: None, events: vec![e] })
}

fn nest(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let mut rng = rctx.rng(&[Tag::Str("nest")]);
    let cell = 1.0;
    let Some((full, first)) = longest_line(src) else { return Ok(unplaced("no source line", dst)) };
    let lines: Vec<Vec<Pt>> = src.iter().filter(|m| m.points.len() > 1).map(|m| m.points.clone()).collect();
    let occ = raster(&lines, rctx.frame, cell);
    let d = occ.edt(cell);
    let (ny, nx) = (occ.ny, occ.nx);
    let (c0, c1) = pair(p, "crook_mm");
    let cand: Vec<(usize, usize)> = (0..ny * nx).filter(|&j| d[j] > c0 && d[j] < c1).map(|j| (j / nx, j % nx)).collect();
    if cand.is_empty() {
        return Ok(unplaced("the source encloses no crook", dst));
    }
    let order = rng.permutation(cand.len());
    let angs = npmath::linspace_open(0.0, 2.0 * std::f64::consts::PI, 12);
    let cs: Vec<(f64, f64)> = angs.iter().map(|&a| (pyfloat::cos(a), pyfloat::sin(a))).collect();
    let mut best: Option<(f64, Pt)> = None;
    for &j in order.iter().take(600) {
        let (y, x) = cand[j];
        let r = d[y * nx + x];
        if best.is_some_and(|bb| r <= bb.0) {
            continue;
        }
        let ts = super::kitpros::arange(r, 3.2 * r, cell);
        let mut hits = 0;
        for &(ca, sa) in &cs {
            for &t in &ts {
                let xx = (x as f64 + ca * t / cell) as i64;
                let yy = (y as f64 + sa * t / cell) as i64;
                if !(0 <= xx && xx < nx as i64 && 0 <= yy && yy < ny as i64) {
                    break;
                }
                if occ.occ[yy as usize * nx + xx as usize] {
                    hits += 1;
                    break;
                }
            }
        }
        if hits >= 9 {
            best = Some((r, ((x as f64 + 0.5) * cell, (y as f64 + 0.5) * cell)));
        }
    }
    let Some((r, c)) = best else { return Ok(unplaced("the source encloses no crook", dst)) };
    let s_line = &full.points;
    let (l0, l1) = pair(p, "len_mm");
    let Some((a, bb)) = pick_gesture(&mut rng, s_line, l0, l1, false, None) else {
        return Ok(unplaced("no gesture with character on the source", dst));
    };
    let g = &s_line[a..=bb];
    let gm = mean0(g);
    let mut mx = f64::NEG_INFINITY;
    for &q in g {
        let (dx, dy) = (q.0 - gm.0, q.1 - gm.1);
        let v = (dx * dx + dy * dy).sqrt();
        if v > mx || v.is_nan() {
            mx = v;
        }
    }
    let k = 0.62 * r / pyfloat::max(mx, 1e-9);
    let z: Vec<Pt> = g.iter().map(|&q| ((q.0 - gm.0) * k, (q.1 - gm.1) * k)).collect();
    let ang = u(&mut rng, 0.0, 360.0);
    let q: Vec<Pt> = rotate(&z, (0.0, 0.0), ang).into_iter().map(|q| add(q, c)).collect();
    let m = piece(&full, &q, a as f64 * STEP, bb as f64 * STEP, vec![("mid", Value::from(format!("{}:0", rctx.dst))), ("mid_s0", Value::from(0.0)),
                                                                     ("listen", Value::from("nest"))]);
    let mut e = ev("nest");
    e.insert("at".into(), pt(c));
    e.insert("s".into(), json!([0.0, arclen(&q).last().copied().unwrap_or(0.0)]));
    src_ref(&mut e, first, a, bb);
    Ok(RelOut { dst: Some(vec![m]), src: None, events: vec![e] })
}

fn bind(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let mut rng = rctx.rng(&[Tag::Str("bind")]);
    let b = bounds_of(rctx, p);
    let margin = fp(p, "margin");
    let mut ids: Vec<String> = Vec::new();
    let mut by: HashMap<String, Vec<M>> = HashMap::new();
    for m in src {
        let k = match sget(m, "score_layer") {
            Some(Value::String(s)) => s.clone(),
            Some(v) => v.to_string(),
            None => String::new(),
        };
        if !by.contains_key(&k) {
            ids.push(k.clone());
        }
        by.entry(k).or_default().push(m.clone());
    }
    if ids.len() < 2 {
        return Ok(unplaced("needs two layers to bind", dst));
    }
    let (la, lb) = (longest_line(&by[&ids[0]]), longest_line(&by[&ids[1]]));
    let (Some((la, _)), Some((lb, _))) = (la, lb) else { return Ok(unplaced("a bound layer has no line", dst)) };
    if la.points.len() < 9 || lb.points.len() < 9 {
        return Ok(unplaced("a bound layer has no line", dst));
    }
    let (pa, pb) = (&la.points, &lb.points);
    let (na, nb) = (pa.len(), pb.len());
    let (d0, d1) = pair(p, "dist_mm");
    let nrm = |v: Pt| accel::norm(&[v.0, v.1]);
    let mut best: Option<(f64, Pt, Pt, Pt, Pt)> = None;
    for (ea, ta) in [(pa[na - 1], sub(pa[na - 1], pa[na - 8])), (pa[0], sub(pa[0], pa[7]))] {
        for (sb, tb) in [(pb[0], sub(pb[7], pb[0])), (pb[nb - 1], sub(pb[nb - 8], pb[nb - 1]))] {
            let dist = nrm(sub(sb, ea));
            if d0 <= dist && dist <= d1 && best.as_ref().is_none_or(|bb| dist < bb.0) {
                best = Some((dist, ea, ta, sb, tb));
            }
        }
    }
    let Some((dist, p0, t0, p1, t1)) = best else { return Ok(unplaced("the two layers' ends are too near or too far", dst)) };
    let n0 = pyfloat::max(nrm(t0), 1e-9);
    let t0 = (t0.0 / n0, t0.1 / n0);
    let n1 = pyfloat::max(nrm(t1), 1e-9);
    let t1 = (t1.0 / n1, t1.1 / n1);
    let hh = dist * u(&mut rng, 0.35, 0.6);
    let num = (pyfloat::int(dist * 3.0 / STEP)).max(20) as usize;
    let us = npmath::linspace(0.0, 1.0, num);
    let q: Vec<Pt> = us.iter().map(|&x| {
        let u3 = pyfloat::pow(x, 3.0);
        let u2 = x * x;
        let a_ = (2.0 * u3 - 3.0 * u2) + 1.0;
        let b_ = ((u3 - 2.0 * u2) + x) * hh;
        let c_ = -2.0 * u3 + 3.0 * u2;
        let d_ = (u3 - u2) * hh;
        let f = |p0: f64, t0: f64, p1: f64, t1: f64| ((a_ * p0 + (b_ * t0) * 3.0) + c_ * p1) + (d_ * t1) * 3.0;
        (f(p0.0, t0.0, p1.0, t1.0), f(p0.1, t0.1, p1.1, t1.1))
    }).collect();
    let q = resample(&q, STEP);
    if !inside(&q, b, margin) {
        return Ok(unplaced("the ligature would leave the paper", dst));
    }
    let mid = q.len() / 2;
    let sq = arclen(&q);
    let base_len = length(&la.points);
    let second = sp(p, "second");
    let colour = if second == "src" { main_colour(&by[&ids[1]]) } else { Some(second.to_string()) }.filter(|c| !c.is_empty());
    let lid = rctx.dst;
    let mut halves = vec![piece(&la, &q[..=mid], 0.0, base_len * 0.5, vec![("mid", Value::from(format!("{lid}:0"))), ("listen", Value::from("bind")),
                                                                         ("mid_s0", Value::from(0.0))])];
    let mut m1 = vec![("mid", Value::from(format!("{lid}:0"))), ("listen", Value::from("bind")), ("mid_s0", Value::from(sq[mid]))];
    if let Some(c) = &colour {
        m1.push(("own_pen", json!({"colour": c})));
    }
    halves.push(piece(&la, &q[mid..], base_len * 0.5, base_len, m1));
    let mut e = ev("bind");
    e.insert("at".into(), pt(q[mid]));
    e.insert("s".into(), json!([0.0, sq[sq.len() - 1]]));
    e.insert("from".into(), Value::from(ids[0].clone()));
    e.insert("to".into(), Value::from(ids[1].clone()));
    Ok(RelOut { dst: Some(halves), src: None, events: vec![e] })
}

// ---------------------------------------------------------------------------
// the void
// ---------------------------------------------------------------------------

/// `shapely.contains_xy(Polygon(poly), xs, ys)`.
fn contains_xy(g: &Geom, pts: &[Pt]) -> Result<Vec<bool>, String> {
    pts.iter().map(|&(x, y)| g.contains(&Geom::point(x, y))).collect()
}

/// `_inside_intervals(m, poly)`.
fn inside_intervals(m: &Mark, g: &Geom) -> Result<Vec<(f64, f64)>, String> {
    let s = arclength(&m.points);
    if s.len() < 2 || s[s.len() - 1] <= 0.0 {
        return Ok(Vec::new());
    }
    let l = s[s.len() - 1];
    let n = pyfloat::int(l / 0.25).max(2) as usize;
    let t = npmath::linspace(0.0, l, n + 1);
    let xs = npmath::interp(&t, &s, &m.points.iter().map(|p| p.0).collect::<Vec<_>>());
    let ys = npmath::interp(&t, &s, &m.points.iter().map(|p| p.1).collect::<Vec<_>>());
    let pts: Vec<Pt> = xs.into_iter().zip(ys).collect();
    let ins = contains_xy(g, &pts)?;
    let mut out = Vec::new();
    let mut i = 0;
    while i < ins.len() {
        if !ins[i] {
            i += 1;
            continue;
        }
        let a = i;
        while i < ins.len() && ins[i] {
            i += 1;
        }
        let bb = i - 1;
        let lo = if a == 0 { 0.0 } else { (t[a - 1] + t[a]) / 2.0 };
        let hi = if bb == t.len() - 1 { l } else { (t[bb] + t[bb + 1]) / 2.0 };
        out.push((lo, hi));
    }
    Ok(out)
}

fn mask(rctx: &RCtx, dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let flat: Vec<f64> = p.get("polygon").and_then(Value::as_array).map(|a| a.iter().map(|v| v.as_f64().unwrap()).collect()).unwrap_or_default();
    if flat.len() < 6 || flat.len() % 2 == 1 || dst.is_empty() {
        return Ok(RelOut::default());
    }
    let poly: Vec<Pt> = flat.chunks(2).map(|c| (c[0], c[1])).collect();
    let mut ring = poly.clone();
    if ring[0] != ring[ring.len() - 1] {
        ring.push(ring[0]);
    }
    let mut g = Geom::polygon(&ring)?;
    g.prepare();
    let before = match (rctx.ground.index(rctx.dst), rctx.ground.index(rctx.src)) {
        (Some(d), Some(s)) => d < s,
        _ => true,
    };
    let flipped = sp(p, "flip").split(',').map(str::trim).filter(|v| !v.is_empty()).any(|v| v == rctx.dst);
    let respect = before != flipped;
    let mut hit: HashMap<usize, Vec<(f64, f64)>> = HashMap::new();
    for (i, m) in dst.iter().enumerate() {
        let v = inside_intervals(m, &g)?;
        if !v.is_empty() {
            hit.insert(i, v);
        }
    }
    if hit.is_empty() {
        return Ok(RelOut::default());
    }
    // `at`: the mean of the hit marks' points strictly inside the void, else of the polygon's points
    let mut keys: Vec<usize> = hit.keys().copied().collect();
    keys.sort_unstable();
    let pts: Vec<Pt> = keys.iter().flat_map(|&i| dst[i].points.iter().copied()).collect();
    let inside: Vec<Pt> = pts.iter().copied().zip(contains_xy(&g, &pts)?).filter(|(_, k)| *k).map(|(q, _)| q).collect();
    let at = if inside.is_empty() { mean0(&poly) } else { mean0(&inside) };
    if !respect {
        let mut e = ev("ignore");
        e.insert("at".into(), json!([at.0, at.1]));
        return Ok(RelOut { dst: None, src: None, events: vec![e] });
    }
    let min_stub = fp(p, "min_stub");
    let mut out = Vec::new();
    for (i, m) in dst.iter().enumerate() {
        let Some(iv) = hit.get(&i) else {
            out.push(m.clone());
            continue;
        };
        let whole = length(&m.points);
        for pc in cut(m, iv, min_stub) {
            let l = length(&pc.points);
            if l >= min_stub || (l - whole).abs() < 1e-9 {
                out.push(pc);
            }
        }
    }
    let mut e = ev("mask");
    e.insert("at".into(), json!([at.0, at.1]));
    e.insert("pieces_in".into(), Value::from(hit.len()));
    Ok(RelOut { dst: Some(out), src: None, events: vec![e] })
}
