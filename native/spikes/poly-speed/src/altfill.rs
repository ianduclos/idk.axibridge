//! Pure-Rust versions of the three GEOS-bound effects' polygon pipelines
//! (invert, fat_tube, offset_fill) on a pluggable backend (i_overlay or
//! Clipper2). Ring simplification in offset_fill stays GEOS's own (shared by
//! every variant), so a comparison isolates the offsetting itself.

use crate::alt::{self, cl, ring_pts, to_c, C, Reg};
use crate::geosx::{simplified_rings, OfParams};
use axibridge_engine::geom::poly::Join;
use axibridge_engine::geom::{is_closed, Path, Pt};
use rayon::prelude::*;

#[derive(Clone, Copy, PartialEq)]
pub enum Be {
    IOverlay,
    Clipper,
}

pub fn union(b: Be, x: &Reg, y: &Reg) -> Reg {
    match b { Be::IOverlay => alt::io_union(x, y), Be::Clipper => cl::union(x, y) }
}
pub fn diff(b: Be, x: &Reg, y: &Reg) -> Reg {
    match b { Be::IOverlay => alt::io_diff(x, y), Be::Clipper => cl::diff(x, y) }
}
pub fn evenodd(b: Be, x: &Reg) -> Reg {
    match b { Be::IOverlay => alt::io_evenodd(x), Be::Clipper => cl::evenodd(x) }
}
pub fn stroke(b: Be, paths: &[Vec<Pt>], r: f64, q: i32) -> Reg {
    match b { Be::IOverlay => alt::io_stroke(paths, r, q), Be::Clipper => cl::stroke(paths, r, q) }
}
/// strokes in parallel chunks, then one union
pub fn stroke_par(b: Be, paths: &[Vec<Pt>], r: f64, q: i32) -> Reg {
    // chunks of 32 paths, then a pairwise tree of unions, on any thread count:
    // one stroke call over hundreds of overlapping paths is pathological in
    // both libraries (measured: 15 s for i_overlay on the 200k solid case)
    if paths.len() <= 32 {
        return stroke(b, paths, r, q);
    }
    let chunk = 32;
    let parts: Vec<Reg> = paths.par_chunks(chunk).map(|c| stroke(b, c, r, q)).collect();
    // pairwise tree union
    let mut parts = parts;
    while parts.len() > 1 {
        parts = parts.par_chunks(2).map(|p| if p.len() == 2 { union(b, &p[0], &p[1]) } else { p[0].clone() }).collect();
    }
    parts.pop().unwrap_or_default()
}

/// grouped (outer + holes) shapes of a region
pub fn group(x: &Reg) -> Vec<Reg> {
    use i_overlay::core::{fill_rule::FillRule, overlay_rule::OverlayRule};
    use i_overlay::float::single::SingleFloatOverlay;
    x.overlay(&Reg::new(), OverlayRule::Subject, FillRule::NonZero)
}
/// polygon offset (d < 0 erodes), grouped
pub fn offset(b: Be, x: &Reg, d: f64, join: Join, q: i32) -> Vec<Reg> {
    let mitre = match join { Join::Mitre => true, _ => false };
    match b {
        // GEOS mitre_limit 3 <-> a minimum interior angle of 2 asin(1/3)
        Be::IOverlay => alt::io_offset(x, d, if mitre { Some(2.0 * (1.0f64 / 3.0).asin()) } else { None }, q),
        Be::Clipper => group(&cl::offset(x, d, if mitre { Some(3.0) } else { None }, q)),
    }
}

fn area(s: &Reg) -> f64 {
    s.iter().map(|c| {
        let n = c.len();
        (0..n).map(|i| c[i][0] * c[(i + 1) % n][1] - c[(i + 1) % n][0] * c[i][1]).sum::<f64>() / 2.0
    }).sum::<f64>().abs()
}
fn pip(p: [f64; 2], s: &[C]) -> bool {
    let mut c = false;
    for r in s {
        let n = r.len();
        for i in 0..n {
            let (a, b) = (r[i], r[(i + 1) % n]);
            if (a[1] > p[1]) != (b[1] > p[1]) && p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) {
                c = !c;
            }
        }
    }
    c
}

