//! Fast marching for the two image sources `fast_marching_topo` and
//! `fast_marching_contours` (`axibridge/sources/_fast_marching.py`,
//! `_fm_threading.py`), written for speed and character, NOT bit-for-bit
//! parity: the one experiment in this crate that does not follow PORTING.md's
//! exactness rule (Ian, 2026-11-23: "curious if you try fast marching without
//! trying to be exact, if we get improvements and how different it ends up").
//! What differs and by how much is measured in `parity/rsfm.py` and written up
//! in `RESULTS-rsfm.md`.
//!
//! * [`travel_time`]  the same first-order, 4-neighbour upwind Eikonal update
//!   as the Python reference solver, with two queues: [`Queue::Heap`] (a
//!   binary heap ordered by `(time, flat index)`, Python's own tie-break) and
//!   [`Queue::Untidy`] (Yatziv, Bartesaghi & Sapiro 2006: a circular bucket
//!   queue, O(N), pops within one bucket of the true minimum; buckets a
//!   sixteenth of the smallest step keep it within ~1e-4 contour spacings of
//!   the heap's field on average, measured, and it is still ~3x faster).
//! * [`gaussian`]     scipy's `gaussian_filter(mode="nearest", truncate=4)`,
//!   separable, rows in parallel (summation order differs from scipy's).
//! * [`iso_levels`]   contourpy's `lines(level)` for many levels: marching
//!   squares, saddles split by the cell centre, open lines end on the grid
//!   edge, closed rings repeat their first point; levels in parallel.
//! * [`clip_to_alpha`] the Python function, same rules.
//! * [`thread::thread_boundary`] the boundary threading, same algorithm.
//!
//! Registered under the Python ids by default, so documents use it;
//! `AXENGINE_RSFM=0` opts out (see [`enabled`]) and the app keeps the Python door.

pub mod thread;

use std::cmp::Reverse;
use std::collections::BinaryHeap;
use std::sync::OnceLock;

use rayon::prelude::*;

use crate::geom::Pt;

/// Whether the Rust fast marching sources are registered under the Python
/// ids: yes by default (Ian, 2026-11-23, after the contact sheets: "cant
/// notice a difference"); `AXENGINE_RSFM=0` (or `false` / `off` / `no`) opts
/// out, back to the Python door. Read once per process.
pub fn enabled() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        std::env::var("AXENGINE_RSFM")
            .map(|v| !matches!(v.trim().to_ascii_lowercase().as_str(), "0" | "false" | "off" | "no"))
            .unwrap_or(true)
    })
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Queue {
    /// binary heap keyed `(time, index)`: the Python solver's pop order
    Heap,
    /// circular bucket queue, bucket width = the smallest step (1 / max speed) / [`UNTIDY_DIV`]
    Untidy,
}

impl Queue {
    pub fn parse(s: &str) -> Result<Queue, String> {
        match s {
            "heap" => Ok(Queue::Heap),
            "untidy" => Ok(Queue::Untidy),
            _ => Err(format!("queue: {s:?} not heap|untidy")),
        }
    }
}

/// The default queue for the modules (chosen by measurement, RESULTS-rsfm.md).
pub const DEFAULT_QUEUE: Queue = Queue::Untidy;

/// Bucket width = smallest step / this. Measured (RESULTS-rsfm.md): 1 (Yatziv's
/// choice) moves topo contours 0.38 spacings on average, 16 moves them 1e-4,
/// at the same speed.
pub const UNTIDY_DIV: f64 = 16.0;

