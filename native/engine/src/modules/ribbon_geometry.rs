//! `_ribbon_geometry.py` (+ `_ribbon_fracture.py`): spine sampling, frames,
//! sharp corners, swept corner envelopes, the silhouette, mask clipping and
//! the self mask. `math.hypot` is CPython's (`pyfloat::hypot`, rule 1),
//! `sum()` Neumaier (rule 2), `sin` / `cos` of one argument out of line
//! (rule 3), `atan2` / `tan` libm. `self_mask` iterates a Python `set` of
//! face indices: its order is CPython's hash-table order ([`PySetOrder`]),
//! because it is the order the blockers reach `unary_union`.

use crate::geom::poly::{self, Geom, GeomLike, GeomOps, LINESTRING, MULTIPOLYGON, POINT, POLYGON};
use crate::geom::Pt;
use crate::pyfloat;

pub const EPS: f64 = 1e-9;

#[derive(Clone, Copy, Debug)]
pub struct Node {
    pub p: Pt,
    pub s: f64,
}

#[derive(Clone, Copy, Debug)]
pub struct Corner {
    pub s: f64,
    pub turn: f64,
}

fn mix(a: f64, b: f64, t: f64) -> f64 {
    a + (b - a) * t
}

pub fn distance(a: Pt, b: Pt) -> f64 {
    pyfloat::hypot(b.0 - a.0, b.1 - a.1)
}

fn bisect_left(xs: &[f64], x: f64) -> usize {
    xs.partition_point(|&v| v < x)
}

fn bisect_right(xs: &[f64], x: f64) -> usize {
    xs.partition_point(|&v| v <= x)
}

/// Python `max(xs)`: the first maximum.
pub fn list_max(xs: &[f64]) -> f64 {
    let mut m = xs[0];
    for &x in &xs[1..] {
        if x > m {
            m = x;
        }
    }
    m
}

fn list_min(xs: &[f64]) -> f64 {
    let mut m = xs[0];
    for &x in &xs[1..] {
        if x < m {
            m = x;
        }
    }
    m
}

/// `sample_polyline(points, spacing)` -> (spine, stations, total)
pub fn sample_polyline(points: &[Pt], spacing: f64) -> Result<(Vec<Pt>, Vec<f64>, f64), String> {
    if points.is_empty() {
        return Ok((vec![], vec![], 0.0));
    }
    if spacing <= 0.0 {
        return Err("ValueError: spacing must be positive".into());
    }
    let mut spine = vec![points[0]];
    let mut stations = vec![0.0];
    let mut total = 0.0;
    for w in points.windows(2) {
        let (a, b) = (w[0], w[1]);
        let length = distance(a, b);
        let count = 1i64.max((length / spacing).ceil() as i64);
        for j in 1..=count {
            let t = j as f64 / count as f64;
            spine.push((mix(a.0, b.0, t), mix(a.1, b.1, t)));
            total += length / count as f64;
            stations.push(total);
        }
    }
    Ok((spine, stations, total))
}

/// `frames(spine)`: capped-miter normals.
pub fn frames(spine: &[Pt]) -> Vec<Pt> {
    let n = spine.len();
    let mut out = Vec::with_capacity(n);
    for i in 0..n {
        let here = spine[i];
        let prev = spine[i.saturating_sub(1)];
        let nxt = spine[(i + 1).min(n - 1)];
        let (mut ax, mut ay, mut bx, mut by) = (here.0 - prev.0, here.1 - prev.1, nxt.0 - here.0, nxt.1 - here.1);
        if i == 0 {
            ax = bx;
            ay = by;
        }
        if i == n - 1 {
            bx = ax;
            by = ay;
        }
        let mut al = pyfloat::hypot(ax, ay);
        if al == 0.0 {
            al = 1.0;
        }
        let mut bl = pyfloat::hypot(bx, by);
        if bl == 0.0 {
            bl = 1.0;
        }
        ax /= al;
        ay /= al;
        bx /= bl;
        by /= bl;
        let n1 = (-ay, ax);
        let n2 = (-by, bx);
        let (mut nx, mut ny) = (n1.0 + n2.0, n1.1 + n2.1);
        let norm = pyfloat::hypot(nx, ny);
        if norm < 1e-6 {
            nx = n2.0;
            ny = n2.1;
        } else {
            nx /= norm;
            ny /= norm;
        }
        let miter = pyfloat::min(2.4, 1.0 / pyfloat::max(0.35, nx * n2.0 + ny * n2.1));
        out.push((nx * miter, ny * miter));
    }
    out
}

