//! Faces of the drawing for the Fill tool: the smallest bounded face around a click, found from the resolved lines
//! through GEOS (node, optionally bridge dangling ends within Gap, polygonize), and captured as editable pen rings.
//! A port of `axibridge/fill_geometry.py` (`find_face`, `fit_face`) and of the checks `Session.preview_fill_face`
//! makes, with the same limits and the same refusal messages.
//!
//! GEOS is called as shapely calls it (`geom::poly`), so the face itself is Python's; the fit goes through
//! [`crate::curvefit`], which is close to Python's but not bit for bit (see there).

use std::collections::{BinaryHeap, HashMap};

use serde_json::{Value, json};

use crate::curvefit::{self, detail_tolerance, fit_bezier};
use crate::geom::poly::{self, Geom, GeomLike, GeomOps};
use crate::geom::{Path, Pt};
use crate::modules::pen::{PenAnchor, PenSubpath, flatten_subpath};

pub const MAX_SEGMENTS: usize = 20000;
pub const MAX_NODED_SEGMENTS: usize = 50000;
pub const MAX_CANDIDATE_PAIRS: usize = 250000;
pub const MAX_FIT_EDGE_MM: f64 = 0.5;
pub const MAX_GAP_COMPARISONS: usize = 2000000;
pub const MAX_RING_VERTICES: usize = 20000;
pub const MAX_ANCHORS: usize = 2000;

/// A face: its outer ring and its holes, each closed (first == last), in GEOS's order.
#[derive(Clone, Debug, PartialEq)]
pub struct Face {
    pub exterior: Vec<Pt>,
    pub holes: Vec<Vec<Pt>>,
}

impl Face {
    pub fn rings(&self) -> Vec<Vec<Pt>> {
        std::iter::once(self.exterior.clone()).chain(self.holes.iter().cloned()).collect()
    }

    pub fn polygon(&self) -> Result<Geom, String> {
        Geom::polygon_with_holes(&self.exterior, &self.holes)
    }

    pub fn area(&self) -> f64 {
        self.polygon().map(|p| p.area()).unwrap_or(0.0)
    }
}

fn bounded(value: f64, lower: f64, upper: f64, name: &str) -> Result<(), String> {
    if !value.is_finite() || !(lower <= value && value <= upper) {
        return Err(format!("{name} must be finite and between {lower} and {upper}"));
    }
    Ok(())
}

/// `_preflight_union`: refuse before native noding when bounding boxes overlap too often.
fn preflight_union(boxes: &[(f64, f64, f64, f64)]) -> Result<(), String> {
    // Unordered pairs whose boxes intersect (inclusive, as STRtree.query), counted by a sweep on x.
    let mut order: Vec<usize> = (0..boxes.len()).collect();
    order.sort_by(|&a, &b| boxes[a].0.partial_cmp(&boxes[b].0).unwrap_or(std::cmp::Ordering::Equal));
    let mut candidates = 0usize;
    for (k, &i) in order.iter().enumerate() {
        let a = boxes[i];
        for &j in &order[k + 1..] {
            let b = boxes[j];
            if b.0 > a.2 {
                break;
            }
            if b.1 <= a.3 && a.1 <= b.3 {
                candidates += 1;
                if candidates > MAX_CANDIDATE_PAIRS {
                    return Err("Fill geometry candidate pair limit exceeded; simplify the drawing".into());
                }
            }
        }
    }
    Ok(())
}

fn bbox(a: Pt, b: Pt) -> (f64, f64, f64, f64) {
    (a.0.min(b.0), a.1.min(b.1), a.0.max(b.0), a.1.max(b.1))
}

/// `_edges`: every two-point piece of the noded lines.
fn edges(noded: &Geom) -> Result<Vec<(Pt, Pt)>, String> {
    let mut out = Vec::new();
    for part in noded.parts() {
        let c = part.coords();
        for w in c.windows(2) {
            out.push((w[0], w[1]));
            if out.len() > MAX_NODED_SEGMENTS {
                return Err("Fill geometry noded segment limit exceeded; simplify the drawing".into());
            }
        }
    }
    Ok(out)
}

