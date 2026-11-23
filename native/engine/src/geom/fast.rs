//! Exactness::Fast polygon routes (PORTING.md "Two modes"): never used in
//! Exact mode. Measured in `native/spikes/poly-speed` (handles L7, U1, I5).
//!
//! * [`Shapes`]: a polygonal region as plain coordinates (per polygon: the
//!   closed shell, then the closed holes), the form every Fast route trades in.
//! * [`union`] / [`union_many`]: boolean union through i_overlay 9.2 (even-odd
//!   per operand: the inputs are valid polygons, whose rings never overlap).
//! * [`EdgeMask`]: the purpose-built line clipper (L7). Per segment it finds
//!   the crossings with nearby mask edges (a uniform grid), splits there, and
//!   classifies each sub-segment by an even-odd ray cast of its midpoint (a
//!   midpoint ON an edge counts as inside, as GEOS's overlay keeps boundary
//!   linework with the polygon). No general overlay, no noding.
//!
//! Retraces: GEOS's `line.difference(mask)` nodes the line against itself
//! and dissolves the stretches a path draws twice; the clipper on its own
//! keeps them. [`self_overlaps`] finds such paths (two segments of one path
//! collinear and overlapping over a positive length), and the compositor
//! sends those few through GEOS, so Fast matches GEOS's dissolve by default
//! (`ResolveOptions::keep_retraces` keeps them instead).

use i_overlay::core::fill_rule::FillRule;
use i_overlay::core::overlay_rule::OverlayRule;
use i_overlay::float::single::SingleFloatOverlay;

use crate::geom::poly::{Geom, GeomLike, MULTIPOLYGON, POLYGON};
use crate::geom::Pt;

/// polygons, each `[shell, hole, ...]`, every ring closed (first == last)
pub type Shapes = Vec<Vec<Vec<Pt>>>;

/// The polygons of a GEOS result (empty parts and non-polygons skipped).
pub fn shapes_of(g: &impl GeomLike) -> Shapes {
    let mut out = Vec::new();
    if g.is_empty() {
        return out;
    }
    for p in g.parts() {
        if p.type_id() != POLYGON || p.is_empty() {
            continue;
        }
        let mut s = vec![p.exterior().coords()];
        for r in p.interiors() {
            s.push(r.coords());
        }
        out.push(s);
    }
    out
}

/// Shapes back into GEOS (a Polygon, a MultiPolygon, or None when empty).
pub fn to_geom(shapes: &[Vec<Vec<Pt>>]) -> Result<Option<Geom>, String> {
    let mut polys = Vec::with_capacity(shapes.len());
    for s in shapes {
        if s.is_empty() || s[0].len() < 4 {
            continue;
        }
        polys.push(Geom::polygon_from_rings(&s[0], &s[1..])?);
    }
    Ok(match polys.len() {
        0 => None,
        1 => polys.pop(),
        _ => Some(Geom::multi(MULTIPOLYGON, polys)?),
    })
}

pub fn ring_count(s: &[Vec<Vec<Pt>>]) -> usize {
    s.iter().map(|p| p.iter().map(|r| r.len()).sum::<usize>()).sum()
}

fn contours(s: &[Vec<Vec<Pt>>]) -> Vec<Vec<[f64; 2]>> {
    let mut out = Vec::new();
    for poly in s {
        for r in poly {
            let mut c: Vec<[f64; 2]> = r.iter().map(|p| [p.0, p.1]).collect();
            if c.len() > 1 && c[0] == c[c.len() - 1] {
                c.pop();
            }
            if c.len() >= 3 {
                out.push(c);
            }
        }
    }
    out
}

fn from_io(shapes: Vec<Vec<Vec<[f64; 2]>>>) -> Shapes {
    shapes.into_iter().map(|sh| {
        sh.into_iter().filter(|c| c.len() >= 3).map(|c| {
            let mut v: Vec<Pt> = c.iter().map(|p| (p[0], p[1])).collect();
            v.push(v[0]);
            v
        }).collect::<Vec<_>>()
    }).filter(|s: &Vec<Vec<Pt>>| !s.is_empty()).collect()
}

