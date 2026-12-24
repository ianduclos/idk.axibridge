//! "Mould": a stain that starts somewhere in the shapes and spreads (`damp` and `drop` of
//! `tools/matter/r23_lead_fills.py`, after `r21_cover_3.py`, `r18_cover_10.py` `grow` and r18 a08).
//!
//! * **Damp** grows: from its starting spots through the shapes, faster along damp edges, slower where the paper is dry; a
//!   ring for every dry day, death in the oldest middle, and a few first small spots elsewhere.
//! * **One drop** soaks: each spot is the same drop, its colours come apart on the way out, and the shape cuts it. It does
//!   not go round corners.
//!
//! Both know which shapes belong together: with `crossing` 0 every shape is by itself, else shapes closer than that share
//! their stains. What has a length in the research drawing (rings, bands of colour) keeps its share of the spread.

use super::field::{arrival, blur, blur_in, inside, Dice, Given, Grid, Noise, Shore};
use super::marks::{clean, cut, mix, sig, twice, Cell, Hand, Last, Plate, Shapes};
use super::{Drawn, Params, Spot, INKS, LAG_TOP, MOST_SPOTS};
use crate::geom::Pt;
use std::cmp::Reverse;
use std::collections::BinaryHeap;
use std::sync::Arc;

/// The spread the damp mould of round 21 stopped at, mm: at it every length below is as in Python.
const DAMP: f64 = 96.0;
/// The reach of the largest drop of round 23, mm.
const DROP: f64 = 104.0;
const NONE: u16 = u16::MAX;

/// The shapes on coarse cells: which shape a cell is in, how deep, and which cells a stain can go through.
struct Ground {
    g: Grid,
    on: Vec<bool>,
    /// The shape (outer ring) of every cell, [`NONE`] outside.
    own: Vec<u16>,
    /// Shapes that share their stains have the same number here; the gaps they are bridged over too.
    group: Vec<u16>,
    /// Millimetres to the nearest outline, inside and outside.
    deep: Vec<f32>,
}

impl Ground {
    fn new(rings: &[Vec<Pt>], edge: &[Vec<Shore>], area: (f64, f64, f64, f64), crossing: f64) -> Ground {
        let e = crossing / 2.0 + 4.0;
        let wide = (area.0 - e, area.1 - e, area.2 + e, area.3 + e);
        let h = ((wide.2 - wide.0) * (wide.3 - wide.1) / 1.0e5).sqrt().clamp(0.5, 3.0);
        let g = Grid::over(wide, h);
        let on = inside(&g, rings);
        let flat: Vec<Shore> = edge.concat();
        let (deep, _) = arrival(&g, &flat);
        // Outer rings from the outside in, so that an island in a hole is a shape of its own.
        let within = |p: Pt, r: &[Pt]| (0..r.len()).filter(|k| crosses(p, r[*k], r[(k + 1) % r.len()])).count() % 2 == 1;
        let mid = |r: &[Pt]| ((r[0].0 + r[1].0) / 2.0, (r[0].1 + r[1].1) / 2.0);
        let mut outer: Vec<(usize, usize)> = (0..rings.len())
            .map(|i| (rings.iter().enumerate().filter(|(k, o)| *k != i && within(mid(&rings[i]), o)).count(), i))
            .filter(|(depth, _)| depth % 2 == 0)
            .collect();
        outer.sort_unstable();
        let mut own = vec![NONE; g.len()];
        for (_, i) in outer.iter().take(usize::from(NONE)) {
            for (o, _) in own.iter_mut().zip(inside(&g, std::slice::from_ref(&rings[*i]))).filter(|(_, is)| *is) {
                *o = *i as u16;
            }
        }
        own.iter_mut().zip(&on).filter(|(_, on)| !**on).for_each(|(o, _)| *o = NONE);
        let mut group = own.clone();
        if crossing > 0.0 {
            // Cells inside, and those in reach of an outline: what hangs together there is one group.
            let open: Vec<bool> = on.iter().zip(&deep).map(|(on, d)| *on || f64::from(*d) <= crossing / 2.0).collect();
            group.fill(NONE);
            let mut next = 0u16;
            for from in 0..g.len() {
                if !open[from] || group[from] != NONE || next == NONE {
                    continue;
                }
                let mut todo = vec![from];
                group[from] = next;
                while let Some(at) = todo.pop() {
                    for b in around(&g, at, &STEPS[..8]) {
                        if open[b.0] && group[b.0] == NONE {
                            group[b.0] = next;
                            todo.push(b.0);
                        }
                    }
                }
                next += 1;
            }
        }
        Ground { g, on, own, group, deep }
    }