/// A point as a map key: Python's tuple equality (0.0 == -0.0).
fn key(p: Pt) -> (u64, u64) {
    ((p.0 + 0.0).to_bits(), (p.1 + 0.0).to_bits())
}

#[derive(PartialEq)]
struct Visit(f64, (u64, u64));
impl Eq for Visit {}
impl PartialOrd for Visit {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(other))
    }
}
impl Ord for Visit {
    fn cmp(&self, other: &Self) -> std::cmp::Ordering {
        // a min-heap on distance
        other.0.partial_cmp(&self.0).unwrap_or(std::cmp::Ordering::Equal).then_with(|| other.1.cmp(&self.1))
    }
}

fn seg_len(e: &(Pt, Pt)) -> f64 {
    (e.1.0 - e.0.0).hypot(e.1.1 - e.0.1)
}

/// The connectors Gap adds: from each dangling end to the nearest line within Gap that is not its own branch.
fn connectors(noded: &Geom, edges: &[(Pt, Pt)], gap: f64) -> Result<Vec<(Pt, Pt)>, String> {
    let mut degrees: HashMap<(u64, u64), (Pt, usize)> = HashMap::new();
    for e in edges {
        for p in [e.0, e.1] {
            degrees.entry(key(p)).or_insert((p, 0)).1 += 1;
        }
    }
    let mut dangling: Vec<Pt> = degrees.values().filter(|(_, d)| *d == 1).map(|(p, _)| *p).collect();
    dangling.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    if dangling.len().saturating_mul(edges.len()) > MAX_GAP_COMPARISONS {
        return Err("Fill geometry gap search limit exceeded; simplify the drawing or set Gap to zero".into());
    }
    let mut adjacency: HashMap<(u64, u64), Vec<((u64, u64), f64)>> = HashMap::new();
    for e in edges {
        let l = seg_len(e);
        adjacency.entry(key(e.0)).or_default().push((key(e.1), l));
        adjacency.entry(key(e.1)).or_default().push((key(e.0), l));
    }
    let mut out = Vec::new();
    for &source in &dangling {
        let sk = key(source);
        let mut reached: HashMap<(u64, u64), f64> = HashMap::from([(sk, 0.0)]);
        let mut queue = BinaryHeap::from([Visit(0.0, sk)]);
        while let Some(Visit(travelled, node)) = queue.pop() {
            if reached.get(&node) != Some(&travelled) {
                continue;
            }
            for &(next, length) in adjacency.get(&node).map(Vec::as_slice).unwrap_or(&[]) {
                let d = travelled + length;
                if d <= gap && d < reached.get(&next).copied().unwrap_or(f64::INFINITY) {
                    reached.insert(next, d);
                    queue.push(Visit(d, next));
                }
            }
        }
        let start = Geom::point(source.0, source.1);
        let mut best: Option<(f64, f64, f64)> = None;
        for e in edges {
            if key(e.0) == sk || key(e.1) == sk {
                continue;
            }
            let line = Geom::line_string(&[e.0, e.1])?;
            let projection = line.project(&start)?;
            let length = seg_len(e);
            let local = (reached.get(&key(e.0)).copied().unwrap_or(f64::INFINITY) + projection)
                .min(reached.get(&key(e.1)).copied().unwrap_or(f64::INFINITY) + length - projection);
            if local <= gap {
                continue;
            }
            let t = if length > 0.0 { projection / length } else { 0.0 };
            let target = (e.0.0 + (e.1.0 - e.0.0) * t, e.0.1 + (e.1.1 - e.0.1) * t);
            let distance = (target.0 - source.0).hypot(target.1 - source.1);
            if distance > 0.0 && distance <= gap {
                let connector = Geom::line_string(&[source, target])?;
                if noded.covers(&connector)? {
                    continue;
                }
                let c = (distance, target.0, target.1);
                if best.is_none_or(|b| c.partial_cmp(&b) == Some(std::cmp::Ordering::Less)) {
                    best = Some(c);
                }
            }
        }
        if let Some((_, x, y)) = best {
            out.push((source, (x, y)));
        }
    }
    Ok(out)
}

