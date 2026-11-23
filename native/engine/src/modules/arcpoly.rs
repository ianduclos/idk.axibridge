//! `_arcpoly` <- axibridge/effects/_arcpoly.py: arc-native polyline offsetting
//! (bulge polylines: fit, raw offset, prune, flatten), the `engine="arc"` of
//! `offset_fill_v2`. Line for line; every float operation in Python's order
//! (`math.hypot` / `math.dist` are CPython's, `%` is Python's, `sin` / `cos`
//! out of line: PORTING.md rules 1, 3, 5).

use std::f64::consts::PI;

use crate::geom::poly::{self, Geom, GeomLike, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

const STRAIGHT: f64 = 1e-9;
const MAX_RADIUS_RATIO: f64 = 1e4;
const MITRE_LIMIT: f64 = 3.0;
const TWO_PI: f64 = 2.0 * PI;

fn max_sweep() -> f64 {
    2.0 * PI / 3.0
}

#[derive(Clone, Copy, Debug)]
pub struct Vertex {
    pub x: f64,
    pub y: f64,
    pub bulge: f64,
}

impl Vertex {
    fn pt(&self) -> Pt {
        (self.x, self.y)
    }
}

#[derive(Clone, Debug)]
pub struct Contour {
    pub vertices: Vec<Vertex>,
    pub closed: bool,
}

impl Contour {
    fn segments(&self) -> impl Iterator<Item = (Vertex, Vertex)> + '_ {
        let n = self.vertices.len();
        let last = if self.closed { n } else { n.saturating_sub(1) };
        (0..last).map(move |i| (self.vertices[i], self.vertices[(i + 1) % n]))
    }
}

struct Arc {
    cx: f64,
    cy: f64,
    r: f64,
    a0: f64,
    a1: f64,
    ccw: bool,
}

fn arc_of(v0: &Vertex, v1: &Vertex) -> Option<Arc> {
    if v0.bulge.abs() < STRAIGHT {
        return None;
    }
    let theta = 4.0 * v0.bulge.atan();
    let (dx, dy) = (v1.x - v0.x, v1.y - v0.y);
    let chord = pyfloat::hypot(dx, dy);
    if chord < STRAIGHT {
        return None;
    }
    let radius = chord / (2.0 * pyfloat::sin(theta.abs() / 2.0));
    let mid = ((v0.x + v1.x) / 2.0, (v0.y + v1.y) / 2.0);
    let h = pyfloat::max(radius * radius - pyfloat::pow(chord / 2.0, 2.0), 0.0).sqrt();
    let (ux, uy) = (-dy / chord, dx / chord);
    let mut sign = if theta > 0.0 { 1.0 } else { -1.0 };
    if theta.abs() > PI {
        sign = -sign;
    }
    let (cx, cy) = (mid.0 + sign * h * ux, mid.1 + sign * h * uy);
    let a0 = (v0.y - cy).atan2(v0.x - cx);
    let a1 = (v1.y - cy).atan2(v1.x - cx);
    Some(Arc { cx, cy, r: radius, a0, a1, ccw: theta > 0.0 })
}

fn sweep(a0: f64, a1: f64, ccw: bool) -> f64 {
    if ccw { pyfloat::fmod(a1 - a0, TWO_PI) } else { -pyfloat::fmod(a0 - a1, TWO_PI) }
}

fn flatten_segment(v0: &Vertex, v1: &Vertex, tol: f64, out: &mut Vec<Pt>) -> Result<(), String> {
    let Some(a) = arc_of(v0, v1) else {
        out.push(v0.pt());
        return Ok(());
    };
    let total = sweep(a.a0, a.a1, a.ccw).abs();
    if a.r <= tol {
        out.push(v0.pt());
        return Ok(());
    }
    let step = 2.0 * pyfloat::max(-1.0, pyfloat::min(1.0, 1.0 - tol / a.r)).acos();
    if step == 0.0 {
        return Err("ZeroDivisionError: float division by zero".into());
    }
    let n = 1i64.max((total / step).ceil() as i64);
    for i in 0..n {
        let ang = a.a0 + sweep(a.a0, a.a1, a.ccw) * (i as f64 / n as f64);
        out.push((a.cx + a.r * pyfloat::cos(ang), a.cy + a.r * pyfloat::sin(ang)));
    }
    Ok(())
}

pub fn flatten(c: &Contour, tol: f64) -> Result<Vec<Pt>, String> {
    let mut pts = Vec::new();
    for (v0, v1) in c.segments() {
        flatten_segment(&v0, &v1, tol, &mut pts)?;
    }
    if c.closed {
        if !pts.is_empty() {
            pts.push(pts[0]);
        }
    } else {
        let last = c.vertices.last().ok_or("IndexError: list index out of range")?;
        pts.push(last.pt());
    }
    Ok(pts)
}

