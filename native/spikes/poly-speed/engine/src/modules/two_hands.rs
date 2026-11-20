//! `two_hands` <- axibridge/sources/two_hands.py
//!
//! Two line-agents alternate marks, each perceiving the sheet so far. All
//! randomness is one CPython `random.Random(seed)` stream (`pyrandom`), so the
//! port must draw from it in exactly the Python order, including inside
//! conditional expressions (`x if rng.random() > a else y[rng.randrange(n)]`
//! draws the second number only on the else branch) and the lift-set
//! comprehension (`random()` first, `randrange` only when it passes).

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, max, min, sin};
use crate::pyrandom::PyRandom;
use crate::registry::SourceModule;
use std::f64::consts::{PI, TAU};

const STEP: f64 = 0.8;

pub struct TwoHandsParams {
    pub rounds: i64,
    pub agreeableness: f64,
    pub attention: f64,
    pub size: f64,
    pub draw: String,
    pub hands: [Hand; 2],
    pub seed: i64,
}

#[derive(Clone, Copy)]
pub struct Hand {
    pub curvature: f64,
    pub length: f64,
    pub lifts: f64,
    pub jitter: f64,
}

impl FromParams for TwoHandsParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let rounds = r.int("rounds", 14, ge_le(1.0, 60.0))?;
        let agreeableness = r.float("agreeableness", 0.7, ge_le(0.0, 1.0))?;
        let attention = r.float("attention", 0.4, ge_le(0.0, 1.0))?;
        let size = r.float("size", 150.0, ge_le(30.0, 280.0))?;
        let draw = r.choice("draw", "both", &["both", "hand_a", "hand_b"])?;
        let a = Hand {
            curvature: r.float("a_curvature", 0.25, ge_le(0.0, 1.0))?,
            length: r.float("a_length", 40.0, ge_le(5.0, 80.0))?,
            lifts: r.float("a_lifts", 0.2, ge_le(0.0, 1.0))?,
            jitter: r.float("a_jitter", 0.3, ge_le(0.0, 1.0))?,
        };
        let b = Hand {
            curvature: r.float("b_curvature", 0.7, ge_le(0.0, 1.0))?,
            length: r.float("b_length", 20.0, ge_le(5.0, 80.0))?,
            lifts: r.float("b_lifts", 0.45, ge_le(0.0, 1.0))?,
            jitter: r.float("b_jitter", 0.15, ge_le(0.0, 1.0))?,
        };
        let seed = r.int("seed", 0, ge_le(0.0, 99999.0))?;
        Ok(TwoHandsParams { rounds, agreeableness, attention, size, draw, hands: [a, b], seed })
    }
}

/// `_respond`: perceive the sheet, choose where and how to answer
fn respond(strokes: &[(usize, Vec<Pt>)], p: &TwoHandsParams, rng: &mut PyRandom) -> (Pt, f64) {
    if strokes.is_empty() {
        let x = p.size * (0.35 + 0.3 * rng.random());
        let y = p.size * (0.35 + 0.3 * rng.random());
        return ((x, y), rng.random() * TAU);
    }
    let focus = if rng.random() > p.attention {
        &strokes[strokes.len() - 1].1
    } else {
        let k = rng.randrange(strokes.len() as i64) as usize;
        &strokes[k].1
    };
    let i = rng.randrange(focus.len() as i64) as usize;
    let (fx, fy) = focus[i];
    let j0 = std::cmp::max(i as i64 - 2, 0) as usize;
    let j1 = std::cmp::min(i + 2, focus.len() - 1);
    let (tx, ty) = (focus[j1].0 - focus[j0].0, focus[j1].1 - focus[j0].1);
    let tangent = if tx != 0.0 || ty != 0.0 { ty.atan2(tx) } else { rng.random() * TAU };
    let agree = rng.random() < p.agreeableness;
    let side: f64 = if rng.random() < 0.5 { 1.0 } else { -1.0 };
    if agree && rng.random() < 0.4 {
        let (ex, ey) = focus[focus.len() - 1];
        let (ex2, ey2) = focus[std::cmp::max(focus.len() as i64 - 3, 0) as usize];
        let end_tan = if ex != ex2 || ey != ey2 { (ey - ey2).atan2(ex - ex2) } else { tangent };
        let gap = 1.5 + 3.0 * rng.random();
        let start = (ex + gap * cos(end_tan), ey + gap * sin(end_tan));
        return (start, end_tan + (rng.random() - 0.5) * 0.3);
    }
    if agree {
        let off = 3.0 + 5.0 * rng.random();
        let (nx, ny) = (-sin(tangent) * side, cos(tangent) * side);
        return ((fx + nx * off, fy + ny * off), tangent + (rng.random() - 0.5) * 0.4);
    }
    let heading = tangent + side * (PI / 2.0 + (rng.random() - 0.5) * 0.6);
    let back = 6.0 + 6.0 * rng.random();
    ((fx - back * cos(heading), fy - back * sin(heading)), heading)
}

