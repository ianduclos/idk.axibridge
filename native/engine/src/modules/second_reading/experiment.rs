//! `sources/_second_reading_experiment.py`: the shape readings (responsive,
//! shapes, relations) on the first engine's decisions, the boundary modes and
//! the whole-element fit.

use crate::geom::{Path, Pt};
use crate::pyfloat::{self, dist, sin};
use crate::pyrandom::PyRandom;

use super::core::{self, add, by_id, cubic, list_max, list_min, mul, normal, resample, sub, unit, Commitment, Passage};
use super::first;
use super::gestures::{articulated, follow};

/// `frame(width, height, boundary)`: (x, y, w, h)
pub fn frame(width: f64, height: f64, boundary: &str) -> (f64, f64, f64, f64) {
    if boundary == "fit" {
        (-width * 0.5, -height * 0.5, width * 2.0, height * 2.0)
    } else {
        (0.0, 0.0, width, height)
    }
}

/// `fit_transform(paths, width, height)` -> (scale, dx, dy): never enlarges.
pub fn fit_transform(paths: &[Path], width: f64, height: f64) -> (f64, f64, f64) {
    let pts = || paths.iter().flat_map(|p| p.points.iter());
    if pts().next().is_none() {
        return (1.0, 0.0, 0.0);
    }
    let (lo_x, hi_x) = (list_min(pts().map(|p| p.0)), list_max(pts().map(|p| p.0)));
    let (lo_y, hi_y) = (list_min(pts().map(|p| p.1)), list_max(pts().map(|p| p.1)));
    // min(1., a, b): the first smallest
    let scale = list_min([1.0, (width - 8.0) / pyfloat::max(1e-9, hi_x - lo_x), (height - 8.0) / pyfloat::max(1e-9, hi_y - lo_y)]);
    (scale, (width - scale * (lo_x + hi_x)) / 2.0, (height - scale * (lo_y + hi_y)) / 2.0)
}

pub fn transformed(paths: &[Path], t: (f64, f64, f64)) -> Vec<Path> {
    let (scale, dx, dy) = t;
    paths.iter().map(|p| Path::new(p.points.iter().map(|&(x, y)| (x * scale + dx, y * scale + dy)).collect(), p.filled)).collect()
}

fn bend(v: f64, size: f64) -> f64 {
    let value = size - (pyfloat::fmod(v, 2.0 * size) - size).abs();
    let margin = pyfloat::min(8.0, size * 0.08);
    if value < margin {
        return margin / 2.0 + value * value / (2.0 * margin);
    }
    if value > size - margin {
        let distance = size - value;
        return size - margin / 2.0 - distance * distance / (2.0 * margin);
    }
    value
}

/// `contain(paths, width, height, boundary)`: fold back inside ("contain"),
/// or clip to the work frame ("clip", "fit").
pub fn contain(paths: &[Path], width: f64, height: f64, boundary: &str) -> Vec<Path> {
    if boundary == "contain" {
        return paths.iter().map(|path| {
            let mut points = vec![path.points[0]];
            for w in path.points.windows(2) {
                let (a, b) = (w[0], w[1]);
                let count = (dist(a, b) / 2.0).ceil().max(1.0).min(256.0) as usize;
                points.extend((1..=count).map(|i| add(a, mul(sub(b, a), i as f64 / count as f64))));
            }
            Path::open(points.into_iter().map(|(x, y)| (bend(x, width), bend(y, height))).collect())
        }).collect();
    }
    let (x, y, w, h) = frame(width, height, boundary);
    // `-x` of the int 0 is the int 0: `x * 1 + 0` gives +0.0 where Rust's `-0.0` would keep -0.0.
    let shifted = transformed(paths, (1.0, 0.0 - x, 0.0 - y));
    transformed(&core::clip_paths(&shifted, w, h), (1.0, x, y))
}

/// The three shape readings' Controls the experiment reads.
pub struct Dials {
    pub recurrence: f64,
    pub persistence: f64,
    pub attention: f64,
    pub reach: f64,
    pub departure: f64,
    pub scale: f64,
}