/// `curve_frames(source, spine, stations)`
pub fn curve_frames(source: &[Pt], spine: &[Pt], stations: &[f64]) -> Vec<Pt> {
    let mut out = frames(spine);
    let mut knots: Vec<Pt> = Vec::new();
    for &p in source {
        while knots.len() >= 2 {
            let (a, b) = (knots[knots.len() - 2], knots[knots.len() - 1]);
            let (ax, ay, bx, by) = (b.0 - a.0, b.1 - a.1, p.0 - b.0, p.1 - b.1);
            if ax * bx + ay * by <= 0.0
                || (ax * by - ay * bx).abs() > 1e-10 * pyfloat::hypot(ax, ay) * pyfloat::hypot(bx, by) {
                break;
            }
            knots.pop();
        }
        knots.push(p);
    }
    if knots.len() < 3 {
        return out;
    }
    let mut ss = vec![0.0];
    for w in knots.windows(2) {
        let last = ss[ss.len() - 1];
        ss.push(last + distance(w[0], w[1]));
    }
    let normals = frames(&knots);
    let hard: Vec<f64> = sharp_corners(&knots, &ss).iter().map(|c| c.s).collect();
    let mut j = 0usize;
    for (i, &at) in stations.iter().enumerate() {
        while j < knots.len() - 2 && at > ss[j + 1] + EPS {
            j += 1;
        }
        if hard.contains(&ss[j]) || hard.contains(&ss[j + 1]) {
            continue;
        }
        let length = ss[j + 1] - ss[j];
        let t = pyfloat::max(0.0, pyfloat::min(1.0, (at - ss[j]) / (if length != 0.0 { length } else { 1.0 })));
        let (a, b) = (normals[j], normals[j + 1]);
        out[i] = (mix(a.0, b.0, t), mix(a.1, b.1, t));
    }
    out
}

/// `sharp_corners(spine, stations)`
pub fn sharp_corners(spine: &[Pt], stations: &[f64]) -> Vec<Corner> {
    let mut out = Vec::new();
    for i in 1..spine.len().saturating_sub(1) {
        let a = (spine[i].0 - spine[i - 1].0, spine[i].1 - spine[i - 1].1);
        let b = (spine[i + 1].0 - spine[i].0, spine[i + 1].1 - spine[i].1);
        let turn = (a.0 * b.1 - a.1 * b.0).atan2(a.0 * b.0 + a.1 * b.1);
        if turn.abs() > 0.4 {
            out.push(Corner { s: stations[i], turn });
        }
    }
    out
}

/// `width * min(4, abs(tan(turn / 2))) * 2 + extra`
fn reach(width: f64, turn: f64, extra: f64) -> f64 {
    width * pyfloat::min(4.0, (turn / 2.0).tan().abs()) * 2.0 + extra
}

/// `join_ranges(stations, corners, width)`
pub fn join_ranges(stations: &[f64], corners: &[Corner], width: f64) -> Vec<[usize; 2]> {
    let mut supports: Vec<[f64; 2]> = Vec::new();
    let last_s = stations[stations.len() - 1];
    for c in corners {
        let r = reach(width, c.turn, 12.0);
        let lo = pyfloat::max(0.0, c.s - r);
        let hi = pyfloat::min(last_s, c.s + r);
        match supports.last_mut() {
            Some(sp) if lo <= sp[1] => sp[1] = pyfloat::max(sp[1], hi),
            _ => supports.push([lo, hi]),
        }
    }
    let mut ranges: Vec<[usize; 2]> = Vec::new();
    for [lo, hi] in supports {
        let start = bisect_left(stations, lo).saturating_sub(1);
        let end = (stations.len() - 1).min(bisect_right(stations, hi));
        match ranges.last_mut() {
            Some(r) if start <= r[1] => r[1] = r[1].max(end),
            _ => ranges.push([start, end]),
        }
    }
    ranges
}

