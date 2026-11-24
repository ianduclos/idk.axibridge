//! `_synthesis/kit/relations_ccolour.py`: the relations of the `ccolour` and `arch` writers. Geometry
//! (grow): `paste`, `answer`, `catch`, `cover`, `steer`, `flicker`; pens (contact): `carry`, `ride`,
//! `reverse`, `contain`, `spill`, `touch`, `cover_cut`.
//!
//! The geometry is the arrangers' (`kitplay.rs`: found_play's walk, entry, exit motif, densest, the
//! answer's bridge; `kitarch.rs`: steer, turns, tokens, settle; `kitfound.rs`: clip_rect, rect_polygon,
//! cover_polygon), opened `pub(crate)` as the Python imports them, never copied. What is the relations'
//! own is ported here: the lent runs (`_take`, `_stretch`, `_apply_spans`), the ground read at play time
//! (`_nearest_layer`, `_code_runs`, `_poly_intervals`), and the score meta they write (`own_pen`, `lent`,
//! `lent_ev`, `found_kind`, `text`, `cover`, `caught`, `heard`, `answers`, ...), kept in the mark's
//! score meta (`synth::sget` / `with_meta`).

use std::collections::{BTreeMap, HashMap};
use std::sync::Arc;

use serde_json::{json, Map, Value};

use crate::geom::poly::{Geom, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::kit::{Mark, Tag};
use super::kitfound::{arclen, rect_polygon, resample, tangents};
use super::kitnib::{arclength, length, remap};
use super::nprandom::Rng;
use super::synrel::{cut, fp, Grid};
use super::synth::{ev, mid_s0, sget, truthy, with_meta, RCtx, RelOut, M};
use super::{accel, npmath};

pub const PORTED: &[&str] = &["paste", "answer", "catch", "cover", "cover_cut", "carry", "ride", "reverse", "contain", "spill",
                              "touch", "steer", "flicker"];
const UNSEEN: &str = "unseen";

pub fn call(kind: &str, rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    match kind {
        "paste" => paste(rctx, src, dst, p),
        "answer" => answer(rctx, src, dst, p),
        "catch" => catch(rctx, src, dst, p),
        "cover" => cover(rctx, src, dst, p),
        "cover_cut" => cover_cut(rctx, src, dst, p),
        "carry" => carry(rctx, src, dst, p),
        "ride" => ride(rctx, src, dst, p),
        "reverse" => reverse(rctx, src, dst, p),
        "contain" => stain(rctx, src, dst, p, false),
        "spill" => stain(rctx, src, dst, p, true),
        "touch" => touch(rctx, src, dst, p),
        "steer" => steer(rctx, src, dst, p),
        "flicker" => flicker(rctx, src, dst, p),
        other => Err(format!("{}relation {other:?}", super::synth::NOT_PORTED)),
    }
}

// ---------------------------------------------------------------------------
// small helpers
// ---------------------------------------------------------------------------

fn floats(p: &Map<String, Value>, k: &str) -> Vec<f64> {
    p.get(k).and_then(Value::as_array).map(|a| a.iter().filter_map(Value::as_f64).collect()).unwrap_or_default()
}

fn sp<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap_or("")
}

fn bp(p: &Map<String, Value>, k: &str) -> bool {
    p.get(k).is_some_and(truthy)
}

fn ip(p: &Map<String, Value>, k: &str) -> i64 {
    p[k].as_i64().unwrap_or_else(|| p[k].as_f64().unwrap() as i64)
}

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

fn norm(v: Pt) -> f64 {
    accel::norm(&[v.0, v.1])
}

fn pt(p: Pt) -> Value {
    json!([p.0, p.1])
}

fn set_of(s: &str) -> Vec<String> {
    s.split(',').map(|r| r.trim().to_string()).filter(|r| !r.is_empty()).collect()
}

/// The score meta string at `k` ("" when absent or not a string).
fn mstr<'a>(m: &'a Mark, k: &str) -> Option<&'a str> {
    sget(m, k).and_then(Value::as_str)
}

fn role(m: &Mark) -> Option<&str> {
    mstr(m, "of_role").or(m.meta.of_role)
}

fn is_text(m: &Mark) -> bool {
    sget(m, "text").map(truthy).unwrap_or(m.meta.text)
}

/// `str(m.meta.get("score_layer", m.meta.get("layer", "?")))`.
fn layer_of(m: &Mark) -> String {
    match sget(m, "score_layer").or_else(|| sget(m, "layer")) {
        Some(Value::String(s)) => s.clone(),
        Some(v) => v.to_string(),
        None => "?".into(),
    }
}

/// `_groups(marks)`: marks by score layer, in order of first appearance.
fn groups(marks: &[M]) -> Vec<(String, Vec<M>)> {
    let mut out: Vec<(String, Vec<M>)> = Vec::new();
    for m in marks {
        let k = layer_of(m);
        match out.iter_mut().find(|(g, _)| *g == k) {
            Some((_, v)) => v.push(m.clone()),
            None => out.push((k, vec![m.clone()])),
        }
    }
    out
}

/// The channel names a Python mark carries beyond the four required ones (`age` among them).
fn extra_channels(m: &Mark) -> Vec<String> {
    let mut v: Vec<String> = m.ch.keys().filter(|k| !["r", "phi", "W", "M"].contains(&k.as_str())).cloned().collect();
    if m.age.is_some() {
        v.push("age".into());
    }
    v
}

/// `_need(*groups)`: the channels every mark carries (beyond the required four, which every mark has).
fn need(groups: &[&[M]]) -> Vec<String> {
    let mut it = groups.iter().flat_map(|g| g.iter());
    let Some(first) = it.next() else { return Vec::new() };
    let mut out = extra_channels(first);
    for m in it {
        let e = extra_channels(m);
        out.retain(|k| e.contains(k));
    }
    out
}

/// `Mark(points, _fill(ch, n, need), meta)`: a fresh mark (fresh meta) with channels `ch`, and every
/// needed channel it lacks at its default (0.0 beyond the required four).
fn fresh(points: Vec<Pt>, ch: BTreeMap<String, Vec<f64>>, need: &[String], meta: &[(&str, Value)]) -> M {
    let n = points.len();
    let mut m = Mark::new(points);
    m.ch = ch;
    for k in need {
        if k == "age" {
            m.age = Some(vec![0.0; n]);
        } else if !m.ch.contains_key(k) {
            m.ch.insert(k.clone(), vec![0.0; n]);
        }
    }
    let kv: Vec<(&str, Option<Value>)> = meta.iter().map(|(k, v)| (*k, Some(v.clone()))).collect();
    Arc::new(with_meta(m, &kv))
}

/// `_ink(m)`: own pen, else the layer's, else black.
fn ink_of(m: &Mark) -> String {
    sget(m, "own_pen").and_then(|o| o.get("colour")).filter(|v| truthy(v)).and_then(Value::as_str)
        .or_else(|| mstr(m, "colour").filter(|s| !s.is_empty())).unwrap_or("black").to_string()
}

/// `_lend_map(text)`.
fn lend_map(text: &str) -> HashMap<String, String> {
    let mut out = HashMap::new();
    for part in text.split(',') {
        if let Some((k, v)) = part.split_once('=') {
            out.insert(k.trim().to_string(), v.trim().to_string());
        }
    }
    out
}

/// `_lend_of(lid, marks, lend)`.
fn lend_of(lid: &str, marks: &[M], lend: &HashMap<String, String>) -> String {
    if let Some(v) = lend.get(lid).filter(|v| !v.is_empty()) {
        return v.clone();
    }
    marks.first().and_then(|m| mstr(m, "colour")).filter(|s| !s.is_empty()).unwrap_or("black").to_string()
}

fn colour_of(m: &Mark) -> Option<String> {
    sget(m, "colour").and_then(Value::as_str).map(str::to_string)
}

/// `_box(v, rctx, inset)`.
fn boxed(v: &[f64], rctx: &RCtx, inset: f64) -> [f64; 4] {
    if v.len() >= 4 {
        return [v[0], v[1], v[2], v[3]];
    }
    let [w, h] = rctx.frame;
    [inset, inset, w - 2.0 * inset, h - 2.0 * inset]
}

fn interp1(x: f64, s: &[f64], v: &[f64]) -> f64 {
    npmath::interp(&[x], s, v)[0]
}

fn at_s(m: &Mark, s: &[f64], a: f64) -> Value {
    let xs: Vec<f64> = m.points.iter().map(|p| p.0).collect();
    let ys: Vec<f64> = m.points.iter().map(|p| p.1).collect();
    json!([interp1(a, s, &xs), interp1(a, s, &ys)])
}

/// `_piece(m, s, a, b, meta)`.
fn piece(m: &M, s: &[f64], a: f64, b: f64, meta: Option<&Map<String, Value>>) -> M {
    let mut sn = vec![a];
    sn.extend(s.iter().copied().filter(|&v| v > a + 1e-9 && v < b - 1e-9));
    sn.push(b);
    let mut kv: Vec<(&str, Option<Value>)> = meta.map(|md| md.iter().map(|(k, v)| (k.as_str(), Some(v.clone()))).collect()).unwrap_or_default();
    let ms0;
    if sget(m, "mid").is_some() {
        ms0 = Value::from(mid_s0(m) + a);
        kv.retain(|(k, _)| *k != "mid_s0");
        kv.push(("mid_s0", Some(ms0)));
    }
    Arc::new(with_meta(remap(m, &sn), &kv))
}

/// `arrangers_ccolour.LEGEND`: the round-13 diagnostic map's pen per code.
fn legend_pen(c: i64) -> &'static str {
    match c {
        1 => "orange",
        5 => "green",
        6 => "cyan",
        7 => "blue",
        8 => "red",
        9 => "purple",
        10 => "magenta",
        _ => "black",
    }
}

