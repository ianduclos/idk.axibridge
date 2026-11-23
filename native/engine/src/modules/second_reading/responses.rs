//! `sources/_second_reading_responses.py`: responses that use a passage's shape.

use crate::geom::{Path, Pt};
use crate::pyfloat::{self, cos, dist, hypot, sin};
use crate::pyrandom::PyRandom;

use super::core::{add, cubic, mul, normal, sub, unit, Passage};
use super::gestures::sampled;

/// `through(knots, corners)`: interpolating cubic runs; a corner interrupts the tangent.
pub fn through(knots: &[Pt], corners: &[usize]) -> Vec<Pt> {
    let mut result = vec![knots[0]];
    let n = knots.len();
    for i in 0..n - 1 {
        let (a, b) = (knots[i], knots[i + 1]);
        let incoming = sub(b, knots[i.saturating_sub(1)]);
        let outgoing = sub(knots[(n - 1).min(i + 2)], a);
        let chord = dist(a, b);
        let mut left = mul(unit(incoming), pyfloat::min(chord * 0.38, hypot(incoming.0, incoming.1) * 0.16));
        let mut right = mul(unit(outgoing), pyfloat::min(chord * 0.38, hypot(outgoing.0, outgoing.1) * 0.16));
        if corners.contains(&i) {
            left = mul(sub(b, a), 0.25);
        }
        if corners.contains(&(i + 1)) {
            right = mul(sub(b, a), 0.25);
        }
        result.extend(cubic(a, add(a, left), sub(b, right), b, 18).into_iter().skip(1));
    }
    result
}

/// A whole-passage relative: unequal scale and rotation, one shared map.
pub fn transfer(target: &Passage, reach: f64, side: i64, rng: &mut PyRandom) -> Vec<Path> {
    let pivot = target.endpoints[rng.randrange(target.endpoints.len() as i64) as usize];
    let side = side as f64;
    let angle = side * rng.uniform(0.3, 0.95);
    let small = rng.uniform(0.55, 0.8);
    let large = rng.uniform(1.2, 1.65);
    let mut size = [small, large][rng.choice_index(2)];
    size *= 0.8 + 0.5 * reach;
    let (along, across) = (target.direction, normal(target.direction));
    let stretch = rng.uniform(0.65, 1.6);
    let displacement = mul(across, side * (7.0 + reach * 20.0));
    let (cosine, sine) = (cos(angle), sin(angle));
    target.paths.iter().take(3)
        .map(|path| {
            Path::open(sampled(&path.points, 80).into_iter().map(|p| {
                let d = sub(p, pivot);
                let x = d.0 * along.0 + d.1 * along.1;
                let y = d.0 * across.0 + d.1 * across.1;
                let d = add(mul(along, x * size), mul(across, y * size * stretch));
                let rotated = (cosine * d.0 - sine * d.1, sine * d.0 + cosine * d.1);
                add(add(pivot, displacement), rotated)
            }).collect())
        })
        .collect()
}

pub fn depart(target: &Passage, extent: f64, side: i64, rng: &mut PyRandom) -> Vec<Path> {
    let profile = sampled(&target.spine().points, 9);
    let start = profile[8];
    let tangent = unit(sub(profile[8], profile[7]));
    let across = normal(tangent);
    let width = rng.uniform(0.18, 0.48) * extent * side as f64;
    let mut knots = vec![start, add(start, mul(tangent, extent * 0.25))];
    let source_origin = profile[0];
    let source_axis = unit(sub(profile[8], source_origin));
    let source_normal = normal(source_axis);
    let span = pyfloat::max(5.0, super::core::list_max(profile.iter().map(|&p| dist(p, source_origin))));
    let pi = std::f64::consts::PI;
    for j in [3usize, 5, 7, 8] {
        let t = j as f64 / 8.0;
        let d = sub(profile[j], source_origin);
        let shape = (d.0 * source_normal.0 + d.1 * source_normal.1) / span;
        let forward = extent * (t * 0.95 + 0.12 * sin(t * pi));
        let lateral = width * sin(t * pi * 1.35) + shape * extent * 0.85;
        knots.push(add(start, add(mul(tangent, forward), mul(across, lateral))));
    }
    let corners: Vec<usize> = if rng.random() < 0.4 { vec![rng.randrange2(2, 5) as usize] } else { vec![] };
    vec![Path::open(through(&knots, &corners))]
}