/// `balance_edge_widths(left, right, stations, corners, width)`
pub fn balance_edge_widths(left: &[f64], right: &[f64], stations: &[f64], corners: &[Corner], width: f64)
                           -> (Vec<f64>, Vec<f64>) {
    let ranges = join_ranges(stations, corners, width);
    if ranges.is_empty() {
        return (left.to_vec(), right.to_vec());
    }
    let total: Vec<f64> = left.iter().zip(right).map(|(a, b)| a + b).collect();
    let mut balanced = left.to_vec();
    for (k, &[start, end]) in ranges.iter().enumerate() {
        let area_left = pyfloat::sum((start..end).map(|i| (left[i] + left[i + 1]) * 0.5 * (stations[i + 1] - stations[i])));
        let area_total = pyfloat::sum((start..end).map(|i| (total[i] + total[i + 1]) * 0.5 * (stations[i + 1] - stations[i])));
        let ratio = if area_total > EPS { area_left / area_total } else { 0.5 };
        let (lo, hi) = (stations[start], stations[end]);
        let before = if k > 0 { pyfloat::min(width, (lo - stations[ranges[k - 1][1]]) / 2.0) }
                     else { pyfloat::min(width, lo - stations[0]) };
        let after = if k + 1 < ranges.len() { pyfloat::min(width, (stations[ranges[k + 1][0]] - hi) / 2.0) }
                    else { pyfloat::min(width, stations[stations.len() - 1] - hi) };
        for (i, &s) in stations.iter().enumerate() {
            let t = if s < lo {
                if before > EPS { pyfloat::min(1.0, (lo - s) / before) } else { 1.0 }
            } else if s > hi {
                if after > EPS { pyfloat::min(1.0, (s - hi) / after) } else { 1.0 }
            } else {
                0.0
            };
            let strength = 1.0 - t * t * (3.0 - 2.0 * t);
            if strength != 0.0 {
                balanced[i] = left[i] + strength * (ratio * total[i] - left[i]);
            }
        }
    }
    let r = total.iter().zip(&balanced).map(|(w, a)| w - a).collect();
    (balanced, r)
}

fn tri(a: Pt, b: Pt, c: Pt) -> Result<Geom, String> {
    Geom::polygon(&[a, b, c])
}

/// the polygons of a union: `list(merged.geoms) if MultiPolygon else [merged]`
fn candidates(merged: &Geom) -> Vec<poly::GeomRef<'_>> {
    if merged.type_id() == MULTIPOLYGON { merged.parts() } else { vec![merged.view()] }
}

/// `route(step)` between ring indices `ia` and `ib`
fn route(ring: &[Pt], ia: usize, ib: usize, step: i64) -> Vec<Pt> {
    let n = ring.len() as i64;
    let mut path = Vec::new();
    let mut i = ia as i64;
    while i != ib as i64 {
        path.push(ring[i as usize]);
        i = (i + step).rem_euclid(n);
    }
    path.push(ring[ib]);
    path
}

fn score(line: &Geom, path: &[Pt]) -> Result<f64, String> {
    let mut ds = Vec::with_capacity(path.len());
    for &p in path {
        ds.push(line.distance(&Geom::point(p.0, p.1))?);
    }
    Ok(pyfloat::sum(ds))
}

/// The shared tail of `envelope` / `_fractured_side`: pick the ring through
/// both offset ends, re-station the chosen route, splice the patch.
fn chosen_patch(chosen: &[Pt], nodes: &[Node], offset: &[Pt], ss: &[f64], stations: &[f64], start: usize, end: usize)
                -> Result<Vec<Node>, String> {
    let offset_line = Geom::line_string(offset)?;
    let mut ol = vec![0.0];
    for w in offset.windows(2) {
        let last = ol[ol.len() - 1];
        ol.push(last + distance(w[0], w[1]));
    }
    let mut previous = stations[start];
    let mut path = Vec::with_capacity(chosen.len());
    for (index, &p) in chosen.iter().enumerate() {
        if index == 0 {
            path.push(Node { p: nodes[start].p, s: stations[start] });
            continue;
        }
        if index == chosen.len() - 1 {
            path.push(Node { p: nodes[end].p, s: stations[end] });
            continue;
        }
        let d = offset_line.project(&Geom::point(p.0, p.1))?;
        let br = bisect_right(&ol, d) as i64 - 1;
        let j = ((offset.len() as i64 - 2).min(0i64.max(br))) as usize;
        let den = ol[j + 1] - ol[j];
        let t = (d - ol[j]) / (if den != 0.0 { den } else { 1.0 });
        let best_s = ss[j] + t * (ss[j + 1] - ss[j]);
        previous = pyfloat::max(previous, best_s);
        path.push(Node { p, s: previous });
    }
    Ok(path)
}

fn splice(nodes: &[Node], patches: Vec<(usize, usize, Vec<Node>)>) -> Vec<Node> {
    let mut result = Vec::new();
    let mut cursor = 0usize;
    for (start, end, path) in patches {
        if start > cursor {
            result.extend_from_slice(&nodes[cursor.min(nodes.len())..start.min(nodes.len())]);
        }
        result.extend(path);
        cursor = end + 1;
    }
    if cursor < nodes.len() {
        result.extend_from_slice(&nodes[cursor..]);
    }
    result
}

fn find_ring_index(ring: &[Pt], target: Pt) -> Option<usize> {
    ring.iter().position(|&p| distance(p, target) < 1e-7)
}

/// `{corner.s: corner.turn}` (a later corner at the same station wins)
fn turns_of(corners: &[Corner]) -> Vec<(f64, f64)> {
    let mut t: Vec<(f64, f64)> = Vec::new();
    for c in corners {
        match t.iter_mut().find(|(s, _)| *s == c.s) {
            Some(e) => e.1 = c.turn,
            None => t.push((c.s, c.turn)),
        }
    }
    t
}

