//! `_hand_drift/penrender.py`: a regime stroke inked in one of five nib styles (a, b+, c, e, c+e),
//! with pen-lift chaining over a coverage raster (the app's numpy raster, not Pillow).

use crate::geom::poly::{self, Buffer, Geom, GeomLike, GeomOps};
use crate::geom::Pt;

use super::regime::{self, densify, maximum, plen, polys, ring, smoothstep, split_runs, Knn, Stroke};
use super::scipy::{self, Mode};

pub const LANE_SPACING: f64 = 0.85;
pub const LANE_COVER: f64 = 0.95;
const CHAIN_PXMM: f64 = 10.0;

pub fn mass_fill(st: &Stroke) -> Stroke {
    let mut f: Vec<f64> = st.r.iter().map(|&r| smoothstep((r - 1.0) / 0.25)).collect();
    if let Some(sf) = &st.fill {
        f = f.iter().zip(sf).map(|(&a, &b)| maximum(a, b)).collect();
    }
    let mut s = st.clone();
    s.fill = Some(f.into_iter().map(|v| v.clamp(0.0, 1.0)).collect());
    s
}

pub fn with_fill(st: &Stroke, f: &[f64]) -> Stroke {
    let m = mass_fill(st);
    let mf = m.fill.as_ref().unwrap();
    let mut s = st.clone();
    s.fill = Some(f.iter().zip(mf).map(|(&a, &b)| {
        let v = maximum(a, b);
        if v < 0.0 { 0.0 } else if v > 1.0 { 1.0 } else { v }
    }).collect());
    s
}

/// `ideal_ink(G, runs, pen)`.
pub fn ideal_ink(g: &Option<Geom>, runs: &[Vec<Pt>], pen: f64) -> Result<Option<Geom>, String> {
    let b16 = Buffer { quad_segs: 16, ..Buffer::METHOD };
    let mut parts = Vec::new();
    if let Some(gg) = g.as_ref().filter(|g| !g.is_empty()) {
        parts.push(gg.buffer(0.5 * pen, &b16)?);
    }
    for r in runs {
        if r.len() >= 2 {
            parts.push(Geom::line_string(r)?.buffer(0.5 * pen, &b16)?);
        } else if r.len() == 1 {
            parts.push(Geom::point(r[0].0, r[0].1).buffer(0.5 * pen, &Buffer::METHOD)?);
        }
    }
    Ok(if parts.is_empty() { None } else { Some(poly::unary_union(parts.iter())?) })
}

pub struct Frame {
    pub p: Vec<Pt>,
    pub a: Vec<f64>,
    pub u: Vec<Pt>,
    pub t: Vec<Pt>,
    pub n: Vec<Pt>,
    pub h: Vec<f64>,
    pub f: Vec<f64>,
    pub closed: bool,
}

pub fn gradient_pts(p: &[Pt]) -> Vec<Pt> {
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    super::npmath::gradient(&xs).into_iter().zip(super::npmath::gradient(&ys)).collect()
}

/// `_centre_frame(st, pen)`.
pub fn centre_frame(st: &Stroke, pen: f64) -> Option<Frame> {
    let pr = regime::prep(st, pen);
    let p = pr.q.points.clone();
    if p.len() < 3 {
        return None;
    }
    let t: Vec<Pt> = if pr.q.closed {
        let mut ext: Vec<Pt> = p[p.len() - 3..].to_vec();
        ext.extend_from_slice(&p);
        ext.extend_from_slice(&p[..3]);
        let g = gradient_pts(&ext);
        g[3..g.len() - 3].to_vec()
    } else {
        gradient_pts(&p)
    };
    let mode = if pr.q.closed { Mode::Wrap } else { Mode::Nearest };
    let tx = scipy::gaussian_filter1d(&t.iter().map(|v| v.0).collect::<Vec<_>>(), 1.0, mode);
    let ty = scipy::gaussian_filter1d(&t.iter().map(|v| v.1).collect::<Vec<_>>(), 1.0, mode);
    let t: Vec<Pt> = tx.iter().zip(&ty).map(|(&x, &y)| {
        let nrm = (x * x + y * y).sqrt() + 1e-12;
        (x / nrm, y / nrm)
    }).collect();
    let n: Vec<Pt> = t.iter().map(|&(x, y)| (-y, x)).collect();
    let h: Vec<f64> = (0..p.len()).map(|i| {
        let s = (pr.u[i].0 * t[i].1 - pr.u[i].1 * t[i].0).abs();
        pr.a[i] * s + pr.rr[i]
    }).collect();
    let f = mass_fill(&pr.q).fill.unwrap();
    Some(Frame { p, a: pr.a, u: pr.u, t, n, h, f, closed: pr.q.closed })
}

