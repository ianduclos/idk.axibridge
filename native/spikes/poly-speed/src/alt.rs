//! The non-GEOS alternatives: i_overlay, Clipper2 (clipper2-rust, the pure
//! Rust port), geo (which runs i_overlay underneath), and a purpose-built
//! line-against-mask clipper.
//!
//! A region is a list of contours (`Reg`), outer and hole rings with
//! consistent orientation, so even-odd and non-zero agree on it.

use axibridge_engine::Pt;
use i_overlay::core::{fill_rule::FillRule as IFR, overlay_rule::OverlayRule as IOR};
use i_overlay::float::clip::FloatClip;
use i_overlay::float::single::SingleFloatOverlay;
use i_overlay::mesh::float::outline::offset::OutlineOffset;
use i_overlay::mesh::float::stroke::offset::StrokeOffset;
use i_overlay::mesh::float::style::{LineCap, LineJoin, OutlineStyle, StrokeStyle};
use i_overlay::mesh::math::MathMode;
use i_overlay::string::clip::ClipRule;

pub type C = Vec<[f64; 2]>;
pub type Reg = Vec<C>;

pub fn to_c(p: &[Pt]) -> C {
    let mut v: C = p.iter().map(|q| [q.0, q.1]).collect();
    if v.len() > 2 && v[0] == v[v.len() - 1] {
        v.pop();
    }
    v
}
pub fn open_c(p: &[Pt]) -> C {
    p.iter().map(|q| [q.0, q.1]).collect()
}
/// closed ring as engine points (first == last)
pub fn ring_pts(c: &[[f64; 2]]) -> Vec<Pt> {
    let mut v: Vec<Pt> = c.iter().map(|p| (p[0], p[1])).collect();
    if !v.is_empty() && v[0] != v[v.len() - 1] {
        v.push(v[0]);
    }
    v
}
pub fn reg_rings(r: &Reg) -> Vec<Vec<Pt>> {
    r.iter().filter(|c| c.len() >= 3).map(|c| ring_pts(c)).collect()
}

pub fn circle(x: f64, y: f64, r: f64, quad_segs: usize) -> C {
    let n = 4 * quad_segs;
    (0..n).map(|i| {
        let a = 2.0 * std::f64::consts::PI * i as f64 / n as f64;
        [x + r * a.cos(), y + r * a.sin()]
    }).collect()
}

/// GEOS quad_segs -> i_overlay's round parameter (segment length / radius)
pub fn io_angle(quad_segs: i32) -> f64 {
    std::f64::consts::FRAC_PI_2 / quad_segs as f64
}

// ---------------------------------------------------------------- i_overlay

