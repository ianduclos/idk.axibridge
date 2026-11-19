//! Throwaway spike: axibridge's occlusion clip (open polylines MINUS a polygon
//! mask) done two ways in Rust, callable from Python without installation.
//!
//! * `clip_pathops` — VectorCraft's `vectorcraft-pathops`: `crossings_on` →
//!   `trim::spans` → winding test at each span's midpoint → `without_spans`.
//! * `clip_baseline` — a plain segment-vs-polygon clipper written here: uniform
//!   grid over mask edges, even-odd ray casting over a y-band index.
//!
//! Wire format (all little-endian): subject = f64 xy coords + u64 offsets
//! (n_paths + 1); mask = f64 xy coords + u64 ring offsets (rings closed, first
//! == last as shapely gives them). Output = coords + offsets + per-piece
//! source index (u64) + per-piece "untouched" flag (u8), plus kernel ns and a
//! stats dict.

use std::time::Instant;

use kurbo::{BezPath, ParamCurve, Point, Rect, Shape};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict};
use vectorcraft_geom::{PathData, SubPath};
use vectorcraft_pathops::addons::pathtools::{MAX_CROSSING_SEGMENTS, crossings_on, spans, without_spans};

// ---------------------------------------------------------------------------
// wire helpers

fn f64s(b: &[u8]) -> Vec<f64> {
    b.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect()
}
fn u64s(b: &[u8]) -> Vec<usize> {
    b.chunks_exact(8).map(|c| u64::from_le_bytes(c.try_into().unwrap()) as usize).collect()
}

fn read_paths(coords: &[u8], offsets: &[u8]) -> Vec<Vec<Point>> {
    let c = f64s(coords);
    let o = u64s(offsets);
    o.windows(2).map(|w| (w[0]..w[1]).map(|i| Point::new(c[2 * i], c[2 * i + 1])).collect()).collect()
}

#[derive(Default)]
struct Out {
    coords: Vec<u8>,
    offsets: Vec<u8>,
    src: Vec<u8>,
    untouched: Vec<u8>,
    n: u64,
}

impl Out {
    fn new() -> Self {
        let mut o = Out::default();
        o.offsets.extend_from_slice(&0u64.to_le_bytes());
        o
    }
    fn push(&mut self, pts: &[Point], src: usize, untouched: bool) {
        for p in pts {
            self.coords.extend_from_slice(&p.x.to_le_bytes());
            self.coords.extend_from_slice(&p.y.to_le_bytes());
        }
        self.n += pts.len() as u64;
        self.offsets.extend_from_slice(&self.n.to_le_bytes());
        self.src.extend_from_slice(&(src as u64).to_le_bytes());
        self.untouched.push(untouched as u8);
    }
}

fn bbox(pts: &[Point]) -> Rect {
    let mut r = Rect::new(f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    for p in pts {
        r.x0 = r.x0.min(p.x);
        r.y0 = r.y0.min(p.y);
        r.x1 = r.x1.max(p.x);
        r.y1 = r.y1.max(p.y);
    }
    r
}

fn overlaps(a: &Rect, b: &Rect) -> bool {
    !(a.x1 < b.x0 || a.x0 > b.x1 || a.y1 < b.y0 || a.y0 > b.y1)
}

/// axibridge's `is_closed`: >= 4 points, first exactly equal to last.
fn is_closed(pts: &[Point]) -> bool {
    pts.len() >= 4 && pts[0] == pts[pts.len() - 1]
}

fn dedupe(pts: Vec<Point>) -> Vec<Point> {
    let mut out: Vec<Point> = Vec::with_capacity(pts.len());
    for p in pts {
        match out.last() {
            Some(q) if (p.x - q.x).abs() <= 1e-7 && (p.y - q.y).abs() <= 1e-7 => {}
            _ => out.push(p),
        }
    }
    out
}

fn result<'py>(py: Python<'py>, out: Out, kernel_ns: u128, stats: &[(&str, u64)]) -> PyResult<Bound<'py, PyAny>> {
    let d = PyDict::new(py);
    for (k, v) in stats {
        d.set_item(*k, *v)?;
    }
    let t = (
        PyBytes::new(py, &out.coords),
        PyBytes::new(py, &out.offsets),
        PyBytes::new(py, &out.src),
        PyBytes::new(py, &out.untouched),
        kernel_ns as u64,
        d,
    );
    Ok(t.into_pyobject(py)?.into_any())
}