/// a ∪ b (each operand even-odd: valid polygonal regions)
pub fn union(a: &[Vec<Vec<Pt>>], b: &[Vec<Vec<Pt>>]) -> Shapes {
    if a.is_empty() {
        return b.to_vec();
    }
    if b.is_empty() {
        return a.to_vec();
    }
    from_io(contours(a).overlay(&contours(b), OverlayRule::Union, FillRule::EvenOdd))
}

/// The union of many regions, each valid on its own but overlapping each
/// other: orient each polygon (shell positive, holes negative), then
/// non-zero winding over chunks, folded pairwise as a tree (one overlay over
/// thousands of overlapping contours is far slower than a tree of small ones).
pub fn union_many(regions: &[Vec<Vec<Pt>>]) -> Shapes {
    use rayon::prelude::*;
    const CHUNK: usize = 64;
    let oriented: Vec<Vec<[f64; 2]>> = regions.iter().flat_map(|poly| {
        poly.iter().enumerate().filter_map(|(i, r)| {
            let mut c: Vec<[f64; 2]> = r.iter().map(|p| [p.0, p.1]).collect();
            if c.len() > 1 && c[0] == c[c.len() - 1] {
                c.pop();
            }
            if c.len() < 3 {
                return None;
            }
            let pos = signed_area(&c) > 0.0;
            if pos != (i == 0) {
                c.reverse();
            }
            Some(c)
        }).collect::<Vec<_>>()
    }).collect();
    if oriented.is_empty() {
        return Vec::new();
    }
    let empty: Vec<Vec<[f64; 2]>> = Vec::new();
    let mut parts: Vec<Shapes> = oriented.par_chunks(CHUNK)
        .map(|c| from_io(c.to_vec().overlay(&empty, OverlayRule::Subject, FillRule::NonZero)))
        .collect();
    while parts.len() > 1 {
        parts = parts.par_chunks(2).map(|p| if p.len() == 2 { union(&p[0], &p[1]) } else { p[0].clone() }).collect();
    }
    parts.pop().unwrap_or_default()
}

fn signed_area(c: &[[f64; 2]]) -> f64 {
    let n = c.len();
    let mut t = 0.0;
    for i in 0..n {
        let (p, q) = (c[i], c[(i + 1) % n]);
        t += p[0] * q[1] - q[0] * p[1];
    }
    t / 2.0
}

fn seg_dist(p: Pt, a: Pt, b: Pt) -> f64 {
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    let l2 = dx * dx + dy * dy;
    let t = if l2 > 0.0 { (((p.0 - a.0) * dx + (p.1 - a.1) * dy) / l2).clamp(0.0, 1.0) } else { 0.0 };
    let (x, y) = (a.0 + t * dx - p.0, a.1 + t * dy - p.1);
    (x * x + y * y).sqrt()
}

/// Two segments of one path collinear and overlapping over a positive length
/// (a stretch the pen would draw twice), found with a per-path grid.
pub fn self_overlaps(pts: &[Pt]) -> bool {
    self_contact(pts, false).0
}

