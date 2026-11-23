//! Anchored erosion for `offset_fill` and `offset_fill_v2` (rsoff, 2026-11-23).
//!
//! The reference erodes every level from the ORIGINAL region: ring k is
//! `region.buffer(-k * spacing)`. GEOS's cost for one such call grows steeply
//! with the depth, because the raw offset curve of the whole outline at a
//! depth past the shape's local feature size folds over itself many times and
//! all of it is noded: a 100 mm drawn blob at 0.4 mm spacing spends 15-100 ms
//! per deep level (3.3 s in all in Python, 0.63 s on 12 cores here), and a
//! bed-sized one 12 s.
//!
//! This route erodes from **anchors** instead: anchor 0 is the region, anchor
//! j + 1 is anchor j eroded by `D` (about 4 mm, a whole number of spacings)
//! and lightly simplified. The erosion at depth x is the deepest anchor above
//! it eroded by the rest (`x - j * D`, at most `D`). Every call is then a
//! shallow erosion, which GEOS does in well under a millisecond, the anchors
//! are a short sequential chain, and the levels between them still run in
//! parallel.
//!
//! Why this is the same drawing: erosion by a disk composes (eroding by a then
//! b is eroding by a + b), and the mitre offset of straight edges composes too
//! (the corner moves along its bisector either way). What does not compose is
//! GEOS's own approximation: a buffer simplifies its input by 1% of the
//! distance (`BufferInputLineSimplifier`), so a 30 mm deep ring of the
//! reference is off the true offset by up to 0.3 mm (round joins, measured
//! against the distance to the outline). Anchored rings stay within 0.045 mm
//! of it. Where they part from the reference:
//!
//! * round joins: the reference's deep rings sit up to 0.3 mm inside the true
//!   offset; these sit on it (within 0.045 mm);
//! * mitre / bevel at very sharp concave corners (past the mitre limit): the
//!   reference bevels the corner once, flat, at 3 x the depth; here each
//!   anchor bevels its own corner, so a deep ring's corner comes out rounder,
//!   between the bevel and a round join;
//! * which crumb survives at the exact depth a component dies.
//!
//! The anchors are simplified (`TopologyPreserveSimplify`, [`ANCHOR_EPS_MM`])
//! because round joins otherwise compound: every arc vertex of anchor j is a
//! concave vertex of anchor j + 1 and grows its own little arc (35x the
//! vertices over 100 levels when chained ring by ring). Simplification moves a
//! boundary by at most the epsilon and the next erosion is at least a spacing
//! (0.2 mm or more), so a ring can never leave the shape or touch the ring
//! above it.
//!
//! `AXENGINE_OFFSET=geos` restores the reference route (every level from the
//! region; bit-identical to Python). The parity harness pins it.

use crate::geom::poly::{Frozen, Geom, GeomLike, GeomOps, GeomRef};
use crate::geom::Pt;
use std::sync::OnceLock;

/// Anchor spacing, mm: anchor j sits at depth j * 4 mm whatever the ring
/// spacing. An erosion of 4 mm is still a shallow one for GEOS, and the chain
/// stays short (25 anchors for a bed-sized shape).
pub const ANCHOR_MM: f64 = 4.0;

/// How far an anchor's simplification may move its boundary, mm.
pub const ANCHOR_EPS_MM: f64 = 0.005;

/// Round joins coarser than this many segments per quarter stay on the
/// reference route (see [`composes`]).
pub const ROUND_MIN_SEGS: i32 = 6;

/// Whether these joins compose closely enough to take anchors. Mitre does
/// (the corner moves along its bisector either way), and so do round joins
/// at the default detail or finer (the anchored arcs are the truer ones).
/// Two settings would change character and stay on the reference route:
/// **bevel**, because a bevel of a bevel is a second facet (a deep ring's
/// corner came out 1-2 mm rounder than the reference's single flat), and
/// **coarse round joins** (`smooth` under [`ROUND_MIN_SEGS`]), because the
/// facets are what that setting asks for, and anchored arcs, built from
/// short radii, come out smooth instead. offset_fill_v2 derives its segments
/// from a tolerance, so its round joins always take anchors.
pub fn composes(join: crate::geom::poly::Join, quad_segs: i32) -> bool {
    use crate::geom::poly::Join;
    match join {
        Join::Mitre => true,
        Join::Round => quad_segs >= ROUND_MIN_SEGS,
        Join::Bevel => false,
    }
}