    fn cell(&self, p: Pt) -> usize {
        let i = ((p.0 - self.g.x0) / self.g.h).clamp(0.0, (self.g.w - 1) as f64) as usize;
        let j = ((p.1 - self.g.y0) / self.g.h).clamp(0.0, (self.g.n - 1) as f64) as usize;
        j * self.g.w + i
    }

    /// The group of the shape at a place; a place in a cell whose middle is outside belongs to the cell beside it.
    fn at(&self, p: Pt) -> u16 {
        let at = self.cell(p);
        if self.group[at] != NONE {
            return self.group[at];
        }
        around(&self.g, at, &STEPS).map(|b| self.group[b.0]).find(|g| *g != NONE).unwrap_or(NONE)
    }

    fn mid(&self, at: usize) -> Pt {
        self.g.at(at % self.g.w, at / self.g.w)
    }
}

/// Whether the ray from `p` along +x crosses `a`-`b`.
fn crosses(p: Pt, a: Pt, b: Pt) -> bool {
    (a.1 > p.1) != (b.1 > p.1) && p.0 < a.0 + (b.0 - a.0) * (p.1 - a.1) / (b.1 - a.1)
}

/// The eight neighbours, then the eight a knight's move away: enough ways to go for a round front.
const STEPS: [(i64, i64); 16] = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1), (2, 1), (1, 2), (-1, 2), (-2, 1), (-2, -1), (-1, -2), (1, -2), (2, -1)];

fn around<'a>(g: &'a Grid, at: usize, steps: &'a [(i64, i64)]) -> impl Iterator<Item = (usize, (i64, i64))> + 'a {
    let (i, j) = ((at % g.w) as i64, (at / g.w) as i64);
    steps.iter().filter_map(move |(a, b)| {
        let (x, y) = (i + a, j + b);
        (x >= 0 && y >= 0 && x < g.w as i64 && y < g.n as i64).then(|| (y as usize * g.w + x as usize, (*a, *b)))
    })
}

/// When a stain from `seeds` (cell, start) arrives at every cell, and which one it was (`grow` of `r18_cover_10.py`):
/// the quickest way through cells of one group. `slow` is the time a millimetre takes.
fn grow(gr: &Ground, seeds: &[(usize, f64)], slow: &[f32]) -> (Vec<f32>, Vec<u16>) {
    let g = &gr.g;
    let mut t = vec![f32::INFINITY; g.len()];
    let mut who = vec![NONE; g.len()];
    let mut heap: BinaryHeap<Reverse<(u32, u32)>> = BinaryHeap::new();
    // Times are never negative, so their bits are in their order.
    for (k, (at, start)) in seeds.iter().enumerate() {
        let start = start.max(0.0) as f32;
        if start < t[*at] {
            t[*at] = start;
            who[*at] = k as u16;
            heap.push(Reverse((start.to_bits(), *at as u32)));
        }
    }
    while let Some(Reverse((bits, at))) = heap.pop() {
        let (now, at) = (f32::from_bits(bits), at as usize);
        if now > t[at] {
            continue;
        }
        for (to, (a, b)) in around(g, at, &STEPS) {
            if gr.group[to] != gr.group[at] {
                continue;
            }
            let len = (g.h * (a as f64).hypot(b as f64)) as f32;
            let mut cost = slow[at] + slow[to];
            let mut n = 2.0;
            if a.abs() + b.abs() == 3 {
                // The two cells a knight's move passes between: it may not jump over a gap.
                let w = g.w as i64;
                let (p, q) = (at as i64 + a / 2 + b / 2 * w, at as i64 + a.signum() + b.signum() * w);
                if gr.group[p as usize] != gr.group[at] || gr.group[q as usize] != gr.group[at] {
                    continue;
                }
                cost += slow[p as usize] + slow[q as usize];
                n = 4.0;
            }
            let then = now + len * cost / n;
            if then < t[to] {
                t[to] = then;
                who[to] = who[at];
                heap.push(Reverse((then.to_bits(), to as u32)));
            }
        }
    }
    (t, who)
}