fn flat(s: Vec<Vec<C>>) -> Reg {
    s.into_iter().flatten().collect()
}
pub fn io_union(a: &Reg, b: &Reg) -> Reg {
    flat(a.overlay(b, IOR::Union, IFR::NonZero))
}
pub fn io_diff(a: &Reg, b: &Reg) -> Reg {
    flat(a.overlay(b, IOR::Difference, IFR::NonZero))
}
pub fn io_evenodd(a: &Reg) -> Reg {
    flat(a.overlay(&Reg::new(), IOR::Subject, IFR::EvenOdd))
}
pub fn io_nonzero(a: &Reg) -> Reg {
    flat(a.overlay(&Reg::new(), IOR::Subject, IFR::NonZero))
}
/// round-capped, round-joined bands of radius r around open paths, unioned
/// (dots as circles)
pub fn io_stroke(paths: &[Vec<Pt>], r: f64, quad_segs: i32) -> Reg {
    let a = io_angle(quad_segs);
    let mut lines: Vec<C> = Vec::new();
    let mut dots: Reg = Vec::new();
    for p in paths {
        if p.len() < 2 || p.iter().all(|q| *q == p[0]) {
            dots.push(circle(p[0].0, p[0].1, r, quad_segs as usize));
        } else {
            lines.push(open_c(p));
        }
    }
    let style = StrokeStyle::new(2.0 * r).line_join(LineJoin::Round(a)).start_cap(LineCap::Round(a))
        .end_cap(LineCap::Round(a)).math(MathMode::Float);
    let s = if lines.is_empty() { Reg::new() } else { flat(lines.stroke(style, false)) };
    if dots.is_empty() { s } else { io_union(&s, &io_nonzero(&dots)) }
}
/// grouped shapes (outer + holes) of one stroke, for per-path tubes
pub fn io_stroke_shapes(p: &[Pt], r: f64, quad_segs: i32) -> Vec<Vec<C>> {
    let a = io_angle(quad_segs);
    if p.len() < 2 || p.iter().all(|q| *q == p[0]) {
        return vec![vec![circle(p[0].0, p[0].1, r, quad_segs as usize)]];
    }
    let style = StrokeStyle::new(2.0 * r).line_join(LineJoin::Round(a)).start_cap(LineCap::Round(a))
        .end_cap(LineCap::Round(a)).math(MathMode::Float);
    open_c(p).stroke(style, false)
}
/// polygon offset (d < 0 erodes); join: Some(mitre min angle) or None = round
pub fn io_offset(r: &Reg, d: f64, mitre_angle: Option<f64>, quad_segs: i32) -> Vec<Vec<C>> {
    let join = match mitre_angle {
        Some(a) => LineJoin::Miter(a),
        None => LineJoin::Round(io_angle(quad_segs)),
    };
    let st = OutlineStyle::new(d).line_join(join);
    r.outline(&st)
}
/// lines minus region (open pieces)
pub fn io_clip_out(lines: &[C], mask: &Reg) -> Vec<C> {
    lines.to_vec().clip_by(mask, IFR::EvenOdd, ClipRule { invert: true, boundary_included: false })
}

// ---------------------------------------------------------------- Clipper2
pub mod cl {
    use super::*;
    use clipper2_rust::{ClipType, ClipperD, EndType, FillRule, JoinType, PathsD, Point};
    /// decimal precision: ClipperD scales by the next power of two above
    /// 10^4 (16384), i.e. a 6.1e-5 mm grid
    pub const PREC: i32 = 4;
    pub fn to(r: &[C]) -> PathsD {
        r.iter().map(|c| c.iter().map(|p| Point { x: p[0], y: p[1] }).collect()).collect()
    }
    pub fn from(p: &PathsD) -> Reg {
        p.iter().map(|c| c.iter().map(|q| [q.x, q.y]).collect()).collect()
    }
    /// GEOS's sagitta for quad_segs at radius r (Clipper's arc tolerance)
    pub fn arc_tol(r: f64, quad_segs: i32) -> f64 {
        r.abs() * (1.0 - (std::f64::consts::FRAC_PI_4 / quad_segs as f64).cos())
    }
    pub fn union(a: &Reg, b: &Reg) -> Reg {
        from(&clipper2_rust::union_d(&to(a), &to(b), FillRule::NonZero, PREC))
    }
    pub fn diff(a: &Reg, b: &Reg) -> Reg {
        from(&clipper2_rust::difference_d(&to(a), &to(b), FillRule::NonZero, PREC))
    }
    pub fn evenodd(a: &Reg) -> Reg {
        from(&clipper2_rust::union_d(&to(a), &PathsD::new(), FillRule::EvenOdd, PREC))
    }
    pub fn stroke(paths: &[Vec<Pt>], r: f64, quad_segs: i32) -> Reg {
        let mut lines: Reg = Vec::new();
        let mut dots: Reg = Vec::new();
        for p in paths {
            if p.len() < 2 || p.iter().all(|q| *q == p[0]) {
                dots.push(circle(p[0].0, p[0].1, r, quad_segs as usize));
            } else {
                lines.push(open_c(p));
            }
        }
        let s = from(&clipper2_rust::inflate_paths_d(&to(&lines), r, JoinType::Round, EndType::Round, 2.0, PREC,
                                                     arc_tol(r, quad_segs)));
        if dots.is_empty() { s } else { union(&s, &dots) }
    }
    pub fn offset(r: &Reg, d: f64, mitre: Option<f64>, quad_segs: i32) -> Reg {
        let (jt, ml) = match mitre { Some(m) => (JoinType::Miter, m), None => (JoinType::Round, 2.0) };
        from(&clipper2_rust::inflate_paths_d(&to(r), d, jt, EndType::Polygon, ml, PREC, arc_tol(d, quad_segs)))
    }
    pub fn clip_out(lines: &[C], mask: &Reg) -> Vec<C> {
        let mut c = ClipperD::new(PREC);
        c.add_open_subject(&to(lines));
        c.add_clip(&to(mask));
        let mut closed = PathsD::new();
        let mut open = PathsD::new();
        c.execute(ClipType::Difference, FillRule::EvenOdd, &mut closed, Some(&mut open));
        from(&open)
    }
}

