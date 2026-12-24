//! Fields on a grid over the shapes: which cells are inside, the skin's arrival from the outline, blurs, and noise that
//! belongs to the paper (the same place has the same value whatever area or cell size is computed).

use crate::geom::Pt;
use rayon::prelude::*;
use std::sync::Arc;

/// Cells of `h` mm; cell (i, j) has its centre at `x0 + (i + .5) h`, `y0 + (j + .5) h`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Grid {
    pub x0: f64,
    pub y0: f64,
    pub h: f64,
    pub w: usize,
    pub n: usize,
}

impl Grid {
    pub fn over((x0, y0, x1, y1): (f64, f64, f64, f64), h: f64) -> Grid {
        // On multiples of h, so that a moved shape does not move the grid under it by a fraction of a cell.
        let (gx, gy) = ((x0 / h).floor() * h, (y0 / h).floor() * h);
        Grid { x0: gx, y0: gy, h, w: ((x1 - gx) / h).ceil().max(1.0) as usize, n: ((y1 - gy) / h).ceil().max(1.0) as usize }
    }
    pub fn len(&self) -> usize {
        self.w * self.n
    }
    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }
    pub fn at(&self, i: usize, j: usize) -> Pt {
        (self.x0 + (i as f64 + 0.5) * self.h, self.y0 + (j as f64 + 0.5) * self.h)
    }
    /// `f` at a point, straight between the four cells around it (held at the grid's edge).
    #[inline]
    pub fn sample(&self, f: &[f32], x: f64, y: f64) -> f32 {
        let u = ((x - self.x0) / self.h - 0.5).clamp(0.0, (self.w - 1) as f64);
        let v = ((y - self.y0) / self.h - 0.5).clamp(0.0, (self.n - 1) as f64);
        let (i, j) = (u as usize, v as usize);
        let (i1, j1) = ((i + 1).min(self.w - 1), (j + 1).min(self.n - 1));
        let (a, b) = ((u - i as f64) as f32, (v - j as f64) as f32);
        let r = |j: usize| f[j * self.w + i] * (1.0 - a) + f[j * self.w + i1] * a;
        r(j) * (1.0 - b) + r(j1) * b
    }
}

/// The cells whose centre is inside `rings`, even-odd.
pub fn inside(g: &Grid, rings: &[Vec<Pt>]) -> Vec<bool> {
    let mut cross: Vec<Vec<f64>> = vec![Vec::new(); g.n];
    for r in rings {
        for k in 0..r.len() {
            let (a, b) = (r[k], r[(k + 1) % r.len()]);
            if a.1 == b.1 {
                continue;
            }
            let (lo, hi) = if a.1 < b.1 { (a, b) } else { (b, a) };
            let first = ((lo.1 - g.y0) / g.h - 0.5).ceil().max(0.0) as usize;
            for (j, row) in cross.iter_mut().enumerate().skip(first) {
                let y = g.at(0, j).1;
                if y >= hi.1 {
                    break;
                }
                if y >= lo.1 {
                    row.push(lo.0 + (hi.0 - lo.0) * (y - lo.1) / (hi.1 - lo.1));
                }
            }
        }
    }
    let mut on = vec![false; g.len()];
    for (j, row) in cross.iter_mut().enumerate() {
        row.sort_by(f64::total_cmp);
        for p in row.chunks_exact(2) {
            let a = ((p[0] - g.x0) / g.h - 0.5).ceil().max(0.0) as usize;
            let b = (((p[1] - g.x0) / g.h - 0.5).ceil().max(0.0) as usize).min(g.w);
            if a < b {
                on[j * g.w + a..j * g.w + b].fill(true);
            }
        }
    }
    on
}

/// A point of the outline: where it is, its outward normal (smoothed along the outline), and how fast the skin comes
/// in from it.
#[derive(Clone, Copy, Debug)]
pub struct Shore {
    pub p: Pt,
    pub out: Pt,
    pub speed: f64,
}