/// How far a stain should get at first, mm: over about two thirds of the largest shape, so that some paper stays clean.
/// A drop goes straight out from its spot to all sides, a growth finds its way and leaves the dry places: so a drop less.
pub fn fitting(outlines: &[Vec<Pt>], bed: (f64, f64), preset: &str, most: f64) -> f64 {
    let (rings, b) = clean(outlines);
    let tight = cut(b, bed, 0.0);
    // The longest way across one shape on the bed.
    let long = rings
        .iter()
        .map(|r| r.iter().fold((f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY), |b, q| (b.0.min(q.0), b.1.min(q.1), b.2.max(q.0), b.3.max(q.1))))
        .map(|b| (b.2.min(tight.2) - b.0.max(tight.0)).max(0.0).hypot((b.3.min(tight.3) - b.1.max(tight.1)).max(0.0)))
        .fold(0.0, f64::max);
    (if preset == "drop" { 0.33 } else { 0.42 } * long).clamp(8.0, most).round()
}

/// Starting spots for these shapes: one in each, the largest first and oldest, to one side of its middle and never at its
/// edge. The same shapes and seed give the same spots.
pub fn places(outlines: &[Vec<Pt>], bed: (f64, f64), seed: i64) -> Vec<Spot> {
    let (rings, b) = clean(outlines);
    let tight = cut(b, bed, 0.0);
    if !(tight.2 > tight.0 && tight.3 > tight.1) {
        return Vec::new();
    }
    let edge = super::field::shore(&rings, 0.5, 4.0);
    let gr = Ground::new(&rings, &edge, tight, 0.0);
    let mut shapes: Vec<(usize, u16, f32)> = Vec::new();
    for ((own, d), at) in gr.own.iter().zip(&gr.deep).zip(0..) {
        let q = gr.mid(at);
        if *own == NONE || q.0 < 0.0 || q.1 < 0.0 || q.0 > bed.0 || q.1 > bed.1 {
            continue;
        }
        match shapes.iter_mut().find(|s| s.1 == *own) {
            Some(s) => (s.0, s.2) = (s.0 + 1, s.2.max(*d)),
            None => shapes.push((1, *own, *d)),
        }
    }
    shapes.sort_by_key(|s| (Reverse(s.0), s.1));
    // The lags of round 23's spots; the turns too.
    const LAGS: [f64; 5] = [0.0, 0.3, 0.15, 0.4, 0.22];
    const TURNS: [f64; 5] = [0.0, 0.9, -0.6, 2.1, -1.7];
    shapes
        .iter()
        .take(MOST_SPOTS)
        .enumerate()
        .map(|(k, (_, own, most))| {
            let mut dice = Dice::new(seed as u64 ^ 0x5907, k as u64);
            // Of the cells deep enough inside, the one furthest toward a side thrown at random, held back a little.
            let way = dice.unit() * std::f64::consts::TAU;
            let cells: Vec<Pt> = (0..gr.g.len()).filter(|at| gr.own[*at] == *own && gr.deep[*at] >= 0.55 * most).map(|at| gr.mid(at)).filter(|q| q.0 > 0.0 && q.1 > 0.0 && q.0 < bed.0 && q.1 < bed.1).collect();
            let along = |q: &Pt| q.0 * way.cos() + q.1 * way.sin();
            let mut order: Vec<usize> = (0..cells.len()).collect();
            order.sort_by(|a, b| along(&cells[*a]).total_cmp(&along(&cells[*b])));
            let at = order.get(((0.6 + 0.35 * dice.unit()) * order.len() as f64) as usize).map_or(gr.mid(0), |i| cells[*i]);
            Spot { at: tenth(at), lag: LAGS[k % 5], turn: TURNS[k % 5] }
        })
        .collect()
}

fn tenth(q: Pt) -> Pt {
    ((q.0 * 10.0).round() / 10.0, (q.1 * 10.0).round() / 10.0)
}