/// Where a path meets itself, per-path grid: `.0` two segments collinear and
/// overlapping over a positive length (a retrace); `.1` (only looked for with
/// `touches`) two non-adjacent segments crossing or touching (GEOS makes a
/// node there and cuts the path into pieces at it, which decides which
/// pieces come out closed).
pub fn self_contact(pts: &[Pt], touches: bool) -> (bool, bool) {
    let n = pts.len();
    if n < 3 {
        return (false, false);
    }
    let closed = pts[0] == pts[n - 1];
    let nseg = n - 1;
    let (mut lx, mut ly, mut hx, mut hy) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
    let mut total = 0.0;
    for w in pts.windows(2) {
        total += ((w[1].0 - w[0].0).powi(2) + (w[1].1 - w[0].1).powi(2)).sqrt();
    }
    for p in pts {
        lx = lx.min(p.0);
        ly = ly.min(p.1);
        hx = hx.max(p.0);
        hy = hy.max(p.1);
    }
    let cell = (total / n as f64).max((hx - lx).max(hy - ly) / 1024.0).max(1e-9);
    let nx = (((hx - lx) / cell) as i64 + 1).min(4096);
    let ny = (((hy - ly) / cell) as i64 + 1).min(4096);
    let cell_x = (hx - lx) / nx as f64;
    let cell_y = (hy - ly) / ny as f64;
    let cx = |x: f64| if cell_x > 0.0 { (((x - lx) / cell_x) as i64).clamp(0, nx - 1) } else { 0 };
    let cy = |y: f64| if cell_y > 0.0 { (((y - ly) / cell_y) as i64).clamp(0, ny - 1) } else { 0 };
    let mut grid: crate::fasthash::FxHashMap<i64, Vec<u32>> = Default::default();
    let mut touch = false;
    for (k, w) in pts.windows(2).enumerate() {
        let (a, b) = (w[0], w[1]);
        if a == b {
            continue;
        }
        let (x0, x1) = (cx(a.0.min(b.0)), cx(a.0.max(b.0)));
        let (y0, y1) = (cy(a.1.min(b.1)), cy(a.1.max(b.1)));
        for y in y0..=y1 {
            for x in x0..=x1 {
                let cellv = grid.entry(y * nx + x).or_default();
                for &j in cellv.iter() {
                    let j = j as usize;
                    let (c, d) = (pts[j], pts[j + 1]);
                    if collinear_overlap(a, b, c, d) {
                        return (true, touches);
                    }
                    if touches && !touch {
                        // adjacent segments share a vertex by construction
                        let adjacent = k == j + 1 || (closed && j == 0 && k == nseg - 1);
                        if !adjacent && segments_meet(a, b, c, d) {
                            touch = true;
                        }
                    }
                }
                cellv.push(k as u32);
            }
        }
    }
    (false, touch)
}

fn orient(o: Pt, p: Pt, q: Pt) -> f64 {
    (p.0 - o.0) * (q.1 - o.1) - (p.1 - o.1) * (q.0 - o.0)
}

fn on_segment(a: Pt, b: Pt, p: Pt) -> bool {
    p.0 >= a.0.min(b.0) && p.0 <= a.0.max(b.0) && p.1 >= a.1.min(b.1) && p.1 <= a.1.max(b.1)
}

/// closed segments ab and cd share a point
fn segments_meet(a: Pt, b: Pt, c: Pt, d: Pt) -> bool {
    let (d1, d2, d3, d4) = (orient(c, d, a), orient(c, d, b), orient(a, b, c), orient(a, b, d));
    if ((d1 > 0.0 && d2 < 0.0) || (d1 < 0.0 && d2 > 0.0)) && ((d3 > 0.0 && d4 < 0.0) || (d3 < 0.0 && d4 > 0.0)) {
        return true;
    }
    (d1 == 0.0 && on_segment(c, d, a)) || (d2 == 0.0 && on_segment(c, d, b)) || (d3 == 0.0 && on_segment(a, b, c))
        || (d4 == 0.0 && on_segment(a, b, d))
}

fn collinear_overlap(a: Pt, b: Pt, c: Pt, d: Pt) -> bool {
    let cross = |o: Pt, p: Pt, q: Pt| (p.0 - o.0) * (q.1 - o.1) - (p.1 - o.1) * (q.0 - o.0);
    if cross(a, b, c) != 0.0 || cross(a, b, d) != 0.0 {
        return false;
    }
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    let l2 = dx * dx + dy * dy;
    let t = |p: Pt| ((p.0 - a.0) * dx + (p.1 - a.1) * dy) / l2;
    let (tc, td) = (t(c), t(d));
    let (lo, hi) = (tc.min(td), tc.max(td));
    hi.min(1.0) - lo.max(0.0) > 1e-12
}