/// The outline every `step` mm, normals smoothed over about `soft` mm.
pub fn shore(rings: &[Vec<Pt>], step: f64, soft: f64) -> Vec<Vec<Shore>> {
    let within = |p: Pt, r: &[Pt]| {
        let mut c = false;
        for k in 0..r.len() {
            let (a, b) = (r[k], r[(k + 1) % r.len()]);
            if (a.1 > p.1) != (b.1 > p.1) && p.0 < a.0 + (b.0 - a.0) * (p.1 - a.1) / (b.1 - a.1) {
                c = !c;
            }
        }
        c
    };
    let area = |r: &[Pt]| (0..r.len()).map(|k| (r[k], r[(k + 1) % r.len()])).map(|(a, b)| a.0 * b.1 - b.0 * a.1).sum::<f64>();
    rings
        .par_iter()
        .enumerate()
        .map(|(ri, r)| {
            // A ring inside an odd number of others is a hole: its outside is the other way.
            let mid = ((r[0].0 + r[1].0) / 2.0, (r[0].1 + r[1].1) / 2.0);
            let hole = rings.iter().enumerate().filter(|(k, o)| *k != ri && within(mid, o)).count() % 2 == 1;
            let turn = if (area(r) > 0.0) != hole { 1.0 } else { -1.0 };
            let mut pts: Vec<(Pt, Pt)> = Vec::new();
            for k in 0..r.len() {
                let (a, b) = (r[k], r[(k + 1) % r.len()]);
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                let len = dx.hypot(dy);
                if len < 1e-9 {
                    continue;
                }
                let m = (len / step).ceil() as usize;
                let nrm = (turn * dy / len, -turn * dx / len);
                for q in 0..m {
                    let t = (q as f64 + 0.5) / m as f64;
                    pts.push(((a.0 + dx * t, a.1 + dy * t), (nrm.0 * len / m as f64, nrm.1 * len / m as f64)));
                }
            }
            let n = pts.len();
            // A running sum over `soft` mm each way: enough to round a corner's normal, and cheap on long outlines.
            let reach = ((soft / step).round() as usize).min(n.saturating_sub(1) / 2);
            (0..n)
                .map(|i| {
                    let (mut x, mut y) = (0.0, 0.0);
                    for o in 0..=2 * reach {
                        let q = pts[(i + n + o - reach) % n].1;
                        let d = (o as f64 - reach as f64) / (reach as f64 * 0.6 + 1e-9);
                        let w = (-0.5 * d * d).exp();
                        x += w * q.0;
                        y += w * q.1;
                    }
                    let l = x.hypot(y);
                    let out = if l > 1e-9 { (x / l, y / l) } else { (0.0, 0.0) };
                    Shore { p: pts[i].0, out, speed: 1.0 }
                })
                .collect()
        })
        .collect()
}

/// When the skin arrives at every cell (distance over speed, the earliest of all outline points) and from which point.
/// The points are handed on from cell to cell, sweeping the grid from its four corners until nothing improves.
pub fn arrival(g: &Grid, shore: &[Shore]) -> (Vec<f32>, Vec<u32>) {
    const NONE: u32 = u32::MAX;
    let mut from = vec![NONE; g.len()];
    let mut best = vec![f32::INFINITY; g.len()];
    let cost = |k: u32, i: usize, j: usize| {
        let (s, c) = (&shore[k as usize], g.at(i, j));
        ((c.0 - s.p.0).hypot(c.1 - s.p.1) / s.speed) as f32
    };
    for (k, s) in shore.iter().enumerate() {
        let (u, v) = (((s.p.0 - g.x0) / g.h).floor(), ((s.p.1 - g.y0) / g.h).floor());
        for (a, b) in [(-1.0, -1.0), (0.0, -1.0), (1.0, -1.0), (-1.0, 0.0), (0.0, 0.0), (1.0, 0.0), (-1.0, 1.0), (0.0, 1.0), (1.0, 1.0)] {
            let (i, j) = (u + a, v + b);
            if i < 0.0 || j < 0.0 || i >= g.w as f64 || j >= g.n as f64 {
                continue;
            }
            let (i, j) = (i as usize, j as usize);
            let c = cost(k as u32, i, j);
            if c < best[j * g.w + i] {
                best[j * g.w + i] = c;
                from[j * g.w + i] = k as u32;
            }
        }
    }
    for _ in 0..4 {
        let mut better = false;
        for (fx, fy) in [(false, false), (true, true), (true, false), (false, true)] {
            let (sx, sy) = (if fx { -1i64 } else { 1 }, if fy { -1i64 } else { 1 });
            for jj in 0..g.n {
                let j = if fy { g.n - 1 - jj } else { jj };
                for ii in 0..g.w {
                    let i = if fx { g.w - 1 - ii } else { ii };
                    let at = j * g.w + i;
                    for (di, dj) in [(-sx, 0), (0, -sy), (-sx, -sy), (sx, -sy)] {
                        let (a, b) = (i as i64 + di, j as i64 + dj);
                        if a < 0 || b < 0 || a >= g.w as i64 || b >= g.n as i64 {
                            continue;
                        }
                        let k = from[b as usize * g.w + a as usize];
                        if k == NONE || k == from[at] {
                            continue;
                        }
                        let c = cost(k, i, j);
                        if c < best[at] {
                            best[at] = c;
                            from[at] = k;
                            better = true;
                        }
                    }
                }
            }
        }
        if !better {
            break;
        }
    }
    (best, from)
}

