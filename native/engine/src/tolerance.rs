//! Comparing two results as DRAWN LINEWORK (not vertex by vertex): the
//! tolerance check of `parity.py --fast` (`axengine tolcmp`), copied from the
//! poly-speed spike's comparator.
//!
//! - max distance: two-sided Hausdorff between the linework, each side sampled
//!   densely (every SAMPLE mm along every segment, plus vertices) and measured
//!   to the nearest SEGMENT of the other side (grid index), capped at CAP mm;
//! - drawn length of each side;
//! - structural: pieces (paths / rings) whose own directed distance to the other
//!   side exceeds TOL (no counterpart within 0.05 mm); pieces split differently
//!   but drawing the same line are NOT counted;
//! - filled results: area of the even-odd symmetric difference (i_overlay);
//!   a piece of it thicker than TOL (2 x area / perimeter) counts as a
//!   filled region gained or lost.

use crate::geom::Pt;
use rayon::prelude::*;
use serde_json::{json, Value};

pub const SAMPLE: f64 = 0.01;
pub const TOL: f64 = 0.05;
pub const CAP: f64 = 5.0;

pub struct SegIndex {
    cell: f64,
    x0: f64,
    y0: f64,
    nx: i64,
    ny: i64,
    start: Vec<u32>,
    ids: Vec<u32>,
    segs: Vec<(Pt, Pt)>,
}

pub fn seg_dist(p: Pt, a: Pt, b: Pt) -> f64 {
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    let l2 = dx * dx + dy * dy;
    let t = if l2 > 0.0 { (((p.0 - a.0) * dx + (p.1 - a.1) * dy) / l2).clamp(0.0, 1.0) } else { 0.0 };
    let (x, y) = (a.0 + t * dx - p.0, a.1 + t * dy - p.1);
    (x * x + y * y).sqrt()
}

impl SegIndex {
    pub fn new(pieces: &[Vec<Pt>], cell: f64) -> SegIndex {
        let mut segs = Vec::new();
        for p in pieces {
            if p.len() == 1 {
                segs.push((p[0], p[0]));
            }
            for w in p.windows(2) {
                segs.push((w[0], w[1]));
            }
        }
        let (mut lx, mut ly, mut hx, mut hy) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
        for &(a, b) in &segs {
            lx = lx.min(a.0.min(b.0));
            ly = ly.min(a.1.min(b.1));
            hx = hx.max(a.0.max(b.0));
            hy = hy.max(a.1.max(b.1));
        }
        if segs.is_empty() {
            (lx, ly, hx, hy) = (0.0, 0.0, 0.0, 0.0);
        }
        let nx = ((hx - lx) / cell) as i64 + 1;
        let ny = ((hy - ly) / cell) as i64 + 1;
        let mut ix = SegIndex { cell, x0: lx, y0: ly, nx, ny, start: vec![0; (nx * ny + 1) as usize], ids: Vec::new(), segs };
        let range = |ix: &SegIndex, a: Pt, b: Pt| {
            let c0 = ix.cell_of(a.0.min(b.0), a.1.min(b.1));
            let c1 = ix.cell_of(a.0.max(b.0), a.1.max(b.1));
            (c0, c1)
        };
        for &(a, b) in &ix.segs {
            let ((x0, y0), (x1, y1)) = range(&ix, a, b);
            for y in y0..=y1 {
                for x in x0..=x1 {
                    ix.start[(y * nx + x) as usize + 1] += 1;
                }
            }
        }
        for i in 1..ix.start.len() {
            ix.start[i] += ix.start[i - 1];
        }
        let mut fill = ix.start.clone();
        ix.ids = vec![0; *ix.start.last().unwrap() as usize];
        for (k, &(a, b)) in ix.segs.iter().enumerate() {
            let ((x0, y0), (x1, y1)) = range(&ix, a, b);
            for y in y0..=y1 {
                for x in x0..=x1 {
                    let c = (y * nx + x) as usize;
                    ix.ids[fill[c] as usize] = k as u32;
                    fill[c] += 1;
                }
            }
        }
        ix
    }

    fn cell_of(&self, x: f64, y: f64) -> (i64, i64) {
        (((x - self.x0) / self.cell).floor().clamp(0.0, (self.nx - 1) as f64) as i64,
         ((y - self.y0) / self.cell).floor().clamp(0.0, (self.ny - 1) as f64) as i64)
    }

