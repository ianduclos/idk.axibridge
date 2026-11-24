//! The round-15 process devices (`devices_meas_*`, Synthesis slice D2): `meas_air`, `meas_ledger`,
//! `meas_arcs`, `meas_inventory`, `meas_stations`, `meas_turning`, `meas_roll`, on the readers in
//! [`super::devread`].

use std::collections::HashMap;

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::devices::{DCtx, DInk, DevErr};
use super::devread::{self as r, Poly, Sheet, Unit, M};
use super::kit::Tag;
use super::kitmeasure::Anchor;
use super::npmath;
use super::scipy::{gaussian_filter1d, Mode};

fn pf(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn pi(p: &Map<String, Value>, k: &str) -> i64 {
    p[k].as_i64().unwrap_or_else(|| p[k].as_f64().unwrap() as i64)
}

fn ps<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap_or("")
}

fn pb(p: &Map<String, Value>, k: &str) -> bool {
    super::synth::truthy(&p[k])
}

/// `min(base + share * min(w, h), cap)`: every panel's padding.
pub fn pad_of(w: f64, h: f64, base: f64, share: f64, cap: f64) -> f64 {
    pyfloat::min(base + share * pyfloat::min(w, h), cap)
}

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

// ---------------------------------------------------------------------------
// meas_air
// ---------------------------------------------------------------------------

type Moves = (Vec<(Pt, Pt, usize)>, Option<Pt>);

/// `air_moves(sheet, level, min_gap)`: (from, to, the 'to' unit's index) in the pen's order, and the first pen-down.
fn air_moves(s: &Sheet, level: &str, min_gap: f64) -> Moves {
    let (segs, ix): (Vec<(Pt, Pt)>, Vec<usize>) = if level == "ink" {
        let segs: Vec<(Pt, Pt)> = s.inks.iter().filter(|k| k.points.len() >= 2).map(|k| (k.points[0], k.points[k.points.len() - 1])).collect();
        let n = segs.len();
        (segs, (0..n).collect())
    } else {
        let us = r::units(s, level);
        (us.iter().map(|u| {
            let last = &u.marks[u.marks.len() - 1].points;
            (u.marks[0].points[0], last[last.len() - 1])
        }).collect(), us.iter().map(|u| u.index).collect())
    };
    let mut out = Vec::new();
    for j in 1..segs.len() {
        let (a1, b0) = (segs[j - 1].1, segs[j].0);
        if r::norm(sub(b0, a1)) >= min_gap {
            out.push((a1, b0, ix[j]));
        }
    }
    (out, segs.first().map(|s| s.0))
}