/// `_runs(mask, closed)`.
pub fn runs(mask: &[bool], closed: bool) -> Vec<Vec<usize>> {
    let idx: Vec<usize> = (0..mask.len()).filter(|&i| mask[i]).collect();
    if idx.is_empty() {
        return vec![];
    }
    if closed && mask.iter().all(|&m| m) {
        let mut r: Vec<usize> = (0..mask.len()).collect();
        r.push(0);
        return vec![r];
    }
    let mut segs = split_runs(&idx);
    if closed && segs.len() > 1 && mask[0] && mask[mask.len() - 1] {
        let mut first = segs.pop().unwrap();
        first.extend_from_slice(&segs[0]);
        let mut out = vec![first];
        out.extend(segs.drain(1..));
        segs = out;
    }
    segs
}

/// `_clip(paths, region, min_len)`.
pub fn clip_paths(paths: Vec<Vec<Pt>>, region: &mut Geom, min_len: f64) -> Result<Vec<Vec<Pt>>, String> {
    if region.is_empty() {
        return Ok(vec![]);
    }
    region.prepare();
    let mut out = Vec::new();
    for p in paths {
        if p.len() < 2 {
            continue;
        }
        let ls = Geom::line_string(&p)?;
        if region.contains(&ls)? {
            out.push(p);
            continue;
        }
        for c in regime::lines(&ls.intersection(&*region)?) {
            if c.len() >= 2 && plen(&c) >= min_len {
                out.push(c);
            }
        }
    }
    Ok(out)
}

/// `_coverage_mask(paths, pen, box, pxmm)`.
fn coverage_mask(paths: &[Vec<Pt>], pen: f64, bx: (f64, f64, f64, f64), pxmm: f64) -> (Vec<bool>, usize, usize) {
    let (x0, y0, x1, y1) = bx;
    let w = ((x1 - x0) * pxmm).ceil() as usize + 1;
    let h = ((y1 - y0) * pxmm).ceil() as usize + 1;
    let mut m = vec![false; h * w];
    for p in paths {
        let mut q: Vec<Pt> = p.iter().map(|&(x, y)| ((x - x0) * pxmm, (y - y0) * pxmm)).collect();
        if q.len() >= 2 {
            q = densify(&q, 0.5);
        }
        for (x, y) in q {
            let ix = (crate::pyfloat::round(x)).clamp(0, w as i64 - 1) as usize;
            let iy = (crate::pyfloat::round(y)).clamp(0, h as i64 - 1) as usize;
            m[iy * w + ix] = true;
        }
    }
    let r = 0.5 * pen * pxmm;
    if r >= 0.5 {
        m = scipy::binary_dilation(&m, h, w, &scipy::disc(r));
    }
    let k = (r.floor() as i64 - 1).max(0);
    if k > 0 {
        m = scipy::binary_erosion(&m, h, w, &scipy::disc(k as f64));
    }
    (m, h, w)
}

pub fn dist(a: Pt, b: Pt) -> f64 {
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    (dx * dx + dy * dy).sqrt()
}