/// `envelope(nodes, spine, stations, corners, width)`
pub fn envelope(nodes: &[Node], spine: &[Pt], stations: &[f64], corners: &[Corner], width: f64)
                -> Result<Vec<Node>, String> {
    if corners.is_empty() {
        return Ok(nodes.to_vec());
    }
    let turns = turns_of(corners);
    let frame = frames(spine);
    let ranges = join_ranges(stations, corners, width);
    let mut patches = Vec::new();
    for [start, end] in ranges {
        let (mut source, mut offset, mut ss): (Vec<Pt>, Vec<Pt>, Vec<f64>) = (vec![], vec![], vec![]);
        for i in start..=end {
            let turn = turns.iter().find(|(s, _)| *s == stations[i]).map(|t| t.1);
            if let (Some(turn), true) = (turn, 0 < i && i < spine.len() - 1) {
                let (a, b) = (spine[i - 1], spine[i]);
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                let length = pyfloat::hypot(dx, dy);
                if length == 0.0 {
                    continue;
                }
                let (nx, ny) = (-dy / length, dx / length);
                let p = nodes[i].p;
                let (fx, fy) = frame[i];
                let den = fx * fx + fy * fy;
                let w = ((p.0 - b.0) * fx + (p.1 - b.1) * fy) / (if den != 0.0 { den } else { 1.0 });
                let angle = ny.atan2(nx);
                let count = 4i64.max((turn.abs() / 0.055).ceil() as i64);
                for j in 0..=count {
                    let th = angle + turn * j as f64 / count as f64;
                    source.push(b);
                    offset.push((b.0 + w * pyfloat::cos(th), b.1 + w * pyfloat::sin(th)));
                    ss.push(stations[i]);
                }
            } else {
                source.push(spine[i]);
                offset.push(nodes[i].p);
                ss.push(stations[i]);
            }
        }
        let mut triangles = Vec::new();
        for k in 0..source.len().saturating_sub(1) {
            let (a, b, c, d) = (source[k], source[k + 1], offset[k + 1], offset[k]);
            for t in [tri(a, b, c)?, tri(a, c, d)?] {
                if t.area().abs() > 1e-10 {
                    triangles.push(t);
                }
            }
        }
        if triangles.is_empty() {
            continue;
        }
        let merged = poly::unary_union(&triangles)?;
        let source_line = Geom::line_string(&source)?;
        let mut chosen = None;
        for pg in candidates(&merged) {
            let mut ring = pg.exterior().coords();
            ring.pop();
            let (Some(ia), Some(ib)) = (find_ring_index(&ring, offset[0]), find_ring_index(&ring, offset[offset.len() - 1]))
                else { continue };
            let one = route(&ring, ia, ib, 1);
            let two = route(&ring, ia, ib, -1);
            chosen = Some(if score(&source_line, &one)? > score(&source_line, &two)? { one } else { two });
            break;
        }
        let Some(chosen) = chosen else { continue };
        patches.push((start, end, chosen_patch(&chosen, nodes, &offset, &ss, stations, start, end)?));
    }
    Ok(splice(nodes, patches))
}