// ---------------------------------------------------------------------------
// pathops route

struct Ring {
    path: PathData,
    bez: BezPath,
    bounds: Rect,
}

fn rings_from(mask: &[Vec<Point>]) -> Vec<Ring> {
    mask.iter()
        .filter(|r| r.len() >= 4)
        .map(|r| {
            let pts = &r[..r.len() - 1]; // drop shapely's closing repeat
            let sp = SubPath::polyline(pts, true);
            let path = PathData::single(sp);
            let bez = path.to_bezpath();
            Ring { path, bez, bounds: bbox(pts) }
        })
        .collect()
}

/// Even-odd over the mask's rings (valid shapely polygons: rings never cross,
/// so "how many rings contain p" mod 2 is inside/outside).
fn inside_rings(rings: &[&Ring], p: Point) -> bool {
    let mut n = 0;
    for r in rings {
        if p.x >= r.bounds.x0 && p.x <= r.bounds.x1 && p.y >= r.bounds.y0 && p.y <= r.bounds.y1 && r.bez.winding(p) != 0 {
            n += 1;
        }
    }
    n % 2 == 1
}

fn point_at(sp: &SubPath, u: f64) -> Point {
    let n = sp.segment_count();
    let u = if sp.closed { u.rem_euclid(n as f64) } else { u.clamp(0.0, n as f64) };
    let seg = (u.floor() as usize).min(n.saturating_sub(1));
    sp.segment(seg).eval(u - seg as f64)
}

/// One open-or-closed polyline (closing repeat already dropped when `closed`)
/// minus the mask. `Ok(None)` = untouched; `Err(())` = pathops refused.
fn clip_one_pathops(pts: &[Point], closed: bool, rings: &[&Ring], st: &mut [u64; 10]) -> Result<Option<Vec<Vec<Point>>>, ()> {
    let sp = SubPath::polyline(pts, closed);
    let path = PathData::single(sp);
    let others: Vec<&PathData> = rings.iter().map(|r| &r.path).collect();
    let t = Instant::now();
    let places = crossings_on(&path, &others);
    st[6] += t.elapsed().as_nanos() as u64;
    let places = match places {
        Some(p) => p,
        None => return Err(()),
    };
    st[2] += places.len() as u64;
    let sp = &path.subpaths[0];
    let pl: Vec<(usize, f64)> = places.iter().filter(|p| p.0 == 0).map(|p| (p.1, p.2)).collect();
    let t = Instant::now();
    let stretches = spans(sp, &pl);
    st[7] += t.elapsed().as_nanos() as u64;
    st[3] += stretches.len() as u64;
    let t = Instant::now();
    let remove: Vec<bool> = stretches.iter().map(|&(a, b)| inside_rings(rings, point_at(sp, (a + b) / 2.0))).collect();
    st[8] += t.elapsed().as_nanos() as u64;
    st[4] += stretches.len() as u64; // winding tests
    let t = Instant::now();
    let r = match without_spans(sp, &stretches, &remove) {
        None => Ok(None),
        Some(pieces) => Ok(Some(pieces.iter().map(|q| q.anchors.iter().map(|a| a.p).collect()).collect())),
    };
    st[9] += t.elapsed().as_nanos() as u64;
    r
}