/// `AXENGINE_OFFSET`: unset or anything but "geos" = anchored (this route);
/// "geos" = the reference route, every level eroded from the region.
pub fn anchored_on() -> bool {
    static F: OnceLock<bool> = OnceLock::new();
    *F.get_or_init(|| std::env::var("AXENGINE_OFFSET").map(|v| v.trim() != "geos").unwrap_or(true))
}

/// The anchor chain of one region.
pub struct Anchors {
    step: f64,
    list: Vec<Frozen>,
    /// the chain ended because the next anchor was empty: past the last
    /// anchor + `step` there is nothing
    died: bool,
}

impl Anchors {
    /// Anchors of `region` every [`ANCHOR_MM`] of depth, while their depth is
    /// under `max_depth` (or until one is empty). `erode(g, d)` is the
    /// module's erosion (its joins, quad segments and mitre limit). The
    /// depths do not depend on the spacing, so one chain serves every
    /// spacing and ring count ([`anchors_for`] keeps the last few).
    pub fn build<F>(region: &Geom, max_depth: f64, eps: f64, erode: F) -> Result<Anchors, String>
    where F: Fn(&GeomRef, f64) -> Result<Geom, String> {
        let mut a = Anchors { step: ANCHOR_MM, list: vec![Frozen::new(region.clone())], died: false };
        a.grow(max_depth, eps, &erode)?;
        Ok(a)
    }

    fn reach(&self) -> f64 {
        (self.list.len() - 1) as f64 * self.step
    }

    fn grow<F>(&mut self, max_depth: f64, eps: f64, erode: &F) -> Result<(), String>
    where F: Fn(&GeomRef, f64) -> Result<Geom, String> {
        while !self.died && self.reach() + self.step < max_depth {
            let next = erode(&self.list.last().unwrap().get().view(), self.step)?;
            let next = if next.is_empty() || eps <= 0.0 { next } else { next.simplify(eps)? };
            if next.is_empty() {
                self.died = true;
                break;
            }
            self.list.push(Frozen::new(next));
        }
        Ok(())
    }

    /// The region eroded by `x` (> 0): the deepest anchor strictly above `x`,
    /// eroded by the rest. Never erodes by zero: a depth on an anchor is
    /// taken from the anchor above it by a whole step.
    pub fn erode_at<F>(&self, x: f64, erode: F) -> Result<Geom, String>
    where F: Fn(&GeomRef, f64) -> Result<Geom, String> {
        let j = (((x / self.step) - 1e-9).ceil() as i64 - 1).max(0) as usize;
        let j = if j >= self.list.len() {
            if self.died {
                return Geom::polygon_from_rings(&[], &[]);
            }
            self.list.len() - 1
        } else {
            j
        };
        erode(&self.list[j].get().view(), x - j as f64 * self.step)
    }

    fn coords(&self) -> usize {
        self.list.iter().map(|f| ncoords(&f.get().view())).sum()
    }
}

// -- the memo ------------------------------------------------------------------

/// Chains kept across calls (most recently used last). A live drag of the
/// spacing or ring count re-erodes the same region with the same joins, so
/// its anchors come back from here. Bounded by entries and by coordinates
/// (16 bytes each, about 48 MB at the default `AXIBRIDGE_CACHE_BUDGET`).
/// `AXENGINE_OFFSET_CACHE=0` turns it off. A hit gives the anchors a cold
/// build gives (anchors are a pure function of the key), so the output never
/// depends on the memo.
const MEMO_ENTRIES: usize = 8;

fn memo_coords() -> usize {
    static F: OnceLock<usize> = OnceLock::new();
    *F.get_or_init(|| {
        let k = std::env::var("AXIBRIDGE_CACHE_BUDGET").ok().and_then(|v| v.parse::<f64>().ok())
            .filter(|k| k.is_finite() && *k >= 0.0).unwrap_or(1.0);
        (k * 3_000_000.0) as usize
    })
}

fn memo_on() -> bool {
    static F: OnceLock<bool> = OnceLock::new();
    *F.get_or_init(|| std::env::var("AXENGINE_OFFSET_CACHE").map(|v| v.trim() != "0").unwrap_or(true))
}

type Memo = Vec<(crate::cache::Key, std::sync::Arc<Anchors>)>;

fn memo() -> &'static std::sync::Mutex<Memo> {
    static M: OnceLock<std::sync::Mutex<Memo>> = OnceLock::new();
    M.get_or_init(|| std::sync::Mutex::new(Vec::new()))
}