/// `_ribbon_fracture.fractured_envelope`
pub fn fractured_envelope(nodes: &[Node], spine: &[Pt], stations: &[f64], corners: &[Corner], width: f64)
                          -> Result<Vec<Node>, String> {
    if corners.is_empty() {
        return Ok(nodes.to_vec());
    }
    let frame = frames(spine);
    let signed: Vec<f64> = nodes.iter().zip(spine).zip(&frame).map(|((nd, pt), nm)| {
        let den = nm.0 * nm.0 + nm.1 * nm.1;
        ((nd.p.0 - pt.0) * nm.0 + (nd.p.1 - pt.1) * nm.1) / (if den != 0.0 { den } else { 1.0 })
    }).collect();
    let reference_mode = signed.iter().any(|&v| v > EPS) && signed.iter().any(|&v| v < -EPS);
    let turns = turns_of(corners);
    // supports / ranges: the same arithmetic as join_ranges
    let ranges = join_ranges(stations, corners, width);
    let mut patches = Vec::new();
    for [start, end] in ranges {
        let (mut source, mut offset, mut ss, mut reference, mut distances):
            (Vec<Pt>, Vec<Pt>, Vec<f64>, Vec<Pt>, Vec<f64>) = (vec![], vec![], vec![], vec![], vec![]);
        for i in start..=end {
            let turn = turns.iter().find(|(s, _)| *s == stations[i]).map(|t| t.1);
            if let (Some(turn), true) = (turn, 0 < i && i < spine.len() - 1) {
                let (a, b) = (spine[i - 1], spine[i]);
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                let length = pyfloat::hypot(dx, dy);
                if length == 0.0 {
                    continue;
                }
                let (nx, ny) = (-dy / length, dx / length);
                let p = nodes[i].p;
                let (fx, fy) = frame[i];
                let den = fx * fx + fy * fy;
                let lane_width = ((p.0 - b.0) * fx + (p.1 - b.1) * fy) / (if den != 0.0 { den } else { 1.0 });
                let angle = ny.atan2(nx);
                let count = 4i64.max((turn.abs() / 0.055).ceil() as i64);
                for j in 0..=count {
                    let theta = angle + turn * j as f64 / count as f64;
                    let (c, s) = (pyfloat::cos(theta), pyfloat::sin(theta));
                    source.push(b);
                    offset.push((b.0 + lane_width * c, b.1 + lane_width * s));
                    ss.push(stations[i]);
                    reference.push((b.0 + width * c, b.1 + width * s));
                    distances.push(lane_width);
                }
            } else {
                source.push(spine[i]);
                offset.push(nodes[i].p);
                ss.push(stations[i]);
                reference.push((spine[i].0 + frame[i].0 * width, spine[i].1 + frame[i].1 * width));
                let (fx, fy) = frame[i];
                let den = fx * fx + fy * fy;
                distances.push(((nodes[i].p.0 - spine[i].0) * fx + (nodes[i].p.1 - spine[i].1) * fy)
                               / (if den != 0.0 { den } else { 1.0 }));
            }
        }
        // add_quad: `polygon.area > 1e-10` (no abs here)
        let add_quad = |a: Pt, b: Pt, c: Pt, d: Pt, target: &mut Vec<Geom>| -> Result<(), String> {
            for t in [tri(a, b, c)?, tri(a, c, d)?] {
                if t.area() > 1e-10 {
                    target.push(t);
                }
            }
            Ok(())
        };
        let mut triangles = Vec::new();
        for k in 0..source.len().saturating_sub(1) {
            add_quad(source[k], source[k + 1], offset[k + 1], offset[k], &mut triangles)?;
        }
        if triangles.is_empty() {
            continue;
        }
        let mut merged = poly::unary_union(&triangles)?;
        let mut source_line = Geom::line_string(&source)?;
        if reference_mode {
            let (mut positive, mut negative, mut faces) = (vec![], vec![], vec![]);
            for i in 0..source.len() - 1 {
                let (a, b, u, v) = (source[i], source[i + 1], offset[i], offset[i + 1]);
                let (wa, wb) = (distances[i], distances[i + 1]);
                add_quad(a, b, reference[i + 1], reference[i], &mut faces)?;
                if wa * wb < 0.0 {
                    let t = wa / (wa - wb);
                    let zero = (mix(a.0, b.0, t), mix(a.1, b.1, t));
                    add_quad(a, zero, zero, u, if wa > 0.0 { &mut positive } else { &mut negative })?;
                    add_quad(zero, b, v, zero, if wb > 0.0 { &mut positive } else { &mut negative })?;
                } else {
                    add_quad(a, b, v, u, if wa + wb >= 0.0 { &mut positive } else { &mut negative })?;
                }
            }
            let ru = poly::unary_union(&faces)?;
            let pu = poly::unary_union(&positive)?;
            let nu = poly::unary_union(&negative)?;
            merged = ru.difference(&pu)?.union(&nu)?;
            source_line = Geom::line_string(&reference)?;
        }
        let polys: Vec<poly::GeomRef> = if merged.type_id() == POLYGON { vec![merged.view()] } else {
            merged.parts().into_iter().filter(|g| g.type_id() == POLYGON).collect()
        };
        let mut rings: Vec<Vec<Pt>> = Vec::new();
        for pg in &polys {
            rings.push(pg.exterior().coords());
            if reference_mode {
                for r in pg.interiors() {
                    rings.push(r.coords());
                }
            }
        }
        let mut chosen = None;
        for mut ring in rings {
            ring.pop();
            let (Some(ia), Some(ib)) = (find_ring_index(&ring, offset[0]), find_ring_index(&ring, offset[offset.len() - 1]))
                else { continue };
            let one = route(&ring, ia, ib, 1);
            let two = route(&ring, ia, ib, -1);
            chosen = Some(if score(&source_line, &one)? > score(&source_line, &two)? { one } else { two });
            break;
        }
        let Some(chosen) = chosen else { continue };
        patches.push((start, end, chosen_patch(&chosen, nodes, &offset, &ss, stations, start, end)?));
    }
    Ok(splice(nodes, patches))
}

