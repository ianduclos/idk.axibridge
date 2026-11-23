//! `sources/_second_reading_gestures.py`: a hand that follows passages with
//! momentum, articulated joints, and the light capture smoothing of a human
//! stroke (Douglas-Peucker through GEOS, as shapely's `simplify` does it).

use crate::geom::poly::{Geom, GeomLike, GeomOps};
use crate::geom::{Path, Pt};
use crate::pyfloat::{self, cos, dist, sin};
use crate::pyrandom::PyRandom;

use super::core::{add, cubic, mul, resample, sub, unit};

/// `bisect.bisect_right(a, x)`
fn bisect_right(a: &[f64], x: f64) -> usize {
    let (mut lo, mut hi) = (0usize, a.len());
    while lo < hi {
        let mid = (lo + hi) / 2;
        if x < a[mid] { hi = mid } else { lo = mid + 1 }
    }
    lo
}

/// `bisect.bisect_left(a, x)`
fn bisect_left(a: &[f64], x: f64) -> usize {
    let (mut lo, mut hi) = (0usize, a.len());
    while lo < hi {
        let mid = (lo + hi) / 2;
        if a[mid] < x { lo = mid + 1 } else { hi = mid }
    }
    lo
}

/// `sampled(points, count)`: `count` points evenly by arc length, endpoints exact.
pub fn sampled(points: &[Pt], count: usize) -> Vec<Pt> {
    let mut distances = Vec::with_capacity(points.len());
    distances.push(0.0f64);
    for w in points.windows(2) {
        let last = *distances.last().unwrap();
        distances.push(last + dist(w[0], w[1]));
    }
    let total = *distances.last().unwrap();
    if total < 1e-9 {
        return vec![points[0]; count];
    }
    let n = points.len() as i64;
    let mut out = Vec::with_capacity(count);
    for i in 0..count {
        let at = total * i as f64 / (count - 1) as f64;
        let j = (n - 2).min((bisect_right(&distances, at) as i64 - 1).max(0)) as usize;
        let t = (at - distances[j]) / pyfloat::max(1e-10, distances[j + 1] - distances[j]);
        out.push(add(points[j], mul(sub(points[j + 1], points[j]), t)));
    }
    out[0] = points[0];
    out[count - 1] = points[points.len() - 1];
    out
}

/// `smooth_capture(points, amount)`: simplify below pen scale, keep detected
/// corners exactly, Chaikin-cut the runs between them.
pub fn smooth_capture(points: &[Pt], amount: f64) -> Result<Vec<Pt>, String> {
    if amount <= 0.0 || points.len() < 3 {
        return Ok(points.to_vec());
    }
    let clean = Geom::line_string(points)?.simplify_dp(0.22 * amount)?.coords();
    if clean.len() < 3 {
        return Ok(clean);
    }
    let n = clean.len();
    let mut cum = Vec::with_capacity(n);
    cum.push(0.0f64);
    for w in clean.windows(2) {
        let last = *cum.last().unwrap();
        cum.push(last + dist(w[0], w[1]));
    }
    let cos55 = cos(pyfloat::radians(55.0));
    let cos50 = cos(pyfloat::radians(50.0));
    let mut corners = vec![0usize];
    for i in 1..n - 1 {
        let left = (bisect_right(&cum, cum[i] - 2.0) as i64 - 1).max(0) as usize;
        let right = (n - 1).min(bisect_left(&cum, cum[i] + 2.0));
        let a = unit(sub(clean[i], clean[i - 1]));
        let b = unit(sub(clean[i + 1], clean[i]));
        let wa = unit(sub(clean[i], clean[left]));
        let wb = unit(sub(clean[right], clean[i]));
        if a.0 * b.0 + a.1 * b.1 < cos55 && wa.0 * wb.0 + wa.1 * wb.1 < cos50 {
            corners.push(i);
        }
    }
    corners.push(n - 1);
    let mut out: Vec<Pt> = Vec::new();
    let budget = points.len().max(384);
    let extra = budget.saturating_sub(n);
    for w in corners.windows(2) {
        let (start, end) = (w[0], w[1]);
        let mut segment: Vec<Pt> = clean[start..=end].to_vec();
        if segment.len() > 2 {
            let cut = 0.25 * amount;
            for _ in 0..3 {
                let mut nxt = Vec::with_capacity(segment.len() * 2);
                nxt.push(segment[0]);
                for s in segment.windows(2) {
                    let (a, b) = (s[0], s[1]);
                    nxt.push(add(mul(a, 1.0 - cut), mul(b, cut)));
                    nxt.push(add(mul(a, cut), mul(b, 1.0 - cut)));
                }
                nxt.push(segment[segment.len() - 1]);
                segment = nxt;
            }
            let allowance = end - start + 1
                + pyfloat::int((extra * (end - start)) as f64 / (n - 1) as f64) as usize;
            segment = resample(&segment, allowance.max(2));
        }
        if out.is_empty() {
            out.extend(segment);
        } else {
            out.extend(segment.into_iter().skip(1));
        }
    }
    let last = out.len() - 1;
    out[0] = points[0];
    out[last] = points[points.len() - 1];
    Ok(out)
}