/// The anchors of `region` for an erosion described by `tag` (everything the
/// module's `erode` reads besides the geometry and the distance: module,
/// joins, segment rule, mitre limit) and `eps`, deep enough for `max_depth`:
/// from the memo when present (grown when it is too shallow), else built.
pub fn anchors_for<F>(tag: &str, region: &Geom, max_depth: f64, eps: f64, erode: F)
                      -> Result<std::sync::Arc<Anchors>, String>
where F: Fn(&GeomRef, f64) -> Result<Geom, String> {
    if !memo_on() {
        return Ok(std::sync::Arc::new(Anchors::build(region, max_depth, eps, erode)?));
    }
    let mut h = crate::cache::Hasher128::new();
    h.str("offset_anchor/1").str(tag).f64(eps).f64(ANCHOR_MM);
    hash_geom(&mut h, &region.view());
    let key = h.finish();
    let hit = {
        let mut m = memo().lock().unwrap_or_else(|e| e.into_inner());
        match m.iter().position(|(k, _)| *k == key) {
            Some(i) => {
                let e = m.remove(i);
                let a = e.1.clone();
                m.push(e);
                Some(a)
            }
            None => None,
        }
    };
    let a = match hit {
        Some(a) if a.died || a.reach() + a.step >= max_depth => return Ok(a),
        Some(a) => {
            // too shallow: a deeper copy (the shared one stays as it was)
            let mut b = Anchors { step: a.step, list: a.list.iter().map(|f| Frozen::new(f.get().clone())).collect(),
                                  died: a.died };
            b.grow(max_depth, eps, &erode)?;
            std::sync::Arc::new(b)
        }
        None => std::sync::Arc::new(Anchors::build(region, max_depth, eps, erode)?),
    };
    let mut m = memo().lock().unwrap_or_else(|e| e.into_inner());
    m.retain(|(k, _)| *k != key);
    m.push((key, a.clone()));
    let cap = memo_coords();
    while m.len() > MEMO_ENTRIES || (m.len() > 1 && m.iter().map(|(_, a)| a.coords()).sum::<usize>() > cap) {
        m.remove(0);
    }
    if a.coords() > cap {
        m.retain(|(k, _)| *k != key);
    }
    Ok(a)
}

fn ncoords(g: &GeomRef) -> usize {
    g.parts().iter().map(|q| {
        q.exterior().coords().len() + q.interiors().iter().map(|r| r.coords().len()).sum::<usize>()
    }).sum()
}

/// Every coordinate of a (multi)polygon, ring by ring, with the structure.
fn hash_geom(h: &mut crate::cache::Hasher128, g: &GeomRef) {
    let parts = g.parts();
    h.u64(parts.len() as u64);
    for q in parts {
        let mut rings = vec![q.exterior()];
        rings.extend(q.interiors());
        h.u64(rings.len() as u64);
        for r in rings {
            let c = r.coords();
            h.u64(c.len() as u64);
            for (x, y) in c {
                h.f64(x).f64(y);
            }
        }
    }
}

// -- the even-odd region of contours that never touch -----------------------