    /// distance from p to the nearest segment (<= cap)
    pub fn nearest(&self, p: Pt, cap: f64) -> f64 {
        if self.segs.is_empty() {
            return cap;
        }
        // distance from p to the grid box (p may lie outside it)
        let gx = ((self.x0 - p.0).max(0.0)).max(p.0 - (self.x0 + self.nx as f64 * self.cell));
        let gy = ((self.y0 - p.1).max(0.0)).max(p.1 - (self.y0 + self.ny as f64 * self.cell));
        let gd = (gx.max(0.0).powi(2) + gy.max(0.0).powi(2)).sqrt();
        if gd > cap {
            return cap;
        }
        let (cx, cy) = self.cell_of(p.0, p.1);
        let mut best = f64::INFINITY;
        let maxk = self.nx.max(self.ny);
        for k in 0..=maxk {
            for y in (cy - k)..=(cy + k) {
                if y < 0 || y >= self.ny {
                    continue;
                }
                let edge_row = y == cy - k || y == cy + k;
                let mut x = cx - k;
                while x <= cx + k {
                    if x >= 0 && x < self.nx {
                        let c = (y * self.nx + x) as usize;
                        for &s in &self.ids[self.start[c] as usize..self.start[c + 1] as usize] {
                            let (a, b) = self.segs[s as usize];
                            let d = seg_dist(p, a, b);
                            if d < best {
                                best = d;
                            }
                        }
                    }
                    x += if edge_row || x == cx + k { 1 } else { 2 * k };
                }
            }
            let reach = k as f64 * self.cell + gd;
            if best <= reach || reach > cap {
                break;
            }
        }
        best.min(cap)
    }
}

/// per piece: max distance of its samples to `other`, and where
fn directed(a: &[Vec<Pt>], other: &SegIndex) -> Vec<(f64, Pt)> {
    a.par_iter().map(|p| {
        let mut worst = (0.0, p.first().copied().unwrap_or((0.0, 0.0)));
        let mut probe = |q: Pt| {
            let d = other.nearest(q, CAP);
            if d > worst.0 {
                worst = (d, q);
            }
        };
        if p.len() == 1 {
            probe(p[0]);
        }
        for w in p.windows(2) {
            let (a, b) = (w[0], w[1]);
            let l = ((b.0 - a.0).powi(2) + (b.1 - a.1).powi(2)).sqrt();
            let n = (l / SAMPLE).ceil().max(1.0) as usize;
            for i in 0..n {
                let t = i as f64 / n as f64;
                probe((a.0 + t * (b.0 - a.0), a.1 + t * (b.1 - a.1)));
            }
        }
        if let Some(&q) = p.last() {
            probe(q);
        }
        worst
    }).collect()
}

pub fn length(a: &[Vec<Pt>]) -> f64 {
    a.iter().map(|p| p.windows(2).map(|w| ((w[1].0 - w[0].0).powi(2) + (w[1].1 - w[0].1).powi(2)).sqrt()).sum::<f64>())
        .sum()
}

fn contours(a: &[Vec<Pt>]) -> Vec<Vec<[f64; 2]>> {
    a.iter().filter(|r| r.len() >= 3).map(|r| {
        let mut v: Vec<[f64; 2]> = r.iter().map(|p| [p.0, p.1]).collect();
        if v.len() > 1 && v[0] == v[v.len() - 1] {
            v.pop();
        }
        v
    }).collect()
}

fn shapes_area(s: &[Vec<Vec<[f64; 2]>>]) -> f64 {
    let mut a = 0.0;
    for sh in s {
        for c in sh {
            let n = c.len();
            let mut t = 0.0;
            for i in 0..n {
                let (p, q) = (c[i], c[(i + 1) % n]);
                t += p[0] * q[1] - q[0] * p[1];
            }
            a += t / 2.0;
        }
    }
    a.abs()
}

/// even-odd area of a ring set, and of the symmetric difference of two
pub fn areas(a: &[Vec<Pt>], b: &[Vec<Pt>]) -> (f64, f64, f64) {
    use i_overlay::core::{fill_rule::FillRule, overlay_rule::OverlayRule};
    use i_overlay::float::single::SingleFloatOverlay;
    let (ca, cb) = (contours(a), contours(b));
    let empty: Vec<Vec<[f64; 2]>> = Vec::new();
    let aa = shapes_area(&ca.overlay(&empty, OverlayRule::Subject, FillRule::EvenOdd));
    let ab = shapes_area(&cb.overlay(&empty, OverlayRule::Subject, FillRule::EvenOdd));
    let ax = shapes_area(&ca.overlay(&cb, OverlayRule::Xor, FillRule::EvenOdd));
    (aa, ab, ax)
}

/// The thickest piece of the even-odd symmetric difference, as
/// 2 x area / perimeter of each xor polygon (a sliver along an outline that
/// moved by d is about d thick; a filled ring gained or lost is about its
/// radius thick).
pub fn xor_thickness(a: &[Vec<Pt>], b: &[Vec<Pt>]) -> f64 {
    use i_overlay::core::{fill_rule::FillRule, overlay_rule::OverlayRule};
    use i_overlay::float::single::SingleFloatOverlay;
    let x = contours(a).overlay(&contours(b), OverlayRule::Xor, FillRule::EvenOdd);
    let mut worst: f64 = 0.0;
    for sh in &x {
        let area = shapes_area(std::slice::from_ref(sh));
        let per: f64 = sh.iter().map(|c| {
            let n = c.len();
            (0..n).map(|i| ((c[(i + 1) % n][0] - c[i][0]).powi(2) + (c[(i + 1) % n][1] - c[i][1]).powi(2)).sqrt())
                .sum::<f64>()
        }).sum();
        if per > 0.0 {
            worst = worst.max(2.0 * area / per);
        }
    }
    worst
}