/// Travel time from `seeds` (flat indices, clamped by the caller) through
/// `speed` (row-major `w * h`). Speed <= 0 or non-finite is unreachable (inf);
/// a seed is 0 whatever its own speed, as in Python.
pub fn travel_time(speed: &[f64], w: usize, h: usize, seeds: &[usize], queue: Queue) -> Vec<f64> {
    let n = w * h;
    assert_eq!(speed.len(), n);
    let mut times = vec![f64::INFINITY; n];
    if n == 0 {
        return times;
    }
    // step = 1 / speed, inf where unreachable: one division per cell instead of one per update
    let step: Vec<f64> = speed
        .iter()
        .map(|&s| if s > 0.0 && s.is_finite() { 1.0 / s } else { f64::INFINITY })
        .collect();
    let mut frozen = vec![false; n];
    let mut seeded = Vec::with_capacity(seeds.len());
    for &s in seeds {
        if s < n && times[s] != 0.0 {
            times[s] = 0.0;
            seeded.push(s);
        }
    }
    match queue {
        Queue::Heap => {
            let mut heap: BinaryHeap<Reverse<(u64, u32)>> = seeded.iter().map(|&s| Reverse((0u64, s as u32))).collect();
            while let Some(Reverse((_, idx))) = heap.pop() {
                let idx = idx as usize;
                if frozen[idx] {
                    continue;
                }
                frozen[idx] = true;
                relax(idx, w, h, &step, &mut times, &frozen, |nidx, t| heap.push(Reverse((t.to_bits(), nidx as u32))));
            }
        }
        Queue::Untidy => {
            let min_step = step.iter().copied().filter(|s| s.is_finite()).fold(f64::INFINITY, f64::min);
            let max_step = step.iter().copied().filter(|s| s.is_finite()).fold(0.0, f64::max);
            if !min_step.is_finite() {
                return times;
            }
            let delta = min_step / UNTIDY_DIV;
            // a relaxation lands at most ~max_step (times sqrt 2 slack) past the popped bucket
            let nb = ((max_step * 1.5 / delta).ceil() as usize + 3).max(4);
            let mut buckets: Vec<Vec<u32>> = vec![Vec::new(); nb];
            buckets[0].extend(seeded.iter().map(|&s| s as u32));
            let mut queued = seeded.len();
            let mut k: usize = 0; // absolute bucket index being drained
            while queued > 0 {
                let slot = k % nb;
                let Some(idx) = buckets[slot].pop() else {
                    k += 1;
                    continue;
                };
                queued -= 1;
                let idx = idx as usize;
                if frozen[idx] {
                    continue;
                }
                frozen[idx] = true;
                let kk = k;
                relax(idx, w, h, &step, &mut times, &frozen, |nidx, t| {
                    let b = ((t / delta) as usize).max(kk).min(kk + nb - 1);
                    buckets[b % nb].push(nidx as u32);
                    queued += 1;
                });
            }
        }
    }
    times
}

/// The Python update for the four neighbours of the cell just frozen.
#[inline(always)]
fn relax(idx: usize, w: usize, h: usize, step: &[f64], times: &mut [f64], frozen: &[bool],
         mut push: impl FnMut(usize, f64)) {
    let (iy, ix) = (idx / w, idx % w);
    let cand = [
        if iy > 0 { idx - w } else { usize::MAX },
        if iy + 1 < h { idx + w } else { usize::MAX },
        if ix > 0 { idx - 1 } else { usize::MAX },
        if ix + 1 < w { idx + 1 } else { usize::MAX },
    ];
    for nidx in cand {
        if nidx == usize::MAX || frozen[nidx] {
            continue;
        }
        let st = step[nidx];
        if !st.is_finite() {
            continue;
        }
        let (ny, nx) = (nidx / w, nidx % w);
        let mut tx = f64::INFINITY;
        let mut ty = f64::INFINITY;
        if nx > 0 && frozen[nidx - 1] {
            tx = times[nidx - 1];
        }
        if nx + 1 < w && frozen[nidx + 1] && times[nidx + 1] < tx {
            tx = times[nidx + 1];
        }
        if ny > 0 && frozen[nidx - w] {
            ty = times[nidx - w];
        }
        if ny + 1 < h && frozen[nidx + w] && times[nidx + w] < ty {
            ty = times[nidx + w];
        }
        let new_time = if !tx.is_finite() {
            ty + st
        } else if !ty.is_finite() {
            tx + st
        } else {
            let d = tx - ty;
            let disc = 2.0 * st * st - d * d;
            if disc >= 0.0 { 0.5 * (tx + ty + disc.sqrt()) } else { tx.min(ty) + st }
        };
        if new_time < times[nidx] {
            times[nidx] = new_time;
            push(nidx, new_time);
        }
    }
}