pub fn meas_air(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (level, min_gap, ring, number_every, label_h, pen, ink) =
        (ps(p, "level"), pf(p, "min_gap"), pf(p, "ring"), pi(p, "number_every"), pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"));
    let (moves, first) = air_moves(s, level, min_gap);
    if moves.is_empty() {
        return Ok(Vec::new());
    }
    let polys: Vec<Poly> = moves.iter().map(|(a, b, _)| vec![*a, *b]).collect();
    let total = pyfloat::sum(moves.iter().map(|(a, b, _)| r::norm(sub(*b, *a))));
    if dctx.place == "over" || dctx.place == "under" {
        let allp = r::all_points(&r::drawing_marks(s));
        let mut out_polys = polys;
        let mut downs_n: Vec<(Pt, Pt, usize)> = vec![(first.unwrap(), (0.0, -1.0), 1)];
        for (j, (a, b, i)) in moves.iter().enumerate() {
            let d = sub(*b, *a);
            let n = r::norm(d) + 1e-12;
            downs_n.push((*b, (-d.1 / n, d.0 / n), if level != "ink" { i + 1 } else { j + 2 }));
        }
        for (j, (b, nrm, num)) in downs_n.iter().enumerate() {
            if ring > 0.0 {
                out_polys.push(r::circle(*b, ring, 16));
            }
            if number_every != 0 && (j as i64) % number_every == 0 {
                out_polys.extend(r::side_label(*b, *nrm, &format!("{num:02}"), label_h, &allp, ring + 0.8));
            }
        }
        return Ok(r::inks(out_polys, pen, ink));
    }
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let bx = dctx.drawing_box;
    let frame = [(bx[0], bx[1]), (bx[0] + bx[2], bx[1] + bx[3])];
    let (k, off) = r::fit_into(&[&frame], [x0 + pad, y0 + pad, w - 2.0 * pad, h - 2.0 * pad - 2.5 * label_h], 0.0);
    let mut out_polys: Vec<Poly> = polys.iter().map(|q| r::place(q, k, off)).collect();
    if ring > 0.0 {
        for (_, b, _) in &moves {
            out_polys.push(r::circle((b.0 * k + off.0, b.1 * k + off.1), pyfloat::max(ring * 0.7, 0.3), 16));
        }
    }
    out_polys.extend(r::tl(&format!("AIR {:.2} M  {} LIFTS", total / 1000.0, moves.len()), x0 + pad, y0 + h - pad - label_h, label_h));
    Ok(r::inks(out_polys, pen, ink))
}

// ---------------------------------------------------------------------------
// meas_ledger
// ---------------------------------------------------------------------------

const LHEAD: [&str; 7] = ["NO", "DID", "WHO", "FROM", "MM", "", "PEN"];
const LCOLX: [f64; 7] = [0.0, 0.06, 0.24, 0.42, 0.56, 0.65, 0.92];

/// The hand-drawn rules (`vd.straight_flags` + `vd.hand_drawn`) both ledgers share.
pub fn drawn(dctx: &DCtx, s: &Sheet, polys: Vec<Poly>, th: f64, hand: &str, straight: &str, amount: f64) -> Result<Vec<Poly>, DevErr> {
    if hand.is_empty() {
        return Ok(polys);
    }
    let g = super::library::load_library_hand(s.pr.lib, hand).map_err(DevErr::Other)?;
    let flags = super::kitdrawn::straight_flags(&polys, th, straight, 0.0, &mut r::drng(dctx, &[Tag::Str("straight")]));
    let mut rng = r::drng(dctx, &[Tag::Str("drawn_by"), Tag::Str(hand)]);
    super::kitdrawn::hand_drawn(polys, &g, &mut rng, amount, 0.006, flags.as_deref()).map_err(DevErr::Other)
}

pub fn meas_ledger(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (by, max_rows, drawn_by, straight, amount, index, label_h, pen, ink, bars) =
        (ps(p, "by"), pi(p, "max_rows") as usize, ps(p, "drawn_by"), ps(p, "straight"), pf(p, "amount"), pb(p, "index"),
         pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"), ps(p, "bars"));
    let mut us: Vec<Unit> = r::units(s, by).into_iter().filter(|u| u.length() > 0.0).collect();
    if us.is_empty() {
        return Ok(Vec::new());
    }
    let more: Option<Vec<Unit>> = (us.len() > max_rows).then(|| us.split_off(max_rows - 1));
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let (x0, y0, w, h) = (x0 + pad, y0 + pad, w - 2.0 * pad, h - 2.0 * pad);
    let nrow = us.len() + more.is_some() as usize;
    let rh = h / (nrow as f64 + 1.8);
    let th = pyfloat::min(label_h, 0.55 * rh);
    let (mut rules, mut letters, mut bar_polys): (Vec<Poly>, Vec<Poly>, Vec<(Poly, String)>) = (Vec::new(), Vec::new(), Vec::new());
    for (j, t) in LHEAD.iter().enumerate() {
        letters.extend(r::tl(t, x0 + LCOLX[j] * w, y0, th));
    }
    let yh = y0 + 1.25 * rh;
    rules.push(r::rule(x0, yh, x0 + w, yh));
    let mut lmax = f64::NEG_INFINITY;
    for u in us.iter().chain(more.iter().flatten()) {
        lmax = pyfloat::max(lmax, u.length());
    }
    let nall = us.len() + more.is_some() as usize;
    for i in 0..nall {
        let u = us.get(i);
        let yt = y0 + (1.6 + i as f64) * rh;
        let row: [String; 7] = match u {
            None => {
                let mv = more.as_ref().unwrap();
                let l = pyfloat::sum(mv.iter().map(|v| v.length()));
                [format!("{:02}", us.len() + 1), format!("+{} MORE", mv.len()), String::new(), String::new(), format!("{l:.0}"),
                 String::new(), String::new()]
            }
            Some(u) => {
                let who: Vec<String> = u.hands.iter().take(2).map(|x| r::short(x, 5)).collect();
                let who = if who.is_empty() { "-".to_string() } else { who.join("/") };
                let mut pens: Vec<f64> = Vec::new();
                for m in &u.marks {
                    let x = r::mpen(m);
                    if x != 0.0 && !pens.contains(&x) {
                        pens.push(x);
                    }
                }
                pens.sort_by(f64::total_cmp);
                let pick: Vec<f64> = if pens.len() > 1 { vec![pens[0], pens[pens.len() - 1]] } else { pens.clone() };
                let pen_s: Vec<String> = pick.iter().map(|&x| pyfloat::format_g_prec(x, 2)).collect();
                let pen_s = if pen_s.is_empty() { "-".to_string() } else { pen_s.join("/") };
                [format!("{:02}", i + 1), r::up(&u.verb, 8), who.chars().take(11).collect(), r::up(&u.family, 7),
                 format!("{:.0}", u.length()), "u".into(), pen_s]
            }
        };
        for (j, cell) in row.iter().enumerate() {
            if j == 5 || cell.is_empty() {
                continue;
            }
            letters.extend(r::tl(cell, x0 + LCOLX[j] * w, yt, th));
        }
        if let Some(u) = u {
            let (bx, bw) = (x0 + LCOLX[5] * w, (LCOLX[6] - LCOLX[5] - 0.03) * w);
            let yc = yt + 0.5 * th;
            bar_polys.push((r::rule(bx, yc, bx + pyfloat::max(u.length() / lmax * bw, 0.4), yc), r::ink_for(bars, Some(u))));
        }
        if i + 1 < nrow {
            let yr = yt + 1.0 * rh - 0.22 * rh;
            rules.push(r::rule(x0 + LCOLX[1] * w, yr, x0 + (LCOLX[6] - 0.02) * w, yr));
        }
    }
    let yl = y0 + (1.6 + nrow as f64) * rh - 0.3 * rh;
    rules.push(r::rule(x0, yl, x0 + w, yl));
    let mut polys = rules;
    polys.extend(letters);
    let polys = drawn(dctx, s, polys, th, drawn_by, straight, amount)?;
    let mut out = r::inks(polys, pen, ink);
    for (q, c) in bar_polys {
        out.extend(r::inks(vec![q], pyfloat::max(pen, 0.5), &c));
    }
    if index {
        let allp = r::all_points(&r::drawing_marks(s));
        for (i, u) in us.iter().enumerate() {
            let nrm = r::normal_at(&u.marks[0].points, 0);
            let mut q = vec![r::circle(u.start(), 0.55, 16)];
            q.extend(r::side_label(u.start(), nrm, &format!("{:02}", i + 1), 0.8 * label_h, &allp, 1.2));
            out.extend(r::inks(q, pen, &r::ink_for(bars, Some(u))));
        }
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// meas_arcs
// ---------------------------------------------------------------------------

/// `_layer_name(lay)` on a played layer (its params are empty).
fn arcs_layer_name(l: &r::PLayer) -> String {
    if !l.label.is_empty() {
        return r::up(&l.label, 8);
    }
    let t = if !l.technique.is_empty() { &l.technique } else if !l.role.is_empty() { &l.role } else { &l.id };
    r::up(t, 8)
}

fn arc(a: f64, b: f64, base: f64, height: f64, vertical: bool) -> Poly {
    let (mid, rr) = ((a + b) / 2.0, (b - a) / 2.0);
    npmath::linspace(0.0, std::f64::consts::PI, 40).into_iter().map(|t| {
        let u = mid - rr * pyfloat::cos(t);
        let v = base - height * pyfloat::sin(t);
        if vertical { (v, u) } else { (u, v) }
    }).collect()
}

/// `_offset_stretch(marks, s0, s1, off)`: the stretch [s0, s1] of the marks end to end, off mm to one side.
fn offset_stretch(marks: &[M], s0: f64, s1: f64, off: f64) -> Vec<Poly> {
    let mut out = Vec::new();
    let mut acc = 0.0;
    for m in marks {
        let p = &m.points;
        let s: Vec<f64> = r::arcl(p).into_iter().map(|v| v + acc).collect();
        acc = s[s.len() - 1];
        let q: Vec<Pt> = p.iter().zip(&s).filter(|(_, &v)| v >= s0 && v <= s1).map(|(z, _)| *z).collect();
        if q.len() >= 2 {
            out.push(offset_by_normals(&q, off));
        }
    }
    out
}

/// `q + normals(q) * off` with numpy's `np.gradient` tangents.
pub fn offset_by_normals(q: &[Pt], off: f64) -> Poly {
    let n = unit_normals(q);
    q.iter().zip(n).map(|(z, nn)| (z.0 + nn.0 * off, z.1 + nn.1 * off)).collect()
}

/// `tg = np.gradient(q, axis=0); tg /= norm(tg, axis=1, keepdims=True) + 1e-12; [-tg_y, tg_x]`.
pub fn unit_normals(q: &[Pt]) -> Vec<Pt> {
    let gx = npmath::gradient(&q.iter().map(|z| z.0).collect::<Vec<_>>());
    let gy = npmath::gradient(&q.iter().map(|z| z.1).collect::<Vec<_>>());
    gx.iter().zip(&gy).map(|(&x, &y)| {
        let n = (x * x + y * y).sqrt() + 1e-12;
        let (tx, ty) = (x / n, y / n);
        (-ty, tx)
    }).collect()
}

fn kinds_set(kinds: &str) -> Vec<String> {
    kinds.split(',').map(str::trim).filter(|k| !k.is_empty()).map(str::to_string).collect()
}

/// The most frequent value, the first seen among equals (Python's `max(set(cs), key=cs.count)`; its
/// ties follow the set's hash order, which only a per-unit colour list with two colours can reach).
fn modal(cs: &[String]) -> Option<String> {
    let mut best: Option<(&String, usize)> = None;
    for c in cs {
        let n = cs.iter().filter(|x| *x == c).count();
        if best.is_none_or(|b| n > b.1) {
            best = Some((c, n));
        }
    }
    best.map(|b| b.0.clone())
}

pub fn meas_arcs(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (style, kinds, crown, ring, hug, label_h, pen, ink) =
        (ps(p, "style"), ps(p, "kinds"), pf(p, "crown"), pf(p, "ring"), pf(p, "hug"), pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"));
    if s.played.layers.is_empty() {
        return Ok(Vec::new());
    }
    let mut rels: Vec<&r::PRel> = s.played.relations.iter().filter(|x| !x.src.is_empty() && !x.dst.is_empty()).collect();
    if !kinds.is_empty() {
        let keep = kinds_set(kinds);
        rels.retain(|x| keep.contains(&x.kind));
    }
    let style = if style == "auto" { if dctx.place == "over" || dctx.place == "under" { "places" } else { "arcs" } } else { style };
    let lm = r::layer_marks(s);
    let us = r::units(s, "line");
    let mut colour_of_mark: HashMap<*const super::kit::Mark, String> = HashMap::new();
    for u in &us {
        for m in &u.marks {
            colour_of_mark.insert(std::sync::Arc::as_ptr(m), u.colour.clone());
        }
    }
    let mut colours: HashMap<String, String> = HashMap::new();
    for (lid, ms) in &lm {
        let cs: Vec<String> = ms.iter().filter_map(|m| colour_of_mark.get(&std::sync::Arc::as_ptr(m)).cloned()).collect();
        colours.insert(lid.clone(), modal(&cs).unwrap_or_else(|| "black".into()));
    }
    let col = |lid: &str| -> String {
        if ink == "source" { colours.get(lid).cloned().unwrap_or_else(|| "black".into()) } else { ink.to_string() }
    };
    if style == "places" {
        let allp = r::all_points(&r::drawing_marks(s));
        let mut out = Vec::new();
        for x in &rels {
            let mut polys = Vec::new();
            if let Some(sv) = x.s.as_ref().and_then(Value::as_array).filter(|a| !a.is_empty()) {
                if let Some((_, ms)) = lm.iter().find(|(l, ms)| *l == x.dst && !ms.is_empty()) {
                    polys.extend(offset_stretch(ms, sv[0].as_f64().unwrap(), sv[1].as_f64().unwrap(), hug));
                }
            }
            if let Some(c) = x.at {
                polys.push(r::circle(c, ring, 16));
                polys.extend(r::side_label(c, (0.0, -1.0), &x.kind.to_uppercase(), label_h, &allp, ring + 0.6));
            }
            out.extend(r::inks(polys, pen, &col(&x.dst)));
        }
        return Ok(out);
    }
    // arcs
    let [x0, y0, w, h] = dctx.region;
    let vertical = h > 1.3 * w;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let ids: Vec<&str> = s.played.layers.iter().map(|l| l.id.as_str()).collect();
    let n = ids.len() as f64;
    let names: Vec<String> = s.played.layers.iter().enumerate().map(|(i, l)| format!("{} {}", i + 1, arcs_layer_name(l))).collect();
    let lab_room = if vertical {
        let mut m = f64::NEG_INFINITY;
        for t in &names {
            m = pyfloat::max(m, r::text_w(t, label_h));
        }
        m + 2.0
    } else {
        2.6 * label_h
    };
    let span = (if vertical { h } else { w }) - 2.0 * pad;
    let pos: HashMap<&str, f64> = ids.iter().enumerate().map(|(i, lid)| (*lid, pad + (i as f64 + 0.5) * span / n)).collect();
    let (base, room) = if vertical {
        (x0 + pad + lab_room, w - 2.0 * pad - lab_room - label_h)
    } else {
        (y0 + h - pad - lab_room, h - 2.0 * pad - lab_room - 1.6 * label_h)
    };
    let mut out = Vec::new();
    let mut polys: Vec<Poly> = Vec::new();
    let o = if vertical { y0 } else { x0 };
    for (i, lid) in ids.iter().enumerate() {
        let q = o + pos[lid];
        if vertical {
            polys.push(r::rule(base - 0.8, q, base, q));
            polys.extend(r::text(&names[i], base - 1.5, q - label_h / 2.0, label_h, Anchor::Right));
        } else {
            polys.push(r::rule(q, base, q, base + 0.8));
            polys.extend(r::text(&names[i], q, base + 1.3, 0.85 * label_h, Anchor::Centre));
        }
    }
    let c0 = col("");
    out.extend(r::inks(polys, pen, if c0 == "black" { "black" } else { &c0 }));
    let mut dmax: Option<f64> = None;
    for x in &rels {
        if let (Some(a), Some(b)) = (pos.get(x.src.as_str()), pos.get(x.dst.as_str())) {
            let d = (a - b).abs();
            dmax = Some(match dmax { None => d, Some(m) => pyfloat::max(m, d) });
        }
    }
    let dmax = dmax.unwrap_or(1.0);
    let mut seen: Vec<((u64, u64), usize)> = Vec::new();
    for x in &rels {
        let (Some(&ps_), Some(&pd)) = (pos.get(x.src.as_str()), pos.get(x.dst.as_str())) else { continue };
        let (mut a, mut b) = if ps_ <= pd { (ps_, pd) } else { (pd, ps_) };
        let key = (a.to_bits(), b.to_bits());
        let rep = match seen.iter_mut().find(|e| e.0 == key) {
            Some(e) => {
                e.1 += 1;
                e.1 - 1
            }
            None => {
                seen.push((key, 1));
                0
            }
        };
        let mut hgt = if b - a < 1e-6 {
            let hh = 0.12 * room;
            let (na, nb) = (a - 0.25 * span / n, a + 0.25 * span / n);
            a = na;
            b = nb;
            hh
        } else {
            crown * room * ((b - a) / dmax).sqrt()
        };
        hgt *= 1.0 - 0.12 * rep as f64;
        let sign = if !vertical { 1.0 } else { -1.0 };
        let ac = arc(o + a, o + b, base, hgt * sign, vertical);
        let dst = o + pd;
        let foot = if vertical { (base, dst) } else { (dst, base) };
        let (d0, d1) = if vertical { ((0.0, -0.9), (0.0, 0.9)) } else { ((-0.9, 0.0), (0.9, 0.0)) };
        let sh = if vertical { (1.2, 0.0) } else { (0.0, -1.2) };
        let bar = vec![((foot.0 + d0.0) + sh.0, (foot.1 + d0.1) + sh.1), ((foot.0 + d1.0) + sh.0, (foot.1 + d1.1) + sh.1)];
        let top = ac[ac.len() / 2];
        let mut q = vec![ac, bar];
        if vertical {
            q.extend(r::tl(&x.kind.to_uppercase(), top.0 + 1.0, top.1 - 0.4 * label_h, 0.8 * label_h));
        } else {
            q.extend(r::text(&x.kind.to_uppercase(), top.0, top.1 - 1.2 * label_h, 0.8 * label_h, Anchor::Centre));
        }
        out.extend(r::inks(q, pen, &col(&x.dst)));
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// meas_inventory
// ---------------------------------------------------------------------------

pub fn meas_inventory(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (by, name, cols, scale, index, max_items, label_h, pen, ink) =
        (ps(p, "by"), ps(p, "name"), pi(p, "cols"), pf(p, "scale"), pb(p, "index"), pi(p, "max_items") as usize, pf(p, "label_h"),
         pf(p, "pen"), ps(p, "ink"));
    let all_units = r::units(s, by);
    let allp: Vec<Pt> = all_units.iter().flat_map(|u| u.marks.iter().flat_map(|m| m.points.iter().copied())).collect();
    let mut us: Vec<&Unit> = all_units.iter().filter(|u| u.length() > 0.0).collect();
    if us.is_empty() {
        return Ok(Vec::new());
    }
    if us.len() > max_items {
        let pick = npmath::linspace(0.0, (us.len() - 1) as f64, max_items);
        us = pick.iter().map(|&v| us[v.round_ties_even() as usize]).collect();
    }
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 2.0, 0.03, 5.0);
    let n = us.len();
    let cols = if cols <= 0 {
        let v = (n as f64 * (w - 2.0 * pad) / pyfloat::max(h - 2.0 * pad, 1e-9)).sqrt();
        (v.round_ties_even() as i64).max(1) as usize
    } else {
        cols as usize
    };
    let rows = n.div_ceil(cols);
    let (cw, ch) = ((w - 2.0 * pad) / cols as f64, (h - 2.0 * pad) / rows as f64);
    let lab_h = pyfloat::min(label_h, 0.16 * ch);
    let (bw, bh) = (0.86 * cw, ch - 2.4 * lab_h - 0.6);
    let bbox = |u: &Unit| {
        let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
        for m in &u.marks {
            for &(x, y) in &m.points {
                lo = (super::regime::minimum(lo.0, x), super::regime::minimum(lo.1, y));
                hi = (super::regime::maximum(hi.0, x), super::regime::maximum(hi.1, y));
            }
        }
        (lo, hi)
    };
    let fits: Vec<f64> = us.iter().map(|u| {
        let (lo, hi) = bbox(u);
        let e = (hi.0 - lo.0, hi.1 - lo.1);
        pyfloat::min(bw / pyfloat::max(e.0, 1e-9), bh / pyfloat::max(e.1, 1e-9))
    }).collect();
    let common = if n > 1 { npmath::quantile(&fits, 1.0 - scale) } else { fits[0] };
    let mut out = Vec::new();
    for (i, u) in us.iter().enumerate() {
        let (rr, c) = (i / cols, i % cols);
        let (cx0, cy0) = (x0 + pad + c as f64 * cw, y0 + pad + rr as f64 * ch);
        let k = pyfloat::min(common, fits[i]);
        let (lo, hi) = bbox(u);
        let mid = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
        let centre = (cx0 + cw / 2.0, cy0 + 0.3 + bh / 2.0);
        let col = r::ink_for(ink, Some(u));
        out.extend(r::inks(u.marks.iter().map(|m| m.points.iter().map(|z| ((z.0 - mid.0) * k + centre.0, (z.1 - mid.1) * k + centre.1)).collect())
                               .collect(), pen, &col));
        let nm = match name {
            "hand" => u.label(7),
            "role" => r::up(&u.verb, 7),
            _ => format!("{} {}", r::up(&u.verb, 5), u.label(6)),
        };
        let mut lab = format!("{:02} {nm}", i + 1);
        if k < common * 0.67 {
            lab.push_str(&format!(" /{:.0}", common / k));
        }
        out.extend(r::inks(r::text(&lab, cx0 + cw / 2.0, cy0 + bh + 1.0, lab_h, Anchor::Centre), pen,
                           if ink == "source" { "black" } else { ink }));
        if index {
            let p0 = u.start();
            let nrm = r::normal_at(&u.marks[0].points, 0);
            let mut q = vec![r::circle(p0, 0.55, 16)];
            q.extend(r::side_label(p0, nrm, &format!("{:02}", i + 1), 0.8 * label_h, &allp, 1.2));
            out.extend(r::inks(q, pen, &col));
        }
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// meas_stations
// ---------------------------------------------------------------------------

/// `crossings(p, c, step)`: (point index float, clock value) where c crosses a multiple of step.
fn clock_crossings(c: &[f64], step: f64) -> Vec<(f64, f64)> {
    let ok: Vec<bool> = c.iter().map(|v| v.is_finite()).collect();
    let mut out = Vec::new();
    if ok.iter().filter(|&&x| x).count() < 2 {
        return out;
    }
    let k: Vec<f64> = c.iter().map(|v| (v / step).floor()).collect();
    for i in 0..c.len().saturating_sub(1) {
        if !(ok[i] && ok[i + 1] && k[i + 1] != k[i]) {
            continue;
        }
        let (lo, hi) = if c[i] <= c[i + 1] { (c[i], c[i + 1]) } else { (c[i + 1], c[i]) };
        let (j0, j1) = ((lo / step).floor() as i64 + 1, (hi / step).floor() as i64 + 1);
        for j in j0..j1 {
            let v = j as f64 * step;
            let t = if c[i + 1] != c[i] { (v - c[i]) / (c[i + 1] - c[i]) } else { 0.0 };
            out.push((i as f64 + t.clamp(0.0, 1.0), v));
        }
    }
    out
}

/// `_at(p, fi)`.
fn at_f(p: &[Pt], fi: f64) -> (Pt, usize) {
    let i = fi.floor().clamp(0.0, (p.len() - 2) as f64) as usize;
    let t = fi - i as f64;
    let (a, b) = (p[i], p[i + 1]);
    ((a.0 * (1.0 - t) + b.0 * t, a.1 * (1.0 - t) + b.1 * t), i)
}

fn nanmin(v: &[f64]) -> f64 {
    v.iter().copied().filter(|x| !x.is_nan()).fold(f64::INFINITY, f64::min)
}

fn nanmax(v: &[f64]) -> f64 {
    v.iter().copied().filter(|x| !x.is_nan()).fold(f64::NEG_INFINITY, f64::max)
}

/// `round(v / step) % label_every == 0`.
fn big(v: f64, step: f64, every: i64) -> bool {
    ((v / step).round_ties_even() as i64).rem_euclid(every) == 0
}

struct Laid {
    m: M,
    length: f64,
    st: Vec<(f64, f64)>,
    col: String,
    ch: &'static str,
    step: f64,
}

pub fn meas_stations(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (clock, stations, label_every, tick, label_h, on_line, pen, ink) =
        (ps(p, "clock"), pi(p, "stations"), pi(p, "label_every"), pf(p, "tick"), pf(p, "label_h"), pb(p, "on_line"), pf(p, "pen"),
         ps(p, "ink"));
    let ms = r::drawing_marks(s);
    let names: &[&str] = if clock == "auto" { &["km", "seconds"] } else if clock == "km" { &["km"] } else { &["seconds"] };
    let mut found: Vec<(&'static str, &'static str, Vec<M>)> = Vec::new();
    for nm in names {
        let (ch, unit) = if *nm == "km" { ("u_km", "KM") } else { ("dance_t", "S") };
        let got: Vec<M> = ms.iter().filter(|m| r::mchan(m, ch).is_some_and(|c| c.iter().any(|v| v.is_finite()))).cloned().collect();
        if !got.is_empty() {
            found.push((ch, unit, got));
        }
    }
    if found.is_empty() {
        return Ok(Vec::new());
    }
    let us = r::units(s, "line");
    let mut unit_of: HashMap<*const super::kit::Mark, usize> = HashMap::new();
    for (i, u) in us.iter().enumerate() {
        for m in &u.marks {
            unit_of.insert(std::sync::Arc::as_ptr(m), i);
        }
    }
    let allp = r::all_points(&ms);
    let (mut out, mut lay): (Vec<DInk>, Vec<Laid>) = (Vec::new(), Vec::new());
    let over = dctx.place == "over" || dctx.place == "under";
    for (ch, unit, marks) in &found {
        let vals: Vec<f64> = marks.iter().flat_map(|m| r::mchan(m, ch).unwrap().iter().copied()).filter(|v| v.is_finite()).collect();
        let span = if vals.is_empty() { 0.0 } else { nanmax(&vals) - nanmin(&vals) };
        if span <= 0.0 {
            continue;
        }
        let step = r::nice(span / stations as f64);
        let mut first_label = true;
        for m in marks {
            let q = &m.points;
            let sarc = r::arcl(q);
            let col = r::ink_for(ink, unit_of.get(&std::sync::Arc::as_ptr(m)).map(|&i| &us[i]));
            let (mut polys, mut labs, mut st): (Vec<Poly>, Vec<Poly>, Vec<(f64, f64)>) = (Vec::new(), Vec::new(), Vec::new());
            let idx: Vec<f64> = (0..sarc.len()).map(|i| i as f64).collect();
            for (fi, v) in clock_crossings(r::mchan(m, ch).unwrap(), step) {
                let (qq, i) = at_f(q, fi);
                let nrm = r::normal_at(q, i);
                st.push((npmath::interp(&[fi], &idx, &sarc)[0], v));
                if over || on_line {
                    polys.push(vec![(qq.0 - nrm.0 * tick, qq.1 - nrm.1 * tick), (qq.0 + nrm.0 * tick, qq.1 + nrm.1 * tick)]);
                    if big(v, step, label_every) {
                        let lab = format!("{}{}", r::g(v), if first_label { format!(" {unit}") } else { String::new() });
                        first_label = false;
                        labs.extend(r::side_label(qq, nrm, &lab, label_h, &allp, tick + 0.6));
                    }
                }
            }
            polys.extend(labs);
            out.extend(r::inks(polys, pen, &col));
            lay.push(Laid { m: m.clone(), length: sarc[sarc.len() - 1], st, col, ch, step });
        }
    }
    if !lay.is_empty() && (dctx.place == "margin" || dctx.place == "beside") {
        out.extend(stations_bar(dctx, &lay, label_every, label_h, pen));
    }
    Ok(out)
}

fn stations_bar(dctx: &DCtx, lay: &[Laid], label_every: i64, label_h: f64, pen: f64) -> Vec<DInk> {
    let [x0, y0, w, h] = dctx.region;
    let pad = 0.08 * pyfloat::min(w, h) + 2.0;
    let vertical = h > 1.6 * w;
    let gap = 3.0;
    let total = pyfloat::sum(lay.iter().map(|t| t.length)) + gap * (lay.len() as f64 - 1.0);
    let span = (if vertical { h } else { w }) - 2.0 * pad;
    let k = span / pyfloat::max(total, 1e-9);
    let mut out = Vec::new();
    let mut pos = 0.0;
    let tk = pyfloat::max(1.2 * label_h, 1.5);
    let (xb, yb) = (x0 + w * 0.35, y0 + h * 0.42);
    for t in lay {
        let mut polys: Vec<Poly> = Vec::new();
        let (a, b) = (pos, pos + t.length * k);
        if vertical {
            polys.push(vec![(xb, y0 + pad + a), (xb, y0 + pad + b)]);
        } else {
            polys.push(vec![(x0 + pad + a, yb), (x0 + pad + b, yb)]);
        }
        for &(sv, v) in &t.st {
            let tt = pos + sv * k;
            let bg = big(v, t.step, label_every);
            let ln = tk * if bg { 1.0 } else { 0.55 };
            if vertical {
                polys.push(vec![(xb, y0 + pad + tt), (xb + ln, y0 + pad + tt)]);
                if bg {
                    polys.extend(r::tl(&r::g(v), xb + ln + 0.8, y0 + pad + tt - label_h / 2.0, label_h));
                }
            } else {
                polys.push(vec![(x0 + pad + tt, yb), (x0 + pad + tt, yb + ln)]);
                if bg {
                    polys.extend(r::text(&r::g(v), x0 + pad + tt, yb + ln + 0.8, label_h, Anchor::Centre));
                }
            }
        }
        out.extend(r::inks(polys, pen, &t.col));
        pos = b + gap * k;
    }
    let drawn = pyfloat::sum(lay.iter().map(|t| t.length));
    let mut note = format!("{drawn:.0} MM DRAWN");
    for (ch, unit) in [("u_km", "KM OF RIVER"), ("dance_t", "S OF DANCE")] {
        let mm: Vec<&M> = lay.iter().filter(|t| t.ch == ch).map(|t| &t.m).collect();
        if mm.is_empty() {
            continue;
        }
        if ch == "u_km" {
            let v = pyfloat::sum(mm.iter().map(|m| {
                let c = r::mchan(m, ch).unwrap();
                nanmax(c) - nanmin(c)
            }));
            note.push_str(&format!("  {v:.0} {unit}"));
        } else {
            let mut hi = f64::NEG_INFINITY;
            let mut lo = f64::INFINITY;
            for m in &mm {
                hi = pyfloat::max(hi, nanmax(r::mchan(m, ch).unwrap()));
            }
            for m in &mm {
                lo = pyfloat::min(lo, nanmin(r::mchan(m, ch).unwrap()));
            }
            note.push_str(&format!("  {:.1} {unit}", hi - lo));
        }
    }
    let z: Vec<f64> = lay.iter().filter_map(|t| r::mchan(&t.m, "zoom")).flat_map(|c| c.iter().copied()).collect();
    if lay.iter().any(|t| r::mchan(&t.m, "zoom").is_some()) {
        note.push_str(&format!("  ZOOM {:.0}-{:.0}", nanmin(&z), nanmax(&z)));
    }
    let polys = if vertical {
        r::tl(&note.chars().take(28).collect::<String>(), x0 + 1.0, y0 + h - pad + 1.0, 0.8 * label_h)
    } else {
        r::tl(&note, x0 + pad, y0 + h * 0.42 - 1.0 - 1.6 * label_h, 0.8 * label_h)
    };
    out.extend(r::inks(polys, pen, &lay[0].col));
    out
}

// ---------------------------------------------------------------------------
// meas_turning
// ---------------------------------------------------------------------------

/// `turning(p, step, smooth_mm)`: (s, turns) of one polyline, or None when it is under 2 steps long.
fn turning(p: &[Pt], step: f64, smooth_mm: f64) -> Option<(Vec<f64>, Vec<f64>)> {
    let s = r::arcl(p);
    let end = s[s.len() - 1];
    if end < 2.0 * step {
        return None;
    }
    let n = ((end - 0.0) / step).ceil() as usize;
    let t: Vec<f64> = (0..n).map(|i| i as f64 * step + 0.0).collect();
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    let (qx, qy) = (npmath::interp(&t, &s, &xs), npmath::interp(&t, &s, &ys));
    let sig = pyfloat::max(smooth_mm / step, 0.5);
    let (qx, qy) = (gaussian_filter1d(&qx, sig, Mode::Nearest), gaussian_filter1d(&qy, sig, Mode::Nearest));
    let th: Vec<f64> = (1..qx.len()).map(|i| (qy[i] - qy[i - 1]).atan2(qx[i] - qx[i - 1])).collect();
    let th = npmath::unwrap(&th);
    let tau = 2.0 * std::f64::consts::PI;
    Some((t[1..].to_vec(), th.iter().map(|v| (v - th[0]) / tau).collect()))
}

pub fn meas_turning(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (min_len, max_lines, name, exclude, x, smooth, label_h, pen, ink) =
        (pf(p, "min_len"), pi(p, "max_lines") as usize, pi(p, "name") as usize, ps(p, "exclude"), ps(p, "x"), pf(p, "smooth"),
         pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"));
    let skip = kinds_set(exclude);
    let us = r::units(s, "line");
    let mut curves: Vec<(f64, (Vec<f64>, Vec<f64>), &Unit)> = Vec::new();
    for u in &us {
        if skip.contains(&u.family) {
            continue;
        }
        for m in &u.marks {
            if r::mlen(m) >= min_len {
                if let Some(tr) = turning(&m.points, 0.5, smooth) {
                    curves.push((r::mlen(m), tr, u));
                }
            }
        }
    }
    if curves.is_empty() {
        return Ok(Vec::new());
    }
    curves.sort_by(|a, b| (-a.0).total_cmp(&(-b.0)));
    curves.truncate(max_lines);
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let lab_w = if name != 0 { r::text_w("MEANDE +00.0", label_h) + 2.0 } else { 0.0 };
    let gut = r::text_w("-00", label_h) + 2.5;
    let (xa, wa) = (x0 + pad + gut, w - 2.0 * pad - gut - lab_w);
    let mut smax = f64::NEG_INFINITY;
    let mut tmax = f64::NEG_INFINITY;
    for c in &curves {
        smax = pyfloat::max(smax, c.1 .0[c.1 .0.len() - 1]);
    }
    for c in &curves {
        let m = c.1 .1.iter().fold(f64::NEG_INFINITY, |a, v| super::regime::maximum(a, v.abs()));
        tmax = pyfloat::max(tmax, m);
    }
    let tmax = pyfloat::max(tmax, 0.5);
    let yc = y0 + h / 2.0;
    let ky = (h / 2.0 - pad - label_h) / tmax;
    let kx = wa / smax;
    if x == "share" {
        for c in &mut curves {
            let last = c.1 .0[c.1 .0.len() - 1];
            c.1 .0 = c.1 .0.iter().map(|v| v / last * smax).collect();
        }
    }
    let mut out = Vec::new();
    for (_, (sv, tt), u) in &curves {
        let line: Poly = sv.iter().zip(tt).map(|(a, b)| (xa + a * kx, yc - b * ky)).collect();
        out.extend(r::inks(vec![line], pen, &r::ink_for(ink, Some(u))));
    }
    let mut axes = vec![r::rule(xa, yc, xa + wa, yc)];
    let step_t = r::nice(tmax / 4.0);
    let mut v = step_t;
    while v <= tmax + 1e-9 {
        for sg in [1.0, -1.0] {
            let y = yc - sg * v * ky;
            axes.push(r::rule(xa - 1.0, y, xa, y));
            axes.extend(r::text(&r::plus_g(sg * v), xa - 1.6, y - 0.4 * label_h, 0.8 * label_h, Anchor::Right));
        }
        v += step_t;
    }
    axes.extend(r::text("TURNS", xa - 1.6, y0 + pad, 0.8 * label_h, Anchor::Right));
    let step_s = r::nice(smax / 5.0);
    let mut v = step_s;
    while x == "mm" && v <= smax + 1e-9 {
        axes.push(r::rule(xa + v * kx, yc, xa + v * kx, yc + 0.8));
        v += step_s;
    }
    if x == "mm" {
        axes.extend(r::text(&format!("{} MM", r::g(step_s)), xa + step_s * kx, yc + 1.4, 0.8 * label_h, Anchor::Centre));
    }
    out.extend(r::inks(axes, pen, if ink == "source" { "black" } else { ink }));
    let mut named: Vec<f64> = Vec::new();
    for (_, (sv, tt), u) in curves.iter().take(name) {
        let last = tt[tt.len() - 1];
        let mut y = yc - last * ky;
        for &yy in &named {
            if (y - yy).abs() < 1.2 * label_h {
                y = yy + 1.2 * label_h * if y >= yy { 1.0 } else { -1.0 };
            }
        }
        named.push(y);
        let lab = format!("{} {:+.1}", u.label(6), last);
        out.extend(r::inks(r::tl(&lab, xa + sv[sv.len() - 1] * kx + 1.2, y - 0.4 * label_h, 0.8 * label_h), pen, &r::ink_for(ink, Some(u))));
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// meas_roll
// ---------------------------------------------------------------------------

/// `_stretched(polys, x, sw, cy, hh)`: the marks end to end, turned to their joint chord, stretched to the note.
fn stretched(polys: &[&[Pt]], x: f64, sw: f64, cy: f64, hh: f64) -> Vec<Poly> {
    let cat: Vec<Pt> = polys.iter().flat_map(|p| p.iter().copied()).collect();
    let q = r::chord_frame(&cat);
    let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
    for &(a, b) in &q {
        lo = (super::regime::minimum(lo.0, a), super::regime::minimum(lo.1, b));
        hi = (super::regime::maximum(hi.0, a), super::regime::maximum(hi.1, b));
    }
    let kx = sw / pyfloat::max(hi.0 - lo.0, 1e-9);
    let ky = hh / pyfloat::max(hi.1 - lo.1, 1e-9);
    let ky = pyfloat::min(ky, kx * 6.0);
    let mid = (lo.1 + hi.1) / 2.0;
    let mut out = Vec::new();
    let mut i = 0;
    for p in polys {
        let n = p.len();
        out.push(q[i..i + n].iter().map(|z| (x + (z.0 - lo.0) * kx, cy + (z.1 - mid) * ky)).collect());
        i += n;
    }
    out
}

pub fn meas_roll(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (by, lanes, shape, fill, gap0, label_h, axis, pen, ink) =
        (ps(p, "by"), ps(p, "lanes"), ps(p, "shape"), pf(p, "fill"), pf(p, "gap"), pf(p, "label_h"), pb(p, "axis"), pf(p, "pen"),
         ps(p, "ink"));
    let us: Vec<Unit> = r::units(s, by).into_iter().filter(|u| u.length() > 0.0).collect();
    if us.is_empty() {
        return Ok(Vec::new());
    }
    let key = |u: &Unit| -> String {
        if lanes == "family" { u.family.clone() } else { u.hands.first().cloned().unwrap_or_else(|| u.family.clone()) }
    };
    let mut names: Vec<String> = Vec::new();
    for u in &us {
        let k = key(u);
        if !names.contains(&k) {
            names.push(k);
        }
    }
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 2.0, 0.04, 5.0);
    let labs: Vec<String> = names.iter().map(|n| r::short(n, 7)).collect();
    let mut gut = f64::NEG_INFINITY;
    for t in &labs {
        gut = pyfloat::max(gut, r::text_w(t, label_h));
    }
    let gut = gut + 2.5;
    let ax_h = if axis { 2.6 * label_h } else { 0.0 };
    let (xa, wa) = (x0 + pad + gut, w - 2.0 * pad - gut);
    let (ya, ha) = (y0 + pad, h - 2.0 * pad - ax_h);
    let lh = ha / names.len() as f64;
    let total = pyfloat::sum(us.iter().map(|u| u.length()));
    let mut gap = gap0;
    let mut usable = wa - gap * (us.len() as f64 - 1.0);
    if usable <= wa * 0.3 {
        gap = 0.0;
        usable = wa;
    }
    let k = usable / total;
    let mut out = Vec::new();
    let mut x = xa;
    let mut bounds: Vec<(f64, f64, usize)> = Vec::new();
    for u in &us {
        let sw = u.length() * k;
        let lane = names.iter().position(|n| *n == key(u)).unwrap();
        let cy = ya + (lane as f64 + 0.5) * lh;
        let polys: Vec<&[Pt]> = u.marks.iter().map(|m| m.points.as_slice()).filter(|q| q.len() >= 2).collect();
        let col = r::ink_for(ink, Some(u));
        if sw < 0.5 {
            out.extend(r::inks(vec![r::rule(x + sw / 2.0, cy - 0.15 * lh, x + sw / 2.0, cy + 0.15 * lh)], pen, &col));
        } else if shape == "whole" {
            let (sc, off) = r::fit_into(&polys, [x, cy - fill * lh / 2.0, sw, fill * lh], 0.0);
            out.extend(r::inks(polys.iter().map(|q| r::place(q, sc, off)).collect(), pen, &col));
        } else {
            out.extend(r::inks(stretched(&polys, x, sw, cy, fill * lh), pen, &col));
        }
        bounds.push((x, x + sw, u.step));
        x += sw + gap;
    }
    let mut lab_polys: Vec<Poly> = Vec::new();
    for (j, t) in labs.iter().enumerate() {
        lab_polys.extend(r::text(t, xa - 2.0, ya + (j as f64 + 0.5) * lh - label_h / 2.0, label_h, Anchor::Right));
    }
    if axis {
        let yb = ya + ha + 0.8 * label_h;
        lab_polys.push(r::rule(xa, yb, xa + wa, yb));
        let mut prev: Option<usize> = None;
        for &(a, _, st) in &bounds {
            if prev != Some(st) {
                lab_polys.push(r::rule(a, yb, a, yb + 0.7 * label_h));
                prev = Some(st);
            }
        }
        lab_polys.push(r::rule(xa + wa, yb, xa + wa, yb + 0.7 * label_h));
        lab_polys.extend(r::text("0", xa, yb + 0.9 * label_h, 0.8 * label_h, Anchor::Centre));
        lab_polys.extend(r::text(&format!("{total:.0} MM"), xa + wa, yb + 0.9 * label_h, 0.8 * label_h, Anchor::Right));
    }
    out.extend(r::inks(lab_polys, pen, if ink == "source" { "black" } else { ink }));
    Ok(out)
}