/// The line clipper (L7): a polygonal mask's edges in a uniform grid.
pub struct EdgeMask {
    edges: Vec<[f64; 4]>,
    /// per edge, the polygon it belongs to, when the polygons may overlap
    /// ([`EdgeMask::new_any`]: inside = inside any of them); empty otherwise
    owner: Vec<u32>,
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

/// per-thread scratch for [`EdgeMask`] queries
pub struct Scratch {
    stamp: Vec<u32>,
    gen: u32,
    cand: Vec<u32>,
    ts: Vec<f64>,
}

/// One piece of a clipped polyline: its points and whether it lies inside.
pub struct Piece {
    pub pts: Vec<Pt>,
    pub inside: bool,
}

impl EdgeMask {
    /// `cell`: grid pitch in mm (0.5 measured best on the owner's masks).
    pub fn new(shapes: &[Vec<Vec<Pt>>], cell: f64) -> EdgeMask {
        Self::build(shapes, cell, false)
    }

    /// The union of polygons that may overlap one another, never computed:
    /// each polygon keeps its own even-odd parity and a point is inside when
    /// it is inside any of them (rsperf: the Fast occlusion masks, so no
    /// polygon union is ever run). Clipping by it gives the lines clipping by
    /// the union would: a line only changes state where it enters or leaves
    /// the union; crossings of edges that lie inside another polygon fall
    /// between two inside pieces.
    pub fn new_any(shapes: &[Vec<Vec<Pt>>], cell: f64) -> EdgeMask {
        Self::build(shapes, cell, true)
    }