/// scipy `gaussian_filter(a, sigma, mode="nearest")` (truncate 4.0), axis 0 then axis 1.
pub fn gaussian(a: &[f64], w: usize, h: usize, sigma: f64) -> Vec<f64> {
    if sigma <= 0.0 || w == 0 || h == 0 {
        return a.to_vec();
    }
    let radius = (4.0 * sigma + 0.5) as usize;
    let mut k: Vec<f64> = (0..=2 * radius)
        .map(|i| {
            let x = i as f64 - radius as f64;
            (-0.5 / (sigma * sigma) * x * x).exp()
        })
        .collect();
    let sum: f64 = k.iter().sum();
    k.iter_mut().for_each(|v| *v /= sum);
    let r = radius as isize;
    // axis 0 (down the columns): each output row is a weighted sum of input rows
    let mut tmp = vec![0.0; w * h];
    tmp.par_chunks_mut(w).enumerate().for_each(|(y, out)| {
        for (t, &kv) in k.iter().enumerate() {
            let yy = (y as isize + t as isize - r).clamp(0, h as isize - 1) as usize;
            let src = &a[yy * w..yy * w + w];
            for (o, &s) in out.iter_mut().zip(src) {
                *o += kv * s;
            }
        }
    });
    // axis 1 (along each row)
    let mut out = vec![0.0; w * h];
    out.par_chunks_mut(w).zip(tmp.par_chunks(w)).for_each(|(o, row)| {
        for (x, ov) in o.iter_mut().enumerate() {
            let mut s = 0.0;
            for (t, &kv) in k.iter().enumerate() {
                let xx = (x as isize + t as isize - r).clamp(0, w as isize - 1) as usize;
                s += kv * row[xx];
            }
            *ov = s;
        }
    });
    out
}

/// `np.linspace(low, high, count + 2)[1:-1]`, `count` at least 2; empty when
/// the field has no finite range.
pub fn levels_for(times: &[f64], count: i64) -> Vec<f64> {
    let (mut low, mut high) = (f64::INFINITY, f64::NEG_INFINITY);
    for &t in times {
        if t.is_finite() {
            low = low.min(t);
            high = high.max(t);
        }
    }
    if !(high > low) {
        return Vec::new();
    }
    let number = count.max(2) as usize;
    let num = number + 2;
    let step = (high - low) / (num - 1) as f64;
    (1..num - 1).map(|i| i as f64 * step + low).collect()
}

const TILE: usize = 32;

/// Edges of a cell: 0 top, 1 right, 2 bottom, 3 left.
const OPP: [u8; 4] = [2, 3, 0, 1];

/// Per-level iso-lines of `z` (row-major `w * h`, x = column, y = row), in
/// level order; each level's lines in the order their first cell appears in a
/// row-major scan, open lines (ending on the grid edge or at a non-finite
/// sample) before closed rings.
pub fn iso_levels(z: &[f64], w: usize, h: usize, levels: &[f64]) -> Vec<Vec<Vec<Pt>>> {
    if w < 2 || h < 2 {
        return levels.iter().map(|_| Vec::new()).collect();
    }
    let (cw, ch) = (w - 1, h - 1);
    let (tw, th) = (cw.div_ceil(TILE), ch.div_ceil(TILE));
    // tile ranges over the corners each tile's cells read; NaN-free: non-finite corners are skipped
    let mut tiles = vec![(f64::INFINITY, f64::NEG_INFINITY); tw * th];
    for ty in 0..th {
        for tx in 0..tw {
            let (x0, x1) = (tx * TILE, ((tx + 1) * TILE).min(cw) + 1);
            let (y0, y1) = (ty * TILE, ((ty + 1) * TILE).min(ch) + 1);
            let (mut lo, mut hi) = (f64::INFINITY, f64::NEG_INFINITY);
            for y in y0..y1 {
                for &v in &z[y * w + x0..y * w + x1] {
                    if v.is_finite() {
                        lo = lo.min(v);
                        hi = hi.max(v);
                    }
                }
            }
            tiles[ty * tw + tx] = (lo, hi);
        }
    }
    let ctx = Grid { z, w, cw, ch, tw, th, tiles: &tiles };
    levels
        .par_iter()
        .map_init(|| vec![0u8; cw * ch], |visited, &level| ctx.trace(level, visited))
        .collect()
}

struct Grid<'a> {
    z: &'a [f64],
    w: usize,
    cw: usize,
    ch: usize,
    tw: usize,
    th: usize,
    tiles: &'a [(f64, f64)],
}