/// `chunk`: most segments per `crossings_on` call (capped at MAX_CROSSING_SEGMENTS).
/// Small chunks shrink each call's bounding box, so fewer mask segments are
/// compared -- glue standing in for the spatial index pathops does not have.
#[pyfunction]
#[pyo3(signature = (sub_coords, sub_offsets, mask_coords, mask_offsets, chunk = MAX_CROSSING_SEGMENTS))]
fn clip_pathops<'py>(py: Python<'py>, sub_coords: &[u8], sub_offsets: &[u8], mask_coords: &[u8], mask_offsets: &[u8], chunk: usize) -> PyResult<Bound<'py, PyAny>> {
    let chunk = chunk.clamp(1, MAX_CROSSING_SEGMENTS);
    let subject = read_paths(sub_coords, sub_offsets);
    let mask = read_paths(mask_coords, mask_offsets);
    let t0 = Instant::now();
    let rings = rings_from(&mask);
    let mbox = rings.iter().map(|r| r.bounds).reduce(|a, b| a.union(b));
    let mut out = Out::new();
    let mut st = [0u64; 10];
    let mut chunked = 0u64;
    for (i, pts) in subject.iter().enumerate() {
        let pb = bbox(pts);
        let Some(mb) = mbox.filter(|mb| overlaps(&pb, mb)) else {
            st[0] += 1;
            out.push(pts, i, true);
            continue;
        };
        let _ = mb;
        let near: Vec<&Ring> = rings.iter().filter(|r| overlaps(&r.bounds, &pb)).collect();
        if near.is_empty() {
            st[0] += 1;
            out.push(pts, i, true);
            continue;
        }
        st[1] += 1;
        if pts.len() == 1 {
            // a dot: drop it if covered (boundary counts as covered, like shapely `covers`)
            if inside_rings(&near, pts[0]) {
                continue;
            }
            out.push(pts, i, true);
            continue;
        }
        let closed = is_closed(pts);
        let core: &[Point] = if closed { &pts[..pts.len() - 1] } else { pts };
        // MAX_CROSSING_SEGMENTS caps one crossings_on call: split long OPEN
        // polylines into chunks (a closed one too long is opened at its start).
        let segs = if closed { core.len() } else { core.len() - 1 };
        let chunks: Vec<(&[Point], bool)> = if segs <= chunk {
            vec![(core, closed)]
        } else {
            chunked += 1;
            let all: &[Point] = pts;
            let mut v = vec![];
            let mut s = 0;
            while s + 1 < all.len() {
                let e = (s + chunk).min(all.len() - 1);
                v.push((&all[s..=e], false));
                s = e;
            }
            v
        };
        let mut pieces_all: Vec<Vec<Point>> = vec![];
        let mut any_cut = false;
        let mut refused = false;
        for (c, cl) in &chunks {
            let cnear: Vec<&Ring> = if chunks.len() > 1 {
                let cb = bbox(c);
                near.iter().copied().filter(|r| overlaps(&r.bounds, &cb)).collect()
            } else {
                near.clone()
            };
            match clip_one_pathops(c, *cl, &cnear, &mut st) {
                Err(()) => {
                    refused = true;
                    break;
                }
                Ok(None) => pieces_all.push(if *cl { let mut v = c.to_vec(); v.push(c[0]); v } else { c.to_vec() }),
                Ok(Some(p)) => {
                    any_cut = true;
                    pieces_all.extend(p);
                }
            }
        }
        if refused {
            st[5] += 1;
            out.push(pts, i, true); // reported; Python side counts these as mismatches
            continue;
        }
        if !any_cut {
            out.push(pts, i, true);
            continue;
        }
        // rejoin consecutive chunk pieces that meet end-to-start
        let mut merged: Vec<Vec<Point>> = vec![];
        for p in pieces_all {
            match merged.last_mut() {
                Some(last) if chunks.len() > 1 && last.last() == p.first() => last.extend_from_slice(&p[1..]),
                _ => merged.push(p),
            }
        }
        // a chunked closed ring: the piece through its start rejoins the last one
        if closed && chunks.len() > 1 && merged.len() >= 2 && merged[0][0] == pts[0] && merged.last().and_then(|l| l.last()) == Some(&pts[0]) {
            let first = merged.remove(0);
            if let Some(last) = merged.last_mut() {
                last.extend_from_slice(&first[1..]);
            }
        }
        for p in merged {
            let p = dedupe(p);
            if p.len() >= 2 {
                out.push(&p, i, false);
            }
        }
    }
    let ns = t0.elapsed().as_nanos();
    result(py, out, ns, &[
        ("bbox_rejected", st[0]), ("tested", st[1]), ("places", st[2]), ("spans", st[3]),
        ("winding_tests", st[4]), ("refused", st[5]), ("chunked", chunked), ("rings", rings.len() as u64),
        ("ms_crossings_on", st[6] / 1_000_000), ("ms_spans", st[7] / 1_000_000), ("ms_winding", st[8] / 1_000_000), ("ms_without_spans", st[9] / 1_000_000),
    ])
}

