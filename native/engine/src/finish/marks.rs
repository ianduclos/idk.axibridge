//! What the finishes share: the outlines made clean, the two ways of laying marks on a tone, and cutting them at the bed.

use super::field::{inside, near, shore, Dice, Grid, Shore};
use super::{Drawn, Ink};
use crate::geom::Pt;
use rayon::prelude::*;
use std::sync::{Arc, Mutex};

/// Between a mark's own edge and the outline, mm: what simplifying and rounding a mark can move it.
pub const CLEAR: f64 = 0.035;
/// Most places tried for one ink, whatever the area and the pens.
pub const MOST_TRIES: f64 = 8.0e6;
/// Most marks one ink lays: hours of plotting, and what keeps a hair-fine pen on a whole A2 sheet from filling the
/// memory (without it the bounds allow 2.5 million marks). Reached, the ink stays as thin as it got, evenly.
pub const MOST_MARKS: usize = 60_000;
/// Between two points of the outline, mm.
const STEP: f64 = 0.5;
/// Most cells of the fine grid: a very large bed is computed on larger cells.
pub const MOST_CELLS: f64 = 3.0e6;

pub fn sig(x: f32) -> f32 {
    1.0 / (1.0 + (-x.clamp(-40.0, 40.0)).exp())
}

/// What one ink should lay (1 = a closed surface) and twice the direction of its marks, per cell.
pub struct Tone {
    pub want: Vec<f32>,
    pub c: Vec<f32>,
    pub s: Vec<f32>,
}

/// The outlines a finish works with: closed rings without the repeated point, and the part of the paper they cover.
/// Left out: rings with a coordinate that is no number, and those of fewer than three points.
pub fn clean(outlines: &[Vec<Pt>]) -> (Vec<Vec<Pt>>, (f64, f64, f64, f64)) {
    let rings: Vec<Vec<Pt>> = outlines
        .iter()
        .filter(|r| r.iter().all(|q| q.0.is_finite() && q.1.is_finite()))
        .map(|r| if r.len() > 1 && r.first() == r.last() { r[..r.len() - 1].to_vec() } else { r.clone() })
        .filter(|r| r.len() >= 3)
        .collect();
    let mut b = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    for q in rings.iter().flatten() {
        b = (b.0.min(q.0), b.1.min(q.1), b.2.max(q.0), b.3.max(q.1));
    }
    (rings, b)
}

/// `b` held to the bed and `e` mm around it.
pub fn cut(b: (f64, f64, f64, f64), bed: (f64, f64), e: f64) -> (f64, f64, f64, f64) {
    (b.0.max(-e), b.1.max(-e), b.2.min(bed.0 + e), b.3.min(bed.1 + e))
}

/// The last thing made, for as long as it is asked for with the same key. While a dial or a spot is dragged the shapes
/// stay, and what is measured on them alone (distances, which shape is where) need not be measured again.
pub struct Last<K, V>(Mutex<Option<(K, Arc<V>)>>);

impl<K: PartialEq, V> Last<K, V> {
    pub const fn new() -> Self {
        Last(Mutex::new(None))
    }
    pub fn get(&self, key: K, make: impl FnOnce() -> V) -> Arc<V> {
        // (A panic elsewhere leaves nothing half made here.)
        let held = |l: &Mutex<Option<(K, Arc<V>)>>| l.lock().unwrap_or_else(std::sync::PoisonError::into_inner).as_ref().filter(|(k, _)| *k == key).map(|(_, v)| v.clone());
        if let Some(v) = held(&self.0) {
            return v;
        }
        let v = Arc::new(make());
        *self.0.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some((key, v.clone()));
        v
    }
}

/// The outlines and the numbers a thing was made from.
pub type Shapes = (Vec<Vec<Pt>>, [f64; 6]);

/// The fine cells over the shapes, on which tones are decided and marks laid.
pub struct Plate {
    pub rings: Vec<Vec<Pt>>,
    pub edge: Vec<Vec<Shore>>,
    pub tight: (f64, f64, f64, f64),
    pub g: Grid,
    pub on: Vec<bool>,
    /// Millimetres to the outline (up to a few), and which way the outside is there.
    pub dist: Vec<f32>,
    pub face: Vec<(f32, f32)>,
}