impl Grid<'_> {
    #[inline(always)]
    fn corners(&self, c: usize) -> [f64; 4] {
        let (i, j) = (c % self.cw, c / self.cw);
        let r0 = j * self.w + i;
        let r1 = r0 + self.w;
        [self.z[r0], self.z[r0 + 1], self.z[r1 + 1], self.z[r1]] // tl tr br bl
    }

    /// The cell's case for `level`, or None (no crossing, or a non-finite corner).
    #[inline(always)]
    fn case(&self, c: usize, level: f64) -> Option<(u8, bool)> {
        let k = self.corners(c);
        if !(k[0].is_finite() && k[1].is_finite() && k[2].is_finite() && k[3].is_finite()) {
            return None;
        }
        let case = (k[0] > level) as u8 | ((k[1] > level) as u8) << 1 | ((k[2] > level) as u8) << 2
            | ((k[3] > level) as u8) << 3;
        if case == 0 || case == 15 {
            return None;
        }
        let centre_above = (k[0] + k[1] + k[2] + k[3]) * 0.25 > level;
        Some((case, centre_above))
    }

    /// Whether edge `e` of a cell with `case` is crossed.
    #[inline(always)]
    fn crossed(case: u8, e: u8) -> bool {
        let b = |bit: u8| (case >> bit) & 1;
        match e {
            0 => b(0) != b(1),
            1 => b(1) != b(2),
            2 => b(3) != b(2),
            _ => b(0) != b(3),
        }
    }

    /// The other end of the segment that enters through `e`.
    #[inline(always)]
    fn partner(case: u8, centre_above: bool, e: u8) -> u8 {
        if case == 5 || case == 10 {
            // mode A pairs top-right / bottom-left, mode B top-left / right-bottom
            let mode_a = (case == 5) == centre_above;
            return if mode_a { [1, 0, 3, 2][e as usize] } else { [3, 2, 1, 0][e as usize] };
        }
        (0..4u8).find(|&o| o != e && Self::crossed(case, o)).unwrap()
    }

    /// The neighbouring cell across edge `e`, if inside the grid.
    #[inline(always)]
    fn across(&self, c: usize, e: u8) -> Option<usize> {
        let (i, j) = (c % self.cw, c / self.cw);
        match e {
            0 => (j > 0).then(|| c - self.cw),
            1 => (i + 1 < self.cw).then(|| c + 1),
            2 => (j + 1 < self.ch).then(|| c + self.cw),
            _ => (i > 0).then(|| c - 1),
        }
    }

    /// The crossing point on edge `e` of cell `c`, from that edge's own two
    /// samples in a fixed order, so both cells sharing it agree exactly.
    #[inline(always)]
    fn point(&self, c: usize, e: u8, level: f64) -> Pt {
        let (i, j) = (c % self.cw, c / self.cw);
        let (a, b) = match e {
            0 => ((i, j), (i + 1, j)),
            1 => ((i + 1, j), (i + 1, j + 1)),
            2 => ((i, j + 1), (i + 1, j + 1)),
            _ => ((i, j), (i, j + 1)),
        };
        let za = self.z[a.1 * self.w + a.0];
        let zb = self.z[b.1 * self.w + b.0];
        let f = if zb == za { 0.5 } else { (level - za) / (zb - za) };
        (a.0 as f64 + (b.0 as f64 - a.0 as f64) * f, a.1 as f64 + (b.1 as f64 - a.1 as f64) * f)
    }

    /// Whether the line leaving cell `c` through edge `e` ends there.
    #[inline(always)]
    fn ends(&self, c: usize, e: u8, level: f64) -> bool {
        match self.across(c, e) {
            None => true,
            Some(n) => self.case(n, level).is_none(),
        }
    }

    fn trace(&self, level: f64, visited: &mut [u8]) -> Vec<Vec<Pt>> {
        // crossing cells, row-major
        let mut cells: Vec<usize> = Vec::new();
        for ty in 0..self.th {
            for tx in 0..self.tw {
                let (lo, hi) = self.tiles[ty * self.tw + tx];
                if !(lo <= level && hi > level) {
                    continue;
                }
                for j in ty * TILE..((ty + 1) * TILE).min(self.ch) {
                    for i in tx * TILE..((tx + 1) * TILE).min(self.cw) {
                        let c = j * self.cw + i;
                        if self.case(c, level).is_some() {
                            cells.push(c);
                        }
                    }
                }
            }
        }
        cells.sort_unstable();
        let mut lines = Vec::new();
        // open lines: from every crossed edge that leads off the grid (or onto a non-finite cell)
        for &c in &cells {
            let (case, centre) = self.case(c, level).unwrap();
            for e in 0..4u8 {
                if Self::crossed(case, e) && visited[c] & (1 << e) == 0 && self.ends(c, e, level) {
                    lines.push(self.walk(c, e, case, centre, level, visited, false));
                }
            }
        }
        // closed rings: whatever is left
        for &c in &cells {
            let (case, centre) = self.case(c, level).unwrap();
            for e in 0..4u8 {
                if Self::crossed(case, e) && visited[c] & (1 << e) == 0 {
                    lines.push(self.walk(c, e, case, centre, level, visited, true));
                }
            }
        }
        for &c in &cells {
            visited[c] = 0;
        }
        lines
    }

    #[allow(clippy::too_many_arguments)]
    fn walk(&self, c0: usize, e0: u8, case0: u8, centre0: bool, level: f64, visited: &mut [u8], ring: bool) -> Vec<Pt> {
        let first = self.point(c0, e0, level);
        let mut pts = vec![first];
        let (mut c, mut e, mut case, mut centre) = (c0, e0, case0, centre0);
        let mut reverse = false;
        loop {
            let out = Self::partner(case, centre, e);
            if c == c0 && e == e0 {
                reverse = self.backwards(c0, e0, out, level);
            }
            visited[c] |= (1 << e) | (1 << out);
            let Some(n) = self.across(c, out) else {
                pts.push(self.point(c, out, level));
                break;
            };
            let Some((nc, ncent)) = self.case(n, level) else {
                pts.push(self.point(c, out, level));
                break;
            };
            let ne = OPP[out as usize];
            if ring && n == c0 && ne == e0 {
                pts.push(first);
                break;
            }
            if visited[n] & (1 << ne) != 0 {
                // only reachable on malformed input; stop rather than loop
                pts.push(self.point(c, out, level));
                break;
            }
            pts.push(self.point(c, out, level));
            (c, e, case, centre) = (n, ne, nc, ncent);
        }
        if reverse {
            pts.reverse();
        }
        pts
    }

    /// contourpy's direction: walking the line, the higher values lie on the
    /// side of `(-dy, dx)` (x right, y down). Python's lines all run that way;
    /// matching it keeps the pen direction (and plot order) Python's. Judged on
    /// the first segment from one corner alone on its side: the corner the two
    /// edges share, or for a straight crossing the top-left corner.
    fn backwards(&self, c: usize, e: u8, out: u8, level: f64) -> bool {
        let (i, j) = (c % self.cw, c / self.cw);
        let pair = (e.min(out), e.max(out));
        let (cx, cy) = match pair {
            (0, 1) => (i + 1, j),
            (1, 2) => (i + 1, j + 1),
            (2, 3) => (i, j + 1),
            _ => (i, j), // (0, 3) shares top-left; (0, 2) and (1, 3) use it too
        };
        let a = self.point(c, e, level);
        let b = self.point(c, out, level);
        let (dx, dy) = (b.0 - a.0, b.1 - a.1);
        let (vx, vy) = (cx as f64 - a.0, cy as f64 - a.1);
        let s = dy * vx - dx * vy;
        let above = self.z[cy * self.w + cx] > level;
        (above && s > 0.0) || (!above && s < 0.0)
    }
}