/// `spots` where they can start: one that lies outside every shape goes back inside the nearest one.
pub fn settle(spots: &[Spot], outlines: &[Vec<Pt>]) -> Vec<Spot> {
    let (rings, _) = clean(outlines);
    let is_in = |p: Pt| rings.iter().flat_map(|r| (0..r.len()).map(move |k| (r[k], r[(k + 1) % r.len()]))).filter(|(a, b)| crosses(p, *a, *b)).count() % 2 == 1;
    spots
        .iter()
        .map(|s| {
            if rings.is_empty() || is_in(s.at) {
                return *s;
            }
            let mut best = (f64::INFINITY, s.at, (0.0, 0.0));
            for (a, b) in rings.iter().flat_map(|r| (0..r.len()).map(move |k| (r[k], r[(k + 1) % r.len()]))) {
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                let u = (((s.at.0 - a.0) * dx + (s.at.1 - a.1) * dy) / (dx * dx + dy * dy).max(1e-12)).clamp(0.0, 1.0);
                let q = (a.0 + u * dx, a.1 + u * dy);
                let d = (s.at.0 - q.0).hypot(s.at.1 - q.1);
                if d < best.0 {
                    best = (d, q, (dx, dy));
                }
            }
            // A few millimetres in from the outline, across it or straight on, whichever way there is room.
            let (_, q, (dx, dy)) = best;
            let l = dx.hypot(dy).max(1e-9);
            let on = ((q.0 - s.at.0) / best.0.max(1e-9), (q.1 - s.at.1) / best.0.max(1e-9));
            let ways = [on, (-dy / l, dx / l), (dy / l, -dx / l)];
            let found = [6.0, 3.0, 1.5, 0.7, 0.3, 0.1].iter().flat_map(|r| ways.iter().map(move |w| (q.0 + r * w.0, q.1 + r * w.1))).find(|p| is_in(*p));
            Spot { at: found.unwrap_or(q), ..*s }
        })
        .collect()
}

pub fn run(outlines: &[Vec<Pt>], bed: (f64, f64), margin: f64, p: &Params, given: &Arc<Given>) -> Drawn {
    let widest = p.inks.iter().map(|i| i.width).fold(0.0, f64::max);
    let Some(plate) = Plate::new(outlines, bed, p.mark, widest) else { return Drawn::nothing(p.inks.len()) };
    // What hangs over the bed is a way for the stain too, as far as it can matter.
    let (_, b) = clean(outlines);
    static LAST: Last<Shapes, Ground> = Last::new();
    let a = cut(b, bed, 40.0);
    let gr = LAST.get((plate.rings.clone(), [a.0, a.1, a.2, a.3, p.crossing, 0.0]), || Ground::new(&plate.rings, &plate.edge, a, p.crossing));
    let spots = match &p.spots {
        Some(s) => settle(s, outlines),
        None => places(outlines, bed, p.seed),
    };
    let (cells, hands) = if p.preset == "drop" { drop(&plate, &gr, &spots, p, given) } else { damp(&plate, &gr, &spots, p, given) };
    plate.draw(&cells, &p.inks, &hands, p.mark, bed, margin, p.seed)
}