/// `_apply_spans(m, spans)`: m split at arc-length spans, the spans' pieces taking their meta.
fn apply_spans(m: &M, spans: &[(f64, f64, Map<String, Value>)]) -> Vec<M> {
    if spans.is_empty() {
        return vec![m.clone()];
    }
    let s = arclength(&m.points);
    let l = s[s.len() - 1];
    let mut sorted: Vec<&(f64, f64, Map<String, Value>)> = spans.iter().collect();
    sorted.sort_by(|x, y| x.0.total_cmp(&y.0));
    let (mut out, mut x) = (Vec::new(), 0.0);
    for (a, b, md) in sorted {
        let (a, b) = (pyfloat::max(*a, x), pyfloat::min(*b, l));
        if b - a < 1e-6 {
            continue;
        }
        if a - x > 1e-6 {
            out.push(piece(m, &s, x, a, None));
        }
        out.push(piece(m, &s, a, b, Some(md)));
        x = b;
    }
    if l - x > 1e-6 {
        out.push(piece(m, &s, x, l, None));
    }
    out.into_iter().filter(|p| p.points.len() >= 2).collect()
}

/// `_lent_meta(m, colour, kind, ev)`.
fn lent_meta(m: &Mark, colour: &str, kind: &str, evn: &str) -> Map<String, Value> {
    let mut own = sget(m, "own_pen").and_then(Value::as_object).cloned().unwrap_or_default();
    own.insert("colour".into(), Value::from(colour));
    let mut md = Map::new();
    md.insert("own_pen".into(), Value::Object(own));
    md.insert("lent".into(), Value::from(kind));
    md.insert("lent_ev".into(), Value::from(evn));
    md
}

/// `_events_on(marks)`.
fn events_on(marks: &[M]) -> i64 {
    let mut seen: Vec<String> = Vec::new();
    for m in marks {
        if let Some(v) = sget(m, "lent_ev").filter(|v| truthy(v)) {
            let k = v.to_string();
            if !seen.contains(&k) {
                seen.push(k);
            }
        }
    }
    seen.len() as i64
}

struct Lp {
    p: f64,
    per_line: i64,
    min_run: f64,
    p_lie: f64,
    lie_mm: f64,
    p_end: f64,
}

fn lend_params(kw: &Map<String, Value>) -> Lp {
    Lp { p: fp(kw, "p"), per_line: ip(kw, "per_line"), min_run: fp(kw, "min_run"), p_lie: fp(kw, "p_lie"),
         lie_mm: fp(kw, "lie_mm"), p_end: fp(kw, "p_end") }
}

/// `_stretch(rng, s, a_s, b_s, ...)`: (a, b, lie).
fn stretch(rng: &mut Rng, s: &[f64], mut a_s: f64, mut b_s: f64, always_lie: bool, lp: &Lp, may_end: bool) -> (f64, f64, String) {
    let l = s[s.len() - 1];
    let mut lie = "none".to_string();
    let r = rng.random();
    if always_lie || r < lp.p_lie {
        let z = rng.normal(pyfloat::max(lp.lie_mm, 1.0).ln(), 0.5).exp();
        let extra = if z < 8.0 { 8.0 } else if z > 400.0 { 400.0 } else { z };
        b_s = pyfloat::min(l, b_s + extra);
        lie = format!("{} mm", pyfloat::round(extra));
    }
    if may_end && rng.random() < lp.p_end {
        b_s = l;
        lie = "to the end".into();
    }
    if b_s - a_s < lp.min_run {
        b_s = pyfloat::min(l, a_s + lp.min_run);
        if b_s - a_s < lp.min_run {
            a_s = pyfloat::max(0.0, b_s - lp.min_run);
        }
    }
    (a_s, b_s, lie)
}