/// The outline's points with its own corners among them. [`shore`] puts its points between the corners, and a line from
/// one to the next cuts a corner off: marks measured from that would lap over it by a tenth of a millimetre.
fn cornered(rings: &[Vec<Pt>], edge: &[Vec<Shore>]) -> Vec<Vec<Shore>> {
    rings
        .iter()
        .zip(edge)
        .map(|(r, points)| {
            let mut out = Vec::with_capacity(points.len() + r.len());
            let mut points = points.iter();
            for k in 0..r.len() {
                let (a, b) = (r[k], r[(k + 1) % r.len()]);
                let len = (b.0 - a.0).hypot(b.1 - a.1);
                // As `shore` counts them.
                if len < 1e-9 {
                    continue;
                }
                let mut here = points.by_ref().take((len / STEP).ceil() as usize).peekable();
                if let Some(first) = here.peek() {
                    out.push(Shore { p: a, ..**first });
                }
                out.extend(here.copied());
            }
            out
        })
        .collect()
}

/// Per ink of one cell: how much it lays, and twice the direction of its marks (cosine, sine).
pub type Cell = ([f32; 4], [f32; 4], [f32; 4]);

impl Plate {
    /// `None` when no shape reaches the bed.
    pub fn new(outlines: &[Vec<Pt>], bed: (f64, f64), size: f64, widest: f64) -> Option<Arc<Plate>> {
        static LAST: Last<Shapes, Option<Arc<Plate>>> = Last::new();
        let (rings, b) = clean(outlines);
        let key = (rings.clone(), [bed.0, bed.1, size, widest, 0.0, 0.0]);
        LAST.get(key, || Plate::over(rings, b, bed, size, widest).map(Arc::new)).as_ref().clone()
    }

    fn over(rings: Vec<Vec<Pt>>, b: (f64, f64, f64, f64), bed: (f64, f64), size: f64, widest: f64) -> Option<Plate> {
        let tight = cut(b, bed, 1.0);
        if !(tight.2 > tight.0 && tight.3 > tight.1) {
            return None;
        }
        let area = (tight.2 - tight.0) * (tight.3 - tight.1);
        let g = Grid::over(tight, (0.5 * size.clamp(0.4, 1.0)).max((area / MOST_CELLS).sqrt()));
        let edge = shore(&rings, STEP, 4.0);
        let on = inside(&g, &rings);
        let (dist, face) = near(&g, &on, &cornered(&rings, &edge), (0.9 * widest + 0.6).max(3.5) + 2.0 * g.h);
        Some(Plate { rings, edge, tight, g, on, dist, face })
    }

    /// `f(place, millimetres to the outline, direction of the outline there)` for every cell inside the shapes.
    pub fn cells(&self, f: impl Fn(Pt, f32, Option<f32>) -> Cell + Sync) -> Vec<Cell> {
        let mut out = vec![Cell::default(); self.g.len()];
        out.par_chunks_mut(self.g.w).enumerate().for_each(|(j, row)| {
            for (i, c) in row.iter_mut().enumerate() {
                let at = j * self.g.w + i;
                if self.on[at] {
                    let o = self.face[at];
                    *c = f(self.g.at(i, j), self.dist[at], (o != (0.0, 0.0)).then(|| o.1.atan2(o.0) + std::f32::consts::FRAC_PI_2));
                }
            }
        });
        out
    }

    /// The marks of every ink, held `margin` inside the bed.
    pub fn draw(&self, cells: &[Cell], inks: &[Ink], hands: &[Hand], size: f64, bed: (f64, f64), margin: f64, seed: i64) -> Drawn {
        let small = size.clamp(0.4, 1.0);
        let inks = inks
            .par_iter()
            .zip(hands)
            .enumerate()
            .map(|(k, (ink, hand))| {
                let w = ink.width;
                // Between its cells the distance reads a little too large around a corner.
                let near = CLEAR + (self.g.h * self.g.h / (4.0 * w)).min(0.12);
                let off = (0.5 * w + hand.off.max(near)) as f32;
                let tone = Tone {
                    want: cells.iter().zip(&self.dist).map(|(c, d)| if *d <= off { 0.0 } else { c.0[k] }).collect(),
                    c: cells.iter().map(|c| c.1[k]).collect(),
                    s: cells.iter().map(|c| c.2[k]).collect(),
                };
                let area = self.g.len() as f64 * self.g.h * self.g.h;
                let tries = (hand.tries * area * (hand.width / w).clamp(0.5, 12.0) / size).min(MOST_TRIES) as usize;
                let long = (hand.long.0 * size, hand.long.1 * size);
                let seed = seed as u64 * 8 + k as u64;
                let marks = match hand.reach {
                    Some(r) => walk(&self.g, &tone, &self.dist, w, near, tries, long, hand.turn, 0.6 * small, (r * size).max(0.6 * w), seed),
                    None => lay(&self.g, &tone, &self.dist, w, near, tries, long, hand.turn, 0.45 * small, seed),
                };
                let e = margin + w / 2.0;
                marks.iter().flat_map(|m| crop(&simplify(m, 0.03), (e, e, bed.0 - e, bed.1 - e))).collect()
            })
            .collect();
        Drawn { inks }
    }
}