/// `clip_to_alpha(lines, alpha, threshold=0.5)`: split lines where the nearest
/// alpha sample is below the threshold; closed rings rotate to start in
/// transparent space first.
pub fn clip_to_alpha(lines: Vec<Vec<Pt>>, alpha: &[f64], w: usize, h: usize) -> Vec<Vec<Pt>> {
    let opaque = |(x, y): Pt| -> bool {
        let xi = (crate::pyfloat::round(x).max(0) as usize).min(w - 1);
        let yi = (crate::pyfloat::round(y).max(0) as usize).min(h - 1);
        alpha[yi * w + xi] >= 0.5
    };
    let mut output = Vec::new();
    for original in lines {
        if original.len() < 2 {
            continue;
        }
        let flags: Vec<bool> = original.iter().map(|&p| opaque(p)).collect();
        if flags.iter().all(|&f| f) {
            output.push(original);
            continue;
        }
        if !flags.iter().any(|&f| f) {
            continue;
        }
        let closed = original.len() >= 3 && original[0] == original[original.len() - 1];
        let line = if closed {
            let body = &original[..original.len() - 1];
            let cut = flags[..flags.len() - 1].iter().position(|&f| !f).unwrap();
            let mut l: Vec<Pt> = body[cut..].iter().chain(&body[..cut]).copied().collect();
            l.push(l[0]);
            l
        } else {
            original
        };
        let mut seg: Vec<Pt> = Vec::new();
        for p in line {
            if opaque(p) {
                seg.push(p);
            } else {
                if seg.len() >= 2 {
                    output.push(std::mem::take(&mut seg));
                }
                seg.clear();
            }
        }
        if seg.len() >= 2 {
            output.push(seg);
        }
    }
    output
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uniform_edge_seed_is_distance() {
        let (w, h) = (7, 5);
        let speed = vec![1.0; w * h];
        let seeds: Vec<usize> = (0..w).collect();
        for q in [Queue::Heap, Queue::Untidy] {
            let t = travel_time(&speed, w, h, &seeds, q);
            for y in 0..h {
                for x in 0..w {
                    assert!((t[y * w + x] - y as f64).abs() < 1e-12, "{q:?} {x},{y} {}", t[y * w + x]);
                }
            }
        }
    }

    #[test]
    fn point_seed_heap_matches_untidy_closely() {
        let (w, h) = (60, 40);
        let speed: Vec<f64> = (0..w * h).map(|i| 0.2 + ((i * 7919) % 97) as f64 / 97.0).collect();
        let a = travel_time(&speed, w, h, &[20 * w + 30], Queue::Heap);
        let b = travel_time(&speed, w, h, &[20 * w + 30], Queue::Untidy);
        let worst = a.iter().zip(&b).map(|(x, y)| (x - y).abs()).fold(0.0, f64::max);
        assert!(worst < 1.0, "{worst}");
    }

    #[test]
    fn ring_and_open_line() {
        // a cone: one closed ring per level inside, open lines once it hits the edge
        let (w, h) = (21, 21);
        let z: Vec<f64> = (0..w * h)
            .map(|i| (((i % w) as f64 - 10.0).powi(2) + ((i / w) as f64 - 10.0).powi(2)).sqrt())
            .collect();
        let out = iso_levels(&z, w, h, &[5.0, 12.0]);
        assert_eq!(out[0].len(), 1);
        let ring = &out[0][0];
        assert_eq!(ring[0], ring[ring.len() - 1]);
        assert_eq!(out[1].len(), 4); // four corner arcs
        for l in &out[1] {
            assert_ne!(l[0], l[l.len() - 1]);
        }
    }

    /// contourpy's direction: higher values on the (-dy, dx) side of every segment.
    #[test]
    fn lines_run_contourpys_way() {
        let (w, h) = (21, 21);
        let z: Vec<f64> = (0..w * h)
            .map(|i| (((i % w) as f64 - 10.3).powi(2) + ((i / w) as f64 - 9.7).powi(2)).sqrt())
            .collect();
        let at = |x: f64, y: f64| (((x - 10.3).powi(2) + (y - 9.7).powi(2)).sqrt());
        for lv in iso_levels(&z, w, h, &[4.5, 12.5]) {
            for l in lv {
                for s in l.windows(2) {
                    let (dx, dy) = (s[1].0 - s[0].0, s[1].1 - s[0].1);
                    let n = (dx * dx + dy * dy).sqrt();
                    if n < 1e-9 {
                        continue;
                    }
                    let (mx, my) = ((s[0].0 + s[1].0) / 2.0, (s[0].1 + s[1].1) / 2.0);
                    let (ox, oy) = (-dy / n * 0.3, dx / n * 0.3);
                    assert!(at(mx + ox, my + oy) > at(mx - ox, my - oy));
                }
            }
        }
    }

    #[test]
    fn gaussian_keeps_constant() {
        let a = vec![3.0; 50 * 20];
        let b = gaussian(&a, 50, 20, 2.5);
        assert!(b.iter().all(|v| (v - 3.0).abs() < 1e-12));
    }
}