pub struct Cmp {
    pub identical: bool,
    pub max_d: f64,
    pub worst: Pt,
    pub len_a: f64,
    pub len_b: f64,
    pub n_a: usize,
    pub n_b: usize,
    pub unmatched_a: usize,
    pub unmatched_b: usize,
    pub area: Option<(f64, f64, f64)>,
    /// the thickest piece of the filled xor (mm): over TOL = a filled region
    /// gained or lost
    pub area_limit: f64,
    /// up to 20 unmatched pieces per side (for the pictures)
    pub ua: Vec<Vec<Pt>>,
    pub ub: Vec<Vec<Pt>>,
}

impl Cmp {
    pub fn structural(&self) -> usize {
        self.unmatched_a + self.unmatched_b + self.area_lost() as usize
    }
    pub fn area_lost(&self) -> bool {
        self.area_limit > TOL
    }
    pub fn verdict(&self) -> &'static str {
        if self.identical {
            "identical"
        } else if self.max_d <= TOL && self.structural() == 0 {
            "within 0.05 mm"
        } else {
            "exceeds"
        }
    }
    pub fn json(&self) -> Value {
        json!({"identical": self.identical, "max_d_mm": self.max_d, "worst": [self.worst.0, self.worst.1],
               "len_a_mm": self.len_a, "len_b_mm": self.len_b, "pieces_a": self.n_a, "pieces_b": self.n_b,
               "unmatched_a": self.unmatched_a, "unmatched_b": self.unmatched_b, "verdict": self.verdict(),
               "xor_thickness_mm": self.area_limit, "area_lost": self.area_lost(),
               "area": self.area.map(|(a, b, x)| json!({"a_mm2": a, "b_mm2": b, "xor_mm2": x}))})
    }
}

/// `fa` / `fb`: the filled rings of each side (empty: no area check)
pub fn compare(a: &[Vec<Pt>], b: &[Vec<Pt>], fa: &[Vec<Pt>], fb: &[Vec<Pt>]) -> Cmp {
    let filled = !fa.is_empty() || !fb.is_empty();
    let identical = a.len() == b.len()
        && a.iter().zip(b).all(|(p, q)| p.len() == q.len()
            && p.iter().zip(q).all(|(u, v)| u.0.to_bits() == v.0.to_bits() && u.1.to_bits() == v.1.to_bits()));
    let (len_a, len_b) = (length(a), length(b));
    if identical {
        return Cmp { identical, max_d: 0.0, worst: (0.0, 0.0), len_a, len_b, n_a: a.len(), n_b: b.len(),
                     unmatched_a: 0, unmatched_b: 0, area: None, area_limit: 0.0, ua: vec![], ub: vec![] };
    }
    let (ia, ib) = (SegIndex::new(a, 0.2), SegIndex::new(b, 0.2));
    let da = directed(a, &ib);
    let db = directed(b, &ia);
    let mut max_d = 0.0;
    let mut worst = (0.0, 0.0);
    for &(d, p) in da.iter().chain(&db) {
        if d > max_d {
            max_d = d;
            worst = p;
        }
    }
    let unmatched_a = da.iter().filter(|x| x.0 > TOL).count();
    let unmatched_b = db.iter().filter(|x| x.0 > TOL).count();
    let area = if filled { Some(areas(fa, fb)) } else { None };
    let area_limit = if filled { xor_thickness(fa, fb) } else { 0.0 };
    let ua = a.iter().zip(&da).filter(|x| x.1 .0 > TOL).take(20).map(|x| x.0.clone()).collect();
    let ub = b.iter().zip(&db).filter(|x| x.1 .0 > TOL).take(20).map(|x| x.0.clone()).collect();
    Cmp { identical, max_d, worst, len_a, len_b, n_a: a.len(), n_b: b.len(), unmatched_a, unmatched_b, area, area_limit,
          ua, ub }
}

/// the pieces of both sides near `c` (for a picture)
pub fn window(a: &[Vec<Pt>], b: &[Vec<Pt>], c: Pt, r: f64) -> Value {
    let near = |s: &[Vec<Pt>]| -> Vec<Vec<[f64; 2]>> {
        let w = 4.0 * r;
        s.iter().filter(|p| p.windows(2).any(|s| s[0].0.min(s[1].0) < c.0 + w && s[0].0.max(s[1].0) > c.0 - w
                                         && s[0].1.min(s[1].1) < c.1 + w && s[0].1.max(s[1].1) > c.1 - w)
                          || p.iter().any(|q| (q.0 - c.0).abs() < w && (q.1 - c.1).abs() < w))
            .map(|p| p.iter().map(|q| [q.0, q.1]).collect()).collect()
    };
    json!({"center": [c.0, c.1], "radius": r, "a": near(a), "b": near(b)})
}
