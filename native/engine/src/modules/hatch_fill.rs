//! `hatch_fill` <- axibridge/effects/hatch_fill.py
//!
//! Every closed filled path joins an even-odd region (`symmetric_difference`
//! in input order; invalid rings first through `buffer(0)`), inset by
//! `buffer(-inset)` (the METHOD: quad_segs=16); each polygon of it is rotated
//! about its centroid so the hatch is horizontal (`affinity.rotate`, ported
//! in `poly::rotate_deg`), cut by scanlines from `miny + spacing/2` while
//! `y < maxy`, serpentine-ordered (`list.sort(key=bounds[0], reverse=flip)`:
//! stable either way), rotated back. `connect_strokes` merges consecutive
//! lines through connectors that stay inside `buffer(1e-6)` (prepared
//! `covers`), straight when short, else along a shared boundary ring
//! (`_Ring`: arc lengths by `math.dist`, `ring.project`, `bisect`), greedy
//! over an 8-line window sorted by `(dist, index, reversed)`.

use crate::context::EffectContext;
use crate::geom::poly::{Geom, GeomLike, GeomOps, Buffer, LINESTRING, POLYGON};
use crate::geom::{is_closed, rpoly, Path, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::EffectModule;

pub struct HatchFillParams {
    pub spacing: f64,
    pub angle_deg: f64,
    pub cross: bool,
    pub inset: f64,
    pub outline: bool,
    pub connect_strokes: bool,
    pub min_stroke: f64,
}

impl FromParams for HatchFillParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(HatchFillParams {
            spacing: r.float("spacing", 2.0, ge_le(0.2, 20.0))?,
            angle_deg: r.float("angle_deg", 45.0, ge_le(0.0, 180.0))?,
            cross: r.bool("cross", false)?,
            inset: r.float("inset", 0.3, ge_le(0.0, 10.0))?,
            outline: r.bool("outline", true)?,
            connect_strokes: r.bool("connect_strokes", false)?,
            min_stroke: r.float("min_stroke", 0.0, ge_le(0.0, 5.0))?,
        })
    }
}

const JOIN_EPS: f64 = 1e-6;
const ON_RING_TOL: f64 = 1e-4;
const DETOUR_EXTRA: f64 = 2.0;
const STRAIGHT_SPAN: f64 = 4.0;
const JOIN_WINDOW: usize = 8;

/// `_hatch(poly, spacing, angle_deg, min_length)`
fn hatch(poly: &impl GeomOps, spacing: f64, angle_deg: f64, min_length: f64) -> Result<Vec<Vec<Pt>>, String> {
    let c = poly.centroid()?.coords();
    let (cx, cy) = c.first().copied().unwrap_or((f64::NAN, f64::NAN));
    let flat = poly.rotate_deg(-angle_deg, cx, cy)?;
    let (minx, miny, maxx, maxy) = flat.bounds();
    let keep = pyfloat::max(min_length, 1e-9);
    let mut segments: Vec<Vec<Pt>> = Vec::new();
    let mut y = miny + spacing / 2.0;
    let mut flip = false;
    while y < maxy {
        let scan = Geom::line_string(&[(minx - 1.0, y), (maxx + 1.0, y)])?;
        let clipped = flat.intersection(&scan)?;
        let mut row: Vec<(f64, Vec<Pt>)> = Vec::new();
        for g in clipped.parts() {
            if g.type_id() == LINESTRING && g.length() > keep {
                row.push((g.bounds().0, g.coords()));
            }
        }
        // stable sort; reverse=True keeps equal keys in their original order
        if flip {
            row.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal));
        } else {
            row.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
        }
        for (_, mut coords) in row {
            if flip {
                coords.reverse();
            }
            segments.push(coords);
        }
        flip = !flip;
        y += spacing;
    }
    let mut out = Vec::with_capacity(segments.len());
    for seg in segments {
        let back = Geom::line_string(&seg)?.rotate_deg(angle_deg, cx, cy)?;
        out.push(back.coords());
    }
    Ok(out)
}