/// `find_face(paths, point, gap_mm)`: the smallest polygonized face strictly containing `point`, or `None` (also for
/// a click on a line).
pub fn find_face(paths: &[Path], point: Pt, gap_mm: f64) -> Result<Option<Face>, String> {
    bounded(gap_mm, 0.0, 5.0, "Gap")?;
    bounded(point.0, -1e6, 1e6, "Click coordinate")?;
    bounded(point.1, -1e6, 1e6, "Click coordinate")?;
    let mut segments: Vec<(Pt, Pt)> = Vec::new();
    let mut input = 0usize;
    for path in paths {
        for w in path.points.windows(2) {
            input += 1;
            if input > MAX_SEGMENTS {
                return Err("Fill geometry input segment limit exceeded; simplify the drawing".into());
            }
            for c in [w[0].0, w[0].1, w[1].0, w[1].1] {
                bounded(c, -1e6, 1e6, "Path coordinate")?;
            }
            if w[0] != w[1] {
                segments.push((w[0], w[1]));
            }
        }
    }
    if segments.is_empty() {
        return Ok(None);
    }
    preflight_union(&segments.iter().map(|&(a, b)| bbox(a, b)).collect::<Vec<_>>())?;
    let lines: Vec<Geom> = segments.iter().map(|&(a, b)| Geom::line_string(&[a, b])).collect::<Result<_, _>>()?;
    let mut noded = poly::unary_union(lines.iter())?;
    let es = edges(&noded)?;
    if gap_mm > 0.0 {
        let extra = connectors(&noded, &es, gap_mm)?;
        if !extra.is_empty() {
            let mut boxes: Vec<_> = es.iter().map(|&(a, b)| bbox(a, b)).collect();
            boxes.extend(extra.iter().map(|&(a, b)| bbox(a, b)));
            preflight_union(&boxes)?;
            let mut parts: Vec<Geom> = vec![noded];
            for &(a, b) in &extra {
                parts.push(Geom::line_string(&[a, b])?);
            }
            noded = poly::unary_union(parts.iter())?;
            edges(&noded)?;
        }
    }
    let faces = poly::polygonize(&noded.parts())?;
    let click = Geom::point(point.0, point.1);
    if noded.distance(&click)? == 0.0 {
        return Ok(None);
    }
    let mut best: Option<(f64, Face)> = None;
    for f in faces.parts() {
        if f.contains_plain(&click)? {
            let area = f.area();
            if best.as_ref().is_none_or(|(a, _)| area < *a) {
                let face = Face { exterior: f.exterior().coords(), holes: f.interiors().iter().map(|r| r.coords()).collect() };
                best = Some((area, face));
            }
        }
    }
    Ok(best.map(|(_, f)| f))
}

fn subpath_of(anchors: &[curvefit::Anchor]) -> PenSubpath {
    PenSubpath {
        anchors: anchors.iter().map(|a| PenAnchor { x: a.x, y: a.y, in_handle: a.in_handle, out_handle: a.out_handle }).collect(),
        closed: true,
        filled: None,
    }
}

