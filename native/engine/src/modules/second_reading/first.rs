//! `sources/_second_reading_first.py`: the first engine (opening, choose,
//! make_action). Its geometry helpers are `core`'s (the same code), except
//! `traverse`'s separation (4 mm here).

use crate::geom::Path;
use crate::pyfloat::{self, cos, sin};
use crate::pyrandom::PyRandom;

use super::core::{self, add, by_id, clip_paths, cubic, describe, mul, normal, resample, Commitment, Passage};

pub fn opening(width: f64, height: f64, rng: &mut PyRandom) -> Result<Vec<Passage>, String> {
    let mut out = Vec::new();
    for (i, scale) in [0.38, 0.17].into_iter().enumerate() {
        let centre = (width * rng.uniform(0.28, 0.72), height * rng.uniform(0.3, 0.7));
        let angle = rng.uniform(-std::f64::consts::PI, std::f64::consts::PI);
        let along = (cos(angle), sin(angle));
        let across = normal(along);
        let length = pyfloat::min(width, height) * scale;
        let a = add(centre, mul(along, -length / 2.0));
        let d = add(centre, mul(along, length / 2.0));
        let b = add(add(a, mul(along, length * 0.3)), mul(across, length * 0.4));
        let c = add(add(a, mul(along, length * 0.7)), mul(across, -length * 0.23));
        let construction = if rng.random() < 0.5 { "angular" } else { "cubic" };
        let points = if construction == "angular" { vec![a, b, c, d] } else { cubic(a, b, c, d, 64) };
        let paths = clip_paths(&[Path::open(points)], width, height);
        out.push(describe(i as i64, paths, construction, "opening", vec![], vec![])?);
    }
    Ok(out)
}

const ACTIONS: [&str; 4] = ["extend", "echo", "traverse", "concentrate"];

pub fn choose(memory: &[Passage], recurrence: f64, persistence: f64, rng: &mut PyRandom) -> Commitment {
    let pool = core::pool(memory, rng);
    let mut target = if rng.random() < recurrence {
        let head = if pool.len() > 1 { &pool[..pool.len() - 1] } else { &pool[..] };
        &memory[head[rng.choice_index(head.len())]]
    } else {
        &memory[memory.len() - 1]
    };
    let mut action = ACTIONS[rng.choice_index(4)];
    if action == "concentrate" {
        while target.action == "concentrate" && !target.targets.is_empty() {
            target = by_id(memory, target.targets[0]);
        }
    }
    let mut targets = vec![target.id];
    if action == "traverse" {
        let candidates: Vec<&Passage> = pool.iter().map(|&i| &memory[i]).filter(|p| p.id != target.id).collect();
        if candidates.is_empty() {
            action = "extend";
        } else {
            targets.push(core::farthest(&candidates, target).id);
        }
    }
    let remaining = 2 + pyfloat::int(persistence * 3.0 + 0.5);
    let side = [-1, 1][rng.choice_index(2)];
    Commitment::new(action, targets, remaining, side)
}

pub fn make_action(c: &Commitment, memory: &[Passage], reach: f64, width: f64, height: f64,
                   rng: &mut PyRandom, boundary: Option<&str>) -> (Vec<Path>, &'static str) {
    let target = by_id(memory, c.target_ids[0]);
    let scale = pyfloat::min(width, height);
    let n = normal(target.direction);
    let iteration = (c.iteration + 1) as f64;
    let side = c.side as f64;
    let paths = match c.action {
        "echo" => {
            let offset = mul(n, side * (2.0 + reach * 9.0) * iteration);
            core::echo(target, offset, 1.0 + side * reach * 0.09 * iteration)
        }
        "extend" => core::extend(target, scale * (0.08 + 0.28 * reach), side * rng.uniform(0.25, 0.95)),
        "traverse" => {
            let other = by_id(memory, c.target_ids[1]);
            core::traverse(target, other, side * (0.08 + 0.3 * reach) * iteration, 4.0)
        }
        _ => core::concentrate(target, 0.25 + 0.5 * rng.random(), 0.25 + 0.45 * reach, 0.24 + 0.45 * reach, c.side),
    };
    let clipped = match boundary {
        Some(mode) => super::experiment::contain(&paths, width, height, mode),
        None => clip_paths(&paths, width, height),
    };
    (clipped.iter().take(6).map(|p| Path::open(resample(&p.points, 64))).collect(), target.construction)
}