// ---------------------------------------------------------------------------
// plain baseline: grid-indexed segment/edge intersection + band-indexed
// even-odd point-in-polygon

struct Edges {
    a: Vec<Point>,
    b: Vec<Point>,
    // uniform grid of edge ids
    gx0: f64,
    gy0: f64,
    cell: f64,
    nx: usize,
    ny: usize,
    cells: Vec<Vec<u32>>,
    // horizontal bands for ray casting
    band_h: f64,
    bands: Vec<Vec<u32>>,
    bounds: Rect,
}

impl Edges {
    fn build(mask: &[Vec<Point>]) -> Edges {
        let mut a = vec![];
        let mut b = vec![];
        for r in mask {
            for w in r.windows(2) {
                if w[0] != w[1] {
                    a.push(w[0]);
                    b.push(w[1]);
                }
            }
        }
        let all: Vec<Point> = a.iter().chain(b.iter()).copied().collect();
        let bounds = if all.is_empty() { Rect::ZERO } else { bbox(&all) };
        let n = a.len().max(1);
        let span = bounds.width().max(bounds.height()).max(1e-6);
        let mut cell = span / (n as f64).sqrt().max(1.0);
        // mean edge length keeps cells from being far smaller than edges
        let mean = a.iter().zip(&b).map(|(p, q)| p.distance(*q)).sum::<f64>() / n as f64;
        cell = cell.max(mean).max(1e-6);
        let nx = ((bounds.width() / cell).floor() as usize + 1).min(4096);
        let ny = ((bounds.height() / cell).floor() as usize + 1).min(4096);
        let cell = cell.max(bounds.width() / nx as f64).max(bounds.height() / ny as f64);
        let mut cells = vec![vec![]; nx * ny];
        let band_h = cell;
        let mut bands = vec![vec![]; ny];
        for i in 0..a.len() {
            let (p, q) = (a[i], b[i]);
            let cx0 = (((p.x.min(q.x) - bounds.x0) / cell) as usize).min(nx - 1);
            let cx1 = (((p.x.max(q.x) - bounds.x0) / cell) as usize).min(nx - 1);
            let cy0 = (((p.y.min(q.y) - bounds.y0) / cell) as usize).min(ny - 1);
            let cy1 = (((p.y.max(q.y) - bounds.y0) / cell) as usize).min(ny - 1);
            for cy in cy0..=cy1 {
                bands[cy].push(i as u32);
                for cx in cx0..=cx1 {
                    cells[cy * nx + cx].push(i as u32);
                }
            }
        }
        Edges { a, b, gx0: bounds.x0, gy0: bounds.y0, cell, nx, ny, cells, band_h, bands, bounds }
    }

    /// even-odd: count edges crossed by the ray from p towards +x.
    fn inside(&self, p: Point) -> bool {
        if self.a.is_empty() || p.y < self.bounds.y0 || p.y > self.bounds.y1 || p.x < self.bounds.x0 || p.x > self.bounds.x1 {
            return false;
        }
        let by = (((p.y - self.gy0) / self.band_h) as usize).min(self.ny - 1);
        let mut c = false;
        for &e in &self.bands[by] {
            let (u, v) = (self.a[e as usize], self.b[e as usize]);
            if (u.y > p.y) != (v.y > p.y) {
                let x = u.x + (p.y - u.y) * (v.x - u.x) / (v.y - u.y);
                if x > p.x {
                    c = !c;
                }
            }
        }
        c
    }