fn circle_through(p0: Pt, p1: Pt, p2: Pt) -> Option<(Pt, f64)> {
    let (ax, ay) = p0;
    let (bx, by) = p1;
    let (cx, cy) = p2;
    let d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by));
    if d.abs() < 1e-12 {
        return None;
    }
    let (a2, b2, c2) = (ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy);
    let ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d;
    let uy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d;
    Some(((ux, uy), pyfloat::hypot(ax - ux, ay - uy)))
}

fn bulge_for(p0: Pt, p1: Pt, centre: Pt, through: Pt) -> f64 {
    let a0 = (p0.1 - centre.1).atan2(p0.0 - centre.0);
    let a1 = (p1.1 - centre.1).atan2(p1.0 - centre.0);
    let am = (through.1 - centre.1).atan2(through.0 - centre.0);
    let ccw = pyfloat::fmod(am - a0, TWO_PI) < pyfloat::fmod(a1 - a0, TWO_PI);
    (sweep(a0, a1, ccw) / 4.0).tan()
}

/// `fit_contour(points, tol, closed)`
pub fn fit_contour(points: &[Pt], tol: f64, closed: bool) -> Contour {
    let mut pts = points.to_vec();
    if closed && pts.len() > 1 && pyfloat::dist(pts[0], pts[pts.len() - 1]) < STRAIGHT {
        pts.pop();
    }
    let n = pts.len();
    if n < 3 {
        return Contour { vertices: pts.iter().map(|&(x, y)| Vertex { x, y, bulge: 0.0 }).collect(), closed };
    }
    let mut out = Vec::new();
    let mut i = 0usize;
    let limit = if closed { n } else { n - 1 };
    let jmax = if closed { n } else { n - 1 };
    while i < limit {
        let (mut best_j, mut best_bulge) = (i + 1, 0.0);
        let mut j = i + 2;
        while j <= jmax {
            let (p0, p1) = (pts[i % n], pts[j % n]);
            let mid = pts[((i + j) / 2) % n];
            let Some((centre, radius)) = circle_through(p0, mid, p1) else { break };
            if radius > MAX_RADIUS_RATIO * pyfloat::max(pyfloat::dist(p0, p1), STRAIGHT) {
                break;
            }
            // `any(...)` over the probes, in their order: a pure predicate
            let off = |p: Pt| (pyfloat::hypot(p.0 - centre.0, p.1 - centre.1) - radius).abs() > tol;
            let mut bad = false;
            for k in i..j {
                let (a, b) = (pts[k % n], pts[(k + 1) % n]);
                if (k > i && off(a)) || off(((a.0 + b.0) / 2.0, (a.1 + b.1) / 2.0)) {
                    bad = true;
                    break;
                }
            }
            if bad {
                break;
            }
            let bulge = bulge_for(p0, p1, centre, mid);
            if (4.0 * bulge.atan()).abs() > max_sweep() {
                break;
            }
            best_j = j;
            best_bulge = bulge;
            j += 1;
        }
        out.push(Vertex { x: pts[i % n].0, y: pts[i % n].1, bulge: best_bulge });
        i = best_j;
    }
    if !closed {
        out.push(Vertex { x: pts[n - 1].0, y: pts[n - 1].1, bulge: 0.0 });
    }
    Contour { vertices: out, closed }
}

fn offset_segment(v0: &Vertex, v1: &Vertex, d: f64) -> Option<(Vertex, Vertex)> {
    let Some(a) = arc_of(v0, v1) else {
        let (dx, dy) = (v1.x - v0.x, v1.y - v0.y);
        let ln = pyfloat::hypot(dx, dy);
        if ln < STRAIGHT {
            return None;
        }
        let (nx, ny) = (-dy / ln * d, dx / ln * d);
        return Some((Vertex { x: v0.x + nx, y: v0.y + ny, bulge: 0.0 },
                     Vertex { x: v1.x + nx, y: v1.y + ny, bulge: 0.0 }));
    };
    let r2 = if a.ccw { a.r - d } else { a.r + d };
    if r2 <= STRAIGHT {
        return None;
    }
    Some((Vertex { x: a.cx + r2 * pyfloat::cos(a.a0), y: a.cy + r2 * pyfloat::sin(a.a0), bulge: v0.bulge },
          Vertex { x: a.cx + r2 * pyfloat::cos(a.a1), y: a.cy + r2 * pyfloat::sin(a.a1), bulge: 0.0 }))
}