/// The distance to the outline for the cells within `reach` mm of it (positive inside), `reach` or `-reach` elsewhere,
/// and the outline's direction there.
pub fn near(g: &Grid, on: &[bool], shore: &[Vec<Shore>], reach: f64) -> (Vec<f32>, Vec<(f32, f32)>) {
    let mut d = vec![reach as f32; g.len()];
    let mut out = vec![(0f32, 0f32); g.len()];
    let r = (reach / g.h).ceil() as i64 + 1;
    for ring in shore {
        for (k, a) in ring.iter().enumerate() {
            let b = &ring[(k + 1) % ring.len()];
            let (dx, dy) = (b.p.0 - a.p.0, b.p.1 - a.p.1);
            let l2 = (dx * dx + dy * dy).max(1e-12);
            let (ci, cj) = (((a.p.0 - g.x0) / g.h).floor() as i64, ((a.p.1 - g.y0) / g.h).floor() as i64);
            for j in (cj - r).max(0)..=(cj + r).min(g.n as i64 - 1) {
                for i in (ci - r).max(0)..=(ci + r).min(g.w as i64 - 1) {
                    let c = g.at(i as usize, j as usize);
                    let t = (((c.0 - a.p.0) * dx + (c.1 - a.p.1) * dy) / l2).clamp(0.0, 1.0);
                    let e = (c.0 - a.p.0 - t * dx).hypot(c.1 - a.p.1 - t * dy) as f32;
                    let at = j as usize * g.w + i as usize;
                    if e < d[at] {
                        d[at] = e;
                        out[at] = (a.out.0 as f32, a.out.1 as f32);
                    }
                }
            }
        }
    }
    for (d, on) in d.iter_mut().zip(on) {
        if !on {
            *d = -*d;
        }
    }
    (d, out)
}

/// A gaussian blur of `s` cells, nothing coming in from beyond the grid.
pub fn blur(g: &Grid, f: &[f32], s: f64) -> Vec<f32> {
    let r = (3.0 * s).ceil() as usize;
    let k: Vec<f32> = (0..=r).map(|i| (-0.5 * (i as f64 / s).powi(2)).exp()).map(|v| v as f32).collect();
    let sum: f32 = k[0] + 2.0 * k[1..].iter().sum::<f32>();
    let k: Vec<f32> = k.iter().map(|v| v / sum).collect();
    let mut a = vec![0f32; g.len()];
    a.par_chunks_mut(g.w).zip(f.par_chunks(g.w)).for_each(|(o, row)| {
        for (i, o) in o.iter_mut().enumerate() {
            let mut v = row[i] * k[0];
            for q in 1..=r {
                v += k[q] * (if i >= q { row[i - q] } else { 0.0 } + if i + q < g.w { row[i + q] } else { 0.0 });
            }
            *o = v;
        }
    });
    let mut b = vec![0f32; g.len()];
    b.par_chunks_mut(g.w).enumerate().for_each(|(j, o)| {
        for (q, w) in k.iter().enumerate() {
            for (t, j) in [(true, j.checked_sub(q)), (q > 0, Some(j + q))] {
                if let (true, Some(j)) = (t, j.filter(|j| *j < g.n)) {
                    o.iter_mut().zip(&a[j * g.w..(j + 1) * g.w]).for_each(|(o, v)| *o += w * v);
                }
            }
        }
    });
    b
}