fn damp(plate: &Plate, gr: &Ground, spots: &[Spot], p: &Params, given: &Arc<Given>) -> (Vec<Cell>, Vec<Hand>) {
    let (g, seed, stop) = (&gr.g, p.seed * 64, p.spread);
    let s = (stop / DAMP) as f32;
    let tight = plate.tight;
    let far = (g.x0, g.y0, g.x0 + g.w as f64 * g.h, g.y0 + g.n as f64 * g.h);
    let ragged = p.ragged as f32;
    let make = |name: &str, area, mm, k, n| given.or(name, || Noise::new(area, mm, seed + k, n));
    // ---- how fast it goes where: a damp part of the paper and a dry one, lobes, and quicker along the edges.
    let ((wet, lobes), drying) = rayon::join(|| (make("wet", far, 150.0, 0, 2), make("lobes", far, 17.0, 4, 3)), || make("drying", far, 40.0, 10, 3));
    let mut damp: Vec<f32> = (0..g.len()).map(|at| gr.mid(at)).map(|q| wet.on(q, q)).collect();
    let (mut m, mut v, mut n) = (0f64, 0f64, 0f64);
    for d in damp.iter().zip(&gr.on).filter(|(_, on)| **on).map(|(d, _)| f64::from(*d)) {
        (m, v, n) = (m + d, v + d * d, n + 1.0);
    }
    let (m, n) = (m / n.max(1.0), n.max(1.0));
    // On a small shape the paper is nearly the same all over, and stays so.
    let sd = (v / n - m * m).max(0.0).sqrt().max(if given.is_empty() { 0.3 } else { 1e-6 });
    damp.iter_mut().for_each(|d| *d = ((f64::from(*d) - m) / sd) as f32);
    // A stain starts where it was wet: around a spot the paper is damp whatever it is elsewhere, so a spot put on dry paper
    // takes too. (Python's spots could land in the dry and stay dots.)
    let wetted = |q: Pt| if given.is_empty() { spots.iter().map(|s| (-((q.0 - s.at.0).powi(2) + (q.1 - s.at.1).powi(2)) / (0.35 * stop).powi(2)).exp()).fold(0.0, f64::max) as f32 * 2.4 } else { 0.0 };
    let dry: Vec<f32> = (0..g.len()).map(|at| (gr.mid(at), damp[at])).map(|(q, w)| sig((w + wetted(q) + 0.25 * drying.on(q, q) + 0.7) / 0.1)).collect();
    let even = ragged.min(1.0);
    let slow: Vec<f32> = (0..g.len())
        .map(|at| {
            if !gr.on[at] {
                return 2.5;      // over a gap: slowly
            }
            let q = gr.mid(at);
            let v = 0.8 * (0.5 * damp[at] * even + 0.42 * ragged * lobes.on(q, q) + 0.95 * (-(gr.deep[at] / 7.0).powi(2)).exp()).exp();
            1.0 / (v * (1.0 - even * 0.9 * (1.0 - dry[at])))
        })
        .collect();
    // ---- the old stains, and a few first small ones where the paper is damp.
    let oldest = spots.iter().map(|q| q.lag).fold(f64::INFINITY, f64::min);
    let mut seeds: Vec<(usize, f64)> = spots.iter().map(|q| (gr.cell(q.at), q.lag * stop)).collect();
    let mut old: Vec<f32> = spots.iter().map(|q| (1.0 - ((q.lag - oldest) / 0.05 - 0.4)).clamp(0.0, 1.0) as f32).collect();
    if given.is_empty() {
        let area = gr.on.iter().filter(|on| **on).count() as f64 * g.h * g.h;
        let k = f64::from(s);
        let many = (area / (5800.0 * k * k)).round().clamp(2.0, 24.0) as usize;
        let mut dice = Dice::new(seed as u64 ^ 0xF125, 0);
        for _ in 0..40 * many {
            let at = ((dice.unit() * g.len() as f64) as usize).min(g.len() - 1);
            let start = stop - (4.0 + 16.0 * dice.unit()) * k;
            if gr.on[at] && gr.deep[at] > 4.0 * s.min(1.0) && dry[at] > 0.5 {
                seeds.push((at, start));
            }
            if seeds.len() >= spots.len() + many {
                break;
            }
        }
    } else {
        seeds.extend(given.firsts.iter().map(|q| (gr.cell((q.0, q.1)), q.2)));
    }
    old.resize(seeds.len(), 0.0);
    // A spot on a cell just outside starts on the nearest one inside.
    for (at, _) in seeds.iter_mut().filter(|(at, _)| !gr.on[*at]) {
        if let Some(b) = around(g, *at, &STEPS).find(|b| gr.on[b.0]) {
            *at = b.0;
        }
    }
    let (t, who) = grow(gr, &seeds, &slow);
    // ---- its fields, soft: when it came, whose it is, and which way it went.
    let one: Vec<f32> = gr.on.iter().map(|o| f32::from(u8::from(*o))).collect();
    let top = (stop as f32) + 60.0 * s.max(0.3);
    let held: Vec<f32> = t.iter().map(|t| t.min(top)).collect();
    let aged: Vec<f32> = who.iter().map(|w| old.get(usize::from(*w)).copied().unwrap_or(0.0)).collect();
    let ((t, wide), aged) = rayon::join(|| (blur_in(g, &held, &one, 1.2 / g.h), blur_in(g, &held, &one, 1.8 / g.h)), || blur_in(g, &aged, &one, (4.0 * f64::from(s)).max(0.6) / g.h));
    let (mut c2, mut s2) = (vec![0f32; g.len()], vec![0f32; g.len()]);
    for at in (0..g.len()).filter(|at| gr.on[*at]) {
        let (i, j) = (at % g.w, at / g.w);
        let f = |i: usize, j: usize| wide[j.min(g.n - 1) * g.w + i.min(g.w - 1)];
        let (x, y) = (f(i + 1, j) - f(i.saturating_sub(1), j), f(i, j + 1) - f(i, j.saturating_sub(1)));
        let l2 = x * x + y * y;
        if l2 > 1e-10 {
            (c2[at], s2[at]) = ((x * x - y * y) / l2, 2.0 * x * y / l2);
        }
    }
    let (c2, s2) = rayon::join(|| blur(g, &c2, 0.7), || blur(g, &s2, 0.7));
    // ---- the four inks.
    let ((fine, mid), (big, (patchy, (base, twist)))) = rayon::join(
        || rayon::join(|| make("fine", tight, 7.0, 16, 3), || make("mid", tight, 26.0, 20, 3)),
        || (make("big", tight, 90.0, 24, 2), rayon::join(|| make("patchy", tight, 34.0, 28, 2), || (make("base", tight, 120.0, 32, 2), make("twist", tight, 22.0, 36, 2)))),
    );
    let rings = p.rings as f32;
    let lean = [0.3, 1.7, -0.4, 1.1];
    let first: Vec<u16> = {
        let mut seen: Vec<u16> = Vec::new();
        for o in gr.own.iter().filter(|o| **o != NONE) {
            if !seen.contains(o) {
                seen.push(*o);
            }
        }
        seen.sort_unstable();
        seen
    };
    let edge: [f32; INKS] = std::array::from_fn(|k| (0.9 * p.inks[k].width + 0.6) as f32);
    let days = [(21.0, 2.3, 0.85), (52.0, 3.0, 1.0)];
    let cells = plate.cells(|q, d, tan| {
        let (fine, mid, big) = (fine.on(q, q), mid.on(q, q), big.on(q, q) + if given.is_empty() { 0.6 } else { 0.0 });
        // Ages and times as they would be at the research drawing's spread.
        let t = g.sample(&t, q.0, q.1) / s;
        let age = DAMP as f32 - t;
        let inn = sig(age / 1.4);
        let aged = g.sample(&aged, q.0, q.1);
        let ring = rings * inn * aged * days.iter().map(|(at, w, k)| k * (-((t - at + 1.6 * mid) / w).powi(2)).exp()).sum::<f32>();
        let dead = sig((age - 72.0 - 12.0 * mid) / 7.0);
        let bare = (-((age + 2.5) / 2.2).powi(2)).exp();
        let grown = sig((age - 27.0 - 9.0 * mid) / 7.0) * (1.0 - 0.8 * dead) * (0.8 + 0.45 * fine).clamp(0.0, 1.3);
        let want = [
            ((0.56 + 0.14 * big + 0.1 * mid) * (1.0 - 0.3 * dead) - 0.5 * bare).max(0.26 * (1.0 - bare)) * (1.0 - 0.45 * inn * (1.0 - dead)),
            inn * (0.58 * (-((age - 11.0) / 17.0).powi(2)).exp() + 0.16) * (1.0 + 0.2 * mid) * (1.0 - 0.5 * grown) * (1.0 - 0.5 * dead),
            0.55 * inn * grown * (1.0 - 0.3 * ring.clamp(0.0, 1.0)),
            0.58 * ring * (0.72 + 0.5 * patchy.on(q, q)).clamp(0.12, 1.25) + 0.16 * inn * grown * sig((fine + 0.5 * mid - 0.95) / 0.3),
        ];
        let own = gr.own[gr.cell(q)];
        let base = 0.5 + 0.5 * base.on(q, q) + first.iter().position(|o| *o == own).map_or(0.0, |k| lean[k % 4]);
        let k = ring.clamp(0.0, 1.0) * 0.85;
        // Along the rings on a ring, else each its own way.
        let ((ca, sa), (cb, sb)) = ((-g.sample(&c2, q.0, q.1), -g.sample(&s2, q.0, q.1)), twice(base + 0.7 * twist.on(q, q)));
        let turn = 0.5 * (k * sa + (1.0 - k) * sb).atan2(k * ca + (1.0 - k) * cb);
        let mut c = Cell::default();
        for i in 0..INKS {
            let y = want[i].clamp(0.0, 1.05);
            c.0[i] = if y > 0.08 { y } else { 0.0 };
            (c.1[i], c.2[i]) = twice(match tan.filter(|_| d < edge[i]) {
                Some(a) => a,
                None if i == 0 => base,
                None => turn,
            });
        }
        c
    });
    let hand = |long, turn, tries, width, reach| Hand { long, turn, tries, width, off: 0.15 + 0.02 * width, reach: Some(reach) };
    (cells, vec![hand((9.0, 40.0), 0.08, 1.0, 3.0, 3.0), hand((3.5, 11.0), 0.22, 1.6, 2.0, 2.3), hand((3.0, 9.0), 0.25, 2.0, 1.5, 1.9), hand((2.0, 8.0), 0.2, 3.6, 0.7, 1.3)])
}