/// `fit_face(face, detail)`: the face's rings as closed pen subpaths (`{anchors, closed, kind}`), refused when the fit
/// changes the face's topology or strays further than the tolerance.
pub fn fit_face(face: &Face, detail: f64) -> Result<Vec<Value>, String> {
    bounded(detail, 0.0, 1.0, "Detail")?;
    let cannot = || "Cannot fit this face; raise Detail or choose another face".to_string();
    let polygon = face.polygon().map_err(|_| cannot())?;
    if polygon.is_empty() || !polygon.is_valid()? {
        return Err(cannot());
    }
    let rings = face.rings();
    if rings.iter().map(Vec::len).sum::<usize>() > MAX_RING_VERTICES {
        return Err("Fill ring vertex limit exceeded; simplify the drawing".into());
    }
    let mut result = Vec::new();
    let mut flattened: Vec<Vec<Pt>> = Vec::new();
    let mut count = 0usize;
    let mut sampled_count = 0usize;
    for ring in &rings {
        for p in ring {
            bounded(p.0, -1e6, 1e6, "Ring coordinate")?;
            bounded(p.1, -1e6, 1e6, "Ring coordinate")?;
        }
        let mut sampled: Vec<Pt> = Vec::new();
        sampled_count += 1;
        for w in ring.windows(2) {
            let (a, b) = (w[0], w[1]);
            let steps = ((a.0 - b.0).hypot(a.1 - b.1) / MAX_FIT_EDGE_MM).ceil().max(1.0) as usize;
            sampled_count += steps;
            if sampled_count > MAX_RING_VERTICES {
                return Err("Fill resampled ring vertex limit exceeded; simplify the drawing".into());
            }
            let n = steps as f64;
            for i in 0..steps {
                let k = i as f64;
                sampled.push((a.0 + (b.0 - a.0) * k / n, a.1 + (b.1 - a.1) * k / n));
            }
        }
        sampled.push(ring[ring.len() - 1]);
        let anchors = fit_bezier(&sampled, true, detail)?;
        count += anchors.len();
        if count > MAX_ANCHORS {
            return Err("Fill anchor limit exceeded; simplify the drawing or lower Detail".into());
        }
        flattened.push(flatten_subpath(&subpath_of(&anchors), 0.05));
        result.push(json!({"anchors": curvefit::anchors_json(&anchors), "closed": true, "kind": "bezier"}));
    }
    let tolerance = detail_tolerance(detail) + 0.05;
    let refused = || "Curve fit changed the selected face or its holes; raise Detail and try again".to_string();
    let Ok(fitted) = Geom::polygon_with_holes(&flattened[0], &flattened[1..]) else { return Err(refused()) };
    let rep = polygon.representative_point()?;
    let valid = fitted.is_valid()?
        && !fitted.is_empty()
        && fitted.interiors().len() == polygon.interiors().len()
        && poly::hausdorff_distance(&fitted.exterior(), &polygon.exterior())? <= tolerance
        && fitted.contains_plain(&rep)?;
    if !valid {
        return Err(refused());
    }
    for (hole, new) in polygon.interiors().iter().zip(fitted.interiors().iter()) {
        let original = Geom::polygon(&hole.coords())?;
        let made = Geom::polygon(&new.coords())?;
        if poly::hausdorff_distance(hole, new)? > tolerance
            || !made.contains_plain(&original.representative_point()?)?
            || !original.contains_plain(&made.representative_point()?)?
        {
            return Err(refused());
        }
    }
    Ok(result)
}

/// What a click captures (`Session.preview_fill_face` after the resolve): the face and its fitted subpaths, refused as
/// Python refuses (no face, a fit that excludes the click, a face beyond the pen's coordinate limits).
/// `bed` is the project's bed (the pen source's coordinate limits follow it).
pub fn capture_face(paths: &[Path], point: Pt, gap_mm: f64, detail: f64, bed: (f64, f64)) -> Result<(Face, Vec<Value>), String> {
    let face = find_face(paths, point, gap_mm)?.ok_or("Click strictly inside a bounded face; no face found here")?;
    let subpaths = fit_face(&face, detail)?;
    check_capture(&subpaths, point, bed)?;
    Ok((face, subpaths))
}