/// `f` blurred among the cells inside only: what is outside neither adds nor thins.
pub fn blur_in(g: &Grid, f: &[f32], on: &[f32], s: f64) -> Vec<f32> {
    let m: Vec<f32> = f.iter().zip(on).map(|(f, o)| f * o).collect();
    let (a, b) = rayon::join(|| blur(g, &m, s), || blur(g, on, s));
    a.iter().zip(&b).map(|(a, b)| a / b.max(0.02)).collect()
}

/// The largest value within `r` mm.
pub fn highest(g: &Grid, f: &[f32], r: f64) -> Vec<f32> {
    let k = (r / g.h).floor() as i64;
    let half: Vec<usize> = (-k..=k).map(|v| ((r / g.h).powi(2) - (v * v) as f64).max(0.0).sqrt() as usize).collect();
    let mut out = vec![0f32; g.len()];
    out.par_chunks_mut(g.w).enumerate().for_each(|(j, o)| {
        for (v, &s) in (-k..=k).zip(&half) {
            let q = j as i64 + v;
            if q < 0 || q >= g.n as i64 {
                continue;
            }
            // The largest in a window sliding along this row (van Herk): blocks of the window's length.
            let row = &f[q as usize * g.w..(q as usize + 1) * g.w];
            let (len, n) = (2 * s + 1, g.w + 2 * s);
            let at = |i: usize| if i < s || i >= s + g.w { 0.0 } else { row[i - s] };
            let mut fwd = vec![0f32; n];
            let mut bwd = vec![0f32; n];
            for i in 0..n {
                fwd[i] = if i % len == 0 { at(i) } else { fwd[i - 1].max(at(i)) };
            }
            for i in (0..n).rev() {
                bwd[i] = if i + 1 == n || (i + 1) % len == 0 { at(i) } else { bwd[i + 1].max(at(i)) };
            }
            for (i, o) in o.iter_mut().enumerate() {
                *o = o.max(bwd[i].max(fwd[i + 2 * s]));
            }
        }
    });
    out
}

#[inline]
pub fn mix(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9E37_79B9_7F4A_7C15);
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

/// A small generator with a state of its own per mark: what one mark draws never shifts the next one's numbers, so a
/// dial moved a little changes the drawing a little.
pub struct Dice(u64);

impl Dice {
    pub fn new(seed: u64, k: u64) -> Dice {
        Dice(mix(seed ^ mix(k)))
    }
    #[inline]
    pub fn unit(&mut self) -> f64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        (mix(self.0) >> 11) as f64 / (1u64 << 53) as f64
    }
    pub fn normal(&mut self) -> f64 {
        let (a, b) = (1.0 - self.unit(), self.unit());
        (-2.0 * a.ln()).sqrt() * (std::f64::consts::TAU * b).cos()
    }
}

/// Soft noise of one size (`mm`, spread 1 over an endless sheet) on the paper: random numbers on a lattice, blurred.
struct Octave {
    g: Grid,
    f: Vec<f32>,
}