pub fn invert(b: Be, paths: &[Path], margin: f64, sw: f64, page: (f64, f64, f64, f64)) -> Vec<Vec<Pt>> {
    let (px, py, pw, ph) = page;
    if pw - 2.0 * margin <= 0.0 || ph - 2.0 * margin <= 0.0 {
        return vec![];
    }
    let (x0, y0, x1, y1) = (px + margin, py + margin, px + pw - margin, py + ph - margin);
    let boundary: Reg = vec![vec![[x0, y0], [x1, y0], [x1, y1], [x0, y1]]];
    let mut fills: Reg = Vec::new();
    let mut strokes: Vec<Vec<Pt>> = Vec::new();
    for p in paths {
        if p.points.len() < 2 {
            continue;
        }
        if p.filled && p.points.len() >= 4 {
            fills.push(to_c(&p.points));
        } else {
            strokes.push(p.points.clone());
        }
    }
    // invert's rule: a fill's depth = how many other fills CONTAIN it
    // (bbox containment + every vertex inside); even depths unioned, odd
    // depths subtracted (overlapping peers are unioned, not xor-ed)
    let mut mass = if fills.is_empty() { Reg::new() } else { contain_mass(b, &fills) };
    if !strokes.is_empty() {
        let band = stroke_par(b, &strokes, sw / 2.0, 8);
        mass = if mass.is_empty() { band } else { union(b, &mass, &band) };
    }
    let region = if mass.is_empty() { boundary } else { diff(b, &boundary, &mass) };
    region.iter().map(|c| ring_pts(c)).filter(|r| r.len() >= 4 && crate::cmp::length(&[r.clone()]) >= 0.05).collect()
}

pub fn fat_tube(b: Be, paths: &[Path], width: f64, solid: bool, smooth: i32) -> Vec<Vec<Pt>> {
    let r = width / 2.0;
    let ps: Vec<Vec<Pt>> = paths.iter().filter(|p| !p.points.is_empty()).map(|p| p.points.clone()).collect();
    if solid {
        return stroke_par(b, &ps, r, smooth).iter().map(|c| ring_pts(c)).collect();
    }
    let per: Vec<Vec<Vec<Pt>>> = ps.par_iter().map(|p| {
        let reg: Reg = match b {
            Be::IOverlay => alt::io_stroke_shapes(p, r, smooth).into_iter().flatten().collect(),
            Be::Clipper => cl::stroke(std::slice::from_ref(p), r, smooth),
        };
        reg.iter().map(|c| ring_pts(c)).collect()
    }).collect();
    per.concat()
}

fn rings(g: &Reg, p: &OfParams) -> Vec<Vec<Pt>> {
    simplified_rings(g.iter().map(|c| ring_pts(c)).collect(), p.simplify)
}

fn level(b: Be, region: &Reg, depth: f64, p: &OfParams) -> Vec<Reg> {
    let q = p.smooth as i32;
    if p.round_center <= 0.0 {
        return offset(b, region, -depth, p.join, q);
    }
    let mut r = p.round_center * depth;
    while r > 0.05 {
        let e = offset(b, region, -(depth + r), p.join, q);
        if !e.is_empty() {
            let flat: Reg = e.into_iter().flatten().collect();
            return offset(b, &flat, r, Join::Round, q);
        }
        r /= 2.0;
    }
    offset(b, region, -depth, p.join, q)
}