fn drop(plate: &Plate, gr: &Ground, spots: &[Spot], p: &Params, given: &Arc<Given>) -> (Vec<Cell>, Vec<Hand>) {
    let (tight, seed) = (plate.tight, p.seed * 64);
    // The noise is the drop's own: it lies around the spot and turns with it, so a drop dragged keeps its form.
    let corners = [(tight.0, tight.1), (tight.2, tight.1), (tight.0, tight.3), (tight.2, tight.3)];
    let all = spots.iter().flat_map(|s| corners.iter().map(move |c| (c.0 - s.at.0).hypot(c.1 - s.at.1))).fold(1.0, f64::max);
    let near = all.min(1.7 * p.spread + 10.0);
    let around = |r: f64| (-r, -r, r, r);
    let make = |name: &str, r: f64, mm, k, n| given.or(name, || Noise::new(around(r), mm, seed + k, n));
    let sheet = || (0..21 * 15).map(|k| (f64::from(k % 21) * 28.0 - 280.0, f64::from(k / 21) * 28.0 - 196.0)).filter(|q| q.0.abs().max(q.1.abs()) < near);
    let ((front, side), (cloud, (paper, base))) = rayon::join(
        || (make("front", all, 60.0, 0, 3).level(sheet(), 0.2), make("side", near, 70.0, 4, 2).level(sheet(), 0.6)),
        || rayon::join(|| make("cloud", near, 24.0, 8, 4), || (make("paper", all, 60.0, 12, 3).level(sheet(), 0.15), given.or("base", || Noise::new(tight, 120.0, seed + 16, 2)))),
    );
    let ripple = given.or("ripple", || Noise::grain(around(1.5 * near), (2.2, 26.0), seed + 20));
    let ragged = p.ragged as f32;
    let rings = p.rings as f32;
    let reach: Vec<f64> = spots.iter().map(|s| (p.spread * (1.0 - s.lag.min(LAG_TOP))).max(1.0)).collect();
    let group: Vec<u16> = spots.iter().map(|s| gr.at(s.at)).collect();
    // The ground never gets so thin that it falls into single marks (on the sheet that was judged it did not).
    let ground = |at: Pt, q: Pt| 0.6 + 0.16 * paper.on(at, q).max(if given.is_empty() { -0.6 } else { -9.0 });
    // The middle of the research sheet, which its fields were turned about.
    let sheet_at = |u: f64, v: f64| (u + 297.0, v + 210.0);
    // How far out in the drop a place is, mm, as the drop sees it.
    let out = |s: &Spot, q: Pt| {
        let (dx, dy) = (q.0 - s.at.0, q.1 - s.at.1);
        let (sn, cs) = s.turn.sin_cos();
        let (u, v) = (cs * dx + sn * dy, -sn * dx + cs * dy);
        let n = front.on(sheet_at(u, v), (u, v));
        // Its grain lay at half a radian on the sheet.
        let (sa, ca) = 0.5f64.sin_cos();
        let r = if (u * u + v * v).sqrt() < 1.5 * near { ripple.on(sheet_at(u, v), (u * ca + v * sa, -u * sa + v * ca)) } else { 0.0 };
        ((u * 0.86).hypot(v) as f32 * (1.0 + 0.2 * ragged * n).max(0.2) + 2.2 * ragged * r, n, (u, v))
    };
    let cells = plate.cells(|q, _, _| {
        let own = gr.at(q);
        let mut best: Option<(f32, usize, f32, f32, Pt)> = None;
        for (k, s) in spots.iter().enumerate().filter(|(k, _)| group[*k] == own && own != NONE) {
            let (d, n, uv) = out(s, q);
            let f = d / reach[k] as f32;
            if best.is_none_or(|b| f < b.0) {
                best = Some((f, k, d, n, uv));
            }
        }
        let base = 0.5 + 0.5 * base.on(q, q);
        let (want, dir) = match best {
            None => ([ground(q, q), 0.0, 0.0], base),
            Some((f, k, d, n, (u, v))) => {
                let at = sheet_at(u, v);
                let r = reach[k] as f32;
                // Lines keep their width down to small drops, then narrow with them.
                let fine = (r / DROP as f32).sqrt().clamp(0.4, 1.0);
                let tide = |t: f32, w: f32| if d < t * r + 0.5 * w * fine { (-((d - t * r) / (w * fine)).powi(2)).exp() * rings } else { 0.0 };
                let inn = sig((1.0 - f) / 0.012);
                let ground = ground(at, (u, v));
                if f > 1.6 {
                    ([ground, 0.0, 0.0], base + spots[k].turn as f32 + 0.15 * n)
                } else {
                    let side = 0.62 + 0.38 * (1.5 * side.on(at, (u, v))).tanh();
                    let halo = inn * (0.34 + 0.44 * (-((f - 0.78) / 0.3).powi(2)).exp() * side) + 0.55 * tide(1.0, 2.6) * side;
                    let core = inn * (0.86 * (-((f - 0.06).max(0.0) / 0.46).powi(2)).exp() * (0.8 + 0.25 * cloud.on(at, (u, v))) + 0.1) + 0.34 * tide(0.66, 3.0) * (1.3 - side) + 0.3 * tide(1.0, 1.3);
                    let ground = ground - 0.16 * inn * side * sig((0.9 - f) / 0.1);
                    let mut dir = base + spots[k].turn as f32 + 0.15 * n;
                    if f < 1.1 {
                        const E: f64 = 1.5;
                        let s = &spots[k];
                        let dx = out(s, (q.0 + E, q.1)).0 - out(s, (q.0 - E, q.1)).0;
                        let dy = out(s, (q.0, q.1 + E)).0 - out(s, (q.0, q.1 - E)).0;
                        let near = (-((f - 1.0).abs() / 0.06).powi(2)).exp() + (-((f - 0.66).abs() / 0.05).powi(2)).exp();
                        dir = mix(dir, dy.atan2(dx) + std::f32::consts::FRAC_PI_2, (0.25 + near * rings.min(1.0)).clamp(0.0, 1.0));
                    }
                    ([ground, halo, core], dir)
                }
            }
        };
        let mut c = Cell::default();
        for i in 0..3 {
            c.0[i] = want[i].clamp(0.0, 1.3);
            (c.1[i], c.2[i]) = twice(dir);
        }
        c
    });
    let hand = |long, width| Hand { long, turn: 0.16, tries: 1.05, width, off: 0.3, reach: None };
    (cells, vec![hand((16.0, 90.0), 1.5), hand((9.0, 60.0), 1.0), hand((5.0, 34.0), 0.5)])
}