impl Octave {
    fn new(area: (f64, f64, f64, f64), mm: f64, seed: i64) -> Octave {
        const SUB: f64 = 2.0;
        let (h, pad) = (mm / SUB, 7usize);
        let (i0, j0) = ((area.0 / h).floor() as i64 - 1, (area.1 / h).floor() as i64 - 1);
        let w = ((area.2 / h).ceil() as i64 + 2 - i0) as usize;
        let n = ((area.3 / h).ceil() as i64 + 2 - j0) as usize;
        let wide = Grid { x0: 0.0, y0: 0.0, h, w: w + 2 * pad, n: n + 2 * pad };
        let mut raw = vec![0f32; wide.len()];
        raw.par_chunks_mut(wide.w).enumerate().for_each(|(j, row)| {
            for (i, v) in row.iter_mut().enumerate() {
                let (a, b) = (i as i64 + i0 - pad as i64, j as i64 + j0 - pad as i64);
                *v = Dice::new(mix(seed as u64) ^ (a as u64).wrapping_mul(0x8CB9_2BA7_2F3D_8DD7), b as u64).normal() as f32;
            }
        });
        let s = blur(&wide, &raw, SUB);
        // The blur of independent numbers of spread 1 has spread 1 / (2 sigma sqrt pi).
        let gain = (2.0 * SUB * std::f64::consts::PI.sqrt()) as f32;
        let mut f = Vec::with_capacity(w * n);
        for j in 0..n {
            f.extend(s[(j + pad) * wide.w + pad..(j + pad) * wide.w + pad + w].iter().map(|v| v * gain));
        }
        Octave { g: Grid { x0: i0 as f64 * h, y0: j0 as f64 * h, h, w, n }, f }
    }
}

/// Fields handed in from outside instead of the engine's own noise: `parity/finishes2.py` draws with Python's, to tell
/// a difference of the port from a difference of the dice. They cover the research sheet and repeat beyond it.
#[derive(Default)]
pub struct Given {
    pub names: Vec<String>,
    pub g: Option<Grid>,
    pub data: Vec<f32>,
    /// The first small spots of a mould, `(x, y, start in mm)`.
    pub firsts: Vec<(f64, f64, f64)>,
}

impl Given {
    pub fn is_empty(&self) -> bool {
        self.names.is_empty()
    }
    /// The field `name` in place of `own`, when it was handed in.
    pub fn or(self: &Arc<Given>, name: &str, own: impl FnOnce() -> Noise) -> Noise {
        match self.names.iter().position(|n| n == name) {
            Some(k) => Noise { octaves: Vec::new(), scale: (1.0, 1.0), gain: 1.0, shift: 0.0, given: Some((self.clone(), k)) },
            None => own(),
        }
    }
}

/// Noise in several sizes, each 2.1 times finer and 0.6 as strong as the one before (`Mat.fract`), spread 1.
pub struct Noise {
    octaves: Vec<(Octave, f32)>,
    /// What a place is multiplied by before the lattice is read (1 but for grain, longer one way than the other).
    scale: (f64, f64),
    gain: f32,
    shift: f32,
    given: Option<(Arc<Given>, usize)>,
}