/// `math.nextafter(x, ±inf)`
fn next_toward(x: f64, up: bool) -> f64 {
    if up { x.next_up() } else { x.next_down() }
}

/// `_spine_at(values, stations, s, hint)`
fn spine_at(values: &[(Pt, f64)], stations: &[f64], s: f64, hint: f64) -> Pt {
    let lower = next_toward(s - EPS, false);
    let upper = next_toward(s + EPS, true);
    let insertion_lo = bisect_left(stations, lower);
    let hi = bisect_right(stations, upper);
    let mut best: Option<(usize, f64)> = None;
    for i in insertion_lo..hi {
        if (stations[i] - s).abs() <= EPS {
            let k = (i as f64 - hint).abs();
            if best.map_or(true, |(_, bk)| k < bk) {
                best = Some((i, k));
            }
        }
    }
    if let Some((i, _)) = best {
        return values[i].0;
    }
    let start = insertion_lo.saturating_sub(2);
    for i in start..values.len().saturating_sub(1) {
        let (a, sa) = values[i];
        let (b, sb) = values[i + 1];
        if sa - EPS > s {
            break;
        }
        if sa - EPS <= s && s <= sb + EPS && sb > sa + EPS {
            let t = pyfloat::max(0.0, pyfloat::min(1.0, (s - sa) / (sb - sa)));
            return (mix(a.0, b.0, t), mix(a.1, b.1, t));
        }
    }
    if s <= values[0].1 { values[0].0 } else { values[values.len() - 1].0 }
}

/// `silhouette(left_nodes, right_nodes, spine_nodes)`; None = an empty GeometryCollection.
pub fn silhouette(left: &[Node], right: &[Node], spine: &[Node]) -> Result<Geom, String> {
    if left.is_empty() || right.is_empty() || spine.is_empty() {
        return Ok(Geom::empty_collection());
    }
    let values: Vec<(Pt, f64)> = spine.iter().map(|n| (n.p, n.s)).collect();
    let stations: Vec<f64> = values.iter().map(|v| v.1).collect();
    let m = spine.len().saturating_sub(1) as f64;
    let mut pieces = Vec::new();
    for nodes in [left, right] {
        let denom = 1usize.max(nodes.len().saturating_sub(1)) as f64;
        for i in 0..nodes.len().saturating_sub(1) {
            let (a, sa) = (nodes[i].p, nodes[i].s);
            let (b, sb) = (nodes[i + 1].p, nodes[i + 1].s);
            let ca = spine_at(&values, &stations, sa, i as f64 / denom * m);
            let cb = spine_at(&values, &stations, sb, (i + 1) as f64 / denom * m);
            for t in [tri(ca, cb, b)?, tri(ca, b, a)?] {
                if t.area().abs() > EPS {
                    pieces.push(t);
                }
            }
        }
    }
    if pieces.is_empty() {
        return Ok(Geom::empty_collection());
    }
    poly::unary_union(&pieces)
}

/// `_segment_visible(a, b, mask)`
fn segment_visible(a: Pt, b: Pt, mask: &Geom) -> Result<Vec<(f64, f64)>, String> {
    let line = Geom::line_string(&[a, b])?;
    if line.length() <= EPS {
        return Ok(if mask.covers(&Geom::point(a.0, a.1))? { vec![] } else { vec![(0.0, 1.0)] });
    }
    let mut cuts = vec![0.0, 1.0];
    let inter = line.intersection(&mask.boundary()?)?;
    for g in inter.parts() {
        if g.is_empty() {
            continue;
        }
        match g.type_id() {
            POINT => cuts.push(line.project_normalized(&g)?),
            LINESTRING => {
                let c = g.coords();
                if c.len() >= 2 {
                    let (f, l) = (c[0], c[c.len() - 1]);
                    cuts.push(line.project_normalized(&Geom::point(f.0, f.1))?);
                    cuts.push(line.project_normalized(&Geom::point(l.0, l.1))?);
                }
            }
            _ => {}
        }
    }
    cuts.sort_by(|x, y| x.partial_cmp(y).unwrap_or(std::cmp::Ordering::Equal));
    let mut unique = Vec::new();
    for (i, &x) in cuts.iter().enumerate() {
        if i == 0 || x - cuts[i - 1] > EPS {
            unique.push(x);
        }
    }
    let mut out = Vec::new();
    for w in unique.windows(2) {
        let (lo, hi) = (w[0], w[1]);
        if hi - lo > EPS && !mask.covers(&line.interpolate_normalized((lo + hi) / 2.0)?)? {
            out.push((lo, hi));
        }
    }
    Ok(out)
}