#[cfg(test)]
mod tests {
    use super::*;

    fn square(x: f64, y: f64, s: f64) -> Vec<Pt> {
        vec![(x, y), (x + s, y), (x + s, y + s), (x, y + s), (x, y)]
    }

    #[test]
    fn a_stain_gets_over_a_gap_only_when_it_may() {
        let rings: Vec<Vec<Pt>> = [square(10.0, 10.0, 40.0), square(56.0, 10.0, 40.0)].iter().map(|r| r[..4].to_vec()).collect();
        let edge = super::super::field::shore(&rings, 0.5, 4.0);
        let right = |crossing: f64| {
            let gr = Ground::new(&rings, &edge, (10.0, 10.0, 96.0, 50.0), crossing);
            let (t, _) = grow(&gr, &[(gr.cell((30.0, 30.0)), 0.0)], &vec![1.0; gr.g.len()]);
            assert!((t[gr.cell((45.0, 30.0))] - 15.0).abs() < 1.5);
            (t[gr.cell((70.0, 30.0))], gr.at((30.0, 30.0)) == gr.at((70.0, 30.0)))
        };
        assert_eq!(right(0.0), (f32::INFINITY, false));
        assert_eq!(right(4.0), (f32::INFINITY, false), "a gap of 6 mm is wider than 4");
        let (t, one) = right(8.0);
        assert!(one && (t - 40.0).abs() < 3.0, "{t}");
    }