fn mitre(a: &Vertex, b: &Vertex, c: &Vertex, e: &Vertex, corner: Pt, r: f64) -> Option<Pt> {
    if a.bulge.abs() > STRAIGHT || c.bulge.abs() > STRAIGHT {
        return None;
    }
    let d1 = (b.x - a.x, b.y - a.y);
    let d2 = (e.x - c.x, e.y - c.y);
    let den = d1.0 * d2.1 - d1.1 * d2.0;
    if den.abs() < 1e-12 {
        return None;
    }
    let t = ((c.x - a.x) * d2.1 - (c.y - a.y) * d2.0) / den;
    let hit = (a.x + d1.0 * t, a.y + d1.1 * t);
    if r > 0.0 && pyfloat::dist(hit, corner) > MITRE_LIMIT * r {
        return None;
    }
    Some(hit)
}

fn bridge_bulge(corner: Pt, p0: Pt, p1: Pt) -> f64 {
    let a0 = (p0.1 - corner.1).atan2(p0.0 - corner.0);
    let a1 = (p1.1 - corner.1).atan2(p1.0 - corner.0);
    let sw = pyfloat::fmod(a1 - a0 + PI, TWO_PI) - PI;
    (sw / 4.0).tan()
}

fn raw_offset(c: &Contour, d: f64) -> Contour {
    let pieces: Vec<((Vertex, Vertex), Vertex)> =
        c.segments().filter_map(|(v0, v1)| offset_segment(&v0, &v1, d).map(|o| (o, v1))).collect();
    if pieces.is_empty() {
        return Contour { vertices: Vec::new(), closed: c.closed };
    }
    let n = pieces.len();
    let mut starts: Vec<Vertex> = pieces.iter().map(|(o, _)| o.0).collect();
    let mut ends: Vec<Vertex> = pieces.iter().map(|(o, _)| o.1).collect();
    let mut bridges: Vec<Option<f64>> = vec![None; n];
    let kmax = if c.closed { n } else { n - 1 };
    for k in 0..kmax {
        let j = (k + 1) % n;
        if pyfloat::dist(ends[k].pt(), starts[j].pt()) <= STRAIGHT {
            continue;
        }
        let hit = mitre(&starts[k], &ends[k], &starts[j], &ends[j], pieces[k].1.pt(), d.abs());
        if let Some(hp) = hit {
            ends[k] = Vertex { x: hp.0, y: hp.1, bulge: 0.0 };
            starts[j] = Vertex { x: hp.0, y: hp.1, bulge: starts[j].bulge };
        } else {
            bridges[k] = Some(bridge_bulge(pieces[k].1.pt(), ends[k].pt(), starts[j].pt()));
        }
    }
    let mut out = Vec::new();
    for k in 0..n {
        out.push(starts[k]);
        let last = !c.closed && k == n - 1;
        if last || pyfloat::dist(ends[k].pt(), starts[(k + 1) % n].pt()) > STRAIGHT {
            // `bridges[k] or 0.0`: None and both zeros give 0.0
            let b = match bridges[k] {
                Some(b) if b != 0.0 => b,
                _ => 0.0,
            };
            out.push(Vertex { x: ends[k].x, y: ends[k].y, bulge: b });
        }
    }
    Contour { vertices: out, closed: c.closed }
}

fn signed_area(pts: &[Pt]) -> f64 {
    pyfloat::sum((0..pts.len().saturating_sub(1)).map(|i| pts[i].0 * pts[i + 1].1 - pts[i + 1].0 * pts[i].1)) / 2.0
}

/// `offset_contour(contour, d, tol, dist_eps, join_eps)` (`join_eps` is unused
/// in the Python too).
pub fn offset_contour(c: &Contour, d: f64, tol: f64, dist_eps: f64) -> Result<Vec<Contour>, String> {
    let raw = raw_offset(c, d);
    if raw.vertices.len() < 2 {
        return Ok(Vec::new());
    }
    let pts = flatten(&raw, tol)?;
    if pts.len() < 4 {
        return Ok(Vec::new());
    }
    let line = Geom::line_string(&pts)?;
    let source = Geom::line_string(&flatten(c, tol)?)?;
    let keep = d.abs() - tol - dist_eps;
    let noded = poly::unary_union([&line])?;
    let faces = poly::polygonize(&noded.parts())?;
    let faces = faces.parts();
    if faces.is_empty() || (faces.len() == 1 && faces[0].is_empty()) {
        return Ok(Vec::new());
    }
    let want_ccw = signed_area(&pts) > 0.0;
    let mut out = Vec::new();
    for face in faces {
        if face.area() <= tol * tol {
            continue;
        }
        if source.distance(&face.exterior())? < keep {
            continue;
        }
        let o = face.orient_polygons(!want_ccw)?;
        let cs = o.exterior().coords();
        if cs.len() >= 4 {
            out.push(fit_contour(&cs, tol, true));
        }
    }
    Ok(out)
}