    /// distance from p to the nearest edge in its cell neighbourhood is <= eps
    fn on_boundary(&self, p: Point, eps: f64) -> bool {
        let cx = (((p.x - self.gx0) / self.cell).max(0.0) as usize).min(self.nx - 1);
        let cy = (((p.y - self.gy0) / self.cell).max(0.0) as usize).min(self.ny - 1);
        for &e in &self.cells[cy * self.nx + cx] {
            let (u, v) = (self.a[e as usize], self.b[e as usize]);
            let d = v - u;
            let l2 = d.hypot2();
            let t = if l2 > 0.0 { ((p - u).dot(d) / l2).clamp(0.0, 1.0) } else { 0.0 };
            if (u + d * t).distance(p) <= eps {
                return true;
            }
        }
        false
    }

    /// covered = inside or on the boundary (shapely's closed-set semantics)
    fn covered(&self, p: Point) -> bool {
        self.inside(p) || self.on_boundary(p, 1e-9)
    }

    /// parameters t in (0,1) where segment p->q meets any edge (collinear
    /// overlaps contribute their overlap ends)
    /// Returns (an edge touches p, an edge touches q).
    fn cuts(&self, p: Point, q: Point, stamp: &mut Vec<u32>, epoch: u32, ts: &mut Vec<f64>) -> (bool, bool) {
        ts.clear();
        let mut touch = (false, false);
        let r = Rect::from_points(p, q);
        if !overlaps(&r, &self.bounds) {
            return touch;
        }
        let cx0 = (((r.x0 - self.gx0) / self.cell).max(0.0) as usize).min(self.nx - 1);
        let cx1 = (((r.x1 - self.gx0) / self.cell).max(0.0) as usize).min(self.nx - 1);
        let cy0 = (((r.y0 - self.gy0) / self.cell).max(0.0) as usize).min(self.ny - 1);
        let cy1 = (((r.y1 - self.gy0) / self.cell).max(0.0) as usize).min(self.ny - 1);
        let d = q - p;
        for cy in cy0..=cy1 {
            for cx in cx0..=cx1 {
                for &e in &self.cells[cy * self.nx + cx] {
                    if stamp[e as usize] == epoch {
                        continue;
                    }
                    stamp[e as usize] = epoch;
                    let (u, v) = (self.a[e as usize], self.b[e as usize]);
                    let f = v - u;
                    let den = d.cross(f);
                    let w = u - p;
                    if den.abs() < 1e-15 * d.hypot() * f.hypot() {
                        // parallel: collinear overlap?
                        if w.cross(d).abs() <= 1e-12 * d.hypot().max(1e-300) {
                            let l2 = d.hypot2();
                            let (t0, t1) = (w.dot(d) / l2, (v - p).dot(d) / l2);
                            if t0.min(t1) <= 1.0 && t0.max(t1) >= 0.0 {
                                touch.0 |= t0.min(t1) <= 0.0;
                                touch.1 |= t0.max(t1) >= 1.0;
                            }
                            for t in [t0, t1] {
                                if t > 0.0 && t < 1.0 {
                                    ts.push(t);
                                }
                            }
                        }
                        continue;
                    }
                    let t = w.cross(f) / den;
                    let s = w.cross(d) / den;
                    if (-1e-12..=1.0 + 1e-12).contains(&s) {
                        if t > 1e-12 && t < 1.0 - 1e-12 {
                            ts.push(t);
                        } else if (-1e-12..=1e-12).contains(&t) {
                            touch.0 = true;
                        } else if (1.0 - 1e-12..=1.0 + 1e-12).contains(&t) {
                            touch.1 = true;
                        }
                    }
                }
            }
        }
        ts.sort_by(f64::total_cmp);
        ts.dedup_by(|a, b| (*a - *b).abs() < 1e-12);
        touch
    }
}