fn medial_tail(b: Be, g: &Reg, p: &OfParams) -> Vec<Vec<Pt>> {
    let (mut lo, mut hi) = (0.0f64, p.spacing);
    let mut best: Option<Reg> = None;
    for _ in 0..6 {
        let mid = (lo + hi) / 2.0;
        let found = offset(b, g, -mid, p.join, p.smooth as i32);
        if found.is_empty() {
            hi = mid;
        } else {
            let mut bi = 0;
            let mut ba = area(&found[0]);
            for (i, s) in found.iter().enumerate().skip(1) {
                let a = area(s);
                if a > ba {
                    ba = a;
                    bi = i;
                }
            }
            best = Some(found.into_iter().nth(bi).unwrap());
            lo = mid;
        }
    }
    match best {
        Some(s) if lo >= 0.5 * p.spacing => rings(&s, p),
        _ => vec![],
    }
}

fn touches(d: &Reg, g: &Reg) -> bool {
    (!d.is_empty() && !d[0].is_empty() && pip(d[0][0], g)) || (!g.is_empty() && !g[0].is_empty() && pip(g[0][0], d))
}

pub fn offset_fill(b: Be, paths: &[Path], p: &OfParams) -> Vec<Path> {
    let mut out = Vec::new();
    let mut fills: Reg = Vec::new();
    for path in paths {
        if !(path.filled && is_closed(&path.points)) {
            out.push(path.clone());
            continue;
        }
        if p.outline {
            out.push(path.clone());
        }
        fills.push(to_c(&path.points));
    }
    if fills.is_empty() {
        return out;
    }
    // symmetric-difference fold of valid polygons = even-odd of their rings
    let lvl0 = group(&evenodd(b, &fills));
    if lvl0.is_empty() {
        return out;
    }
    let region: Reg = lvl0.iter().flatten().cloned().collect();
    let nt = rayon::current_num_threads() as i64;
    let mut levels: Vec<Vec<Reg>> = Vec::new();
    let mut k0 = 1;
    'outer: while k0 <= p.max_rings {
        let k1 = (k0 + nt - 1).min(p.max_rings);
        let batch: Vec<Vec<Reg>> = (k0..=k1).into_par_iter().map(|k| level(b, &region, k as f64 * p.spacing, p)).collect();
        for x in batch {
            let e = x.is_empty();
            levels.push(x);
            if e {
                break 'outer;
            }
        }
        k0 = k1 + 1;
    }
    let mut lvl = lvl0;
    for deeper in levels {
        if p.medial_tail {
            let tails: Vec<Vec<Vec<Pt>>> = lvl.par_iter()
                .map(|g| if deeper.iter().any(|d| touches(d, g)) { vec![] } else { medial_tail(b, g, p) }).collect();
            for r in tails.into_iter().flatten() {
                out.push(Path::open(r));
            }
        }
        if deeper.is_empty() {
            break;
        }
        let rs: Vec<Vec<Vec<Pt>>> = deeper.par_iter().map(|g| rings(g, p)).collect();
        for r in rs.into_iter().flatten() {
            out.push(Path::open(r));
        }
        lvl = deeper;
    }
    let _: Option<&C> = None;
    out
}

/// an interior point the way GEOS's InteriorPointArea finds one: the widest
/// inside interval of the horizontal line through the box's middle
pub fn interior_point(c: &C) -> [f64; 2] {
    let (mut ly, mut hy) = (f64::MAX, f64::MIN);
    for p in c {
        ly = ly.min(p[1]);
        hy = hy.max(p[1]);
    }
    let y = (ly + hy) / 2.0;
    let n = c.len();
    let mut xs: Vec<f64> = Vec::new();
    for i in 0..n {
        let (a, b) = (c[i], c[(i + 1) % n]);
        if (a[1] > y) != (b[1] > y) {
            xs.push(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]));
        }
    }
    xs.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let mut best = (0.0, c[0][0]);
    for w in xs.chunks(2) {
        if w.len() == 2 && w[1] - w[0] > best.0 {
            best = (w[1] - w[0], (w[0] + w[1]) / 2.0);
        }
    }
    [best.1, y]
}