/// `clip_paths(paths, mask)`
pub fn clip_paths(paths: &[Vec<Pt>], mask: &Geom) -> Result<Vec<Vec<Pt>>, String> {
    let mut out: Vec<Vec<Pt>> = Vec::new();
    for path in paths {
        if path.len() < 2 {
            continue;
        }
        let mut current: Option<usize> = None;
        for w in path.windows(2) {
            let (a, b) = (w[0], w[1]);
            let intervals = segment_visible(a, b, mask)?;
            for &(lo, hi) in &intervals {
                let p = (mix(a.0, b.0, lo), mix(a.1, b.1, lo));
                let q = (mix(a.0, b.0, hi), mix(a.1, b.1, hi));
                match current {
                    Some(k) if distance(out[k][out[k].len() - 1], p) <= EPS => out[k].push(q),
                    _ => {
                        out.push(vec![p, q]);
                        current = Some(out.len() - 1);
                    }
                }
            }
            if intervals.is_empty() {
                current = None;
            }
        }
    }
    Ok(out)
}

/// CPython's `set` of non-negative ints (hash = value) built by repeated
/// `add`, iterated in table order (Objects/setobject.c: 8 slots, linear
/// probes of 9 then perturbed probing, resize to 4x used when fill*5 >= mask*3).
pub struct PySetOrder {
    table: Vec<Option<usize>>,
    fill: usize,
    used: usize,
}

const LINEAR_PROBES: usize = 9;
const PERTURB_SHIFT: u32 = 5;

impl PySetOrder {
    pub fn new() -> Self {
        PySetOrder { table: vec![None; 8], fill: 0, used: 0 }
    }

    fn insert_clean(table: &mut [Option<usize>], key: usize) {
        let mask = table.len() - 1;
        let mut perturb = key as u64;
        let mut i = key & mask;
        loop {
            if table[i].is_none() {
                table[i] = Some(key);
                return;
            }
            if i + LINEAR_PROBES <= mask {
                for j in 1..=LINEAR_PROBES {
                    if table[i + j].is_none() {
                        table[i + j] = Some(key);
                        return;
                    }
                }
            }
            perturb >>= PERTURB_SHIFT;
            i = ((i as u64).wrapping_mul(5).wrapping_add(1).wrapping_add(perturb) as usize) & mask;
        }
    }

    pub fn add(&mut self, key: usize) {
        let mask = self.table.len() - 1;
        let mut perturb = key as u64;
        let mut i = key & mask;
        loop {
            let probes = if i + LINEAR_PROBES <= mask { LINEAR_PROBES } else { 0 };
            for j in 0..=probes {
                match self.table[i + j] {
                    None => {
                        self.table[i + j] = Some(key);
                        self.fill += 1;
                        self.used += 1;
                        if self.fill * 5 >= mask * 3 {
                            self.resize(if self.used > 50000 { self.used * 2 } else { self.used * 4 });
                        }
                        return;
                    }
                    Some(k) if k == key => return,
                    _ => {}
                }
            }
            perturb >>= PERTURB_SHIFT;
            i = ((i as u64).wrapping_mul(5).wrapping_add(1).wrapping_add(perturb) as usize) & mask;
        }
    }

    fn resize(&mut self, minused: usize) {
        let mut newsize = 8usize;
        while newsize <= minused {
            newsize <<= 1;
        }
        let old = std::mem::replace(&mut self.table, vec![None; newsize]);
        for k in old.into_iter().flatten() {
            PySetOrder::insert_clean(&mut self.table, k);
        }
        self.fill = self.used;
    }

    pub fn iter(&self) -> impl Iterator<Item = usize> + '_ {
        self.table.iter().filter_map(|e| *e)
    }
}

impl Default for PySetOrder {
    fn default() -> Self {
        Self::new()
    }
}