/// The checks a fit must pass before it is stored: it holds the click, and the pen draws exactly what was fitted.
pub fn check_capture(subpaths: &[Value], point: Pt, bed: (f64, f64)) -> Result<(), String> {
    let flat = flat_rings(subpaths)?;
    let fitted = Geom::polygon_with_holes(&flat[0], &flat[1..])?;
    if !fitted.contains_plain(&Geom::point(point.0, point.1))? {
        return Err("Curve fit excluded the clicked point; raise Detail and try again".into());
    }
    let params = json!({"subpaths": subpaths, "flatten_tol": 0.05});
    let doc = crate::registry::run_source_on("pen", &params, Some(bed))?;
    let made: Vec<Vec<Pt>> = doc.layers.iter().flat_map(|l| l.paths.iter().map(|p| p.points.clone())).collect();
    if made != flat {
        return Err("Selected face exceeds pen coordinate limits; move the source closer to the paper".into());
    }
    Ok(())
}

/// The rings a fit's subpaths flatten to (the pen's own flattening at 0.05 mm).
pub fn flat_rings(subpaths: &[Value]) -> Result<Vec<Vec<Pt>>, String> {
    if subpaths.is_empty() {
        return Err("a face needs at least one ring".into());
    }
    subpaths
        .iter()
        .map(|s| {
            let anchors = s.get("anchors").and_then(Value::as_array).ok_or("a subpath needs anchors")?;
            let anchors: Vec<PenAnchor> = anchors.iter().map(crate::modules::pen::read_anchor).collect::<Result<_, _>>()?;
            Ok(flatten_subpath(&PenSubpath { anchors, closed: true, filled: None }, 0.05))
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn square(x0: f64, y0: f64, s: f64) -> Path {
        Path::new(vec![(x0, y0), (x0 + s, y0), (x0 + s, y0 + s), (x0, y0 + s), (x0, y0)], true)
    }

    #[test]
    fn a_square_with_a_hole_is_found_and_captured() {
        let paths = vec![square(10.0, 10.0, 40.0), square(25.0, 25.0, 10.0)];
        let face = find_face(&paths, (15.0, 15.0), 0.0).unwrap().expect("a face");
        assert_eq!(face.holes.len(), 1);
        assert!((face.area() - 1500.0).abs() < 1e-9);
        let inner = find_face(&paths, (30.0, 30.0), 0.0).unwrap().unwrap();
        assert!((inner.area() - 100.0).abs() < 1e-9);
        assert!(find_face(&paths, (10.0, 20.0), 0.0).unwrap().is_none());
        assert!(find_face(&paths, (5.0, 5.0), 0.0).unwrap().is_none());
        let (_, subs) = capture_face(&paths, (15.0, 15.0), 0.0, 1.0, (300.0, 218.0)).unwrap();
        assert_eq!(subs.len(), 2);
        assert_eq!(subs[0]["anchors"].as_array().unwrap().len(), 4);
    }

    #[test]
    fn gap_bridges_a_small_opening_and_zero_does_not() {
        let p = Path::new(vec![(11.0, 10.0), (50.0, 10.0), (50.0, 50.0), (10.0, 50.0), (10.0, 10.0)], false);
        assert!(find_face(std::slice::from_ref(&p), (30.0, 30.0), 0.0).unwrap().is_none());
        let face = find_face(&[p], (30.0, 30.0), 1.5).unwrap().expect("bridged");
        assert!((face.area() - 1600.0).abs() < 1.0);
    }

    #[test]
    fn crossing_lines_make_faces() {
        let a = Path::new(vec![(0.0, 0.0), (40.0, 40.0)], false);
        let b = Path::new(vec![(0.0, 40.0), (40.0, 0.0)], false);
        let face = find_face(&[a, b, square(0.0, 0.0, 40.0)], (20.0, 5.0), 0.0).unwrap().unwrap();
        assert!((face.area() - 400.0).abs() < 1e-9);
    }
}