    #[test]
    fn spots_start_inside_and_go_back_inside() {
        let rings = [square(20.0, 20.0, 60.0), square(35.0, 35.0, 30.0), square(150.0, 20.0, 12.0)];
        let ok = |s: &Spot| settle(&[*s], &rings)[0] == *s;
        for seed in 0..30 {
            let spots = places(&rings, (300.0, 218.0), seed);
            assert_eq!((spots.len(), spots[0].lag), (2, 0.0));
            assert!(spots.iter().all(ok), "{spots:?}");
        }
        let away = |x: f64, y: f64| settle(&[Spot { at: (x, y), lag: 0.3, turn: 1.0 }], &rings)[0];
        for (x, y) in [(0.0, 0.0), (50.0, 50.0), (140.0, 25.0), (400.0, 300.0), (20.0, 19.0)] {
            let s = away(x, y);
            assert!(ok(&s) && s.lag == 0.3, "{x}, {y} -> {s:?}");
        }
        assert!(away(140.0, 25.0).at.0 > 150.0, "the nearest shape");
        assert!(places(&[], (300.0, 218.0), 1).is_empty());
    }

    #[test]
    fn a_wide_shape_keeps_some_clean_paper_at_first() {
        assert!((30.0..60.0).contains(&fitting(&[square(20.0, 20.0, 80.0)], (300.0, 218.0), "damp", 96.0)));
        assert_eq!(fitting(&[square(0.0, 0.0, 400.0)], (594.0, 420.0), "drop", 96.0), 96.0);
    }
}