// ---------------------------------------------------------------- geo
pub mod geox {
    use super::*;
    use geo::algorithm::buffer::{BufferStyle, LineCap as GCap, LineJoin as GJoin};
    use geo::{BooleanOps, Buffer, Coord, LineString, MultiLineString, MultiPolygon, Polygon};
    pub fn mask_mp(rings_by_poly: &[(Vec<Pt>, Vec<Vec<Pt>>)]) -> MultiPolygon<f64> {
        MultiPolygon(rings_by_poly.iter().map(|(e, h)| {
            let ls = |r: &Vec<Pt>| LineString(r.iter().map(|p| Coord { x: p.0, y: p.1 }).collect());
            Polygon::new(ls(e), h.iter().map(ls).collect())
        }).collect())
    }
    pub fn clip_out(lines: &[Vec<Pt>], mask: &MultiPolygon<f64>) -> Vec<Vec<Pt>> {
        let mls = MultiLineString(lines.iter().map(|p| LineString(p.iter().map(|q| Coord { x: q.0, y: q.1 }).collect()))
            .collect());
        mask.clip(&mls, true).0.into_iter().map(|l| l.0.into_iter().map(|c| (c.x, c.y)).collect()).collect()
    }
    pub fn stroke(lines: &[Vec<Pt>], r: f64, quad_segs: i32) -> Vec<Vec<Pt>> {
        let a = io_angle(quad_segs);
        let mls = MultiLineString(lines.iter().filter(|p| p.len() >= 2)
            .map(|p| LineString(p.iter().map(|q| Coord { x: q.0, y: q.1 }).collect())).collect());
        let st = BufferStyle::new(r).line_cap(GCap::Round(a)).line_join(GJoin::Round(a));
        let mp = mls.buffer_with_style(st);
        let mut out = Vec::new();
        for p in mp.0 {
            out.push(p.exterior().0.iter().map(|c| (c.x, c.y)).collect());
            for h in p.interiors() {
                out.push(h.0.iter().map(|c| (c.x, c.y)).collect());
            }
        }
        out
    }
}

// ---------------------------------------------------------------- purpose-built clipper
/// Subtract a polygonal mask from polylines with a uniform grid of the mask's
/// edges: per segment, find crossings with nearby edges, split there, and keep
/// the sub-segments whose midpoint is outside (even-odd ray cast over the
/// edges of that row; a midpoint ON an edge counts as inside, as GEOS's
/// difference removes boundary-lying linework). No general overlay.
pub struct EdgeMask {
    edges: Vec<[f64; 4]>,
    cell: f64,
    x0: f64,
    y0: f64,
    nx: i64,
    ny: i64,
    start: Vec<u32>,
    ids: Vec<u32>,
    rstart: Vec<u32>,
    rids: Vec<u32>,
    pub bbox: (f64, f64, f64, f64),
}

pub struct Scratch {
    stamp: Vec<u32>,
    gen: u32,
    cand: Vec<u32>,
    ts: Vec<f64>,
}