/// `chain(paths, pen, cover=, max_jump=None)`: join paths whose pen-up move stays on ink.
fn chain(paths: Vec<Vec<Pt>>, pen: f64, cover: &[Vec<Pt>]) -> Vec<Vec<Pt>> {
    let paths: Vec<Vec<Pt>> = paths.into_iter().filter(|p| p.len() >= 2).collect();
    if paths.len() < 2 {
        return paths;
    }
    let max_jump = 6.0;
    let pxmm = CHAIN_PXMM;
    let mut inked: Vec<Vec<Pt>> = paths.clone();
    inked.extend(cover.iter().filter(|c| c.len() >= 2).cloned());
    let all = inked.iter().flatten();
    let (mut mnx, mut mny, mut mxx, mut mxy) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    for &(x, y) in all {
        mnx = mnx.min(x);
        mny = mny.min(y);
        mxx = mxx.max(x);
        mxy = mxy.max(y);
    }
    let mg = 2.0 * pen + 2.0 / pxmm;
    let bx = (mnx - mg, mny - mg, mxx + mg, mxy + mg);
    let (mask, hm, wm) = coverage_mask(&inked, pen, bx, pxmm);
    let ok = |a: Pt, b: Pt| -> bool {
        let d = dist(a, b);
        if d > max_jump {
            return false;
        }
        if d <= 0.5 * pen {
            return true;
        }
        let n = (d * pxmm * 1.5).ceil() as usize + 1;
        let t = super::npmath::linspace(0.0, 1.0, n);
        t.iter().all(|&tt| {
            let sx = (a.0 + tt * (b.0 - a.0) - bx.0) * pxmm;
            let sy = (a.1 + tt * (b.1 - a.1) - bx.1) * pxmm;
            let ix = crate::pyfloat::round(sx).clamp(0, wm as i64 - 1) as usize;
            let iy = crate::pyfloat::round(sy).clamp(0, hm as i64 - 1) as usize;
            mask[iy * wm + ix]
        })
    };
    let closed: Vec<bool> = paths.iter().map(|p| p.len() > 2 && regime::allclose(p[0], p[p.len() - 1])).collect();
    let trees: Vec<Option<Knn>> = paths.iter().zip(&closed)
        .map(|(p, &c)| c.then(|| Knn::new(p[..p.len() - 1].to_vec(), pen.max(0.05) * 4.0))).collect();
    let mut left: Vec<usize> = (0..paths.len()).collect();
    let mut out = Vec::new();
    let mut cur = paths[left.remove(0)].clone();
    while !left.is_empty() {
        let end = cur[cur.len() - 1];
        let mut cands: Vec<(f64, usize, u8, usize)> = left.iter().map(|&k| {
            if closed[k] {
                let nb = trees[k].as_ref().unwrap().query(end, 1);
                (nb[0].0, k, 2u8, nb[0].1)
            } else {
                let p = &paths[k];
                let (a0, a1) = (dist(p[0], end), dist(p[p.len() - 1], end));
                if a0 <= a1 { (a0, k, 0u8, 0) } else { (a1, k, 1u8, 0) }
            }
        }).collect();
        cands.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        let mut joined = false;
        for &(_, k, how, j) in cands.iter().take(6) {
            let p = &paths[k];
            let nxt: Vec<Pt> = match how {
                2 => {
                    let rg = &p[..p.len() - 1];
                    let mut v = rg[j..].to_vec();
                    v.extend_from_slice(&rg[..j]);
                    v.push(rg[j]);
                    v
                }
                1 => p.iter().rev().copied().collect(),
                _ => p.clone(),
            };
            if ok(end, nxt[0]) {
                cur.extend(nxt);
                left.retain(|&x| x != k);
                joined = true;
                break;
            }
        }
        if !joined {
            out.push(std::mem::take(&mut cur));
            let k = cands[0].1;
            left.retain(|&x| x != k);
            cur = paths[k].clone();
        }
    }
    out.push(cur);
    out
}

/// `_lanes_c(fr, pen)`.
pub fn lanes_c(fr: &Frame, pen: f64) -> Vec<Vec<Pt>> {
    let sp = LANE_SPACING * pen;
    let cov = LANE_COVER * pen;
    let live: Vec<bool> = fr.f.iter().map(|&f| f < 0.95).collect();
    let hmax = fr.h.iter().fold(0.0f64, |m, &v| maximum(m, v));
    let jn = (hmax / sp).ceil() as i64 + 1;
    let mut out = Vec::new();
    for j in -jn..=jn {
        let on: Vec<bool> = (0..fr.h.len()).map(|i| {
            let o = if j == 0 { 2.0 * fr.h[i] > cov } else { fr.h[i] > (j.abs() - 1) as f64 * sp + cov };
            o && live[i]
        }).collect();
        for seg in runs(&on, fr.closed) {
            if seg.len() < 2 {
                continue;
            }
            let c: Vec<Pt> = seg.iter().map(|&i| {
                let s = j as f64 * sp;
                (fr.p[i].0 + s * fr.n[i].0, fr.p[i].1 + s * fr.n[i].1)
            }).collect();
            if plen(&c) >= pen {
                out.push(c);
            }
        }
    }
    out
}

/// `_lanes_e(fr, pen)`.
pub fn lanes_e(fr: &Frame, pen: f64) -> Vec<Vec<Pt>> {
    let n = fr.p.len();
    let sin: Vec<f64> = (0..n).map(|i| (fr.u[i].0 * fr.t[i].1 - fr.u[i].1 * fr.t[i].0).abs()).collect();
    let live: Vec<bool> = fr.f.iter().map(|&f| f < 0.95).collect();
    let amax = fr.a.iter().fold(0.0f64, |m, &v| maximum(m, v));
    let cov = LANE_COVER * pen;
    if 2.0 * amax <= cov {
        return vec![];
    }
    let m = (libm_log2(crate::pyfloat::max(2.0 * amax / (LANE_SPACING * pen), 1.0))).ceil() as i64;
    let n1 = 1i64 << m.max(1);
    let d1: Vec<f64> = (0..n).map(|i| 2.0 * fr.a[i] * sin[i] / n1 as f64).collect();
    let mut out = Vec::new();
    for j in 1..n1 {
        let lvl = (j & -j).trailing_zeros() as i64;
        let stride = (1i64 << (lvl + 1)) as f64;
        let on: Vec<bool> = (0..n).map(|i| stride * d1[i] > cov && live[i]).collect();
        let lam = -1.0 + 2.0 * j as f64 / n1 as f64;
        for seg in runs(&on, fr.closed) {
            if seg.len() < 2 {
                continue;
            }
            let c: Vec<Pt> = seg.iter().map(|&i| {
                let s = lam * fr.a[i];
                (fr.p[i].0 + s * fr.u[i].0, fr.p[i].1 + s * fr.u[i].1)
            }).collect();
            if plen(&c) >= pen {
                out.push(c);
            }
        }
    }
    out
}