/// One candidate stretch: (mark index, a_s, b_s, colour, extra event fields).
type Cand = (usize, f64, f64, String, Vec<(&'static str, Value)>);

/// `_take(rctx, cands, marks, kind, lp)`: the new marks and events, or None when nothing fired.
fn take(rctx: &RCtx, cands: Vec<Cand>, marks: &[M], kind: &str, lp: &Lp, always_lie: bool, may_end: bool)
        -> (Option<Vec<M>>, Vec<Map<String, Value>>) {
    let mut rng = rctx.rng(&[Tag::Str(kind)]);
    let mut left = rctx.remaining();
    let mut room = lp.per_line - events_on(marks);
    let mut spans: HashMap<usize, Vec<(f64, f64, Map<String, Value>)>> = HashMap::new();
    let mut events = Vec::new();
    let mut n = 0;
    for (i, a_s, b_s, colour, extra) in cands {
        let u = rng.random();
        if room <= 0 || left.is_some_and(|l| l <= 0) {
            break;
        }
        if u >= lp.p {
            continue;
        }
        let s = arclength(&marks[i].points);
        let (a2, b2, lie) = stretch(&mut rng, &s, a_s, b_s, always_lie, lp, may_end);
        if spans.get(&i).is_some_and(|v| v.iter().any(|(x, y, _)| !(b2 <= *x || a2 >= *y))) {
            continue;
        }
        let evn = format!("{}:{}>{}:{n}", rctx.rid, rctx.src, rctx.dst);
        n += 1;
        spans.entry(i).or_default().push((a2, b2, lent_meta(&marks[i], &colour, kind, &evn)));
        let mut e = ev(kind);
        e.insert("pen".into(), Value::from(colour));
        e.insert("at".into(), at_s(&marks[i], &s, a2));
        e.insert("s".into(), json!([a2, b2]));
        e.insert("mark".into(), Value::from(i));
        e.insert("lie".into(), Value::from(lie));
        for (k, v) in extra {
            e.insert(k.into(), v);
        }
        events.push(e);
        room -= 1;
        if let Some(l) = left.as_mut() {
            *l -= 1;
        }
    }
    if events.is_empty() {
        return (None, Vec::new());
    }
    let mut out = Vec::new();
    for (i, m) in marks.iter().enumerate() {
        match spans.get(&i) {
            Some(sp) => out.extend(apply_spans(m, sp)),
            None => out.push(m.clone()),
        }
    }
    (Some(out), events)
}

fn moved_to_src(events: &mut [Map<String, Value>]) {
    for e in events.iter_mut() {
        if let Some(v) = e.remove("mark") {
            e.insert("mark_src".into(), v);
        }
        if let Some(v) = e.remove("s") {
            e.insert("s_src".into(), v);
        }
    }
}

/// `_layer_tree(marks, step)`: the layer's marks resampled at `step`, as one point set.
fn layer_tree(marks: &[M], step: f64, cell: f64) -> Option<Grid> {
    let mut pts: Vec<Pt> = Vec::new();
    for m in marks {
        if m.points.len() >= 2 {
            pts.extend(resample(&m.points, step));
        }
    }
    if pts.is_empty() {
        return None;
    }
    Some(Grid::new(pts, cell))
}

/// `_nearest_layer(rctx, p, r, exclude, roles)`.
fn nearest_layer(rctx: &RCtx, p: Pt, r: f64, exclude: &[&str], roles: Option<&[&str]>) -> Option<String> {
    let (mut best, mut bd) = (None, r);
    for lid in &rctx.ground.order {
        let ms = rctx.ground.get(lid);
        if exclude.contains(&lid.as_str()) || ms.is_empty() || role(&ms[0]) == Some(UNSEEN) {
            continue;
        }
        if let Some(rs) = roles {
            if !role(&ms[0]).is_some_and(|x| rs.contains(&x)) {
                continue;
            }
        }
        let Some(t) = layer_tree(ms, 0.5, pyfloat::max(bd, 0.5)) else { continue };
        let (d, _) = t.nearest(p, bd);
        if d.is_finite() && d < bd {
            best = Some(lid.clone());
            bd = d;
        }
    }
    best
}

/// `_code_runs(marks, codes)`: [(k, mark index, a, b inclusive, code)].
fn code_runs(marks: &[M], codes: &[i64]) -> Vec<(usize, usize, usize, usize, i64)> {
    let mut out = Vec::new();
    let mut count: HashMap<i64, i64> = HashMap::new();
    let mut carry: Option<i64> = None;
    for (i, m) in marks.iter().enumerate() {
        let Some(neg) = m.ch.get("neg").filter(|_| m.points.len() >= 2) else {
            carry = None;
            continue;
        };
        let c: Vec<i64> = neg.iter().map(|&v| v as i64).collect();
        let mut cuts = vec![0usize];
        cuts.extend((1..c.len()).filter(|&j| c[j] != c[j - 1]));
        cuts.push(c.len());
        for w in cuts.windows(2) {
            let (a, b) = (w[0], w[1]);
            let code = c[a];
            if !codes.contains(&code) {
                continue;
            }
            if !(a == 0 && carry == Some(code)) {
                *count.entry(code).or_insert(-1) += 1;
            }
            out.push((count[&code] as usize, i, a, b - 1, code));
        }
        carry = Some(c[c.len() - 1]);
    }
    out
}

/// `rules._runs(flags)`: (a, b exclusive, value).
fn flag_runs(f: &[bool]) -> Vec<(usize, usize, bool)> {
    let mut out = Vec::new();
    if f.is_empty() {
        return out;
    }
    let mut a = 0;
    for i in 1..f.len() {
        if f[i] != f[i - 1] {
            out.push((a, i, f[a]));
            a = i;
        }
    }
    out.push((a, f.len(), f[a]));
    out
}

fn contains_xy(g: &Geom, pts: &[Pt]) -> Result<Vec<bool>, String> {
    pts.iter().map(|&(x, y)| g.contains(&Geom::point(x, y))).collect()
}

/// `_poly_intervals(m, poly, step)`.
fn poly_intervals(m: &Mark, g: &Geom, step: f64) -> Result<Vec<(f64, f64)>, String> {
    let l = length(&m.points);
    if l <= 0.0 {
        return Ok(Vec::new());
    }
    let n = pyfloat::int(l / step).max(2) as usize;
    let sq = npmath::linspace(0.0, l, n + 1);
    let s = arclength(&m.points);
    let xs = npmath::interp(&sq, &s, &m.points.iter().map(|p| p.0).collect::<Vec<_>>());
    let ys = npmath::interp(&sq, &s, &m.points.iter().map(|p| p.1).collect::<Vec<_>>());
    let q: Vec<Pt> = xs.into_iter().zip(ys).collect();
    let ins = contains_xy(g, &q)?;
    let mut out = Vec::new();
    for (a, b, v) in flag_runs(&ins) {
        if v {
            let s0 = if a == 0 { 0.0 } else { (sq[a - 1] + sq[a]) / 2.0 };
            let s1 = if b >= sq.len() { l } else { (sq[b - 1] + sq[b]) / 2.0 };
            out.push((s0, s1));
        }
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// paste
// ---------------------------------------------------------------------------

fn paste(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let (from_box, to) = (floats(p, "from_box"), floats(p, "to"));
    let mode = sp(p, "mode");
    if mode == "keep" || src.is_empty() || to.len() < 5 || from_box.len() < 4 {
        return Ok(RelOut::default());
    }
    let nd = need(&[src]);
    let (fx, fy, fw) = (from_box[0], from_box[1], from_box[2]);
    let (cx, cy, w, h, ang) = (to[0], to[1], to[2], to[3], to[4]);
    let k = w / pyfloat::max(fw, 1e-9);
    let bx = boxed(&floats(p, "bounds"), rctx, 5.0);
    let kind = Value::from(sp(p, "kind"));
    let (mut out, mut events): (Vec<M>, Vec<Map<String, Value>>) = (Vec::new(), Vec::new());
    if mode == "clip" {
        let rect = rect_polygon(cx, cy, w, h, ang);
        let inner = rect_polygon(bx[0] + bx[2] / 2.0, bx[1] + bx[3] / 2.0, bx[2], bx[3], 0.0);
        let (min_stub, inner_stub, text_mm) = (fp(p, "min_stub"), fp(p, "inner_stub"), fp(p, "text_mm"));
        for m in src {
            let q: Vec<Pt> = m.points.iter().map(|&(x, y)| ((x - fx) * k + (cx - w / 2.0), (y - fy) * k + (cy - h / 2.0))).collect();
            let q = super::kitrzoom::rotate(&q, (cx, cy), ang);
            for pc in super::kitfound::clip_rect(&q, &rect, min_stub)? {
                let (lo, hi) = bounds(&pc);
                let ext = norm(sub(hi, lo));
                let txt = ext < text_mm;
                let sub_pieces = if txt { vec![pc] } else { super::kitfound::clip_rect(&pc, &inner, inner_stub)? };
                for p2 in sub_pieces {
                    out.push(fresh(p2, BTreeMap::new(), &nd, &[("found_kind", kind.clone()), ("text", Value::from(txt))]));
                }
            }
        }
        let mut e = ev("pasted");
        e.insert("at".into(), json!([cx, cy]));
        e.insert("angle".into(), Value::from(ang));
        e.insert("pieces".into(), Value::from(out.len()));
        events.push(e);
    } else {
        let mut qs: Vec<Vec<Pt>> = Vec::new();
        for m in src {
            let u: Vec<Pt> = m.points.iter().map(|&(x, y)| ((x - fx) * k - w / 2.0, (y - fy) * k - h / 2.0)).collect();
            qs.push(super::kitrzoom::rotate(&u, (0.0, 0.0), ang).into_iter().map(|q| (q.0 + cx, q.1 + cy)).collect());
        }
        if qs.is_empty() {
            return Ok(RelOut::default());
        }
        let all: Vec<Pt> = qs.iter().flatten().copied().collect();
        let (lo, hi) = bounds(&all);
        let (x0, y0, bw, bh) = (bx[0], bx[1], bx[2], bx[3]);
        let fct = pyfloat::min(pyfloat::min(1.0, (bw - 4.0) / pyfloat::max(hi.0 - lo.0, 1e-9)), (bh - 4.0) / pyfloat::max(hi.1 - lo.1, 1e-9));
        let mid = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
        let qs: Vec<Vec<Pt>> = qs.into_iter().map(|q| q.into_iter().map(|z| ((z.0 - mid.0) * fct + mid.0, (z.1 - mid.1) * fct + mid.1)).collect()).collect();
        let all: Vec<Pt> = qs.iter().flatten().copied().collect();
        let (lo, hi) = bounds(&all);
        let (blo, bhi) = ((x0 + 2.0, y0 + 2.0), (x0 + bw - 2.0, y0 + bh - 2.0));
        let c0 = |v: f64| if v >= 0.0 || v.is_nan() { v } else { 0.0 };
        let shift = (c0(blo.0 - lo.0) - c0(hi.0 - bhi.0), c0(blo.1 - lo.1) - c0(hi.1 - bhi.1));
        for (m, q) in src.iter().zip(qs) {
            if q.len() >= 2 {
                let mut mm = (**m).clone();
                mm.points = q.into_iter().map(|z| (z.0 + shift.0, z.1 + shift.1)).collect();
                mm.fit = None;
                out.push(Arc::new(with_meta(mm, &[("found_kind", Some(kind.clone()))])));
            }
        }
        let mut e = ev("laid");
        e.insert("at".into(), json!([cx, cy]));
        e.insert("angle".into(), Value::from(ang));
        e.insert("shrunk".into(), Value::from(pyfloat::round_ndigits(fct, 3)));
        events.push(e);
    }
    let mut d = dst.to_vec();
    d.extend(out);
    Ok(RelOut { dst: Some(d), src: None, events })
}

fn bounds(p: &[Pt]) -> (Pt, Pt) {
    let (mut lo, mut hi) = (p[0], p[0]);
    for &(x, y) in &p[1..] {
        lo = (if x < lo.0 { x } else { lo.0 }, if y < lo.1 { y } else { lo.1 });
        hi = (if x > hi.0 { x } else { hi.0 }, if y > hi.1 { y } else { hi.1 });
    }
    (lo, hi)
}

// ---------------------------------------------------------------------------
// answer
// ---------------------------------------------------------------------------

fn answer(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    if src.is_empty() || dst.is_empty() {
        return Ok(RelOut::default());
    }
    if sp(p, "by") == "stress" {
        let lead: Vec<super::kitpros::Heard> = src.iter().map(|m| super::kitpros::Heard::of(m)).collect();
        let a = super::kitpros::Answer { listen_by: sp(p, "listen_by").into(), radius: fp(p, "radius"), answer: fp(p, "answer"),
                                         delay: fp(p, "delay"), window: fp(p, "window") };
        let (mut out, mut events) = (Vec::new(), Vec::new());
        for (i, m) in dst.iter().enumerate() {
            if m.prosody.is_none() {
                out.push(m.clone());
                continue;
            }
            let q = super::kitpros::answer_mark((**m).clone(), &lead, &a);
            out.push(Arc::new(with_meta(q, &[("chorus", Some(json!({"listens_to": rctx.src})))])));
            let mut e = ev("answer");
            e.insert("mark".into(), Value::from(i));
            e.insert("by".into(), Value::from("stress"));
            events.push(e);
        }
        return Ok(RelOut { dst: Some(out), src: None, events });
    }
    let m0 = &dst[0];
    let nd = need(&[src, dst]);
    let step = fp(p, "step");
    let mut mm = resample(&m0.points, step);
    if mm.len() < 4 {
        return Ok(RelOut::default());
    }
    let r_mm = arclen(&mm)[mm.len() - 1] / pyfloat::max(m0.meta.length_r.unwrap_or(3.0), 0.2);
    let gs = groups(src);
    let call_reach = fp(p, "call_reach");
    let mut call_id: Option<usize> = None;
    for (gi, (_, ms)) in gs.iter().enumerate().rev() {
        let e = *ms[ms.len() - 1].points.last().unwrap();
        if pyfloat::min(norm(sub(mm[0], e)), norm(sub(mm[mm.len() - 1], e))) <= call_reach {
            call_id = Some(gi);
            break;
        }
    }
    let Some(ci) = call_id else { return Ok(RelOut::default()) };
    let cid = gs[ci].0.clone();
    let mut rng = rctx.rng(&[Tag::Str("answer")]);
    let cpts: Vec<Pt> = gs[ci].1.iter().flat_map(|m| m.points.iter().copied()).collect();
    let e = cpts[cpts.len() - 1];
    if rng.random() >= fp(p, "answer_p") {
        let mut evm = ev("refuse");
        evm.insert("at".into(), pt(e));
        evm.insert("to".into(), Value::from(cid));
        return Ok(RelOut { dst: None, src: None, events: vec![evm] });
    }
    let bx = boxed(&floats(p, "box"), rctx, 0.0);
    let bd = boxed(&floats(p, "bounds"), rctx, 5.0);
    let bnds = [bd[0], bd[1], bd[0] + bd[2], bd[1] + bd[3]];
    if norm(sub(mm[mm.len() - 1], e)) < norm(sub(mm[0], e)) {
        mm.reverse();
    }
    let cp = resample(&cpts, step);
    let trace = fp(p, "trace_mm");
    let kk = pyfloat::round(pyfloat::min(trace, (cp.len() - 1) as f64 * step) / step).max(3) as usize;
    let mut tail = cp[cp.len().saturating_sub(kk + 1)..].to_vec();
    let t = tangents(&tail, 3);
    let lin = npmath::linspace(0.0, 1.0, tail.len());
    let rg = 2.0 * fp(p, "ride_gap");
    for (z, (tt, l)) in tail.iter_mut().zip(t.iter().zip(&lin)) {
        let gp = rg * (1.0 - l);
        *z = (z.0 + gp * -tt.1, z.1 + gp * tt.0);
    }
    let tip = tail[tail.len() - 1];
    let tl = t[t.len() - 1];
    let mut forward = pyfloat::min(8.0, trace / 2.0);
    for (tv, tp, l0, h0) in [(tl.0, tip.0, bnds[0], bnds[2]), (tl.1, tip.1, bnds[1], bnds[3])] {
        if tv.abs() > 1e-9 {
            let edge = if tv > 0.0 { h0 } else { l0 };
            forward = pyfloat::min(forward, pyfloat::max(0.0, 0.8 * (edge - tp) / tv));
        }
    }
    let ext = resample(&[tip, (tip.0 + tl.0 * forward, tip.1 + tl.1 * forward)], step);
    tail.extend_from_slice(&ext[1..]);
    let tend = tail[tail.len() - 1];
    let want = sub((tend.0 + tl.0 * 6.0, tend.1 + tl.1 * 6.0), mm[0]);
    if let Some(mt) = super::kitplay::shift_into(&mm, want, (bx[0], bx[1]), (bx[0] + bx[2], bx[1] + bx[3]), 1e-6) {
        mm = mt;
    }
    let br = super::kitplay::answer_bridge(tend, tl, mm[0], tangents(&mm, 3)[0], step, bnds);
    let mut pre = tail.clone();
    pre.extend(br);
    let s_pre = arclen(&pre)[pre.len() - 1];
    let mut neg = vec![10.0; pre.len()];
    neg.extend(std::iter::repeat_n(0.0, mm.len()));
    let mut pts = pre;
    pts.extend(mm);
    let mut ch = BTreeMap::new();
    ch.insert("neg".to_string(), neg);
    // {**m0.meta, "answers": ..., "R_mm": ..., "answer_info": ...}: m0's meta (typed and score) carried
    let mut mk = Mark::new(pts);
    mk.ch = ch;
    let n = mk.points.len();
    for k in &nd {
        if k == "age" {
            mk.age = Some(vec![0.0; n]);
        } else if !mk.ch.contains_key(k) {
            mk.ch.insert(k.clone(), vec![0.0; n]);
        }
    }
    mk.meta = m0.meta.clone();
    mk.part = m0.part;
    mk.prosody = m0.prosody.clone();
    let mk = with_meta(mk, &[("answers", Some(Value::from(cid.clone()))), ("R_mm", Some(Value::from(r_mm))),
                              ("answer_info", Some(json!({"answers": cid})))]);
    let mut out = vec![Arc::new(mk)];
    out.extend(dst[1..].iter().cloned());
    let mut evm = ev("answer");
    evm.insert("at".into(), pt(tail[0]));
    evm.insert("to".into(), Value::from(cid));
    evm.insert("mark".into(), Value::from(0));
    evm.insert("s".into(), json!([0.0, s_pre]));
    evm.insert("root".into(), pt(tip));
    Ok(RelOut { dst: Some(out), src: None, events: vec![evm] })
}

// ---------------------------------------------------------------------------
// cover, cover_cut
// ---------------------------------------------------------------------------

fn cover(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let fr = boxed(&floats(p, "frame_box"), rctx, 0.0);
    let o = (fr[0], fr[1]);
    let nd = need(&[src, dst]);
    let (mut found, mut made): (Vec<Vec<Pt>>, Vec<Vec<Pt>>) = (Vec::new(), Vec::new());
    for m in src {
        let q: Vec<Pt> = m.points.iter().map(|&z| sub(z, o)).collect();
        if role(m) == Some("found") { found.push(q) } else { made.push(q) }
    }
    let mut wh = floats(p, "wh");
    wh.extend([34.0, 50.0]);
    let (w, h) = (wh[0], wh[1]);
    let Some((c, _, share)) = super::kitplay::densest(&found, &made, [fr[2], fr[3]], w, h, fp(p, "margin")) else {
        return Ok(RelOut::default());
    };
    let mut rng = rctx.rng(&[Tag::Str("cover")]);
    let poly: Vec<Pt> = super::kitfound::cover_polygon(&mut rng, c, w, h, "torn", fp(p, "tilt"), None, None).into_iter()
        .map(|z| (z.0 + o.0, z.1 + o.1)).collect();
    let cuts_made = bp(p, "breaks") && share >= fp(p, "made_share");
    let mk = fresh(poly, BTreeMap::new(), &nd, &[("cover", Value::from(true)), ("cuts_made", Value::from(cuts_made))]);
    let mut d = dst.to_vec();
    d.push(mk);
    let mut e = ev(if cuts_made { "cover_break" } else { "cover" });
    e.insert("at".into(), json!([c.0 + o.0, c.1 + o.1]));
    e.insert("made_share".into(), Value::from(pyfloat::round_ndigits(share, 2)));
    Ok(RelOut { dst: Some(d), src: None, events: vec![e] })
}

fn cover_cut(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let polys: Vec<&M> = dst.iter().filter(|m| sget(m, "cover").is_some_and(truthy)).collect();
    if polys.is_empty() || src.is_empty() {
        return Ok(RelOut::default());
    }
    if !bp(p, "later") && rctx.ground.order.last().map(String::as_str) != Some(rctx.dst) {
        return Ok(RelOut::default());
    }
    let min_stub = fp(p, "min_stub");
    let cuts_made = polys.iter().any(|m| sget(m, "cuts_made").is_some_and(truthy));
    let gpolys: Vec<Geom> = polys.iter().map(|m| Geom::polygon(&m.points)).collect::<Result<_, _>>()?;
    let (mut out, mut events, mut changed) = (Vec::new(), Vec::new(), false);
    for (i, m) in src.iter().enumerate() {
        let r = role(m);
        if r != Some("found") && !(cuts_made && r == Some("made")) {
            out.push(m.clone());
            continue;
        }
        if is_text(m) {
            let ls = Geom::line_string(&m.points)?;
            let mut hit = false;
            for g in &gpolys {
                if ls.intersects_plain(g)? {
                    hit = true;
                    break;
                }
            }
            if hit {
                changed = true;
                let mut e = ev("cut");
                e.insert("mark_src".into(), Value::from(i));
                e.insert("at".into(), pt(m.points[0]));
                e.insert("whole".into(), Value::from(true));
                events.push(e);
                continue;
            }
            out.push(m.clone());
            continue;
        }
        let mut iv: Vec<(f64, f64)> = Vec::new();
        for g in &gpolys {
            iv.extend(poly_intervals(m, g, 0.2)?);
        }
        if iv.is_empty() {
            out.push(m.clone());
            continue;
        }
        changed = true;
        let ml = length(&m.points);
        out.extend(cut(m, &iv, min_stub).into_iter().filter(|q| length(&q.points) >= pyfloat::min(min_stub, ml)));
        let (a, b) = iv[0];
        let s = arclength(&m.points);
        let mut e = ev("cut");
        e.insert("mark_src".into(), Value::from(i));
        e.insert("s_src".into(), json!([a, b]));
        e.insert("at".into(), at_s(m, &s, a));
        events.push(e);
    }
    Ok(if changed { RelOut { dst: None, src: Some(out), events } } else { RelOut::default() })
}

// ---------------------------------------------------------------------------
// pens
// ---------------------------------------------------------------------------

const LEND_CODES: &[(&str, &[i64])] = &[("river", &[6]), ("chart", &[7, 8]), ("hand", &[9]), ("motif", &[5]), ("call", &[10])];

fn str_list(v: Option<&Value>) -> Vec<String> {
    v.and_then(Value::as_array).map(|a| a.iter().map(|x| x.as_str().map(str::to_string).unwrap_or_else(|| x.to_string())).collect())
        .unwrap_or_default()
}

fn carry(rctx: &RCtx, src: &[M], dst: &[M], kw: &Map<String, Value>) -> Result<RelOut, String> {
    if src.is_empty() || dst.is_empty() || role(&dst[0]) != Some("made") {
        return Ok(RelOut::default());
    }
    let lend = lend_map(sp(kw, "lend"));
    let s_id = rctx.src;
    let pen = lend_of(s_id, src, &lend);
    if Some(&pen) == colour_of(&dst[0]).as_ref() {
        return Ok(RelOut::default());
    }
    let what = set_of(sp(kw, "what"));
    let mut codes: Vec<i64> = what.iter().flat_map(|w| LEND_CODES.iter().find(|(k, _)| k == w).map(|(_, c)| c.to_vec()).unwrap_or_default()).collect();
    codes.sort_unstable();
    codes.dedup();
    let src_kind = if role(&src[0]) == Some("found") { mstr(&src[0], "found_kind").map(str::to_string) } else { None };
    let caught = str_list(sget(&dst[0], "caught"));
    let heard = str_list(sget(&dst[0], "heard"));
    let mut cands: Vec<Cand> = Vec::new();
    for (k, i, a, b, code) in code_runs(dst, &codes) {
        if b - a < 2 {
            continue;
        }
        let m = &dst[i];
        let (ok, why) = if code == 6 || code == 7 || code == 8 {
            (src_kind.as_deref() == Some(if code == 6 { "river" } else { "chart" }),
             if code == 6 { "carries the river".to_string() } else { "carries the chart".to_string() })
        } else if code == 9 {
            let who = if k < caught.len() { Some(caught[k].clone()) } else { heard.last().cloned() };
            (who.as_deref() == Some(s_id), format!("carries {s_id}'s hand"))
        } else if code == 5 {
            let who = mstr(m, "motif_from").filter(|s| !s.is_empty()).map(str::to_string)
                .or_else(|| nearest_layer(rctx, m.points[a], 8.0, &[rctx.dst], Some(&["found"])));
            (who.as_deref() == Some(s_id), "plays the found contour it left".to_string())
        } else {
            (mstr(m, "answers") == Some(s_id), format!("answers {s_id}"))
        };
        if ok {
            let s = arclength(&m.points);
            let wname = LEND_CODES.iter().find(|(_, cs)| cs.contains(&code)).unwrap().0;
            cands.push((i, s[a], s[b], pen.clone(), vec![("why", Value::from(why)), ("code", Value::from(code)), ("what", Value::from(wname))]));
        }
    }
    let (out, events) = take(rctx, cands, dst, "carry", &lend_params(kw), false, true);
    Ok(match out { Some(o) => RelOut { dst: Some(o), src: None, events }, None => RelOut::default() })
}

fn ride(rctx: &RCtx, src: &[M], dst: &[M], kw: &Map<String, Value>) -> Result<RelOut, String> {
    if src.is_empty() || dst.is_empty() || role(&dst[0]) != Some("made") {
        return Ok(RelOut::default());
    }
    let pen = lend_of(rctx.src, src, &lend_map(sp(kw, "lend")));
    if Some(&pen) == colour_of(&dst[0]).as_ref() {
        return Ok(RelOut::default());
    }
    let reach = fp(kw, "reach");
    let mut cands: Vec<Cand> = Vec::new();
    for (_, i, a, b, _) in code_runs(dst, &[1]) {
        if b - a < 2 {
            continue;
        }
        let m = &dst[i];
        let mid = (a + b) / 2;
        if nearest_layer(rctx, m.points[mid], reach, &[rctx.dst], None).as_deref() != Some(rctx.src) {
            continue;
        }
        let s = arclength(&m.points);
        cands.push((i, s[a], s[b], pen.clone(), vec![("why", Value::from(format!("rides {}", rctx.src)))]));
    }
    let (out, events) = take(rctx, cands, dst, "ride", &lend_params(kw), false, true);
    Ok(match out { Some(o) => RelOut { dst: Some(o), src: None, events }, None => RelOut::default() })
}

fn reverse(rctx: &RCtx, src: &[M], dst: &[M], kw: &Map<String, Value>) -> Result<RelOut, String> {
    if src.is_empty() || dst.is_empty() || role(&src[0]) != Some("found") || role(&dst[0]) != Some("made") {
        return Ok(RelOut::default());
    }
    let back = lend_of(rctx.dst, dst, &lend_map(sp(kw, "lend")));
    if Some(&back) == colour_of(&src[0]).as_ref() {
        return Ok(RelOut::default());
    }
    let (reach, near) = (fp(kw, "reach"), fp(kw, "near"));
    let mut cands: Vec<Cand> = Vec::new();
    let mut seen: Vec<(usize, usize)> = Vec::new();
    for (_, i, a, b, _) in code_runs(dst, &[1]) {
        let m = &dst[i];
        if b - a < 2 || nearest_layer(rctx, m.points[(a + b) / 2], reach, &[rctx.dst], Some(&["found"])).as_deref() != Some(rctx.src) {
            continue;
        }
        let seg = Grid::new(m.points[a..=b].to_vec(), pyfloat::max(near, 0.5));
        for (j, f) in src.iter().enumerate() {
            if f.points.len() < 2 || is_text(f) {
                continue;
            }
            let close: Vec<bool> = f.points.iter().map(|&q| seg.nearest(q, near).0 < near).collect();
            let sf = arclength(&f.points);
            for (ra, rb, v) in flag_runs(&close) {
                if v && sf[rb - 1] - sf[ra] > 4.0 && !seen.contains(&(j, ra)) {
                    seen.push((j, ra));
                    cands.push((j, sf[ra], sf[rb - 1], back.clone(),
                                vec![("why", Value::from(format!("{} takes back {}'s pen", rctx.src, rctx.dst)))]));
                }
            }
        }
    }
    cands.sort_by(|x, y| x.0.cmp(&y.0).then(x.1.total_cmp(&y.1)));
    let (out, mut events) = take(rctx, cands, src, "reverse", &lend_params(kw), false, false);
    moved_to_src(&mut events);
    Ok(match out { Some(o) => RelOut { dst: None, src: Some(o), events }, None => RelOut::default() })
}

/// `_stain(...)`: contain / spill.
fn stain(rctx: &RCtx, src: &[M], dst: &[M], kw: &Map<String, Value>, spill: bool) -> Result<RelOut, String> {
    let rect = floats(kw, "rect");
    if src.is_empty() || dst.is_empty() || rect.len() < 5 {
        return Ok(RelOut::default());
    }
    let pen = lend_of(rctx.src, src, &lend_map(sp(kw, "lend")));
    if Some(&pen) == colour_of(&dst[0]).as_ref() {
        return Ok(RelOut::default());
    }
    let g = Geom::polygon(&rect_polygon(rect[0], rect[1], rect[2], rect[3], rect[4]))?;
    let (inside_min, inside_share) = (fp(kw, "inside_min"), fp(kw, "inside_share"));
    // length_of: per mid, the summed length (a key of None groups every mark without a mid)
    let key = |m: &Mark| sget(m, "mid").map(Value::to_string).unwrap_or_default();
    let mut length_of: HashMap<String, f64> = HashMap::new();
    for m in dst {
        *length_of.entry(key(m)).or_insert(0.0) += length(&m.points);
    }
    let why = format!("stained inside the container{}", if spill { ", spills out" } else { "" });
    let mut cands: Vec<Cand> = Vec::new();
    for (i, m) in dst.iter().enumerate() {
        if m.points.len() < 2 {
            continue;
        }
        let ins = contains_xy(&g, &m.points)?;
        let s = arclength(&m.points);
        let l = length_of.get(&key(m)).copied().unwrap_or_else(|| length(&m.points));
        for (a, b, v) in flag_runs(&ins) {
            let run = s[b - 1] - s[a];
            if v && inside_min < run && run < inside_share * l {
                cands.push((i, s[a], s[b - 1], pen.clone(), vec![("why", Value::from(why.clone()))]));
            }
        }
    }
    let mut lp = lend_params(kw);
    if !spill {
        lp.p_lie = 0.0;
        lp.p_end = 0.0;
    }
    let (out, events) = take(rctx, cands, dst, if spill { "spill" } else { "contain" }, &lp, spill, true);
    Ok(match out { Some(o) => RelOut { dst: Some(o), src: None, events }, None => RelOut::default() })
}

fn touch(rctx: &RCtx, src: &[M], dst: &[M], kw: &Map<String, Value>) -> Result<RelOut, String> {
    if src.is_empty() || dst.is_empty() {
        return Ok(RelOut::default());
    }
    let roles = set_of(sp(kw, "touched"));
    let (rd, rs) = (role(&dst[0]), role(&src[0]));
    let inr = |r: Option<&str>| r.is_some_and(|x| roles.iter().any(|y| y == x));
    let (t, o, side_src, oid) = if inr(rd) && rd != rs {
        (dst, src, false, rctx.src)
    } else if inr(rs) && rd != rs {
        (src, dst, true, rctx.dst)
    } else {
        return Ok(RelOut::default());
    };
    let pen = lend_of(oid, o, &lend_map(sp(kw, "lend")));
    if Some(&pen) == colour_of(&t[0]).as_ref() {
        return Ok(RelOut::default());
    }
    let (reach, spacing) = (fp(kw, "reach"), fp(kw, "spacing"));
    let Some(tree) = layer_tree(o, 0.3, pyfloat::max(reach, 0.5)) else { return Ok(RelOut::default()) };
    let mut cands: Vec<Cand> = Vec::new();
    for (i, m) in t.iter().enumerate() {
        if m.points.len() < 2 {
            continue;
        }
        let s = arclength(&m.points);
        let mut last = -1e9;
        for j in (0..m.points.len()).step_by(4) {
            if !tree.nearest(m.points[j], reach).0.is_finite() {
                continue;
            }
            if s[j] - last < spacing {
                continue;
            }
            cands.push((i, s[j], s[j], pen.clone(), vec![("why", Value::from(format!("touches {oid} and catches its pen")))]));
            last = s[j];
        }
    }
    let (out, mut events) = take(rctx, cands, t, "touch", &lend_params(kw), true, true);
    let Some(out) = out else { return Ok(RelOut::default()) };
    if side_src {
        moved_to_src(&mut events);
        return Ok(RelOut { dst: None, src: Some(out), events });
    }
    Ok(RelOut { dst: Some(out), src: None, events })
}

// ---------------------------------------------------------------------------
// steer
// ---------------------------------------------------------------------------

fn steer(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let gs = groups(src);
    let (a, b, via, zone) = (floats(p, "a"), floats(p, "b"), floats(p, "via"), floats(p, "zone"));
    if gs.is_empty() || a.len() < 2 || b.len() < 2 {
        return Ok(RelOut::default());
    }
    let nd = need(&[src, dst]);
    let fr = boxed(&floats(p, "frame_box"), rctx, 0.0);
    let o = (fr[0], fr[1]);
    let two = zone.len() >= 5 && gs.len() >= 2;
    let zoom = fp(p, "zoom");
    let mut srcs: Vec<(Vec<f64>, Vec<(usize, usize)>)> = Vec::new();
    for (_, ms) in gs.iter().take(if two { 2 } else { 1 }) {
        // max(..., key=length): the first longest
        let mut best = &ms[0];
        let mut bl = length(&best.points);
        for m in &ms[1..] {
            let l = length(&m.points);
            if l > bl {
                best = m;
                bl = l;
            }
        }
        let d = super::kitarch::turns(&best.points, zoom);
        if d.len() < 4 {
            return Ok(RelOut::default());
        }
        let t = super::kitarch::tokens(&d)?;
        srcs.push((d, t));
    }
    let mut rng = rctx.rng(&[Tag::Str("steer")]);
    let depth = fp(p, "depth");
    let zrect = if two { Some(([zone[0], zone[1], zone[2], zone[3]], zone[4])) } else { None };
    let mut pick = |pos: Pt, _k: usize| -> usize {
        let Some((rect, ang)) = zrect else { return 0 };
        let x = super::kitarch::core_depth_rect(rect, ang, (pos.0 + o.0, pos.1 + o.1)) / depth;
        let x = if x < 0.0 { 0.0 } else if x > 1.0 { 1.0 } else { x };
        if rng.random() < x * x * (3.0 - 2.0 * x) { 1 } else { 0 }
    };
    let sv: Vec<(&[f64], Vec<(usize, usize)>)> = srcs.iter().map(|(d, t)| (d.as_slice(), t.clone())).collect();
    let viap = if via.len() >= 2 { Some((via[0] - o.0, via[1] - o.1)) } else { None };
    let (pts, who) = super::kitarch::steer(&sv, &mut pick, (a[0] - o.0, a[1] - o.1), (b[0] - o.0, b[1] - o.1), (fr[2], fr[3]),
                                           viap, fp(p, "pull"), fp(p, "ratio"));
    let pts: Vec<Pt> = pts.into_iter().map(|z| (z.0 + o.0, z.1 + o.1)).collect();
    let n = pts.len();
    let mut core: Vec<f64> = who.first().into_iter().chain(who.iter()).map(|&k| if k == 1 { 1.0 } else { 0.0 }).collect();
    core.truncate(n);
    let timing = sp(p, "timing").to_string();
    let mut ch = BTreeMap::new();
    ch.insert("src_core".to_string(), core);
    let (nib_w, mass_w) = (fp(p, "nib_w"), fp(p, "mass_w"));
    if !timing.is_empty() {
        ch.insert("r".into(), vec![0.0; n]);
        ch.insert("W".into(), vec![nib_w; n]);
        ch.insert("phi".into(), vec![pyfloat::radians(35.0); n]);
        ch.insert("M".into(), vec![mass_w; n]);
    }
    let ids: Vec<Value> = gs.iter().take(2).map(|(k, _)| Value::from(k.clone())).collect();
    let mut m = fresh(pts, ch, &nd, &[("steered", Value::from(ids.clone())), ("voices", Value::from(ids.clone()))]);
    {
        let mm = Arc::make_mut(&mut m);
        mm.meta.voices = Some(Arc::new(ids.iter().map(|v| v.as_str().unwrap().to_string()).collect()));
    }
    let mut events = Vec::new();
    let mut e = ev("steered");
    e.insert("at".into(), pt(m.points[0]));
    e.insert("len_mm".into(), Value::from(pyfloat::round_ndigits(length(&m.points), 1)));
    events.push(e);
    if !timing.is_empty() {
        let tm = super::kitarch::validated("modulator", json!({"id": "timing", "tempo": timing, "amount": fp(p, "amount"),
                                                               "mass_width": mass_w, "pen": 0.3, "jitter_gain": 0.6}))?;
        let voice = super::kitarch::validated("voice", json!({"id": "hand", "hand": "matisse"}))?;
        let mut spec = Map::new();
        spec.insert("voice".into(), voice);
        spec.insert("modulators".into(), Value::Array(vec![tm]));
        let tp = super::kit::Part { index: 301, spec, seed: ip(p, "seed"), frame: rctx.frame, sheet_seed: rctx.sheet_seed, lib: rctx.lib };
        let q = tp.modulate(vec![(*m).clone()], fr)?.remove(0);
        m = Arc::new(q);
    }
    let mut out = vec![m.clone()];
    if two && bp(p, "zone_pen") && gs.len() >= 3 && !gs[2].1.is_empty() {
        let zcol = colour_of(&gs[2].1[0]).filter(|s| !s.is_empty()).unwrap_or_else(|| "black".into());
        let zc: &'static str = Box::leak(zcol.clone().into_boxed_str());
        let own: &'static str = "__own__";
        let s = arclength(&m.points);
        let sc = m.ch.get("src_core").cloned().unwrap_or_default();
        let raw: Vec<&'static str> = sc.iter().map(|&v| if v > 0.5 { zc } else { own }).collect();
        let col = super::kitarch::settle(&raw, &s, own, fp(p, "min_run"));
        let mut cuts = vec![0usize];
        cuts.extend((1..col.len()).filter(|&j| col[j] != col[j - 1]));
        cuts.push(col.len());
        let mut spans = Vec::new();
        for w in cuts.windows(2) {
            let (x, y) = (w[0], w[1]);
            if col[x] != own {
                let e = y.min(s.len() - 1);
                let mut md = Map::new();
                md.insert("own_pen".into(), json!({"colour": zcol}));
                md.insert("lent".into(), Value::from("zone"));
                spans.push((s[x], s[e], md));
                let mut evm = ev("speaks");
                evm.insert("mark".into(), Value::from(0));
                evm.insert("s".into(), json!([s[x], s[e]]));
                evm.insert("pen".into(), Value::from(zcol.clone()));
                evm.insert("at".into(), pt(m.points[x]));
                events.push(evm);
            }
        }
        out = apply_spans(&m, &spans);
    }
    let mut d = dst.to_vec();
    d.extend(out);
    Ok(RelOut { dst: Some(d), src: None, events })
}

// ---------------------------------------------------------------------------
// flicker
// ---------------------------------------------------------------------------

fn flicker(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let gs = groups(src);
    if gs.len() < 2 {
        return Ok(RelOut::default());
    }
    let gl: Vec<&Mark> = gs[0].1.iter().filter(|m| m.ch.contains_key("glyph")).map(|m| &**m).collect();
    let figs = super::kitarch::figures_of(&gl)?;
    if figs.is_empty() {
        return Ok(RelOut::default());
    }
    let nd = need(&[src, dst]);
    let roles = set_of(sp(p, "hosts"));
    let mut hosts: Vec<(String, M)> = Vec::new();
    for (lid, ms) in &gs[1..] {
        for m in ms {
            if role(m).is_some_and(|r| roles.iter().any(|x| x == r)) && m.points.len() >= 8 && length(&m.points) >= 25.0 {
                hosts.push((lid.clone(), m.clone()));
            }
        }
    }
    if hosts.is_empty() {
        return Ok(RelOut::default());
    }
    let [w, h] = rctx.frame;
    let mut size = floats(p, "size");
    size.extend([16.0, 24.0]);
    let (lo_s, hi_s) = (size[0], size[1]);
    let (mut allp, mut owner): (Vec<Pt>, Vec<usize>) = (Vec::new(), Vec::new());
    for lid in &rctx.ground.order {
        let ms = rctx.ground.get(lid);
        if ms.is_empty() || role(&ms[0]) == Some(UNSEEN) {
            continue;
        }
        for m in ms {
            if m.points.len() >= 2 {
                let q = resample(&m.points, 1.5);
                owner.extend(std::iter::repeat_n(Arc::as_ptr(m) as usize, q.len()));
                allp.extend(q);
            }
        }
    }
    let tree = Grid::new(allp, pyfloat::max(0.9 * hi_s, 1.0));
    let mut rng = rctx.rng(&[Tag::Str("flicker")]);
    let mut spots: Vec<(f64, usize, usize)> = Vec::new();
    for (hi, (_, m)) in hosts.iter().enumerate() {
        let s = arclength(&m.points);
        let l = s[s.len() - 1];
        let xs = super::kitpros::arange(0.15, 0.86, 0.05);
        for x in xs {
            let x = x * l;
            let j = (s.partition_point(|&v| v < x) as i64).clamp(1, m.points.len() as i64 - 2) as usize;
            let c = m.points[j];
            if !(hi_s + 3.0 < c.0 && c.0 < w - hi_s - 3.0 && hi_s + 3.0 < c.1 && c.1 < h - hi_s - 3.0) {
                continue;
            }
            let near = tree.ball((c.0 + 0.0, c.1 + -0.5 * hi_s), 0.9 * hi_s);
            let me = Arc::as_ptr(m) as usize;
            let crowd = near.iter().filter(|&&k| owner[k] != me).count() as f64;
            spots.push((crowd + rng.random() * 0.5, hi, j));
        }
    }
    if spots.is_empty() {
        return Ok(RelOut::default());
    }
    spots.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)).then(a.2.cmp(&b.2)));
    let n = ip(p, "n") as usize;
    let (mut chosen, mut used): (Vec<(usize, usize)>, Vec<Pt>) = (Vec::new(), Vec::new());
    for &(_, hi, j) in &spots {
        let c = hosts[hi].1.points[j];
        if used.iter().any(|&u| norm(sub(c, u)) < 3.0 * hi_s) || chosen.iter().any(|&(ci, _)| ci == hi) {
            continue;
        }
        chosen.push((hi, j));
        used.push(c);
        if chosen.len() >= n {
            break;
        }
    }
    let order = rng.permutation(figs.len());
    let nib = fp(p, "nib_mm");
    let (mut out, mut events) = (Vec::new(), Vec::new());
    for (k, &(hi, j)) in chosen.iter().enumerate() {
        let (lid, m) = &hosts[hi];
        let (fpts, fr) = &figs[order[k % figs.len()]];
        let stop = m.points[j];
        let sz = rng.uniform(lo_s, hi_s);
        let q: Vec<Pt> = fpts.iter().map(|z| (z.0 * sz + stop.0, z.1 * sz + stop.1)).collect();
        let nq = q.len();
        let mut ch = BTreeMap::new();
        ch.insert("r".to_string(), fr.iter().map(|&v| if v < 0.0 { 0.0 } else if v > 1.4 { 1.4 } else { v }).collect());
        ch.insert("W".into(), vec![nib; nq]);
        ch.insert("M".into(), vec![nib * 1.6; nq]);
        ch.insert("phi".into(), vec![pyfloat::radians(40.0); nq]);
        let ink = ink_of(m);
        out.push(fresh(q, ch, &nd, &[("host", Value::from(lid.clone())), ("own_pen", json!({"colour": ink})), ("figure", Value::from(k))]));
        let s = arclength(&m.points);
        let mut e = ev("surface");
        e.insert("at".into(), pt(stop));
        e.insert("host".into(), Value::from(lid.clone()));
        e.insert("s_src".into(), json!([s[j], s[j]]));
        e.insert("size".into(), Value::from(pyfloat::round_ndigits(sz, 1)));
        e.insert("pen".into(), Value::from(ink));
        events.push(e);
    }
    let mut d = dst.to_vec();
    d.extend(out);
    Ok(RelOut { dst: Some(d), src: None, events })
}


// ---------------------------------------------------------------------------
// catch: found_play's walk of one made line
// ---------------------------------------------------------------------------

/// `found_play`'s validated defaults (`get("arranger", "found_play").defaults()`).
fn found_play_defaults() -> Result<Map<String, Value>, String> {
    super::kit::module("arranger", "found_play")?.validate(&Map::new(), "found_play defaults")
}

/// `_found_ground(...).r1 / r2`: the found parts' pads, as found_play builds them.
fn pads(lines: &[(usize, Vec<Pt>, bool)], kinds: &[(usize, String)], r: f64) -> Result<Vec<(usize, Geom)>, String> {
    use crate::geom::poly::Buffer;
    let mut out = Vec::new();
    for (pi, _) in kinds {
        let ls: Vec<&Vec<Pt>> = lines.iter().filter(|(q, l, t)| q == pi && !t && l.len() >= 2).map(|(_, l, _)| l).collect();
        if !ls.is_empty() {
            let parts: Vec<Geom> = ls.iter().map(|l| Geom::line_string(l)).collect::<Result<_, _>>()?;
            let ml = Geom::multi(crate::geom::poly::MULTILINESTRING, parts)?;
            let mut g = ml.buffer(r, &Buffer { quad_segs: 8, ..Buffer::METHOD })?;
            g.prepare();
            out.push((*pi, g));
        }
    }
    Ok(out)
}

fn regions(pp: &[(usize, Geom)], pts: &[Pt]) -> Result<Vec<i64>, String> {
    let mut reg = vec![-1i64; pts.len()];
    for (pi, poly) in pp {
        for (t, &(x, y)) in pts.iter().enumerate() {
            if reg[t] < 0 && poly.contains(&Geom::point(x, y))? {
                reg[t] = *pi as i64;
            }
        }
    }
    Ok(reg)
}

fn catch(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    use super::kitplay::{contagion_walk, entry, exit_motif, merge_short, runs_ab, turning, Gram, HandGen, PlayQ, Regime, WalkQ};
    use super::kitfound::Ground as FGround;
    if dst.is_empty() {
        return Ok(RelOut::default());
    }
    let legend = bp(p, "legend");
    let a = found_play_defaults()?;
    let f = |k: &str| a[k].as_f64().unwrap();
    let step = f("step");
    let on = set_of(sp(p, "rules"));
    let has = |r: &str| on.iter().any(|x| x == r);
    let breaks = bp(p, "breaks");
    let fr = boxed(&floats(p, "frame_box"), rctx, 0.0);
    let o = (fr[0], fr[1]);
    let bd = boxed(&floats(p, "bounds"), rctx, 5.0);
    let bnds = [bd[0] - o.0, bd[1] - o.1, bd[0] + bd[2] - o.0, bd[1] + bd[3] - o.1];
    let nd = need(&[src, dst]);
    let gs = groups(src);
    let fgroups: Vec<&(String, Vec<M>)> = gs.iter().filter(|(_, v)| role(&v[0]) == Some("found")).collect();
    let heard: Vec<&(String, Vec<M>)> = gs.iter()
        .filter(|(k, v)| !fgroups.iter().any(|(q, _)| q == k) && sget(&v[0], "hand").is_some_and(truthy)).collect();
    // _found_ground
    let mut lines: Vec<(usize, Vec<Pt>, bool)> = Vec::new();
    let mut kinds: Vec<(usize, String)> = Vec::new();
    for (pi, (_, ms)) in fgroups.iter().enumerate() {
        kinds.push((pi, mstr(&ms[0], "found_kind").filter(|s| !s.is_empty()).unwrap_or("printed").to_string()));
        for m in ms {
            if m.points.len() >= 2 {
                lines.push((pi, m.points.iter().map(|&z| sub(z, o)).collect(), is_text(m)));
            }
        }
    }
    let kind_at = |pi: usize| kinds.iter().find(|(q, _)| *q == pi).map(|(_, k)| k.as_str()).unwrap_or("printed");
    let ridable: Vec<(usize, &Vec<Pt>)> = lines.iter().filter(|(_, _, t)| !t).map(|(pi, l, _)| (*pi, l)).collect();
    let g_found = FGround::new(&ridable.iter().map(|(_, l)| (*l).clone()).collect::<Vec<_>>(), step, 1);
    let owner: Vec<usize> = ridable.iter().filter(|(_, l)| l.len() >= 2 && arclen(l)[l.len() - 1] > 4.0 * step).map(|(pi, _)| *pi).collect();
    let (r1_pads, r2_pads) = (pads(&lines, &kinds, f("region_pad"))?, pads(&lines, &kinds, f("exit_pad"))?);
    let river: Vec<Vec<Pt>> = ridable.iter().filter(|(pi, _)| kind_at(*pi) == "river").map(|(_, l)| (*l).clone()).collect();
    let chart: Vec<&Vec<Pt>> = ridable.iter().filter(|(pi, l)| kind_at(*pi) == "chart" && arclen(l)[l.len() - 1] > 30.0).map(|(_, l)| *l).collect();
    let mut found_regs: Vec<(String, FGround, Gram)> = Vec::new();
    if !river.is_empty() {
        if let Ok(g) = super::kitplay::river_grammar(&river, f("river_axis"), f("omega_max")) {
            found_regs.push(("river".into(), FGround::new(&river, step, 1), Gram::River(g)));
        }
    }
    let mut tick_pitch = 6.3;
    let mut plate: Option<super::kitplay::PlateG> = None;
    if !chart.is_empty() {
        let rows: Vec<Vec<Pt>> = chart.iter().map(|l| (*l).clone()).collect();
        let g = super::kitplay::chart_grammar(&rows)?;
        tick_pitch = g.pitch_mm * f("spike_space");
        plate = Some(g.clone());
        found_regs.push(("plate".into(), FGround::new(&rows, step, 2), Gram::Plate(g)));
    }
    // the line
    let m0 = &dst[0];
    let pts0: Vec<Pt> = m0.points.iter().map(|&z| sub(z, o)).collect();
    let neg0: Vec<i64> = m0.ch.get("neg").map(|v| v.iter().map(|&x| x as i64).collect()).unwrap_or_else(|| vec![0; pts0.len()]);
    let k_pre = neg0.iter().position(|&c| c != 10).unwrap_or(neg0.len());
    let mut pre: Option<Vec<Pt>> = if k_pre > 0 { Some(pts0[..k_pre].to_vec()) } else { None };
    let mut mm = resample(if k_pre > 0 { &pts0[k_pre..] } else { &pts0 }, step);
    if mm.len() < 4 {
        return Ok(RelOut::default());
    }
    let length_r = m0.meta.length_r.unwrap_or(3.0);
    let r_mm = match sget(m0, "R_mm").and_then(Value::as_f64).filter(|v| *v != 0.0) {
        Some(v) => v,
        None => arclen(&mm)[mm.len() - 1] / pyfloat::max(length_r, 0.2),
    };
    let hand_id: Option<String> = mstr(m0, "hand").filter(|s| !s.is_empty()).map(str::to_string)
        .or_else(|| m0.meta.voices.as_ref().and_then(|v| v.first().cloned()))
        .or_else(|| sget(m0, "voices").and_then(Value::as_array).and_then(|v| v.first()).and_then(Value::as_str).map(str::to_string));
    let mut rng = rctx.rng(&[Tag::Str("line")]);
    // the rule log: each entry's outcome and its point (`xy`, before the region offset)
    let mut log: Vec<(String, Pt)> = Vec::new();
    let r1 = |z: Pt| (pyfloat::round_ndigits(z.0, 1), pyfloat::round_ndigits(z.1, 1));
    let mut pre_tag = 10.0;
    if pre.is_none() && has("R3") {
        let (pieces, m2) = entry(mm, &g_found, &owner, &mut rng, [fr[2], fr[3]], [bnds[0], bnds[1], bnds[2] - bnds[0], bnds[3] - bnds[1]],
                                 step, fp(p, "inset"), f("grow_reach"), breaks, fp(p, "ride"), f("ride_gap"));
        mm = m2;
        if let Some((pp, tg)) = pieces.into_iter().next() {
            log.push((if tg == 1.0 { "R3_break" } else { "R3_fire" }.into(), r1(pp[0])));
            pre = Some(pp[..pp.len() - 1].to_vec());
            pre_tag = tg;
        }
    }
    let mm = resample(&mm, step);
    let listen_win = f("listen_win");
    let k_own = turning(&mm, step, listen_win);
    let found_kf: Vec<Vec<Vec<f64>>> = found_regs.iter().map(|(_, g, _)| g.lines.iter().map(|l| turning(l, step, listen_win)).collect()).collect();
    let mut hand_grounds: Vec<(usize, FGround, Gram)> = Vec::new();
    for (j, (_, ms)) in heard.iter().enumerate() {
        let h = mstr(&ms[0], "hand").unwrap_or("").to_string();
        let rs = sget(&ms[0], "R_mm").and_then(Value::as_f64).filter(|v| *v != 0.0).unwrap_or(30.0);
        let g = FGround::new(&ms.iter().filter(|m| m.points.len() >= 2).map(|m| m.points.iter().map(|&z| sub(z, o)).collect()).collect::<Vec<_>>(), step, 3);
        if g.lines.is_empty() {
            continue;
        }
        let hg = HandGen { g: super::library::load_library_hand(rctx.lib, &h)?, r_mm: rs * f("hand_scale"), step: 0.2, pull: f("hand_pull"),
                           axis_mm: f("river_axis"), amp_max: f("hand_amp") };
        hand_grounds.push((j, g, Gram::Hand(hg)));
    }
    let hand_kf: Vec<Vec<Vec<f64>>> = hand_grounds.iter().map(|(_, g, _)| g.lines.iter().map(|l| turning(l, step, listen_win)).collect()).collect();
    let mut regs: Vec<Regime> = Vec::new();
    for (ri, (name, g, gm)) in found_regs.iter().enumerate() {
        let (full, decay) = if name == "plate" { (f("full_chart"), f("decay_chart")) } else { (f("full_river"), f("decay_river")) };
        regs.push(Regime { name: name.clone(), ground: g, gram: gm, full, decay, kf: &found_kf[ri] });
    }
    for (ri, (j, g, gm)) in hand_grounds.iter().enumerate() {
        regs.push(Regime { name: format!("line{j}"), ground: g, gram: gm, full: f("full_hand"), decay: f("decay_hand"), kf: &hand_kf[ri] });
    }
    let r4 = has("R4");
    let (listen_k, straight_k) = (f("listen_k"), f("straight_k"));
    let gate = |i: usize, ri: usize, j: usize, i0: usize, c: f64| -> bool {
        if !r4 {
            return true;
        }
        let i = i.min(k_own.len() - 1);
        if k_own[i] >= listen_k {
            return true;
        }
        let kfj = &regs[ri].kf[j];
        breaks && k_own[i] < straight_k && kfj[i0.min(kfj.len() - 1)] < straight_k && c.abs() >= 0.985
    };
    let wq = WalkQ { step, capture: f("capture"), align: f("align"), ride: fp(p, "ride"), ride_sd: f("ride_sd"), min_ride: f("min_ride"),
                     ride_gap: f("ride_gap"), return_mm: f("return_mm"), ramp: f("ramp"), max_offset: f("max_offset"),
                     catches: ip(p, "catches"), own_mm: f("own_mm"), immune_mm: f("immune_mm"), omega_max: f("omega_max"),
                     tick_linger: f("tick_linger"), rule_tol: f("rule_tol"), snap: f("snap"), tick_pitch,
                     rule_shared: f("rule_shared") };
    let (wpts, codes, caught_ri) = contagion_walk(&mm, &regs, &mut rng, &wq, &gate)?;
    let wpts = match &plate {
        Some(g) => super::kitplay::chart_needles(&wpts, &codes, g),
        None => wpts,
    };
    let mut tags: Vec<f64> = codes.iter().map(|&c| match c as i64 { 1 | 2 | 6 => 1.0, 3 => 6.0, 4 => 7.0, 5 => 8.0, 9 => 9.0, _ => 0.0 }).collect();
    let mut events: Vec<Map<String, Value>> = Vec::new();
    let mut caught: Vec<String> = Vec::new();
    for (ri, contact) in caught_ri {
        let name = &regs[ri].name;
        let (who, what) = if let Some(j) = name.strip_prefix("line") {
            let who = heard[j.parse::<usize>().unwrap()].0.clone();
            caught.push(who.clone());
            (who, "hand")
        } else {
            let kd = if name == "plate" { "chart" } else { "river" };
            let who = kinds.iter().find(|(_, k)| k == kd).map(|(pi, _)| fgroups[*pi].0.clone()).unwrap_or_else(|| name.clone());
            (who, kd)
        };
        let mut e = ev("catch");
        e.insert("at".into(), json!([contact.0 + o.0, contact.1 + o.1]));
        e.insert("caught".into(), Value::from(who));
        e.insert("what".into(), Value::from(what));
        e.insert("mark".into(), Value::from(0));
        events.push(e);
    }
    let mut pts = wpts;
    if let Some(pre) = pre.filter(|q| !q.is_empty()) {
        let mut np_ = pre.clone();
        np_.extend(pts);
        pts = np_;
        let mut nt = vec![pre_tag; pre.len()];
        nt.extend(tags);
        tags = nt;
    }
    // finish_line: R2, then R1
    let pq = PlayQ { lead: f("lead"), motif_len: f("motif_len"), motif_scale: f("motif_scale"), sigma: f("sigma"),
                     loops_r: f("loops_r"), loops_p: f("loops_p"), breaks };
    let mut motif_part: Option<i64> = None;
    if has("R2") {
        let reg2 = regions(&r2_pads, &pts)?;
        let inside: Vec<bool> = reg2.iter().map(|&r| r >= 0).collect();
        if let Some((p2, t2, evr, sp_)) = exit_motif(&pts, &tags, &inside, &reg2, &g_found, &owner, step, &pq, bnds) {
            let a = t2.iter().position(|&t| t == 5.0).unwrap_or(0);
            log.push((format!("R2_{evr}"), r1(p2[a])));
            pts = p2;
            tags = t2;
            motif_part = sp_;
        }
    }
    let reg1 = regions(&r1_pads, &pts)?;
    let riding: Vec<bool> = tags.iter().map(|&t| t == 1.0 || t == 4.0).collect();
    let mut bold = if has("R1") {
        let base: Vec<bool> = reg1.iter().zip(&riding).map(|(&r, &rd)| r >= 0 || rd).collect();
        let mut bold = merge_short(&base, pyfloat::round(f("min_run") / step).max(1) as usize);
        for (a, _, _) in runs_ab(&bold).into_iter().skip(1) {
            log.push(("R1_fire".into(), r1(pts[a])));
        }
        if breaks {
            let s = arclen(&pts);
            for (a0, b0, v) in runs_ab(&riding) {
                if !v {
                    continue;
                }
                let l = s[b0 - 1] - s[a0];
                if l < f("carry_min") || b0 >= pts.len() {
                    continue;
                }
                let reach = f("carry_k") * l;
                let (mut j, mut added) = (b0, 0usize);
                while j < pts.len() && s[j] - s[b0] < reach {
                    if !bold[j] && reg1[j] < 0 {
                        bold[j] = true;
                        added += 1;
                    }
                    j += 1;
                }
                if added as f64 * step >= 6.0 {
                    log.push(("R1_break".into(), r1(pts[b0])));
                }
            }
        }
        bold
    } else {
        vec![true; pts.len()]
    };
    let n = pts.len();
    let mut needle: Vec<bool> = tags.iter().map(|&t| t == 8.0).collect();
    for i in 0..n.saturating_sub(1) {
        needle[i] = needle[i] || tags[i + 1] == 8.0;
    }
    if breaks && has("R1") {
        if let Some(i) = (0..n).find(|&i| needle[i] && bold[i]) {
            log.push(("R1_break".into(), pts[i]));
        }
    }
    for i in 0..n {
        if needle[i] {
            bold[i] = false;
        }
    }
    for (e, xy) in log {
        let mut m = ev(&e);
        m.insert("at".into(), json!([xy.0 + o.0, xy.1 + o.1]));
        events.push(m);
    }
    let motif_from: Value = match motif_part {
        Some(sp_) if sp_ >= 0 && (sp_ as usize) < fgroups.len() => Value::from(fgroups[sp_ as usize].0.clone()),
        _ => Value::Null,
    };
    let pp: Vec<Pt> = pts.iter().map(|&z| (z.0 + o.0, z.1 + o.1)).collect();
    let s_all = arclen(&pp);
    let colour = colour_of(m0).unwrap_or_else(|| "black".into());
    let heard_ids: Vec<Value> = heard.iter().map(|(k, _)| Value::from(k.clone())).collect();
    let (bold_pen, hair_pen) = (fp(p, "bold_pen"), fp(p, "hair_pen"));
    let mut out: Vec<M> = Vec::new();
    for (a0, b0, v) in runs_ab(&bold) {
        let e = (b0 + 1).min(pp.len());
        if e - a0 < 2 {
            continue;
        }
        let q = pp[a0..e].to_vec();
        let nq = q.len();
        let mut mk = Mark::new(q);
        mk.ch.insert("neg".into(), tags[a0..e].to_vec());
        mk.ch.insert("bold".into(), vec![if v { 1.0 } else { 0.0 }; nq]);
        for k in &nd {
            if k == "age" {
                mk.age = Some(vec![0.0; nq]);
            } else if !mk.ch.contains_key(k) {
                mk.ch.insert(k.clone(), vec![0.0; nq]);
            }
        }
        // {**m0.meta less answer_info, hand, R_mm, caught, heard, motif_from, bold, pen_mm, mid_s0, (own_pen)}
        mk.meta = m0.meta.clone();
        mk.part = m0.part;
        mk.fit = m0.fit;
        mk.prosody = m0.prosody.clone();
        let mut kv: Vec<(&str, Option<Value>)> = vec![("answer_info", None), ("hand", Some(hand_id.clone().map(Value::from).unwrap_or(Value::Null))),
                                                       ("R_mm", Some(Value::from(r_mm))), ("caught", Some(json!(caught))),
                                                       ("heard", Some(Value::from(heard_ids.clone()))), ("motif_from", Some(motif_from.clone())),
                                                       ("bold", Some(Value::from(v))), ("pen_mm", Some(Value::from(if v { bold_pen } else { hair_pen }))),
                                                       ("mid_s0", Some(Value::from(s_all[a0])))];
        if v {
            kv.push(("own_pen", Some(json!({"colour": colour, "renderer": {"id": "wire", "pen": bold_pen}}))));
        }
        let mk: M = Arc::new(with_meta(mk, &kv));
        if legend {
            // every code in its fixed pen (`LEGEND`), the run split where the pen changes
            let col: Vec<&str> = tags[a0..e].iter().map(|&c| legend_pen(c as i64)).collect();
            let mut cuts = vec![0usize];
            cuts.extend((1..col.len()).filter(|&i| col[i] != col[i - 1]));
            cuts.push(col.len());
            let s = arclength(&mk.points);
            let own = sget(&mk, "own_pen").and_then(Value::as_object).cloned().unwrap_or_default();
            let spans: Vec<(f64, f64, Map<String, Value>)> = cuts.windows(2).map(|w| {
                let mut o = own.clone();
                o.insert("colour".into(), Value::from(col[w[0]]));
                let mut md = Map::new();
                md.insert("own_pen".into(), Value::Object(o));
                (s[w[0]], s[w[1].min(s.len() - 1)], md)
            }).collect();
            out.extend(apply_spans(&mk, &spans));
        } else {
            out.push(mk);
        }
    }
    out.extend(dst[1..].iter().cloned());
    Ok(RelOut { dst: Some(out), src: None, events })
}