/// How one ink is laid: least and most length (mm on an A2 sheet), how much a mark wanders, places tried per mm2 with a
/// pen of `width`, and how far a mark's own edge stays from the outline. With `reach` (mm its ink is counted over) a mark
/// is laid by [`walk`], without by [`lay`].
pub struct Hand {
    pub long: (f64, f64),
    pub turn: f64,
    pub tries: f64,
    pub width: f64,
    pub off: f64,
    pub reach: Option<f64>,
}

/// Twice an angle, as a cosine and a sine.
pub fn twice(a: f32) -> (f32, f32) {
    let (s, c) = (2.0 * a).sin_cos();
    (c, s)
}

/// Between two directions without heads or tails: `k` 0 is `a`, 1 is `b` (`mix` of `r17_cover_paint.py`).
pub fn mix(a: f32, b: f32, k: f32) -> f32 {
    let ((ca, sa), (cb, sb)) = (twice(a), twice(b));
    0.5 * ((1.0 - k) * sa + k * sb).atan2((1.0 - k) * ca + k * cb)
}

/// Paint made of marks (`_lay` of `r17_cover_paint.py`): marks start where most is still missing, wander a little on
/// their own, and lie as close as the tone asks, over one another where it asks for more than one layer. A mark's ink is
/// counted just under it, so a light tone is a patch with gaps, not marks spread evenly ([`walk`] does that).
#[allow(clippy::too_many_arguments)]
pub fn lay(g: &Grid, tone: &Tone, dist: &[f32], w: f64, off: f64, n: usize, (lo, hi): (f64, f64), turn: f64, ds: f64, seed: u64) -> Vec<Vec<Pt>> {
    const MISSING: f32 = 0.3;
    let h = g.h;
    let r = ((w / 2.0 + 0.25) / h).ceil().max(1.0) as i64;
    let mut kernel: Vec<f32> = Vec::new();
    for v in -r..=r {
        for u in -r..=r {
            kernel.push((-((u * u + v * v) as f64) / (0.5 * (r * r) as f64 + 0.3)).exp() as f32);
        }
    }
    let k = (1.05 * w * ds / (h * h)) as f32 / kernel.iter().sum::<f32>();
    kernel.iter_mut().for_each(|v| *v *= k);
    // The wandering is counted in steps of 0.45 mm; smaller steps wander less each.
    let step = (ds / 0.45).sqrt();
    let clear = (0.5 * w + off) as f32;
    let (gw, gn) = (g.w as f64, g.n as f64);
    let mut laid = vec![0f32; g.len()];
    let mut out: Vec<Vec<Pt>> = Vec::new();
    let mut side: [Vec<(Pt, usize)>; 2] = Default::default();
    for t in 0..n {
        if out.len() >= MOST_MARKS {
            break;
        }
        let mut dice = Dice::new(seed, t as u64);
        let (u, v) = (dice.unit() * gw, dice.unit() * gn);
        let at = v as usize * g.w + u as usize;
        if tone.want[at] < 0.02 || tone.want[at] - laid[at] < MISSING {
            continue;
        }
        let len = lo + (hi - lo) * dice.unit().powi(2);
        let first = dice.normal() * turn * 0.6;
        for (q, pts) in side.iter_mut().enumerate() {
            pts.clear();
            let (mut x, mut y) = (g.x0 + u * h, g.y0 + v * h);
            let a = 0.5 * f64::from(tone.s[at]).atan2(f64::from(tone.c[at]));
            let sign = if q == 0 { 1.0 } else { -1.0 };
            let (mut px, mut py) = (sign * a.cos(), sign * a.sin());
            let (mut dev, mut bend, mut d) = (first, dice.normal() * turn * 0.06, 0.0);
            while d < len / 2.0 {
                let (i, j) = ((x - g.x0) / h, (y - g.y0) / h);
                if i < 0.0 || j < 0.0 || i >= gw || j >= gn {
                    break;
                }
                let at = j as usize * g.w + i as usize;
                if (d > 0.0 && tone.want[at] - laid[at] < MISSING * 0.35) || g.sample(dist, x, y) < clear {
                    break;
                }
                pts.push(((x, y), at));
                bend = bend * 0.96 + dice.normal() * turn * 0.02 * step;
                dev = (dev + bend * ds / 0.45) * 0.985;
                let (c, s) = (f64::from(tone.c[at]), f64::from(tone.s[at]));
                let mut cx = ((1.0 + c) * 0.5).max(0.0).sqrt();
                let mut cy = ((1.0 - c) * 0.5).max(0.0).sqrt().copysign(s);
                if cx * px + cy * py < 0.0 {
                    (cx, cy) = (-cx, -cy);
                }
                (px, py) = (cx, cy);
                let (sn, cs) = dev.sin_cos();
                x += (cx * cs - cy * sn) * ds;
                y += (cx * sn + cy * cs) * ds;
                d += ds;
            }
        }
        let count = side[0].len() + side[1].len().saturating_sub(1);
        if (count as f64) * ds < lo * 0.5 || count < 3 {
            continue;
        }
        let all: Vec<(Pt, usize)> = side[1].iter().skip(1).rev().chain(side[0].iter()).copied().collect();
        for (_, at) in &all {
            ink(g, &mut laid, *at, r, &kernel);
        }
        out.push(all.into_iter().map(|(p, _)| p).collect());
    }
    out
}