/// `follow(guide, rng, freedom, arrive, allow_break)`: a steered pen along a guide.
pub fn follow(guide: &[Pt], rng: &mut PyRandom, freedom: f64, arrive: bool, allow_break: bool) -> Vec<Path> {
    let length = pyfloat::sum(guide.windows(2).map(|w| dist(w[0], w[1])));
    if length < 0.5 {
        return vec![Path::open(guide.to_vec())];
    }
    let count = (length / 0.6).ceil().max(48.0).min(280.0) as usize;
    let guide = sampled(guide, count);
    let d0 = sub(guide[1], guide[0]);
    let mut heading = d0.1.atan2(d0.0);
    let mut position = guide[0];
    let mut chunks: Vec<Vec<Pt>> = vec![vec![position]];
    let speed = length / (count - 1) as f64;
    let mut curvature = 0.0f64;
    let mut bias = 0.0f64;
    let mut held: i64 = 0;
    let break_at: i64 = if allow_break && rng.random() < 0.32 {
        rng.randrange2((count / 3) as i64, (count * 4 / 5) as i64)
    } else {
        -1
    };
    let lookahead = rng.randint(4, 14) as usize;
    let gain = rng.uniform(0.075, 0.16);
    let mut stride = 1.0f64;
    let tau = std::f64::consts::TAU;
    let pi = std::f64::consts::PI;
    for i in 1..count {
        if held <= 0 {
            held = rng.randint(9, 28);
            bias = rng.uniform(-0.07, 0.07) * freedom;
            stride = rng.uniform(0.82, 1.22);
        }
        held -= 1;
        let aim = guide[(count - 1).min(i + lookahead)];
        let delta = sub(aim, position);
        let desired = delta.1.atan2(delta.0);
        let error = pyfloat::fmod(desired - heading + pi, tau) - pi;
        let wanted = pyfloat::max(-0.32, pyfloat::min(0.32, error * gain + bias));
        curvature += 0.22 * (wanted - curvature);
        if i as i64 == break_at {
            let sign = [-1.0, 1.0][rng.choice_index(2)];
            heading += sign * rng.uniform(0.7, 1.5);
            curvature *= 0.15;
            if rng.random() < 0.22 {
                position = add(position, (cos(heading) * speed * 2.0, sin(heading) * speed * 2.0));
                chunks.push(vec![position]);
            }
        }
        heading += curvature;
        position = add(position, (cos(heading) * speed * stride, sin(heading) * speed * stride));
        chunks.last_mut().unwrap().push(position);
    }
    if arrive {
        let destination = guide[count - 1];
        let distance = dist(position, destination);
        if distance > 0.01 {
            let tangent = unit(sub(guide[count - 1], guide[count - 2]));
            let b = add(position, (cos(heading) * distance * 0.35, sin(heading) * distance * 0.35));
            let c = sub(destination, mul(tangent, distance * 0.3));
            chunks.last_mut().unwrap().extend(cubic(position, b, c, destination, 24).into_iter().skip(1));
        }
    }
    chunks.into_iter().filter(|p| p.len() > 1).map(Path::open).collect()
}

pub fn opening_gesture(start: Pt, heading: f64, extent: f64, rng: &mut PyRandom, allow_break: bool) -> Vec<Path> {
    let mut heading = heading;
    let mut guide = vec![start, add(start, (cos(heading) * extent * 0.18, sin(heading) * extent * 0.18))];
    for _ in 0..rng.randint(3, 5) {
        heading += rng.uniform(-1.05, 1.2);
        let stride = extent * rng.uniform(0.18, 0.4);
        let last = *guide.last().unwrap();
        guide.push(add(last, (cos(heading) * stride, sin(heading) * stride)));
    }
    follow(&guide, rng, 0.35, false, allow_break)
}

/// `articulated(knots, hinges)`: long runs with rounded joints, a few corners kept.
pub fn articulated(knots: &[Pt], hinges: &[usize]) -> Vec<Path> {
    let mut points = vec![knots[0]];
    for i in 1..knots.len().saturating_sub(1) {
        let (a, b, c) = (knots[i - 1], knots[i], knots[i + 1]);
        if hinges.contains(&i) {
            points.push(b);
        } else {
            let before = add(b, mul(sub(a, b), 0.23));
            let after = add(b, mul(sub(c, b), 0.31));
            points.push(before);
            points.extend(cubic(before, b, b, after, 14).into_iter().skip(1));
        }
    }
    points.push(knots[knots.len() - 1]);
    vec![Path::open(points)]
}