impl Noise {
    pub fn new(area: (f64, f64, f64, f64), mm: f64, seed: i64, n: i32) -> Noise {
        let norm = (0..n).map(|k| 0.36f64.powi(k)).sum::<f64>().sqrt();
        let octaves = (0..n)
            .into_par_iter()
            .map(|k| {
                let size = mm / 2.1f64.powi(k);
                // The research code brought the spread over one A2 sheet to 1; a noise nearly as wide as the sheet varies
                // less than that over a drawing, so its widest ones are a little stronger here too (measured inside the
                // shapes: parity/finishes.py fields).
                let wide = 1.0 + 0.35 * (size / 130.0).powi(2).min(1.0);
                (Octave::new(area, size, seed + i64::from(k)), (0.6f64.powi(k) / norm * wide) as f32)
            })
            .collect();
        Noise { octaves, scale: (1.0, 1.0), gain: 1.0, shift: 0.0, given: None }
    }
    /// Noise of one size along the first axis and another along the second: the grain of a blade, lanes, ripples.
    pub fn grain(area: (f64, f64, f64, f64), (along, across): (f64, f64), seed: i64) -> Noise {
        let a = (area.0 / along, area.1 / across, area.2 / along, area.3 / across);
        Noise { octaves: vec![(Octave::new(a, 1.0, seed), 1.0)], scale: (1.0 / along, 1.0 / across), gain: 1.0, shift: 0.0, given: None }
    }
    /// Shifted and stretched so that over `places` its mean is `mean` and its spread 1. A handed-in field stays as it is.
    pub fn level(mut self, places: impl Iterator<Item = Pt>, mean: f64) -> Noise {
        if self.given.is_none() {
            let v: Vec<f64> = places.map(|q| f64::from(self.at(q.0, q.1))).collect();
            let n = v.len().max(1) as f64;
            let m = v.iter().sum::<f64>() / n;
            let s = (v.iter().map(|x| (x - m).powi(2)).sum::<f64>() / n).sqrt();
            self.gain = (1.0 / s.max(0.2)) as f32;
            self.shift = (mean - m / s.max(0.2)) as f32;
        }
        self
    }
    #[inline]
    pub fn at(&self, x: f64, y: f64) -> f32 {
        let (x, y) = (x * self.scale.0, y * self.scale.1);
        self.octaves.iter().map(|(o, a)| a * o.g.sample(&o.f, x, y)).sum::<f32>() * self.gain + self.shift
    }
    /// The value at `q` in the noise's own coordinates; a handed-in field is read at `p`, its place on the sheet.
    #[inline]
    pub fn on(&self, p: Pt, q: Pt) -> f32 {
        let Some((given, k)) = &self.given else { return self.at(q.0, q.1) };
        let Some(g) = &given.g else { return 0.0 };
        let (w, n) = (g.w as f64 * g.h, g.n as f64 * g.h);
        g.sample(&given.data[k * g.len()..(k + 1) * g.len()], (p.0 - g.x0).rem_euclid(w) + g.x0, (p.1 - g.y0).rem_euclid(n) + g.y0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_hole_faces_into_itself_and_the_skin_arrives_from_the_nearest_edge() {
        let sq = |x: f64, s: f64| vec![(x, x), (x + s, x), (x + s, x + s), (x, x + s)];
        let rings = [sq(0.0, 40.0), sq(15.0, 10.0)];
        let s = shore(&rings, 0.5, 2.0);
        let top = |r: &[Shore], y: f64| r.iter().filter(|q| q.p.1 == y).map(|q| q.out.1).sum::<f64>();
        assert!(top(&s[0], 0.0) < 0.0, "the outside of the square is above its top edge");
        assert!(top(&s[1], 15.0) > 0.0, "the outside at the hole's top edge is the hole");
        let g = Grid::over((0.0, 0.0, 40.0, 40.0), 1.0);
        let on = inside(&g, &rings);
        assert_eq!(on.iter().filter(|o| **o).count(), 1600 - 100);
        let flat: Vec<Shore> = s.concat();
        let (t, _) = arrival(&g, &flat);
        assert!((t[7 * 40 + 7] - 7.5).abs() < 0.05, "{}", t[7 * 40 + 7]);
        assert!((t[30 * 40 + 20] - 5.5).abs() < 0.05, "{}", t[30 * 40 + 20]);
    }

    #[test]
    fn noise_belongs_to_the_paper_and_has_spread_one() {
        let a = Noise::new((0.0, 0.0, 300.0, 200.0), 6.0, 5, 3);
        let b = Noise::new((120.0, 80.0, 140.0, 100.0), 6.0, 5, 3);
        assert!((a.at(130.0, 90.0) - b.at(130.0, 90.0)).abs() < 1e-4);
        let v: Vec<f64> = (0..60_000).map(|k| f64::from(a.at((k % 300) as f64, (k / 300) as f64))).collect();
        let m = v.iter().sum::<f64>() / v.len() as f64;
        let s = (v.iter().map(|x| (x - m).powi(2)).sum::<f64>() / v.len() as f64).sqrt();
        assert!((0.85..1.1).contains(&s), "spread {s}");
    }

    #[test]
    fn the_highest_nearby_is_a_disc() {
        let g = Grid { x0: 0.0, y0: 0.0, h: 1.0, w: 21, n: 21 };
        let mut f = vec![0f32; 441];
        f[10 * 21 + 10] = 3.0;
        let m = highest(&g, &f, 5.0);
        for j in 0..21usize {
            for i in 0..21usize {
                let near = (i as i64 - 10).pow(2) + (j as i64 - 10).pow(2) <= 25;
                assert_eq!(m[j * 21 + i] == 3.0, near, "{i} {j}");
            }
        }
    }
}