/// Adds one step's ink to what is laid.
#[inline]
fn ink(g: &Grid, laid: &mut [f32], at: usize, r: i64, kernel: &[f32]) {
    let span = (2 * r + 1) as usize;
    let (i, j) = ((at % g.w) as i64, (at / g.w) as i64);
    let (i0, i1) = ((i - r).max(0), (i + r).min(g.w as i64 - 1));
    for q in (j - r).max(0)..=(j + r).min(g.n as i64 - 1) {
        let row = &mut laid[q as usize * g.w + i0 as usize..=q as usize * g.w + i1 as usize];
        let from = (q - j + r) as usize * span + (i0 - i + r) as usize;
        row.iter_mut().zip(&kernel[from..]).for_each(|(l, k)| *l += k);
    }
}

/// Lays marks where their ink is still missing: a mark follows the direction both ways from a place thrown at random,
/// and ends where enough is laid already. Its ink is counted over a wide surrounding, so a light tone means marks far
/// apart, not a patch of full ones. Its own edge stays `off` mm inside the outline.
#[allow(clippy::too_many_arguments)]
pub fn walk(g: &Grid, tone: &Tone, dist: &[f32], w: f64, off: f64, n: usize, (lo, hi): (f64, f64), turn: f64, ds: f64, reach: f64, seed: u64) -> Vec<Vec<Pt>> {
    let h = g.h;
    let r = (reach / h).ceil() as i64;
    let mut kernel: Vec<f32> = Vec::new();
    for v in -r..=r {
        for u in -r..=r {
            let q = (u * u + v * v) as f64;
            kernel.push(if q <= (r * r) as f64 { (-q / (0.32 * (r * r) as f64 + 0.3)).exp() as f32 } else { 0.0 });
        }
    }
    let k = (w * ds / (h * h)) as f32 / kernel.iter().sum::<f32>();
    kernel.iter_mut().for_each(|v| *v *= k);
    let mut laid = vec![0f32; g.len()];
    let mut out: Vec<Vec<Pt>> = Vec::new();
    let mut side: [Vec<(Pt, usize)>; 2] = Default::default();
    // The pen's own half: no point of a mark comes closer to the outline than this.
    let clear = (0.5 * w + off) as f32;
    let (gw, gn) = (g.w as f64, g.n as f64);
    for t in 0..n {
        if out.len() >= MOST_MARKS {
            break;
        }
        let mut dice = Dice::new(seed, t as u64);
        let (u, v) = (dice.unit() * gw, dice.unit() * gn);
        let at = v as usize * g.w + u as usize;
        let want = tone.want[at];
        if want < 0.03 || want - laid[at] < 0.5 * want * (1.0 - 0.6 * t as f32 / n as f32) {
            continue;
        }
        let len = lo + (hi - lo) * dice.unit().powf(1.6);
        let dev = dice.normal() * turn;
        for (q, pts) in side.iter_mut().enumerate() {
            pts.clear();
            let (mut x, mut y) = (g.x0 + u * h, g.y0 + v * h);
            let a = 0.5 * f64::from(tone.s[at]).atan2(f64::from(tone.c[at]));
            let sign = if q == 0 { 1.0 } else { -1.0 };
            let (mut px, mut py) = (sign * a.cos(), sign * a.sin());
            let mut d = 0.0;
            while d < len / 2.0 {
                let (i, j) = ((x - g.x0) / h, (y - g.y0) / h);
                if i < 0.0 || j < 0.0 || i >= gw || j >= gn {
                    break;
                }
                let at = j as usize * g.w + i as usize;
                if tone.want[at] < 0.03 || (d > 0.0 && laid[at] > tone.want[at] * 1.02) || g.sample(dist, x, y) < clear {
                    break;
                }
                pts.push(((x, y), at));
                // Half the doubled angle, without a trigonometric call per step; the way that goes on is taken.
                let (c, s) = (f64::from(tone.c[at]), f64::from(tone.s[at]));
                let mut cx = ((1.0 + c) * 0.5).max(0.0).sqrt();
                let mut cy = ((1.0 - c) * 0.5).max(0.0).sqrt().copysign(s);
                if cx * px + cy * py < 0.0 {
                    (cx, cy) = (-cx, -cy);
                }
                (px, py) = (cx, cy);
                x += (cx - dev * cy) * ds;
                y += (cy + dev * cx) * ds;
                d += ds;
            }
        }
        let count = side[0].len() + side[1].len().saturating_sub(1);
        if (count as f64) * ds < lo * 0.6 || count < 2 {
            continue;
        }
        let all: Vec<(Pt, usize)> = side[1].iter().skip(1).rev().chain(side[0].iter()).copied().collect();
        for (_, at) in &all {
            ink(g, &mut laid, *at, r, &kernel);
        }
        out.push(all.into_iter().map(|(p, _)| p).collect());
    }
    out
}

