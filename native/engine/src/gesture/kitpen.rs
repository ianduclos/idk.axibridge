//! The kit's `_research/penrender.py` (research commit c712045) as `renderers_base.nib` calls it:
//! `nib_style(style)` as `regime.render`'s `nib_renderer` hook, for the styles the renderer
//! offers (a, b, b+, c, e, c+e, b++c+e). It differs from the Hand Drift copy
//! (`penrender.rs`) in three places, which is why it is its own file:
//!
//! - the pen-lift coverage mask is Pillow's raster (`ImageDraw.line(width, joint="curve")` and
//!   end-cap ellipses, `pildraw.rs`), not the app's numpy raster, at 20 px/mm;
//! - `chain` finds a ring's entry vertex by `argmin` (no cKDTree, so no tie question) and sorts
//!   candidates by distance alone (stable);
//! - the hook builds on `regime.render`'s spliced paths, and the inset styles (b, b+) re-render
//!   their own strokes.
//!
//! What the diff shows identical is shared from `penrender.rs` (`_centre_frame`, `_lanes_c`,
//! `_lanes_e`, `touch_up`, `ideal_ink`, `_mass_fill`, `_with_fill`, `_runs`, `_clip` inside).

use crate::geom::poly::{Buffer, Geom, GeomLike, GeomOps};
use crate::geom::Pt;

use super::penrender::{self as hd, clip_paths, dist};
use super::pildraw::Canvas;
use super::regime::{self, smoothstep, RawParts, Stroke};
use super::scipy;

const PXMM: f64 = 20.0;

/// `AXENGINE_GESTURE_TIMING=1`: stage times on stderr (CPU-bound stages, for profiling).
pub fn tick(label: &str, t: std::time::Instant) {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if *ON.get_or_init(|| std::env::var_os("AXENGINE_GESTURE_TIMING").is_some()) {
        eprintln!("  {label}: {:.1} ms", t.elapsed().as_secs_f64() * 1000.0);
    }
}

/// `_coverage_mask(paths, pen, box, pxmm)`: Pillow lines and end discs, eroded by pen/2 less 1 px.
fn coverage_mask(paths: &[Vec<Pt>], pen: f64, bx: (f64, f64, f64, f64), pxmm: f64) -> (Vec<bool>, usize, usize) {
    let (x0, y0, x1, y1) = bx;
    let w = ((x1 - x0) * pxmm).ceil() as i32 + 1;
    let h = ((y1 - y0) * pxmm).ceil() as i32 + 1;
    let mut img = Canvas::new(w, h);
    let rpx = 0.5 * pen * pxmm;
    let lw = crate::pyfloat::round(pen * pxmm).max(1) as i32;
    for p in paths {
        let q: Vec<Pt> = p.iter().map(|&(x, y)| ((x - x0) * pxmm, (y - y0) * pxmm)).collect();
        if q.len() >= 2 {
            img.line(&q, 255, lw, true);
        }
        for v in [q[0], q[q.len() - 1]] {
            img.ellipse_filled([(v.0 - rpx, v.1 - rpx), (v.0 + rpx, v.1 + rpx)], 255);
        }
    }
    let m: Vec<bool> = img.px.iter().map(|&v| v > 127).collect();
    let k = (((0.5 * pen * pxmm).floor()) as i64 - 1).max(0);
    let (hu, wu) = (h as usize, w as usize);
    if k > 0 {
        return (scipy::binary_erosion(&m, hu, wu, &scipy::disc(k as f64)), hu, wu);
    }
    (m, hu, wu)
}

/// A path's bounding box, for a lower bound of its vertex distances.
struct BBox {
    x0: f64,
    y0: f64,
    x1: f64,
    y1: f64,
}

impl BBox {
    fn of(p: &[Pt]) -> BBox {
        let mut b = BBox { x0: f64::INFINITY, y0: f64::INFINITY, x1: f64::NEG_INFINITY, y1: f64::NEG_INFINITY };
        for &(x, y) in p {
            b.x0 = b.x0.min(x);
            b.y0 = b.y0.min(y);
            b.x1 = b.x1.max(x);
            b.y1 = b.y1.max(y);
        }
        b
    }

    /// Below every `dist(vertex, q)`: the box distance, less a relative margin for rounding.
    fn lower_bound(&self, q: Pt) -> f64 {
        let dx = (self.x0 - q.0).max(q.0 - self.x1).max(0.0);
        let dy = (self.y0 - q.1).max(q.1 - self.y1).max(0.0);
        (dx * dx + dy * dy).sqrt() * (1.0 - 1e-12)
    }
}