pub fn choose(memory: &[Passage], k: &Dials, rng: &mut PyRandom, relational: bool) -> Commitment {
    if !relational {
        return first::choose(memory, k.recurrence, k.persistence, rng);
    }
    let mut c = first::choose(memory, k.attention, k.persistence, rng);
    if c.action == "traverse" {
        let target = by_id(memory, c.target_ids[0]);
        let others: Vec<&Passage> = memory.iter().filter(|p| p.id != target.id).collect();
        let key = |p: &Passage| {
            let dot = pyfloat::sum([p.direction.0 * target.direction.0, p.direction.1 * target.direction.1]);
            dist(p.centre, target.centre) * (0.35 + dot.abs())
        };
        let mut best = others[0];
        let mut best_k = key(best);
        for &p in &others[1..] {
            let kk = key(p);
            if kk > best_k {
                best = p;
                best_k = kk;
            }
        }
        c.target_ids = vec![target.id, best.id];
    }
    c
}

pub fn make_action(c: &mut Commitment, memory: &[Passage], k: &Dials, width: f64, height: f64,
                   rng: &mut PyRandom, boundary: &str, relational: bool) -> (Vec<Path>, &'static str) {
    let target = by_id(memory, c.target_ids[0]);
    let (reach, departure, scale) = (k.reach, k.departure, k.scale);
    let side = c.side as f64;
    let iteration = (c.iteration + 1) as f64;
    let extent = pyfloat::min(width, height) * (0.04 + 0.38 * scale) * rng.uniform(0.65, 1.35);
    let pi = std::f64::consts::PI;
    let mut paths = match c.action {
        "echo" => {
            let paths = core::echo(target, mul(normal(target.direction), side * (2.0 + reach * 9.0) * iteration),
                                   1.0 + side * departure * 0.18 * iteration);
            if departure != 0.0 {
                paths.iter().map(|path| {
                    let mut distances = vec![0.0f64];
                    for w in path.points.windows(2) {
                        let last = *distances.last().unwrap();
                        distances.push(last + dist(w[0], w[1]));
                    }
                    let total = *distances.last().unwrap();
                    Path::open(path.points.iter().zip(&distances).map(|(&point, &distance)| {
                        add(point, mul(target.direction,
                            sin(pi * distance / pyfloat::max(1e-9, total)) * departure * target.length * 0.12))
                    }).collect())
                }).collect()
            } else {
                paths
            }
        }
        "extend" => core::extend(target, extent, side * (0.12 + 0.85 * departure)),
        "traverse" => {
            let other = by_id(memory, c.target_ids[1]);
            let paths = core::traverse(target, other, side * (0.04 + 0.42 * departure) * iteration, 4.0);
            if relational {
                let pts = &paths[0].points;
                let (a, d) = (pts[0], pts[pts.len() - 1]);
                let delta = sub(d, a);
                let n = normal(unit(delta));
                let b = add(add(a, mul(delta, 0.18)), mul(n, side * extent));
                let e = add(add(a, mul(delta, 0.82)), mul(n, side * extent * (0.35 + 0.6 * departure)));
                vec![Path::open(cubic(a, b, e, d, 64))]
            } else {
                paths
            }
        }
        _ => core::concentrate(target, 0.25 + 0.5 * rng.random(), 0.15 + 0.45 * scale, 0.24 + 0.45 * reach, c.side),
    };
    if (c.action == "extend" || c.action == "traverse") && rng.random() < 0.16 {
        let guide: Vec<Pt> = paths[0].points.clone();
        paths = follow(&guide, rng, 0.3 + 0.5 * departure, c.action == "traverse", true);
        c.response = Some("wandering guide");
    } else {
        paths = paths.into_iter()
            .map(|p| if p.points.len() == 4 { articulated(&p.points, &[1]).remove(0) } else { p })
            .collect();
        c.response = if relational && c.action == "traverse" { Some("open interval") } else { None };
    }
    let mut paths = contain(&paths, width, height, boundary);
    paths.truncate(6);
    let per = 384 / paths.len().max(1);
    (paths.iter().map(|p| Path::open(resample(&p.points, per))).collect(), target.construction)
}