/// The even-odd region of `rings` (closed, first == last) when no two of them
/// touch or cross: a contour inside an even number of others is a shell, and
/// the contours directly inside it are its holes. That is the set the
/// reference's `symmetric_difference` fold builds, without the fold (which is
/// quadratic in the nesting: 94 ms of `stone`'s 152). `None` when any two
/// contours touch or cross, or any one is not a simple ring: the caller
/// takes the fold.
///
/// Touching is decided conservatively in floating point (a zero orientation
/// on the other segment counts as touching), and every polygon built is
/// checked valid by GEOS, so an undecided case falls back rather than
/// building a wrong region.
pub fn nested_region(rings: &[&[Pt]]) -> Result<Option<Vec<Geom>>, String> {
    let n = rings.len();
    if n < 2 || rings.iter().any(|r| r.len() < 4) {
        return Ok(None);
    }
    let bbox: Vec<[f64; 4]> = rings.iter().map(|r| {
        let mut b = [f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY];
        for &(x, y) in r.iter() {
            b[0] = b[0].min(x);
            b[1] = b[1].min(y);
            b[2] = b[2].max(x);
            b[3] = b[3].max(y);
        }
        b
    }).collect();
    if bbox.iter().any(|b| !(b[0] < b[2] && b[1] < b[3]) || !b.iter().all(|v| v.is_finite())) {
        return Ok(None);
    }
    if any_touch(rings, &bbox) {
        return Ok(None);
    }
    // depth: how many others contain contour i (its first vertex: the
    // boundaries are disjoint, so one vertex decides for the whole contour)
    let mut parents: Vec<Vec<usize>> = vec![Vec::new(); n];
    for i in 0..n {
        let (px, py) = rings[i][0];
        for j in 0..n {
            if i != j && bbox[j][0] <= px && px <= bbox[j][2] && bbox[j][1] <= py && py <= bbox[j][3]
                && inside(rings[j], px, py) {
                parents[i].push(j);
            }
        }
    }
    let depth: Vec<usize> = parents.iter().map(|v| v.len()).collect();
    let mut holes: Vec<Vec<usize>> = vec![Vec::new(); n];
    for i in 0..n {
        if depth[i] % 2 == 1 {
            // the direct parent: the container one level up
            match parents[i].iter().find(|&&j| depth[j] + 1 == depth[i]) {
                Some(&j) => holes[j].push(i),
                None => return Ok(None),
            }
        }
    }
    let mut out = Vec::new();
    for i in 0..n {
        if depth[i] % 2 == 0 {
            let hs: Vec<Vec<Pt>> = holes[i].iter().map(|&h| rings[h].to_vec()).collect();
            let g = Geom::polygon_with_holes(rings[i], &hs)?;
            if !g.is_valid()? || g.is_empty() {
                return Ok(None);
            }
            out.push(g);
        }
    }
    Ok(Some(out))
}

fn inside(r: &[Pt], x: f64, y: f64) -> bool {
    let mut c = false;
    for w in r.windows(2) {
        let ((x0, y0), (x1, y1)) = (w[0], w[1]);
        if (y0 > y) != (y1 > y) && x < x0 + (y - y0) * (x1 - x0) / (y1 - y0) {
            c = !c;
        }
    }
    c
}

fn orient(a: Pt, b: Pt, c: Pt) -> f64 {
    (b.0 - a.0) * (c.1 - a.1) - (b.1 - a.1) * (c.0 - a.0)
}

fn on_seg(a: Pt, b: Pt, p: Pt) -> bool {
    a.0.min(b.0) <= p.0 && p.0 <= a.0.max(b.0) && a.1.min(b.1) <= p.1 && p.1 <= a.1.max(b.1)
}

/// Whether segments ab and cd share a point (touching counts).
fn seg_touch(a: Pt, b: Pt, c: Pt, d: Pt) -> bool {
    let (d1, d2, d3, d4) = (orient(c, d, a), orient(c, d, b), orient(a, b, c), orient(a, b, d));
    if ((d1 > 0.0 && d2 < 0.0) || (d1 < 0.0 && d2 > 0.0)) && ((d3 > 0.0 && d4 < 0.0) || (d3 < 0.0 && d4 > 0.0)) {
        return true;
    }
    (d1 == 0.0 && on_seg(c, d, a)) || (d2 == 0.0 && on_seg(c, d, b))
        || (d3 == 0.0 && on_seg(a, b, c)) || (d4 == 0.0 && on_seg(a, b, d))
}