/// [`hatch`] through the pure-Rust scanline (Fast, `rpoly::rust_route`), on a
/// polygon given as its closed rings (shell first): the same rotation about
/// the centroid, bounds and rows; each row's inside intervals come from one
/// edge-bucketed sweep instead of a GEOS `intersection` per row. A row
/// through a vertex (where GEOS's boundary rule decides) asks GEOS, as Exact.
fn hatch_fast(rings: &[Vec<Pt>], (cx, cy): Pt, spacing: f64, angle_deg: f64, min_length: f64)
              -> Result<Vec<Vec<Pt>>, String> {
    let fwd = rpoly::rotation(-angle_deg, cx, cy);
    let rings: Vec<Vec<Pt>> = rings.iter().map(|r| r.iter().map(|&q| rpoly::apply(&fwd, q)).collect()).collect();
    let (mut minx, mut miny, mut maxx, mut maxy) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    for &(x, y) in &rings[0] {
        minx = minx.min(x);
        miny = miny.min(y);
        maxx = maxx.max(x);
        maxy = maxy.max(y);
    }
    let keep = pyfloat::max(min_length, 1e-9);
    let ys = rpoly::row_ys(miny, maxy, spacing);
    let rows = rpoly::scan_rows(&rings, &ys);
    let mut flat: Option<Geom> = None;
    let back = rpoly::rotation(angle_deg, cx, cy);
    let mut out = Vec::new();
    for (k, (row, &y)) in rows.into_iter().zip(&ys).enumerate() {
        let flip = k % 2 == 1;
        let mut segs: Vec<Vec<Pt>> = match row {
            Some(iv) => iv.into_iter().filter(|(a, b)| b - a > keep).map(|(a, b)| vec![(a, y), (b, y)]).collect(),
            None => {
                if flat.is_none() {
                    flat = Some(Geom::polygon_with_holes(&rings[0], &rings[1..])?);
                }
                let scan = Geom::line_string(&[(minx - 1.0, y), (maxx + 1.0, y)])?;
                let clipped = flat.as_ref().unwrap().intersection(&scan)?;
                let mut row: Vec<(f64, Vec<Pt>)> = Vec::new();
                for g in clipped.parts() {
                    if g.type_id() == LINESTRING && g.length() > keep {
                        row.push((g.bounds().0, g.coords()));
                    }
                }
                row.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
                row.into_iter().map(|(_, c)| c).collect()
            }
        };
        if flip {
            segs.reverse();
        }
        for mut seg in segs {
            if flip {
                seg.reverse();
            }
            out.push(seg.into_iter().map(|q| rpoly::apply(&back, q)).collect());
        }
    }
    Ok(out)
}

/// The module in Fast mode: when the shapes cross each other a lot
/// (`rpoly::crossing_heavy`), the even-odd region in one i_overlay overlay
/// (`rpoly::even_odd_region`) instead of the symmetric_difference fold; then
/// as the GEOS route (the inset is GEOS's `buffer(-inset)`, the centroid
/// GEOS's), each polygon hatched by the scanline, polygons in parallel.
fn apply_fast(paths: &[Path], p: &HatchFillParams) -> Result<Vec<Path>, String> {
    let mut out: Vec<Path> = Vec::new();
    for path in paths {
        if !(path.filled && is_closed(&path.points)) || p.outline {
            out.push(path.clone());
        }
    }
    let region = if rpoly::crossing_heavy(paths) {
        let Some(region) = rpoly::even_odd_region(paths)? else { return Ok(out) };
        region
    } else {
        // few crossings: the GEOS fold is cheap, and its region (vertex for
        // vertex) keeps connect_strokes' greedy joins Python's
        let mut shapes: Vec<Geom> = Vec::new();
        for path in paths {
            if path.filled && is_closed(&path.points) {
                let mut poly = Geom::polygon(&path.points)?;
                if !poly.is_valid()? {
                    poly = poly.buffer(0.0, &Buffer::METHOD)?;
                }
                if !poly.is_empty() {
                    shapes.push(poly);
                }
            }
        }
        let mut it = shapes.into_iter();
        let Some(mut region) = it.next() else { return Ok(out) };
        for poly in it {
            region = region.symmetric_difference(&poly)?;
        }
        return hatch_region(region, p, out);
    };
    // oriented as GEOS's overlay gives them (shell clockwise, holes counter-
    // clockwise, y up): connect_strokes walks the boundary rings
    let rings: Vec<Vec<Vec<Pt>>> = region.iter().map(|s| s.iter().enumerate().map(|(i, c)| {
        let mut c = c.clone();
        if (rpoly::signed_area(&c) > 0.0) == (i == 0) {
            c.reverse();
        }
        rpoly::ring(&c)
    }).collect()).collect();
    let Some(region) = crate::geom::fast::to_geom(&rings)? else { return Ok(out) };
    hatch_region(region, p, out)
}