/// `_mark`: one turn's stroke in the hand's character; lifts may split it
fn mark(hand: &Hand, start: Pt, mut heading: f64, size: f64, rng: &mut PyRandom) -> Vec<Vec<Pt>> {
    let clamp = |v: f64| min(max(v, 2.0), size - 2.0);
    let (mut x, mut y) = (clamp(start.0), clamp(start.1));
    let curl: f64 = if rng.random() < 0.5 { 1.0 } else { -1.0 };
    let phase = rng.random() * TAU;
    let n = std::cmp::max((hand.length / STEP).trunc() as i64, 3);
    let mut lift_at: Vec<i64> = Vec::with_capacity(2);
    for _ in 0..2 {
        if rng.random() < hand.lifts {
            lift_at.push(rng.randrange2(n / 4, n)); // n >= 3: Python // == Rust / here
        }
    }
    let mut pieces: Vec<Vec<Pt>> = vec![vec![(x, y)]];
    for i in 0..n {
        heading += hand.curvature * 0.16 * (0.5 * curl + 0.8 * sin(i as f64 * 0.07 + phase));
        heading += (rng.random() - 0.5) * 0.45 * hand.jitter;
        let mut nx = x + STEP * cos(heading);
        let mut ny = y + STEP * sin(heading);
        if !(2.0 <= nx && nx <= size - 2.0 && 2.0 <= ny && ny <= size - 2.0) {
            let to_c = (size / 2.0 - y).atan2(size / 2.0 - x);
            heading = to_c + (rng.random() - 0.5) * 0.8;
            nx = x + STEP * cos(heading);
            ny = y + STEP * sin(heading);
        }
        x = nx;
        y = ny;
        if lift_at.contains(&i) {
            x = min(max(x + 2.5 * cos(heading), 2.0), size - 2.0);
            y = min(max(y + 2.5 * sin(heading), 2.0), size - 2.0);
            pieces.push(vec![(x, y)]);
        } else {
            pieces.last_mut().unwrap().push((x, y));
        }
    }
    pieces.into_iter().filter(|p| p.len() >= 2).collect()
}

pub struct TwoHands;

impl SourceModule for TwoHands {
    type P = TwoHandsParams;
    const ID: &'static str = "two_hands";

    fn generate(p: &TwoHandsParams) -> PathDocument {
        let mut rng = PyRandom::new(p.seed as i128);
        let mut strokes: Vec<(usize, Vec<Pt>)> = Vec::new();
        for _ in 0..p.rounds {
            for who in 0..2 {
                let (start, heading) = respond(&strokes, p, &mut rng);
                let pieces = mark(&p.hands[who], start, heading, p.size, &mut rng);
                strokes.extend(pieces.into_iter().map(|q| (who, q)));
            }
        }
        let wanted: &[usize] = match p.draw.as_str() {
            "hand_a" => &[0],
            "hand_b" => &[1],
            _ => &[0, 1],
        };
        let paths = strokes
            .into_iter()
            .filter(|(who, pts)| wanted.contains(who) && pts.len() >= 2)
            .map(|(_, pts)| Path::open(pts))
            .collect();
        PathDocument {
            layers: vec![Layer::new(1, "two hands", "#26241f", paths)],
            width: Some(p.size),
            height: Some(p.size),
            source: format!("two_hands {}", p.draw),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn hand_filters_partition_the_conversation() {
        let both = TwoHands::generate(&TwoHandsParams::from_json(&json!({"seed": 5})).unwrap());
        let a = TwoHands::generate(&TwoHandsParams::from_json(&json!({"seed": 5, "draw": "hand_a"})).unwrap());
        let b = TwoHands::generate(&TwoHandsParams::from_json(&json!({"seed": 5, "draw": "hand_b"})).unwrap());
        assert_eq!(both.layers[0].paths.len(), a.layers[0].paths.len() + b.layers[0].paths.len());
        for path in &both.layers[0].paths {
            for &(x, y) in &path.points {
                assert!((2.0..=148.0).contains(&x) && (2.0..=148.0).contains(&y));
            }
        }
    }
}