/// Whether any two DIFFERENT contours touch, or any contour touches itself
/// away from its neighbouring segments: a uniform grid of segment boxes.
fn any_touch(rings: &[&[Pt]], bbox: &[[f64; 4]]) -> bool {
    let nseg: usize = rings.iter().map(|r| r.len() - 1).sum();
    let mut b = [f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY];
    for q in bbox {
        b[0] = b[0].min(q[0]);
        b[1] = b[1].min(q[1]);
        b[2] = b[2].max(q[2]);
        b[3] = b[3].max(q[3]);
    }
    let side = ((nseg as f64).sqrt().ceil() as usize).clamp(1, 1024);
    let cw = (b[2] - b[0]) / side as f64;
    let ch = (b[3] - b[1]) / side as f64;
    let cell = |x: f64, y: f64| -> (usize, usize) {
        let cx = (((x - b[0]) / cw) as isize).clamp(0, side as isize - 1) as usize;
        let cy = (((y - b[1]) / ch) as isize).clamp(0, side as isize - 1) as usize;
        (cx, cy)
    };
    let mut grid: Vec<Vec<(u32, u32)>> = vec![Vec::new(); side * side];
    for (ri, r) in rings.iter().enumerate() {
        for si in 0..r.len() - 1 {
            let (a, c) = (r[si], r[si + 1]);
            let (x0, y0) = cell(a.0.min(c.0), a.1.min(c.1));
            let (x1, y1) = cell(a.0.max(c.0), a.1.max(c.1));
            if (x1 - x0 + 1) * (y1 - y0 + 1) > 4096 {
                return true; // a segment spanning most of the grid: undecided, fall back
            }
            for gy in y0..=y1 {
                for gx in x0..=x1 {
                    grid[gy * side + gx].push((ri as u32, si as u32));
                }
            }
        }
    }
    for c in &grid {
        for i in 0..c.len() {
            let (ra, sa) = (c[i].0 as usize, c[i].1 as usize);
            let ar = rings[ra];
            let (a0, a1) = (ar[sa], ar[sa + 1]);
            for &(rb, sb) in &c[i + 1..] {
                let (rb, sb) = (rb as usize, sb as usize);
                if ra == rb {
                    // neighbours share their joint by construction; the
                    // ring's own simplicity is GEOS's is_valid's job
                    continue;
                }
                let br = rings[rb];
                if seg_touch(a0, a1, br[sb], br[sb + 1]) {
                    return true;
                }
            }
        }
    }
    false
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::geom::poly::{Buffer, Join};

    fn sq(x0: f64, y0: f64, s: f64) -> Vec<Pt> {
        vec![(x0, y0), (x0 + s, y0), (x0 + s, y0 + s), (x0, y0 + s), (x0, y0)]
    }

    fn erode(g: &GeomRef, d: f64) -> Result<Geom, String> {
        g.buffer(-d, &Buffer { quad_segs: 8, join: Join::Mitre, mitre_limit: 3.0, ..Buffer::METHOD })
    }

    #[test]
    fn nested_region_by_containment() {
        let (a, b, c, d) = (sq(0.0, 0.0, 100.0), sq(10.0, 10.0, 80.0), sq(20.0, 20.0, 60.0), sq(200.0, 0.0, 10.0));
        let rings: Vec<&[Pt]> = vec![&a, &b, &c, &d];
        let polys = nested_region(&rings).unwrap().expect("disjoint contours");
        // a with hole b, c (an island in b), d
        assert_eq!(polys.len(), 3);
        assert_eq!(polys[0].interiors().len(), 1);
        let area: f64 = polys.iter().map(|g| g.area()).sum();
        assert_eq!(area, 100.0 * 100.0 - 80.0 * 80.0 + 60.0 * 60.0 + 100.0);
        // a contour touching another (a shared edge) is the fold's job
        let e = sq(100.0, 0.0, 50.0);
        assert!(nested_region(&[&a, &e]).unwrap().is_none());
        // crossing contours too
        let f = sq(50.0, 50.0, 100.0);
        assert!(nested_region(&[&a, &f]).unwrap().is_none());
    }

    #[test]
    fn erosion_from_anchors_ends_where_the_shape_does() {
        let region = Geom::polygon(&sq(0.0, 0.0, 30.0)).unwrap();
        let a = Anchors::build(&region, 100.0, ANCHOR_EPS_MM, erode).unwrap();
        assert!(a.died, "a 30 mm square dies at 15 mm");
        for k in 1..40 {
            let x = k as f64 * 0.5;
            let g = a.erode_at(x, erode).unwrap();
            let direct = erode(&region.view(), x).unwrap();
            assert_eq!(g.is_empty(), direct.is_empty(), "depth {x}");
            if !g.is_empty() {
                // a square erodes to a square: the same one either way
                assert!((g.area() - direct.area()).abs() < 1e-9, "depth {x}");
            }
        }
    }

    #[test]
    fn memo_hit_is_the_cold_build() {
        let region = Geom::polygon(&sq(3.0, 7.0, 41.0)).unwrap();
        let cold = Anchors::build(&region, 30.0, ANCHOR_EPS_MM, erode).unwrap();
        let first = anchors_for("test", &region, 12.0, ANCHOR_EPS_MM, erode).unwrap(); // shallow
        let deeper = anchors_for("test", &region, 30.0, ANCHOR_EPS_MM, erode).unwrap(); // grown from the memo
        assert!(first.list.len() <= deeper.list.len());
        assert_eq!(cold.list.len(), deeper.list.len());
        for (c, w) in cold.list.iter().zip(&deeper.list) {
            let (mut hc, mut hw) = (crate::cache::Hasher128::new(), crate::cache::Hasher128::new());
            hash_geom(&mut hc, &c.get().view());
            hash_geom(&mut hw, &w.get().view());
            assert!(hc.finish() == hw.finish());
        }
    }
}