/// `chain(paths, pen, max_jump=None, pxmm=20)`.
pub fn chain(paths: Vec<Vec<Pt>>, pen: f64) -> Vec<Vec<Pt>> {
    let paths: Vec<Vec<Pt>> = paths.into_iter().filter(|p| p.len() >= 2).collect();
    if paths.len() < 2 {
        return paths;
    }
    let max_jump = 6.0;
    let pxmm = PXMM;
    // numpy's min / max reductions over finite values: any order gives the same value
    let (mut mnx, mut mny, mut mxx, mut mxy) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    for &(x, y) in paths.iter().flatten() {
        mnx = mnx.min(x);
        mny = mny.min(y);
        mxx = mxx.max(x);
        mxy = mxy.max(y);
    }
    let m = 2.0 * pen + 2.0 / pxmm;
    let bx = (mnx - m, mny - m, mxx + m, mxy + m);
    let t0 = std::time::Instant::now();
    let (mask, hm, wm) = coverage_mask(&paths, pen, bx, pxmm);
    tick(&format!("chain mask {}x{} for {} paths", wm, hm, paths.len()), t0);
    let t0 = std::time::Instant::now();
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
    let boxes: Vec<BBox> = paths.iter().map(|p| BBox::of(&p[..p.len() - 1])).collect();
    let mut left: Vec<usize> = (0..paths.len()).collect();
    let mut out = Vec::new();
    let mut cur = paths[left.remove(0)].clone();
    while !left.is_empty() {
        let end = cur[cur.len() - 1];
        // The six nearest candidates in Python's stable order (distance, then position in `left`).
        // A ring is measured only when its box could hold one of them: its box distance is a lower
        // bound of every vertex distance, so a ring whose bound exceeds the sixth exact distance
        // found cannot be among them, and the stable sort of the measured ones gives the same six.
        let mut cands: Vec<(f64, usize, u8, usize, usize)> = Vec::with_capacity(left.len());
        let mut rings: Vec<(f64, usize, usize)> = Vec::new();
        for (pos, &k) in left.iter().enumerate() {
            let p = &paths[k];
            if closed[k] {
                rings.push((boxes[k].lower_bound(end), pos, k));
            } else {
                let (d0, d1) = (dist(p[0], end), dist(p[p.len() - 1], end));
                cands.push(if d0 <= d1 { (d0, pos, 0u8, k, 0) } else { (d1, pos, 1u8, k, 0) });
            }
        }
        rings.sort_by(|a, b| a.0.total_cmp(&b.0));
        let sixth = |c: &Vec<(f64, usize, u8, usize, usize)>| -> f64 {
            if c.len() < 6 {
                return f64::INFINITY;
            }
            let mut d: Vec<f64> = c.iter().map(|x| x.0).collect();
            d.select_nth_unstable_by(5, |a, b| a.total_cmp(b));
            d[5]
        };
        let mut bound = sixth(&cands);
        for (n, &(lb, pos, k)) in rings.iter().enumerate() {
            if lb > bound {
                break;
            }
            let p = &paths[k];
            let (j, d) = regime::argmin_dist(&p[..p.len() - 1], end);
            cands.push((d, pos, 2u8, k, j));
            if n % 8 == 7 || cands.len() == 6 {
                bound = sixth(&cands);
            }
        }
        cands.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        let cands: Vec<(f64, usize, u8, usize)> = cands.into_iter().map(|(d, _, h, k, j)| (d, k, h, j)).collect();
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
    tick("chain joins", t0);
    out
}

/// `inset(k)(strokes, pen)`: (b) k = 6, (b+) k = None. Re-renders its own strokes.
fn inset(sts: &[Stroke], pen: f64, k: Option<f64>) -> Result<Vec<Vec<Pt>>, String> {
    let filled: Vec<Stroke> = sts.iter().map(|st| {
        let w = regime::ink_width(st, pen, Some(2.0));
        let f: Vec<f64> = st.r.iter().zip(&w).map(|(&r, &wi)| {
            let nib = smoothstep(r / 0.3);
            match k {
                None => nib,
                Some(k) => nib * (1.0 - smoothstep((wi / pen - k) / (0.5 * k))),
            }
        }).collect();
        hd::with_fill(st, &f)
    }).collect();
    let (paths, _) = regime::render_kit(&filled, pen)?;
    Ok(chain(paths, pen))
}

/// The style's hook on one mark: `nib_style(style)(strokes, pen, paths=, parts=)`. `paths` are
/// `regime.render`'s spliced polylines, `parts` its raw pieces. Style "a" is no hook.
pub fn style(style: &str, sts: &[Stroke], pen: f64, paths: Vec<Vec<Pt>>, parts: &RawParts) -> Result<Vec<Vec<Pt>>, String> {
    let (fill, kinds): (Option<Option<f64>>, &[&str]) = match style {
        "a" => return Ok(paths),
        "b" => return inset(sts, pen, Some(6.0)),
        "b+" => return inset(sts, pen, None),
        "c" => (None, &["c"]),
        "e" => (None, &["e"]),
        "c+e" => (None, &["c", "e"]),
        "b++c+e" => (Some(None), &["c", "e"]),
        s => return Err(format!("nib style {s:?} is not ported")),
    };
    let base = match fill {
        Some(k) => inset(sts, pen, k)?,
        None => paths,
    };
    let t0 = std::time::Instant::now();
    let mut lanes = Vec::new();
    for st in sts {
        let Some(fr) = hd::centre_frame(st, pen) else { continue };
        for k in kinds {
            lanes.extend(if *k == "c" { hd::lanes_c(&fr, pen) } else { hd::lanes_e(&fr, pen) });
        }
    }
    if let Some(g) = parts.g.as_ref() {
        if !lanes.is_empty() {
            let mut region = g.buffer(0.05 * pen, &Buffer::METHOD)?;
            lanes = clip_paths(lanes, &mut region, pen)?;
        }
    }
    tick("lanes + clip", t0);
    let t0 = std::time::Instant::now();
    let mut drawn = base;
    drawn.extend(lanes);
    let ideal = hd::ideal_ink(&parts.g, &parts.runs, pen)?;
    let tu = hd::touch_up(&drawn, &ideal, pen)?;
    drawn.extend(tu);
    tick("ideal ink + touch_up", t0);
    Ok(chain(drawn, pen))
}

/// GEOS's `Distance::pointToSegment` (GEOS is compiled with `-ffp-contract=off`).
fn point_to_segment(p: Pt, a: Pt, b: Pt) -> f64 {
    let d = |u: Pt, v: Pt| {
        let (dx, dy) = (u.0 - v.0, u.1 - v.1);
        (dx * dx + dy * dy).sqrt()
    };
    if a == b {
        return d(p, a);
    }
    let l2 = (b.0 - a.0) * (b.0 - a.0) + (b.1 - a.1) * (b.1 - a.1);
    let r = ((p.0 - a.0) * (b.0 - a.0) + (p.1 - a.1) * (b.1 - a.1)) / l2;
    if r <= 0.0 {
        return d(p, a);
    }
    if r >= 1.0 {
        return d(p, b);
    }
    let s = ((a.1 - p.1) * (b.0 - a.0) - (a.0 - p.0) * (b.1 - a.1)) / l2;
    s.abs() * l2.sqrt()
}

/// `renderers_base._on_outline(p, G, pen)`: a closed path running along the silhouette boundary,
/// i.e. `max(shapely.distance(points(p), G.boundary)) <= 0.05 * pen`. GEOS's point-to-boundary
/// distance is the minimum of `pointToSegment` over the boundary's segments, so the test is "every
/// point has a segment within tol": only segments whose box comes near the point are evaluated
/// (a grid of 2·tol cells, built once per mark), with GEOS's own arithmetic, so the answer is
/// GEOS's.
pub struct Outline {
    tol: f64,
    cell: f64,
    segs: Vec<(Pt, Pt)>,
    grid: std::collections::HashMap<(i64, i64), Vec<u32>>,
}

impl Outline {
    pub fn new(g: &Option<Geom>, pen: f64) -> Outline {
        let tol = 0.05 * pen;
        let cell = 2.0 * tol + 1e-9;
        let mut o = Outline { tol, cell, segs: Vec::new(), grid: Default::default() };
        let Some(g) = g.as_ref().filter(|g| !g.is_empty()) else { return o };
        for poly in regime::polys(g) {
            let mut rings = vec![poly.exterior().coords()];
            rings.extend(poly.interiors().iter().map(|r| r.coords()));
            for r in rings {
                o.segs.extend(r.windows(2).map(|w| (w[0], w[1])));
            }
        }
        for (k, &(a, b)) in o.segs.iter().enumerate() {
            let (i0, j0) = o.key(a.0.min(b.0), a.1.min(b.1));
            let (i1, j1) = o.key(a.0.max(b.0), a.1.max(b.1));
            for i in i0..=i1 {
                for j in j0..=j1 {
                    o.grid.entry((i, j)).or_default().push(k as u32);
                }
            }
        }
        o
    }

    fn key(&self, x: f64, y: f64) -> (i64, i64) {
        ((x / self.cell).floor() as i64, (y / self.cell).floor() as i64)
    }

    fn near(&self, q: Pt) -> bool {
        let m = self.tol * 1.001 + 1e-9;
        let (i0, j0) = self.key(q.0 - m, q.1 - m);
        let (i1, j1) = self.key(q.0 + m, q.1 + m);
        for i in i0..=i1 {
            for j in j0..=j1 {
                if let Some(ks) = self.grid.get(&(i, j)) {
                    for &k in ks {
                        let (a, b) = self.segs[k as usize];
                        if point_to_segment(q, a, b) <= self.tol {
                            return true;
                        }
                    }
                }
            }
        }
        false
    }

    /// The test for one closed path (G empty or absent: false).
    pub fn on_outline(&self, p: &[Pt]) -> bool {
        !self.segs.is_empty() && p.iter().all(|&q| self.near(q))
    }
}