/// `self_mask(paths_nodes, left_nodes, right_nodes, stations, corners, width, reverse)`
pub fn self_mask(lanes: &[Vec<Node>], left_nodes: &[Node], right_nodes: &[Node], stations: &[f64],
                 corners: &[Corner], width: f64, reverse: bool) -> Result<Vec<Vec<Pt>>, String> {
    let resample = |nodes: &[Node]| -> Vec<Pt> {
        let mut i = 0usize;
        let mut out = Vec::with_capacity(stations.len());
        for &s in stations {
            while i + 1 < nodes.len().saturating_sub(1) && nodes[i + 1].s < s {
                i += 1;
            }
            let (a, sa) = (nodes[i].p, nodes[i].s);
            let nb = nodes[(i + 1).min(nodes.len() - 1)];
            let (b, sb) = (nb.p, nb.s);
            let den = sb - sa;
            let t = pyfloat::max(0.0, pyfloat::min(1.0, (s - sa) / (if den != 0.0 { den } else { 1.0 })));
            out.push((mix(a.0, b.0, t), mix(a.1, b.1, t)));
        }
        out
    };
    let left = resample(left_nodes);
    let right = resample(right_nodes);
    let cell = pyfloat::max(16.0, width * 2.0);
    let keys = |x0: f64, y0: f64, x1: f64, y1: f64| -> Vec<(i64, i64)> {
        let mut k = Vec::new();
        for x in (x0 / cell).floor() as i64..=(x1 / cell).floor() as i64 {
            for y in (y0 / cell).floor() as i64..=(y1 / cell).floor() as i64 {
                k.push((x, y));
            }
        }
        k
    };
    struct Face {
        poly: Geom,
        fs: f64,
        fe: f64,
        x0: f64,
        x1: f64,
        y0: f64,
        y1: f64,
    }
    let mut faces: Vec<Face> = Vec::new();
    let mut grid: std::collections::HashMap<(i64, i64), Vec<usize>> = std::collections::HashMap::new();
    for i in 0..stations.len().saturating_sub(1) {
        let ring = [left[i], left[i + 1], right[i + 1], right[i]];
        let xs: Vec<f64> = ring.iter().map(|p| p.0).collect();
        let ys: Vec<f64> = ring.iter().map(|p| p.1).collect();
        let mut pg = Geom::polygon(&ring)?;
        if !pg.is_valid()? {
            pg = pg.make_valid()?;
        }
        let f = Face { poly: pg, fs: stations[i], fe: stations[i + 1], x0: list_min(&xs), x1: list_max(&xs),
                       y0: list_min(&ys), y1: list_max(&ys) };
        for k in keys(f.x0, f.y0, f.x1, f.y1) {
            grid.entry(k).or_default().push(i);
        }
        faces.push(f);
    }
    let joins: Vec<(f64, f64)> = corners.iter().map(|c| (c.s, reach(width, c.turn, 8.0))).collect();
    let mut result: Vec<Vec<Pt>> = Vec::new();
    for nodes in lanes {
        let mut run: Vec<Pt> = Vec::new();
        let finish = |run: &mut Vec<Pt>, result: &mut Vec<Vec<Pt>>| {
            if run.len() > 1 {
                result.push(std::mem::take(run));
            } else {
                run.clear();
            }
        };
        for w in nodes.windows(2) {
            let (a, sa, b, sb) = (w[0].p, w[0].s, w[1].p, w[1].s);
            let (x0, x1) = (pyfloat::min(a.0, b.0), pyfloat::max(a.0, b.0));
            let (y0, y1) = (pyfloat::min(a.1, b.1), pyfloat::max(a.1, b.1));
            let mut set = PySetOrder::new();
            for k in keys(x0, y0, x1, y1) {
                if let Some(v) = grid.get(&k) {
                    for &j in v {
                        set.add(j);
                    }
                }
            }
            let mut blockers: Vec<&Geom> = Vec::new();
            for j in set.iter() {
                let f = &faces[j];
                let skip = if reverse { f.fe >= sa - 4.0 } else { f.fs <= sb + 4.0 };
                if skip {
                    continue;
                }
                if f.x1 < x0 || f.x0 > x1 || f.y1 < y0 || f.y0 > y1 {
                    continue;
                }
                if joins.iter().any(|&(cs, r)| ((sa + sb) / 2.0 - cs).abs() < r && ((f.fs + f.fe) / 2.0 - cs).abs() < r) {
                    continue;
                }
                blockers.push(&f.poly);
            }
            let intervals = if !blockers.is_empty() {
                let m = poly::unary_union(blockers)?;
                segment_visible(a, b, &m)?
            } else {
                vec![(0.0, 1.0)]
            };
            if intervals.is_empty() {
                finish(&mut run, &mut result);
                continue;
            }
            for (lo, hi) in intervals {
                let p = (mix(a.0, b.0, lo), mix(a.1, b.1, lo));
                let q = (mix(a.0, b.0, hi), mix(a.1, b.1, hi));
                if lo > EPS || (!run.is_empty() && distance(run[run.len() - 1], p) > 1e-7) {
                    finish(&mut run, &mut result);
                }
                if run.is_empty() {
                    run.push(p);
                }
                if distance(run[run.len() - 1], q) > EPS {
                    run.push(q);
                }
                if hi < 1.0 - EPS {
                    finish(&mut run, &mut result);
                }
            }
        }
        finish(&mut run, &mut result);
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pyset_order_small() {
        // list({3, 1, 2}) == [1, 2, 3] in CPython
        let mut s = PySetOrder::new();
        for k in [3, 1, 2] {
            s.add(k);
        }
        assert_eq!(s.iter().collect::<Vec<_>>(), vec![1, 2, 3]);
    }
}