/// Fast, from the even-odd region on: inset (GEOS), then every polygon
/// hatched by the scanline, polygons in parallel.
fn hatch_region(mut region: Geom, p: &HatchFillParams, mut out: Vec<Path>) -> Result<Vec<Path>, String> {
    use crate::geom::poly::ReadOnly;
    use rayon::prelude::*;
    if p.inset > 0.0 {
        region = region.buffer(-p.inset, &Buffer::METHOD)?;
    }
    let mut angles = vec![p.angle_deg];
    if p.cross {
        angles.push((p.angle_deg + 90.0) % 180.0);
    }
    let polys: Vec<ReadOnly> = if region.is_empty() { Vec::new() } else {
        region.parts().into_iter().filter(|g| g.type_id() == POLYGON && !g.is_empty()).map(|g| g.read_only()).collect()
    };
    let each: Vec<Result<Vec<Vec<Pt>>, String>> = polys.par_iter().map(|ro| {
        let sub = ro.get();
        let mut rings = vec![sub.exterior().coords()];
        rings.extend(sub.interiors().iter().map(|r| r.coords()));
        let c = sub.centroid()?.coords();
        let c = c.first().copied().unwrap_or((f64::NAN, f64::NAN));
        let mut all = Vec::new();
        for &a in &angles {
            let mut lines = hatch_fast(&rings, c, p.spacing, a, p.min_stroke)?;
            if p.connect_strokes {
                lines = join_where_possible(&sub, lines, p.spacing)?;
            }
            all.extend(lines.into_iter().filter(|l| l.len() >= 2));
        }
        Ok(all)
    }).collect();
    for e in each {
        out.extend(e?.into_iter().map(|l| Path::new(l, false)));
    }
    Ok(out)
}

/// `_Ring`
struct Ring {
    ring: Geom,
    verts: Vec<Pt>,
    cum: Vec<f64>,
    total: f64,
    b: (f64, f64, f64, f64),
}

impl Ring {
    fn new(ring: Geom) -> Ring {
        let verts = ring.coords();
        let mut cum = Vec::with_capacity(verts.len());
        let mut run = 0.0;
        for w in verts.windows(2) {
            cum.push(run);
            run += pyfloat::dist(w[0], w[1]);
        }
        let b = ring.bounds();
        let n = verts.len().saturating_sub(1);
        Ring { verts: verts[..n].to_vec(), ring, cum, total: run, b }
    }

    fn holds(&self, x: f64, y: f64, pt: &Geom) -> Result<bool, String> {
        let (minx, miny, maxx, maxy) = self.b;
        if !(minx - ON_RING_TOL <= x && x <= maxx + ON_RING_TOL && miny - ON_RING_TOL <= y && y <= maxy + ON_RING_TOL) {
            return Ok(false);
        }
        Ok(self.ring.distance(pt)? <= ON_RING_TOL)
    }

    fn bisect_left(&self, x: f64) -> usize {
        self.cum.partition_point(|&v| v < x)
    }

    fn bisect_right(&self, x: f64) -> usize {
        self.cum.partition_point(|&v| v <= x)
    }

    fn forward(&self, start: f64, span: f64) -> Vec<Pt> {
        let lo = start + JOIN_EPS;
        let hi = start + span - JOIN_EPS;
        if hi <= self.total {
            let n = self.verts.len();
            let (i, j) = (self.bisect_left(lo).min(n), self.bisect_right(hi).min(n));
            // a Python slice: clamped, empty when j <= i
            return if j > i { self.verts[i..j].to_vec() } else { Vec::new() };
        }
        let i = self.bisect_left(lo).min(self.verts.len());
        let j = self.bisect_right(hi - self.total).min(self.verts.len());
        let mut v = self.verts[i..].to_vec();
        v.extend_from_slice(&self.verts[..j]);
        v
    }

    fn arcs(&self, p0: Pt, p1: Pt, max_span: f64) -> Result<Vec<Vec<Pt>>, String> {
        if self.total <= JOIN_EPS {
            return Ok(Vec::new());
        }
        let d0 = self.ring.project(&Geom::point(p0.0, p0.1))?;
        let d1 = self.ring.project(&Geom::point(p1.0, p1.1))?;
        let span = pyfloat::fmod(d1 - d0, self.total);
        // sorted([(span, d0, False), (total - span, d1, True)]): tuple order
        let mut both = [(span, d0, false), (self.total - span, d1, true)];
        if (both[1].0, both[1].1, both[1].2) < (both[0].0, both[0].1, both[0].2) {
            both.swap(0, 1);
        }
        let mut out = Vec::new();
        for (length, start, rev) in both {
            if length > max_span {
                continue;
            }
            let mut walk = self.forward(start, length);
            if rev {
                walk.reverse();
            }
            out.push(walk);
        }
        Ok(out)
    }
}

/// `_connector`: Some(interior points) or None (the pen lifts).
fn connector(cover: &Geom, rings: &[Ring], p0: Pt, p1: Pt, spacing: f64) -> Result<Option<Vec<Pt>>, String> {
    let straight = Geom::line_string(&[p0, p1])?;
    let slen = straight.length();
    if slen <= JOIN_EPS {
        return Ok(Some(Vec::new()));
    }
    if slen <= STRAIGHT_SPAN * spacing && cover.covers(&straight)? {
        return Ok(Some(Vec::new()));
    }
    let (a, b) = (Geom::point(p0.0, p0.1), Geom::point(p1.0, p1.1));
    let mut shared = None;
    for r in rings {
        if r.holds(p0.0, p0.1, &a)? && r.holds(p1.0, p1.1, &b)? {
            shared = Some(r);
            break;
        }
    }
    let Some(ring) = shared else { return Ok(None) };
    let budget = slen + DETOUR_EXTRA * spacing;
    for arc in ring.arcs(p0, p1, budget)? {
        let mut pts = vec![p0];
        pts.extend_from_slice(&arc);
        pts.push(p1);
        let hug = Geom::line_string(&pts)?;
        if hug.length() > budget {
            continue;
        }
        if cover.covers(&hug)? {
            return Ok(Some(arc));
        }
    }
    Ok(None)
}