/// stats: [paths_bbox_rejected, paths_tested, cuts, pip_tests]
#[pyfunction]
fn clip_baseline<'py>(py: Python<'py>, sub_coords: &[u8], sub_offsets: &[u8], mask_coords: &[u8], mask_offsets: &[u8]) -> PyResult<Bound<'py, PyAny>> {
    let subject = read_paths(sub_coords, sub_offsets);
    let mask = read_paths(mask_coords, mask_offsets);
    let t0 = Instant::now();
    let ed = Edges::build(&mask);
    let mut stamp = vec![0u32; ed.a.len()];
    let mut epoch = 0u32;
    let mut ts: Vec<f64> = vec![];
    let mut out = Out::new();
    let mut st = [0u64; 4];
    for (i, pts) in subject.iter().enumerate() {
        let pb = bbox(pts);
        if ed.a.is_empty() || !overlaps(&pb, &ed.bounds) {
            st[0] += 1;
            out.push(pts, i, true);
            continue;
        }
        st[1] += 1;
        if pts.len() == 1 {
            st[3] += 1;
            if !ed.covered(pts[0]) {
                out.push(pts, i, true);
            }
            continue;
        }
        // walk sub-intervals; state flips are re-tested by PIP after each cut
        let mut pieces: Vec<Vec<Point>> = vec![];
        let mut cur: Vec<Point> = vec![];
        let mut cut_any = false;
        let mut state: Option<bool> = None; // Some(inside) for the current run
        let mut prev_end_touch = false;
        for k in 0..pts.len() - 1 {
            let (p, q) = (pts[k], pts[k + 1]);
            if p == q {
                continue;
            }
            epoch = epoch.wrapping_add(1);
            if epoch == 0 {
                stamp.iter_mut().for_each(|s| *s = 0);
                epoch = 1;
            }
            let touch = ed.cuts(p, q, &mut stamp, epoch, &mut ts);
            st[2] += ts.len() as u64;
            let mut bounds_t = Vec::with_capacity(ts.len() + 2);
            bounds_t.push(0.0);
            bounds_t.extend_from_slice(&ts);
            bounds_t.push(1.0);
            for w in bounds_t.windows(2) {
                let (ta, tb) = (w[0], w[1]);
                let a = p.lerp(q, ta);
                let b = p.lerp(q, tb);
                // re-test inside/outside only where it can change: the path's
                // first run, after a cut, or where an edge touches a vertex
                let retest = state.is_none() || ta > 0.0 || (ta == 0.0 && (touch.0 || prev_end_touch));
                let inside = match state {
                    Some(s) if !retest => s,
                    _ => {
                        st[3] += 1;
                        ed.covered(p.lerp(q, (ta + tb) / 2.0))
                    }
                };
                state = Some(inside);
                if inside {
                    cut_any = true;
                    if cur.len() >= 2 {
                        pieces.push(std::mem::take(&mut cur));
                    } else {
                        cur.clear();
                    }
                } else {
                    if cur.is_empty() {
                        cur.push(a);
                    }
                    cur.push(b);
                }
            }
            prev_end_touch = touch.1;
        }
        if cur.len() >= 2 {
            pieces.push(cur);
        }
        if !cut_any {
            out.push(pts, i, true);
            continue;
        }
        // a closed ring cut somewhere: the piece through its start joins the
        // piece ending at its end. NOTE shapely/GEOS does NOT do this (measured:
        // it leaves a break at the ring's first vertex); pathops' without_spans
        // does, and one pen lift fewer is the better plot, so the baseline follows it.
        if is_closed(pts) && pieces.len() >= 2 {
            let first_starts = pieces[0][0] == pts[0];
            let last_ends = *pieces.last().unwrap().last().unwrap() == pts[pts.len() - 1];
            if first_starts && last_ends {
                let first = pieces.remove(0);
                let last = pieces.last_mut().unwrap();
                last.extend_from_slice(&first[1..]);
            }
        }
        for p in pieces {
            let p = dedupe(p);
            if p.len() >= 2 {
                out.push(&p, i, false);
            }
        }
    }
    let ns = t0.elapsed().as_nanos();
    result(py, out, ns, &[("bbox_rejected", st[0]), ("tested", st[1]), ("cuts", st[2]), ("pip_tests", st[3]), ("edges", ed.a.len() as u64)])
}

#[pymodule]
fn occlspike(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(clip_pathops, m)?)?;
    m.add_function(wrap_pyfunction!(clip_baseline, m)?)?;
    Ok(())
}