    fn build(shapes: &[Vec<Vec<Pt>>], cell: f64, any: bool) -> EdgeMask {
        let mut edges = Vec::new();
        let mut owner = Vec::new();
        for (i, poly) in shapes.iter().enumerate() {
            for r in poly {
                for w in r.windows(2) {
                    if w[0] != w[1] {
                        edges.push([w[0].0, w[0].1, w[1].0, w[1].1]);
                        if any {
                            owner.push(i as u32);
                        }
                    }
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
        // a coarser grid for huge masks keeps the index bounded (<= ~4M cells)
        let mut cell = cell;
        while ((hx - lx) / cell + 1.0) * ((hy - ly) / cell + 1.0) > 4.0e6 {
            cell *= 2.0;
        }
        let nx = ((hx - lx) / cell) as i64 + 1;
        let ny = ((hy - ly) / cell) as i64 + 1;
        let mut m = EdgeMask { edges, owner, cell, x0: lx, y0: ly, nx, ny, start: vec![0; (nx * ny + 1) as usize], ids: vec![],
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

    pub fn is_empty(&self) -> bool {
        self.edges.is_empty()
    }

    pub fn scratch(&self) -> Scratch {
        Scratch { stamp: vec![0; self.edges.len()], gen: 0, cand: vec![], ts: vec![] }
    }

    fn cell_of(&self, x: f64, y: f64) -> (i64, i64) {
        (((x - self.x0) / self.cell).floor().clamp(0.0, (self.nx - 1) as f64) as i64,
         ((y - self.y0) / self.cell).floor().clamp(0.0, (self.ny - 1) as f64) as i64)
    }

    fn inside(&self, p: Pt, near: &[u32]) -> bool {
        // on an edge (within 1e-9 mm) = inside (GEOS keeps boundary linework with the polygon)
        for &k in near {
            let e = self.edges[k as usize];
            if seg_dist(p, (e[0], e[1]), (e[2], e[3])) < 1e-9 {
                return true;
            }
        }
        if p.1 < self.bbox.1 || p.1 > self.bbox.3 || p.0 < self.bbox.0 || p.0 > self.bbox.2 {
            return false;
        }
        let row = self.cell_of(p.0, p.1).1 as usize;
        if !self.owner.is_empty() {
            // per polygon parity: inside when any polygon's count is odd
            let mut hit: Vec<u32> = Vec::new();
            for &k in &self.rids[self.rstart[row] as usize..self.rstart[row + 1] as usize] {
                let e = self.edges[k as usize];
                if (e[1] > p.1) != (e[3] > p.1) {
                    let x = e[0] + (p.1 - e[1]) * (e[2] - e[0]) / (e[3] - e[1]);
                    if x > p.0 {
                        hit.push(self.owner[k as usize]);
                    }
                }
            }
            hit.sort_unstable();
            let mut i = 0;
            while i < hit.len() {
                let mut j = i + 1;
                while j < hit.len() && hit[j] == hit[i] {
                    j += 1;
                }
                if (j - i) % 2 == 1 {
                    return true;
                }
                i = j;
            }
            return false;
        }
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

    /// the mask covers the point (boundary included)
    pub fn covers(&self, p: Pt, s: &mut Scratch) -> bool {
        if self.edges.is_empty() {
            return false;
        }
        self.candidates(p, p, s);
        let c = std::mem::take(&mut s.cand);
        let r = self.inside(p, &c);
        s.cand = c;
        r
    }

    /// The pieces of one polyline (>= 2 points), alternating inside and
    /// outside, in path order. `None`: no mask edge crosses or touches the
    /// path; then `Some(inside)` of the whole path is returned in the second
    /// slot instead.
    pub fn split(&self, pts: &[Pt], s: &mut Scratch) -> Result<Vec<Piece>, bool> {
        let (bx0, by0, bx1, by1) = self.bbox;
        let mut out: Vec<Piece> = Vec::new();
        let mut cur: Vec<Pt> = Vec::new();
        let mut cur_in = false;
        let mut state: Option<bool> = None;
        let mut touched = false;
        let push = |out: &mut Vec<Piece>, cur: &mut Vec<Pt>, cur_in: bool| {
            if cur.len() >= 2 {
                out.push(Piece { pts: std::mem::take(cur), inside: cur_in });
            } else {
                cur.clear();
            }
        };
        for w in pts.windows(2) {
            let (a, b) = (w[0], w[1]);
            let off = self.edges.is_empty() || a.0.max(b.0) < bx0 || a.0.min(b.0) > bx1 || a.1.max(b.1) < by0
                || a.1.min(b.1) > by1;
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
                        // parallel: a collinear overlap is cut at the edge's ends
                        if wx * dy - wy * dx == 0.0 {
                            let l2 = dx * dx + dy * dy;
                            if l2 > 0.0 {
                                for (px, py) in [(e[0], e[1]), (e[2], e[3])] {
                                    let t = ((px - a.0) * dx + (py - a.1) * dy) / l2;
                                    if (0.0..=1.0).contains(&t) {
                                        s.ts.push(t);
                                    }
                                }
                                s.ts.push(0.0);
                            }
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
                        if off {
                            false
                        } else {
                            self.candidates(m, m, s);
                            let c = std::mem::take(&mut s.cand);
                            let r = self.inside(m, &c);
                            s.cand = c;
                            r
                        }
                    }
                };
                state = Some(st);
                if st != cur_in {
                    push(&mut out, &mut cur, cur_in);
                    cur_in = st;
                }
                if cur.is_empty() {
                    cur.push(a);
                }
                cur.push(b);
                continue;
            }
            touched = true;
            s.ts.push(0.0);
            s.ts.push(1.0);
            s.ts.sort_by(|x, y| x.partial_cmp(y).unwrap());
            s.ts.dedup();
            let near = std::mem::take(&mut s.cand);
            let ts = std::mem::take(&mut s.ts);
            let at = |t: f64| if t == 0.0 { a } else if t == 1.0 { b } else { (a.0 + t * (b.0 - a.0), a.1 + t * (b.1 - a.1)) };
            for iv in ts.windows(2) {
                let (p, q) = (at(iv[0]), at(iv[1]));
                if p == q {
                    continue;
                }
                let m = ((p.0 + q.0) / 2.0, (p.1 + q.1) / 2.0);
                let ins = self.inside(m, &near);
                state = Some(ins);
                if ins != cur_in {
                    // the boundary point closes one piece and opens the next
                    let last = cur.last().copied();
                    push(&mut out, &mut cur, cur_in);
                    cur_in = ins;
                    if let Some(l) = last {
                        if l == p {
                            cur.push(p);
                        }
                    }
                }
                if cur.is_empty() || *cur.last().unwrap() != p {
                    cur.push(p);
                }
                cur.push(q);
            }
            s.cand = near;
            s.ts = ts;
        }
        if !touched {
            return Err(state == Some(true));
        }
        push(&mut out, &mut cur, cur_in);
        Ok(out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn square(x0: f64, y0: f64, x1: f64, y1: f64) -> Vec<Vec<Pt>> {
        vec![vec![(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]
    }

    #[test]
    fn clips_a_line_through_a_square() {
        let m = EdgeMask::new(&[square(4.0, 0.0, 6.0, 10.0)], 0.5);
        let mut s = m.scratch();
        let p = m.split(&[(0.0, 5.0), (10.0, 5.0)], &mut s).ok().unwrap();
        let outside: Vec<&Piece> = p.iter().filter(|x| !x.inside).collect();
        assert_eq!(outside.len(), 2);
        assert_eq!(outside[0].pts, vec![(0.0, 5.0), (4.0, 5.0)]);
        assert_eq!(outside[1].pts, vec![(6.0, 5.0), (10.0, 5.0)]);
        assert_eq!(p.iter().filter(|x| x.inside).count(), 1);
        assert_eq!(m.split(&[(0.0, 20.0), (10.0, 20.0)], &mut s).err(), Some(false));
        assert_eq!(m.split(&[(4.5, 2.0), (5.5, 2.0)], &mut s).err(), Some(true));
        assert!(m.covers((4.0, 3.0), &mut s));
    }

    #[test]
    fn any_mask_is_the_union() {
        // two overlapping squares: even-odd over all edges would call the
        // overlap outside; `new_any` calls it inside, as their union does
        let m = EdgeMask::new_any(&[square(0.0, 0.0, 6.0, 10.0), square(4.0, 0.0, 10.0, 10.0)], 0.5);
        let mut s = m.scratch();
        assert!(m.covers((5.0, 5.0), &mut s));
        let p = m.split(&[(-2.0, 5.0), (12.0, 5.0)], &mut s).ok().unwrap();
        let outside: Vec<&Piece> = p.iter().filter(|x| !x.inside).collect();
        assert_eq!(outside.len(), 2);
        assert_eq!(outside[0].pts, vec![(-2.0, 5.0), (0.0, 5.0)]);
        assert_eq!(outside[1].pts, vec![(10.0, 5.0), (12.0, 5.0)]);
    }

    #[test]
    fn finds_retraces() {
        assert!(self_overlaps(&[(0.0, 0.0), (5.0, 0.0), (2.0, 0.0)]));
        assert!(!self_overlaps(&[(0.0, 0.0), (5.0, 0.0), (5.0, 5.0), (0.0, 5.0), (0.0, 0.0)]));
        assert!(!self_overlaps(&[(0.0, 0.0), (5.0, 5.0), (5.0, 0.0), (0.0, 5.0)]));
        assert_eq!(self_contact(&[(0.0, 0.0), (5.0, 5.0), (5.0, 0.0), (0.0, 5.0)], true), (false, true));
        let sq = [(0.0, 0.0), (5.0, 0.0), (5.0, 5.0), (0.0, 5.0), (0.0, 0.0)];
        assert_eq!(self_contact(&sq, true), (false, false));
        // a figure eight touching itself at a vertex
        let eight = [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (4.0, 2.0), (4.0, 4.0), (2.0, 4.0), (2.0, 2.0), (0.0, 2.0),
                     (0.0, 0.0)];
        assert_eq!(self_contact(&eight, true), (false, true));
    }

    #[test]
    fn unions() {
        let u = union(&[square(0.0, 0.0, 2.0, 2.0)], &[square(1.0, 0.0, 3.0, 2.0)]);
        assert_eq!(u.len(), 1);
        let m = union_many(&[square(0.0, 0.0, 2.0, 2.0), square(1.0, 0.0, 3.0, 2.0), square(10.0, 0.0, 11.0, 1.0)]);
        assert_eq!(m.len(), 2);
    }
}