impl EdgeMask {
    pub fn new(rings: &[Vec<Pt>], cell: f64) -> EdgeMask {
        let mut edges = Vec::new();
        for r in rings {
            for w in r.windows(2) {
                if w[0] != w[1] {
                    edges.push([w[0].0, w[0].1, w[1].0, w[1].1]);
                }
            }
        }
        let (mut lx, mut ly, mut hx, mut hy) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
        for e in &edges {
            lx = lx.min(e[0].min(e[2]));
            ly = ly.min(e[1].min(e[3]));
            hx = hx.max(e[0].max(e[2]));
            hy = hy.max(e[1].max(e[3]));
        }
        if edges.is_empty() {
            (lx, ly, hx, hy) = (0.0, 0.0, 0.0, 0.0);
        }
        let nx = ((hx - lx) / cell) as i64 + 1;
        let ny = ((hy - ly) / cell) as i64 + 1;
        let mut m = EdgeMask { edges, cell, x0: lx, y0: ly, nx, ny, start: vec![0; (nx * ny + 1) as usize], ids: vec![],
                               rstart: vec![0; ny as usize + 1], rids: vec![], bbox: (lx, ly, hx, hy) };
        for pass in 0..2 {
            let mut fill = m.start.clone();
            let mut rfill = m.rstart.clone();
            for (k, e) in m.edges.iter().enumerate() {
                let (cx0, cy0) = m.cell_of(e[0].min(e[2]), e[1].min(e[3]));
                let (cx1, cy1) = m.cell_of(e[0].max(e[2]), e[1].max(e[3]));
                for y in cy0..=cy1 {
                    if pass == 0 {
                        m.rstart[y as usize + 1] += 1;
                    } else {
                        m.rids[rfill[y as usize] as usize] = k as u32;
                        rfill[y as usize] += 1;
                    }
                    for x in cx0..=cx1 {
                        let c = (y * nx + x) as usize;
                        if pass == 0 {
                            m.start[c + 1] += 1;
                        } else {
                            m.ids[fill[c] as usize] = k as u32;
                            fill[c] += 1;
                        }
                    }
                }
            }
            if pass == 0 {
                for i in 1..m.start.len() {
                    m.start[i] += m.start[i - 1];
                }
                for i in 1..m.rstart.len() {
                    m.rstart[i] += m.rstart[i - 1];
                }
                m.ids = vec![0; *m.start.last().unwrap() as usize];
                m.rids = vec![0; *m.rstart.last().unwrap() as usize];
            }
        }
        m
    }
    pub fn scratch(&self) -> Scratch {
        Scratch { stamp: vec![0; self.edges.len()], gen: 0, cand: vec![], ts: vec![] }
    }
    fn cell_of(&self, x: f64, y: f64) -> (i64, i64) {
        (((x - self.x0) / self.cell).floor().clamp(0.0, (self.nx - 1) as f64) as i64,
         ((y - self.y0) / self.cell).floor().clamp(0.0, (self.ny - 1) as f64) as i64)
    }
    fn inside(&self, p: Pt, near: &[u32]) -> bool {
        // on an edge (within 1e-9 mm) = inside (removed, as GEOS does)
        for &k in near {
            let e = self.edges[k as usize];
            if crate::cmp::seg_dist(p, (e[0], e[1]), (e[2], e[3])) < 1e-9 {
                return true;
            }
        }
        if p.1 < self.bbox.1 || p.1 > self.bbox.3 || p.0 < self.bbox.0 || p.0 > self.bbox.2 {
            return false;
        }
        let row = self.cell_of(p.0, p.1).1 as usize;
        let mut c = false;
        for &k in &self.rids[self.rstart[row] as usize..self.rstart[row + 1] as usize] {
            let e = self.edges[k as usize];
            if (e[1] > p.1) != (e[3] > p.1) {
                let x = e[0] + (p.1 - e[1]) * (e[2] - e[0]) / (e[3] - e[1]);
                if x > p.0 {
                    c = !c;
                }
            }
        }
        c
    }
    fn candidates(&self, a: Pt, b: Pt, s: &mut Scratch) {
        s.gen = s.gen.wrapping_add(1);
        if s.gen == 0 {
            s.stamp.iter_mut().for_each(|v| *v = 0);
            s.gen = 1;
        }
        s.cand.clear();
        let (cx0, cy0) = self.cell_of(a.0.min(b.0), a.1.min(b.1));
        let (cx1, cy1) = self.cell_of(a.0.max(b.0), a.1.max(b.1));
        for y in cy0..=cy1 {
            for x in cx0..=cx1 {
                let c = (y * self.nx + x) as usize;
                for &k in &self.ids[self.start[c] as usize..self.start[c + 1] as usize] {
                    if s.stamp[k as usize] != s.gen {
                        s.stamp[k as usize] = s.gen;
                        s.cand.push(k);
                    }
                }
            }
        }
    }
    /// mask covers point (boundary included)
    pub fn covers(&self, p: Pt, s: &mut Scratch) -> bool {
        self.candidates(p, p, s);
        let c = s.cand.clone();
        self.inside(p, &c)
    }
    /// the outside pieces of one polyline (None = untouched, keep as is)
    pub fn clip(&self, pts: &[Pt], s: &mut Scratch) -> Option<Vec<Vec<Pt>>> {
        let (bx0, by0, bx1, by1) = self.bbox;
        let mut out: Vec<Vec<Pt>> = Vec::new();
        let mut cur: Vec<Pt> = Vec::new();
        let mut state: Option<bool> = None; // inside?
        let mut touched = false;
        for w in pts.windows(2) {
            let (a, b) = (w[0], w[1]);
            let off = a.0.max(b.0) < bx0 || a.0.min(b.0) > bx1 || a.1.max(b.1) < by0 || a.1.min(b.1) > by1;
            s.ts.clear();
            if !off {
                self.candidates(a, b, s);
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                for &k in &s.cand {
                    let e = self.edges[k as usize];
                    let (ex, ey) = (e[2] - e[0], e[3] - e[1]);
                    let den = dx * ey - dy * ex;
                    let (wx, wy) = (e[0] - a.0, e[1] - a.1);
                    if den == 0.0 {
                        // parallel: collinear overlap -> cut at the edge's ends
                        if wx * dy - wy * dx == 0.0 {
                            let l2 = dx * dx + dy * dy;
                            for (px, py) in [(e[0], e[1]), (e[2], e[3])] {
                                let t = ((px - a.0) * dx + (py - a.1) * dy) / l2;
                                if (0.0..=1.0).contains(&t) {
                                    s.ts.push(t);
                                }
                            }
                            s.ts.push(0.0);
                        }
                        continue;
                    }
                    let t = (wx * ey - wy * ex) / den;
                    let u = (wx * dy - wy * dx) / den;
                    if (0.0..=1.0).contains(&t) && (0.0..=1.0).contains(&u) {
                        s.ts.push(t);
                    }
                }
            }
            if s.ts.is_empty() {
                let st = match state {
                    Some(v) => v,
                    None => {
                        let m = ((a.0 + b.0) / 2.0, (a.1 + b.1) / 2.0);
                        if off { false } else { self.candidates(m, m, s); let c = s.cand.clone(); self.inside(m, &c) }
                    }
                };
                state = Some(st);
                if st && cur.len() >= 2 {
                    out.push(std::mem::take(&mut cur));
                }
                if st {
                    cur.clear();
                }
                if !st {
                    if cur.is_empty() {
                        cur.push(a);
                    }
                    cur.push(b);
                }
                continue;
            }
            touched = true;
            s.ts.push(0.0);
            s.ts.push(1.0);
            s.ts.sort_by(|x, y| x.partial_cmp(y).unwrap());
            s.ts.dedup();
            let near = s.cand.clone();
            let ts = s.ts.clone();
            let at = |t: f64| if t == 0.0 { a } else if t == 1.0 { b } else { (a.0 + t * (b.0 - a.0), a.1 + t * (b.1 - a.1)) };
            for iv in ts.windows(2) {
                let (p, q) = (at(iv[0]), at(iv[1]));
                let m = ((p.0 + q.0) / 2.0, (p.1 + q.1) / 2.0);
                let ins = self.inside(m, &near);
                state = Some(ins);
                if ins {
                    if cur.len() >= 2 {
                        out.push(std::mem::take(&mut cur));
                    }
                    cur.clear();
                } else {
                    if cur.is_empty() {
                        cur.push(p);
                    } else if *cur.last().unwrap() != p {
                        cur.push(p);
                    }
                    cur.push(q);
                }
            }
        }
        if !touched {
            return if state == Some(true) { Some(vec![]) } else { None };
        }
        if cur.len() >= 2 {
            out.push(cur);
        }
        Some(out)
    }
}