/// `_join_where_possible`
fn join_where_possible(sub: &impl GeomOps, lines: Vec<Vec<Pt>>, spacing: f64) -> Result<Vec<Vec<Pt>>, String> {
    if lines.is_empty() {
        return Ok(lines);
    }
    let mut cover = sub.buffer(JOIN_EPS, &Buffer::METHOD)?;
    cover.prepare();
    let mut rings = vec![Ring::new(sub.exterior().to_owned_geom())];
    for r in sub.interiors() {
        rings.push(Ring::new(r.to_owned_geom()));
    }
    let mut remaining = lines;
    let mut out = Vec::new();
    while !remaining.is_empty() {
        let mut stroke = remaining.remove(0);
        while !remaining.is_empty() {
            let tail = stroke[stroke.len() - 1];
            let mut cands: Vec<(f64, usize, bool)> = Vec::new();
            for (i, line) in remaining.iter().take(JOIN_WINDOW).enumerate() {
                for rev in [false, true] {
                    let end = if rev { line[line.len() - 1] } else { line[0] };
                    cands.push((pyfloat::dist(tail, end), i, rev));
                }
            }
            cands.sort_by(|x, y| x.partial_cmp(y).unwrap_or(std::cmp::Ordering::Equal));
            let mut joined = false;
            for &(_, i, rev) in &cands {
                let line = &remaining[i];
                let end = if rev { line[line.len() - 1] } else { line[0] };
                let Some(conn) = connector(&cover, &rings, tail, end, spacing)? else { continue };
                let line = remaining.remove(i);
                stroke.extend(conn);
                if rev {
                    stroke.extend(line.into_iter().rev());
                } else {
                    stroke.extend(line);
                }
                joined = true;
                break;
            }
            if !joined {
                break;
            }
        }
        out.push(stroke);
    }
    Ok(out)
}

pub struct HatchFill;

impl EffectModule for HatchFill {
    type P = HatchFillParams;
    const ID: &'static str = "hatch_fill";

    fn apply(paths: &[Path], p: &HatchFillParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("hatch_fill")
    }

    fn try_apply(paths: &[Path], p: &HatchFillParams, ctx: &EffectContext) -> Result<Vec<Path>, String> {
        if rpoly::rust_route(ctx.exactness, "hatch_fill") {
            return apply_fast(paths, p);
        }
        let mut out: Vec<Path> = Vec::new();
        let mut shapes: Vec<Geom> = Vec::new();
        for path in paths {
            if !(path.filled && is_closed(&path.points)) {
                out.push(path.clone());
                continue;
            }
            if p.outline {
                out.push(path.clone());
            }
            let mut poly = Geom::polygon(&path.points)?;
            if !poly.is_valid()? {
                poly = poly.buffer(0.0, &Buffer::METHOD)?;
            }
            if !poly.is_empty() {
                shapes.push(poly);
            }
        }
        if shapes.is_empty() {
            return Ok(out);
        }
        let mut it = shapes.into_iter();
        let mut region = it.next().unwrap();
        for poly in it {
            region = region.symmetric_difference(&poly)?;
        }
        if p.inset > 0.0 {
            region = region.buffer(-p.inset, &Buffer::METHOD)?;
        }
        let mut angles = vec![p.angle_deg];
        if p.cross {
            // math.fmod is C fmod (Rust's %), not Python's %
            angles.push((p.angle_deg + 90.0) % 180.0);
        }
        // `region.geoms if hasattr(region, "geoms") else [region]`
        let polys = match region.type_id() {
            POLYGON | LINESTRING | crate::geom::poly::POINT | crate::geom::poly::LINEARRING => vec![region.view()],
            _ => (0..region.num_geometries()).map(|i| region.part(i)).collect(),
        };
        for sub in polys {
            if sub.type_id() != POLYGON || sub.is_empty() {
                continue;
            }
            for &a in &angles {
                let mut lines = hatch(&sub, p.spacing, a, p.min_stroke)?;
                if p.connect_strokes {
                    lines = join_where_possible(&sub, lines, p.spacing)?;
                }
                for line in lines {
                    if line.len() >= 2 {
                        out.push(Path::new(line, false));
                    }
                }
            }
        }
        Ok(out)
    }
}