/// Fewer points, none of the left-out ones further than `tol` from the line (Douglas-Peucker).
pub fn simplify(p: &[Pt], tol: f64) -> Vec<Pt> {
    let mut keep = vec![false; p.len()];
    let mut todo = vec![(0, p.len() - 1)];
    (keep[0], keep[p.len() - 1]) = (true, true);
    while let Some((a, b)) = todo.pop() {
        let (dx, dy) = (p[b].0 - p[a].0, p[b].1 - p[a].1);
        let l = dx.hypot(dy);
        let mut far = (tol, 0);
        for (i, q) in p.iter().enumerate().take(b).skip(a + 1) {
            let (x, y) = (q.0 - p[a].0, q.1 - p[a].1);
            let e = if l > 1e-9 { (x * dy - y * dx).abs() / l } else { x.hypot(y) };
            if e > far.0 {
                far = (e, i);
            }
        }
        if far.1 > 0 {
            keep[far.1] = true;
            todo.push((a, far.1));
            todo.push((far.1, b));
        }
    }
    p.iter().zip(&keep).filter(|(_, k)| **k).map(|(q, _)| *q).collect()
}

/// A mark cut at a window's edge (pieces under 0.3 mm dropped), its points rounded to a thousandth of a millimetre.
pub fn crop(p: &[Pt], (x0, y0, x1, y1): (f64, f64, f64, f64)) -> Vec<Vec<Pt>> {
    let round = |q: Pt| ((q.0 * 1000.0).round() / 1000.0, (q.1 * 1000.0).round() / 1000.0);
    let within = |q: &Pt| q.0 >= x0 && q.0 <= x1 && q.1 >= y0 && q.1 <= y1;
    if p.iter().all(within) {
        return vec![p.iter().map(|q| round(*q)).collect()];
    }
    let mut out: Vec<Vec<Pt>> = Vec::new();
    let mut run: Vec<Pt> = Vec::new();
    for s in p.windows(2) {
        let (a, d) = (s[0], (s[1].0 - s[0].0, s[1].1 - s[0].1));
        let (mut t0, mut t1) = (0f64, 1f64);
        for (p, d, lo, hi) in [(a.0, d.0, x0, x1), (a.1, d.1, y0, y1)] {
            if d.abs() < 1e-12 {
                if p < lo || p > hi {
                    t1 = -1.0;
                }
            } else {
                let (u, v) = ((lo - p) / d, (hi - p) / d);
                t0 = t0.max(u.min(v));
                t1 = t1.min(u.max(v));
            }
        }
        if t1 <= t0 {
            out.push(std::mem::take(&mut run));
            continue;
        }
        let at = |t: f64| (a.0 + t * d.0, a.1 + t * d.1);
        if run.is_empty() {
            run.push(at(t0));
        }
        run.push(at(t1));
        if t1 < 1.0 {
            out.push(std::mem::take(&mut run));
        }
    }
    out.push(run);
    let long = |r: &Vec<Pt>| r.windows(2).map(|s| (s[1].0 - s[0].0).hypot(s[1].1 - s[0].1)).sum::<f64>() >= 0.3;
    out.into_iter().filter(long).map(|r| r.into_iter().map(round).collect()).collect()
}