/// `compose.build_mask`'s fill rule (NOT even-odd): fills sorted by area,
/// each one's depth = how many larger fills cover its interior point; even
/// depth unions, odd subtracts, in that order (same-parity runs batched)
pub fn fill_mask(b: Be, fills: &[C]) -> Reg {
    let ccw: Vec<C> = fills.iter().map(|c| { let mut c = c.clone(); if signed(&c) < 0.0 { c.reverse(); } c }).collect();
    let areas: Vec<f64> = ccw.iter().map(|c| signed(c)).collect();
    let mut order: Vec<usize> = (0..ccw.len()).collect();
    order.sort_by(|&i, &j| areas[j].partial_cmp(&areas[i]).unwrap_or(std::cmp::Ordering::Equal));
    let boxes: Vec<(f64, f64, f64, f64)> = ccw.iter().map(|c| c.iter().fold((f64::MAX, f64::MAX, f64::MIN, f64::MIN),
        |q, p| (q.0.min(p[0]), q.1.min(p[1]), q.2.max(p[0]), q.3.max(p[1])))).collect();
    let depth: Vec<usize> = (0..order.len()).into_par_iter().map(|k| {
        let pt = interior_point(&ccw[order[k]]);
        order[..k].iter().filter(|&&j| { let q = boxes[j]; pt[0] >= q.0 && pt[0] <= q.2 && pt[1] >= q.1 && pt[1] <= q.3 }
                                          && pip(pt, std::slice::from_ref(&ccw[j]))).count()
    }).collect();
    let mut mask = Reg::new();
    let mut k = 0;
    while k < order.len() {
        let par = depth[k] % 2;
        let mut e = k;
        while e < order.len() && depth[e] % 2 == par {
            e += 1;
        }
        let run: Reg = order[k..e].iter().map(|&i| ccw[i].clone()).collect();
        let run = match b { Be::IOverlay => alt::io_nonzero(&run), Be::Clipper => cl_nonzero(&run) };
        mask = if par == 0 { if mask.is_empty() { run } else { union(b, &mask, &run) } }
               else if mask.is_empty() { mask } else { diff(b, &mask, &run) };
        k = e;
    }
    mask
}
fn signed(c: &C) -> f64 {
    let n = c.len();
    (0..n).map(|i| c[i][0] * c[(i + 1) % n][1] - c[(i + 1) % n][0] * c[i][1]).sum::<f64>() / 2.0
}
fn cl_nonzero(r: &Reg) -> Reg {
    cl::union(r, &Reg::new())
}

fn contain_mass(b: Be, fills: &[C]) -> Reg {
    let ccw: Vec<C> = fills.iter().map(|c| { let mut c = c.clone(); if signed(&c) < 0.0 { c.reverse(); } c }).collect();
    let boxes: Vec<(f64, f64, f64, f64)> = ccw.iter().map(|c| c.iter().fold((f64::MAX, f64::MAX, f64::MIN, f64::MIN),
        |q, p| (q.0.min(p[0]), q.1.min(p[1]), q.2.max(p[0]), q.3.max(p[1])))).collect();
    let odd: Vec<bool> = (0..ccw.len()).into_par_iter().map(|i| {
        let bi = boxes[i];
        (0..ccw.len()).filter(|&j| {
            let bj = boxes[j];
            j != i && bj.0 <= bi.0 && bj.1 <= bi.1 && bj.2 >= bi.2 && bj.3 >= bi.3
                && ccw[i].iter().all(|p| pip(*p, std::slice::from_ref(&ccw[j])))
        }).count() % 2 == 1
    }).collect();
    let even: Reg = ccw.iter().zip(&odd).filter(|x| !*x.1).map(|x| x.0.clone()).collect();
    let oddr: Reg = ccw.iter().zip(&odd).filter(|x| *x.1).map(|x| x.0.clone()).collect();
    let nz = |r: &Reg| match b { Be::IOverlay => alt::io_nonzero(r), Be::Clipper => cl_nonzero(r) };
    let m = if even.is_empty() { Reg::new() } else { nz(&even) };
    if oddr.is_empty() || m.is_empty() { m } else { diff(b, &m, &nz(&oddr)) }
}