/// `touch_up(paths, ink, pen)`.
pub fn touch_up(paths: &[Vec<Pt>], ink: &Option<Geom>, pen: f64) -> Result<Vec<Vec<Pt>>, String> {
    let Some(ink) = ink.as_ref().filter(|g| !g.is_empty()) else { return Ok(vec![]) };
    if paths.is_empty() {
        return Ok(vec![]);
    }
    let b6 = Buffer { quad_segs: 6, ..Buffer::METHOD };
    let bufs: Vec<Geom> = super::gfast::buffer_lines(paths, 0.49 * pen, &b6)?;
    let cov = super::gfast::unary_union(&bufs)?;
    let hole = ink.buffer(-0.05 * pen, &Buffer::METHOD)?.difference(&cov)?;
    let ma = crate::pyfloat::pow(0.35 * pen, 2.0);   // Python `x ** 2`: libm pow (PORTING rule 4)
    if super::gfast::on() {
        return super::gfast::touch_up_lanes(&hole, pen, ma);
    }
    let mut out = Vec::new();
    for h in polys(&hole) {
        if h.area() < ma {
            continue;
        }
        let mut g = h.buffer(-0.3 * pen, &Buffer::METHOD)?;
        if g.is_empty() {
            g = h.buffer(-0.1 * pen, &Buffer::METHOD)?;
        }
        let mut k = 0;
        while !g.is_empty() && k < 100 {
            for p in polys(&g) {
                out.push(ring(p.exterior().coords()));
                out.extend(p.interiors().iter().map(|i| ring(i.coords())));
            }
            g = g.buffer(-LANE_SPACING * pen, &Buffer::METHOD)?;
            k += 1;
        }
    }
    Ok(out.into_iter().filter(|o| o.len() >= 3).collect())
}

/// `ink(strokes, style, pen)` -> (outline rings, the other passes).
pub fn ink(sts: &[Stroke], style: &str, pen: f64) -> Result<(Vec<Vec<Pt>>, Vec<Vec<Pt>>), String> {
    let sts: Vec<Stroke> = sts.iter().filter(|s| !s.is_empty()).cloned().collect();
    if sts.is_empty() {
        return Ok((vec![], vec![]));
    }
    if style == "a" {
        let p = regime::render_parts(&sts, pen)?;
        let mut rest = p.runs;
        rest.extend(p.fill);
        return Ok((p.rings, rest));
    }
    if style == "b+" {
        let filled: Vec<Stroke> = sts.iter().map(|st| {
            let f: Vec<f64> = st.r.iter().map(|&r| smoothstep(r / 0.3)).collect();
            with_fill(st, &f)
        }).collect();
        let p = regime::render_parts(&filled, pen)?;
        let mut rest = p.runs;
        rest.extend(p.fill);
        return Ok((p.rings.clone(), chain(rest, pen, &p.rings)));
    }
    let kinds: &[&str] = if style == "c+e" { &["c", "e"] } else if style == "c" { &["c"] } else { &["e"] };
    let mf: Vec<Stroke> = sts.iter().map(mass_fill).collect();
    let parts = regime::render_parts(&mf, pen)?;
    let mut lanes = Vec::new();
    for st in &sts {
        let Some(fr) = centre_frame(st, pen) else { continue };
        for k in kinds {
            lanes.extend(if *k == "c" { lanes_c(&fr, pen) } else { lanes_e(&fr, pen) });
        }
    }
    if let Some(g) = parts.g.as_ref() {
        if !lanes.is_empty() {
            let mut region = g.buffer(0.05 * pen, &Buffer::METHOD)?;
            lanes = clip_paths(lanes, &mut region, pen)?;
        }
    }
    let mut drawn = parts.runs.clone();
    drawn.extend(parts.fill.iter().cloned());
    drawn.extend(lanes);
    let mut tu_in = parts.rings.clone();
    tu_in.extend(drawn.iter().cloned());
    let ideal = ideal_ink(&parts.g, &parts.runs, pen)?;
    drawn.extend(touch_up(&tu_in, &ideal, pen)?);
    Ok((parts.rings.clone(), chain(drawn, pen, &parts.rings)))
}

extern "C" {
    #[link_name = "log2"]
    fn c_log2(x: f64) -> f64;
}

#[inline(never)]
fn libm_log2(x: f64) -> f64 {
    unsafe { c_log2(x) }
}