/// Borrow part of a contour, then return around a substantial open space.
pub fn surround(target: &Passage, reach: f64, side: i64, rng: &mut PyRandom) -> Vec<Path> {
    let spine = sampled(&target.spine().points, 13);
    let start = rng.randint(0, 3) as usize;
    let stop = rng.randint(9, 12) as usize;
    let (a, b) = (spine[start], spine[stop]);
    let axis = unit(sub(b, a));
    let across = mul(normal(axis), side as f64);
    let width = (12.0 + reach * 35.0) * rng.uniform(0.8, 1.5);
    let middle = spine[(start + stop) / 2];
    let k1 = spine[stop.min(start + 2)];
    let k2 = add(b, mul(across, width * 0.18));
    let k3 = add(add(b, mul(axis, width * 0.3)), mul(across, width));
    let k4 = add(middle, mul(across, width * rng.uniform(0.85, 1.65)));
    let k5 = add(add(a, mul(axis, -width * 0.25)), mul(across, width * 0.7));
    let k6 = add(a, mul(across, width * 0.18));
    let knots = [a, k1, k2, k3, k4, k5, k6];
    let corners: Vec<usize> = if rng.random() < 0.65 { vec![[2usize, 4, 5][rng.choice_index(3)]] } else { vec![] };
    vec![Path::open(through(&knots, &corners))]
}

pub fn bridge(first: &Passage, second: &Passage, reach: f64, side: i64, rng: &mut PyRandom) -> Vec<Path> {
    let ap = sampled(&first.spine().points, 9);
    let bp = sampled(&second.spine().points, 9);
    let a = ap[[0usize, 4, 8][rng.choice_index(3)]];
    let b = bp[[0usize, 4, 8][rng.choice_index(3)]];
    let axis = unit(sub(b, a));
    let across = mul(normal(axis), side as f64);
    let distance = dist(a, b);
    let bow = pyfloat::min(65.0, distance * (0.2 + reach * 0.45));
    let first_bend = sub(ap[4], mul(add(ap[0], ap[8]), 0.5));
    let second_bend = sub(bp[4], mul(add(bp[0], bp[8]), 0.5));
    let knots = [
        a,
        add(add(a, mul(sub(b, a), 0.23)), add(mul(across, bow), mul(first_bend, 0.45))),
        add(add(a, mul(sub(b, a), 0.7)), add(mul(across, bow * 0.55), mul(second_bend, 0.45))),
        b,
    ];
    vec![Path::open(through(&knots, &[]))]
}

/// One short dark assertion, made from six passes at pen-scale spacing.
pub fn insist(target: &Passage, rng: &mut PyRandom, position: Option<f64>) -> Vec<Path> {
    let spine = sampled(&target.spine().points, 65);
    let mut start = rng.randint(5, 40);
    let mut stop = 64.min(start + rng.randint(10, 22));
    if let Some(position) = position {
        let half = (stop - start) as f64 / 2.0;
        let centre = pyfloat::max(half, pyfloat::min(64.0 - half, position * 64.0));
        start = pyfloat::round(centre - half);
        stop = pyfloat::round(centre + half);
    }
    let interval = sampled(&spine[start as usize..=stop as usize], 48);
    let pi = std::f64::consts::PI;
    (0..6)
        .map(|k| {
            Path::open(interval.iter().enumerate().map(|(i, &p)| {
                let tangent = unit(sub(interval[47.min(i + 1)], interval[i.saturating_sub(1)]));
                let taper = 0.25 + 0.75 * sin(pi * i as f64 / 47.0);
                add(p, mul(normal(tangent), (k as f64 - 2.5) * 0.18 * taper))
            }).collect())
        })
        .collect()
}
