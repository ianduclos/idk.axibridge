//! The shared parts of `axibridge/static/js/territory/engine.js` the meander drawing uses:
//! the RNG, noise, polyline helpers, the ink sheet, the camp fields of the v2 territory
//! (`add` / `sub` / `labels` / `contours`, `resolveCores`, the arrival loop), the population
//! sheet (`randomSheet`), the hand (`handLine`) and the contour graph. Names follow the JS.
//!
//! What the v2 arrival does beyond the fields (its pursuit lines, the occupancy it writes,
//! the distance fields it reads) never reaches the meander drawing, which reads only the
//! fields, so it is not ported: `arrive` keeps `add`, the disregard draw and its `sub` + `add`.

use std::collections::HashMap;
use std::rc::Rc;

use crate::jsmath as js;

pub const W: f64 = 300.0;
pub const H: f64 = 218.0;
pub const GW: usize = 300;
pub const GH: usize = 218;
pub const N: usize = GW * GH;
pub const MARGIN: f64 = 2.0;
pub const SELFWIN: f64 = 8.0;
pub const CLOSEARC: f64 = 10.0;
pub const PI: f64 = std::f64::consts::PI;

pub type P2 = [f64; 2];

// ---- the RNG --------------------------------------------------------------------------------

#[derive(Clone)]
pub struct Rng {
    a: u32,
}

impl Rng {
    /// `mulberry32(a)` (a is ToInt32'd by the generator's `a |= 0`).
    pub fn mulberry(a: f64) -> Rng {
        Rng { a: js::to_int32(a) as u32 }
    }

    pub fn next(&mut self) -> f64 {
        self.a = self.a.wrapping_add(0x6D2B79F5);
        let a = self.a;
        let mut t = (a ^ (a >> 15)).wrapping_mul(1 | a);
        t = t.wrapping_add((t ^ (t >> 7)).wrapping_mul(61 | t)) ^ t;
        ((t ^ (t >> 14)) as f64) / 4294967296.0
    }
}

/// `rngFor(seed, ...keys)`.
pub fn rng_for(seed: f64, keys: &[i64]) -> Rng {
    let mut h = js::to_uint32(seed) ^ 0x9e3779b9;
    for &k in keys {
        h = (h ^ (k as i32 as u32)).wrapping_mul(2654435761);
        h ^= h >> 13;
    }
    Rng { a: h }
}

/// `noise1(rng)`: 512 values in a Float32Array, smoothstep between lattice points.
pub struct Noise1 {
    v: Vec<f32>,
}

impl Noise1 {
    pub fn new(rng: &mut Rng) -> Noise1 {
        Noise1 { v: (0..512).map(|_| (rng.next() * 2.0 - 1.0) as f32).collect() }
    }

    pub fn at(&self, t: f64) -> f64 {
        let i = t.floor();
        let f = t - i;
        let u = f * f * (3.0 - 2.0 * f);
        let a = self.v[(((i % 512.0) + 512.0) % 512.0) as usize] as f64;
        let b = self.v[((((i + 1.0) % 512.0) + 512.0) % 512.0) as usize] as f64;
        a + (b - a) * u
    }
}

// ---- helpers --------------------------------------------------------------------------------

#[inline]
pub fn clamp(v: f64, a: f64, b: f64) -> f64 {
    js::max(a, js::min(b, v))
}
#[inline]
pub fn smooth(a: f64, b: f64, x: f64) -> f64 {
    let t = clamp((x - a) / (b - a), 0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}
#[inline]
pub fn wrap(a: f64) -> f64 {
    js::atan2(js::sin(a), js::cos(a))
}
#[inline]
pub fn rad(d: f64) -> f64 {
    d * PI / 180.0
}
#[inline]
pub fn cell_of(x: f64, y: f64) -> usize {
    let j = clamp(y.floor(), 0.0, (GH - 1) as f64);
    let i = clamp(x.floor(), 0.0, (GW - 1) as f64);
    (j * GW as f64 + i) as usize
}
#[inline]
pub fn hypot(a: f64, b: f64) -> f64 {
    js::hypot(a, b)
}
#[inline]
pub fn dist(a: &P2, b: &P2) -> f64 {
    js::hypot(a[0] - b[0], a[1] - b[1])
}

pub fn poly_len(p: &[P2]) -> f64 {
    let mut s = 0.0;
    for i in 1..p.len() {
        s += hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]);
    }
    s
}

pub fn resample(p: &[P2], step: f64) -> Vec<P2> {
    if p.len() < 2 {
        return p.to_vec();
    }
    let mut out = vec![p[0]];
    let mut carry = 0.0;
    for i in 1..p.len() {
        let [x0, y0] = p[i - 1];
        let [x1, y1] = p[i];
        let seg = hypot(x1 - x0, y1 - y0);
        let mut d = step - carry;
        while d <= seg {
            let t = d / seg;
            out.push([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t]);
            d += step;
        }
        carry = seg - (d - step);
    }
    let last = p[p.len() - 1];
    let o = out[out.len() - 1];
    if hypot(last[0] - o[0], last[1] - o[1]) > step * 0.3 {
        out.push(last);
    }
    out
}

pub fn smooth_pts(p: &[P2], passes: usize) -> Vec<P2> {
    let mut q = p.to_vec();
    for _ in 0..passes {
        let n = q.len();
        q = (0..n)
            .map(|i| {
                if i == 0 || i == n - 1 {
                    q[i]
                } else {
                    [(q[i - 1][0] + q[i][0] * 2.0 + q[i + 1][0]) / 4.0, (q[i - 1][1] + q[i][1] * 2.0 + q[i + 1][1]) / 4.0]
                }
            })
            .collect();
    }
    q
}

pub fn centroid(p: &[P2]) -> P2 {
    let (mut x, mut y) = (0.0, 0.0);
    for q in p {
        x += q[0];
        y += q[1];
    }
    [x / p.len() as f64, y / p.len() as f64]
}

/// `pointHash(pts, cell)`: cell key -> points, in push order.
pub fn point_hash<T: Copy>(pts: &[T], cell: f64, xy: impl Fn(&T) -> (f64, f64)) -> HashMap<i64, Vec<T>> {
    let mut h: HashMap<i64, Vec<T>> = HashMap::new();
    for p in pts {
        let (x, y) = xy(p);
        h.entry(hkey((x / cell).floor(), (y / cell).floor())).or_default().push(*p);
    }
    h
}

/// The JS spatial-hash key `gx * 4096 + gy`, kept as the same number.
#[inline]
pub fn hkey(gx: f64, gy: f64) -> i64 {
    (gx * 4096.0 + gy) as i64
}

/// The stable sort V8 runs for `Array.prototype.sort` on short arrays (TimSort: the first
/// run, then binary insertion), call for call: it matters for comparators that are not
/// consistent (a random comparator, ties broken one way only). Longer arrays need a
/// consistent comparator; any stable sort then gives V8's order.
pub fn v8_sort<T>(v: &mut Vec<T>, mut cmp: impl FnMut(&T, &T) -> f64) {
    let n = v.len();
    if n < 2 {
        return;
    }
    if n >= 64 {
        v.sort_by(|a, b| {
            let c = cmp(a, b);
            if c < 0.0 {
                std::cmp::Ordering::Less
            } else if c > 0.0 {
                std::cmp::Ordering::Greater
            } else {
                std::cmp::Ordering::Equal
            }
        });
        return;
    }
    // CountAndMakeRun(0, n)
    let mut run = 2;
    let desc = cmp(&v[1], &v[0]) < 0.0;
    for idx in 2..n {
        let o = cmp(&v[idx], &v[idx - 1]);
        if desc {
            if o >= 0.0 || o.is_nan() {
                break;
            }
        } else if o < 0.0 {
            break;
        }
        run += 1;
    }
    if desc {
        v[..run].reverse();
    }
    // BinaryInsertionSort(0, run, n)
    for start in run..n {
        let (mut left, mut right) = (0, start);
        while left < right {
            let mid = left + ((right - left) >> 1);
            if cmp(&v[start], &v[mid]) < 0.0 {
                right = mid;
            } else {
                left = mid + 1;
            }
        }
        let p = v.remove(start);
        v.insert(left, p);
    }
}

// ---- the ink sheet --------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Hit {
    No,
    Edge,
    Ink,
    SelfInk,
}

pub type Related = Rc<dyn Fn(i32, i32) -> bool>;

pub struct Sheet {
    pub owner: Vec<i32>,
    pub arc: Vec<f32>,
    pub related: Option<Related>,
}

impl Sheet {
    pub fn new() -> Sheet {
        Sheet { owner: vec![0; N], arc: vec![0.0; N], related: None }
    }

    pub fn mark(&mut self, x: f64, y: f64, id: i32, s: f64, r: f64) {
        let mut j = (y - r).floor();
        while j <= (y + r).floor() {
            if j >= 0.0 && j < GH as f64 {
                let mut i = (x - r).floor();
                while i <= (x + r).floor() {
                    if i >= 0.0 && i < GW as f64 && hypot(i + 0.5 - x, j + 0.5 - y) <= r + 0.2 {
                        let c = j as usize * GW + i as usize;
                        if self.owner[c] == 0 {
                            self.owner[c] = id;
                            self.arc[c] = s as f32;
                        }
                    }
                    i += 1.0;
                }
            }
            j += 1.0;
        }
    }

    pub fn hit(&self, x: f64, y: f64, id: i32, s: f64, closing: bool) -> Hit {
        if x < MARGIN || x > W - MARGIN || y < MARGIN || y > H - MARGIN {
            return Hit::Edge;
        }
        let c = cell_of(x, y);
        let o = self.owner[c];
        if o == 0 {
            return Hit::No;
        }
        if o != id {
            let rel = self.related.as_ref().is_some_and(|f| o > 0 && f(o, id));
            return if rel { Hit::No } else { Hit::Ink };
        }
        let arc = self.arc[c] as f64;
        if s - arc > SELFWIN {
            return if closing && arc < CLOSEARC { Hit::No } else { Hit::SelfInk };
        }
        Hit::No
    }
}

impl Default for Sheet {
    fn default() -> Self {
        Sheet::new()
    }
}

// ---- fields ---------------------------------------------------------------------------------

/// `chamfer(seedMask)`: unclamped chamfer distance, Float32Array.
pub fn chamfer(seed: &[u8]) -> Vec<f32> {
    let d2 = std::f64::consts::SQRT_2;
    let mut d: Vec<f32> = seed.iter().map(|&s| if s != 0 { 0.0 } else { 1e6 }).collect();
    for j in 0..GH {
        for i in 0..GW {
            let c = j * GW + i;
            let mut v = d[c] as f64;
            if i > 0 {
                v = js::min(v, d[c - 1] as f64 + 1.0);
            }
            if j > 0 {
                v = js::min(v, d[c - GW] as f64 + 1.0);
                if i > 0 {
                    v = js::min(v, d[c - GW - 1] as f64 + d2);
                }
                if i < GW - 1 {
                    v = js::min(v, d[c - GW + 1] as f64 + d2);
                }
            }
            d[c] = v as f32;
        }
    }
    for j in (0..GH).rev() {
        for i in (0..GW).rev() {
            let c = j * GW + i;
            let mut v = d[c] as f64;
            if i < GW - 1 {
                v = js::min(v, d[c + 1] as f64 + 1.0);
            }
            if j < GH - 1 {
                v = js::min(v, d[c + GW] as f64 + 1.0);
                if i < GW - 1 {
                    v = js::min(v, d[c + GW + 1] as f64 + d2);
                }
                if i > 0 {
                    v = js::min(v, d[c + GW - 1] as f64 + d2);
                }
            }
            d[c] = v as f32;
        }
    }
    d
}

pub struct Iso {
    pub pts: Vec<P2>,
    pub closed: bool,
}

/// `isolines(val, valid, level, minLen)`.
pub fn isolines(val: &[f32], valid: &[u8], level: f64, min_len: f64) -> Vec<Iso> {
    let v = |c: usize| val[c] as f64 - level;
    let edge_pt = |id: usize| -> P2 {
        let c = id >> 1;
        let i = c % GW;
        let j = c / GW;
        let horiz = id & 1 == 0;
        let a = v(c);
        let b = if horiz { v(c + 1) } else { v(c + GW) };
        let t = clamp(a / (a - b), 0.0, 1.0);
        if horiz {
            [i as f64 + 0.5 + t, j as f64 + 0.5]
        } else {
            [i as f64 + 0.5, j as f64 + 0.5 + t]
        }
    };
    let mut segs: Vec<[usize; 2]> = Vec::new();
    for j in 0..GH - 1 {
        for i in 0..GW - 1 {
            let c = j * GW + i;
            if !(valid[c] != 0 && valid[c + 1] != 0 && valid[c + GW] != 0 && valid[c + GW + 1] != 0) {
                continue;
            }
            let tl = v(c) > 0.0;
            let tr = v(c + 1) > 0.0;
            let br = v(c + GW + 1) > 0.0;
            let bl = v(c + GW) > 0.0;
            let mut e = Vec::with_capacity(4);
            if tl != tr {
                e.push(c * 2);
            }
            if tr != br {
                e.push((c + 1) * 2 + 1);
            }
            if br != bl {
                e.push((c + GW) * 2);
            }
            if bl != tl {
                e.push(c * 2 + 1);
            }
            if e.len() == 2 {
                segs.push([e[0], e[1]]);
            } else if e.len() == 4 {
                segs.push([e[0], e[1]]);
                segs.push([e[2], e[3]]);
            }
        }
    }
    let mut adj: HashMap<usize, Vec<usize>> = HashMap::new();
    for (k, s) in segs.iter().enumerate() {
        for &id in s {
            adj.entry(id).or_default().push(k);
        }
    }
    let mut used = vec![false; segs.len()];
    let mut out = Vec::new();
    let extend = |chain: &mut Vec<usize>, mut end: usize, used: &mut Vec<bool>| -> usize {
        loop {
            let nxt = adj.get(&end).and_then(|a| a.iter().copied().find(|&q| !used[q]));
            let Some(nxt) = nxt else { return end };
            used[nxt] = true;
            end = if segs[nxt][0] == end { segs[nxt][1] } else { segs[nxt][0] };
            chain.push(end);
        }
    };
    for k in 0..segs.len() {
        if used[k] {
            continue;
        }
        used[k] = true;
        let mut fwd = vec![segs[k][0], segs[k][1]];
        let end_f = extend(&mut fwd, segs[k][1], &mut used);
        let closed = end_f == segs[k][0];
        let ids = if !closed {
            let mut back = vec![segs[k][0]];
            extend(&mut back, segs[k][0], &mut used);
            back.reverse();
            back.extend_from_slice(&fwd[1..]);
            back
        } else {
            fwd
        };
        let pts: Vec<P2> = ids.iter().map(|&id| edge_pt(id)).collect();
        if poly_len(&pts) >= min_len {
            out.push(Iso { pts, closed });
        }
    }
    out
}

// ---- cores ----------------------------------------------------------------------------------

pub const BETA: f64 = 8.0;
pub const TAU_OUT: f64 = 0.4;
const CAMP_WEIGHT: [f64; 4] = [0.0, 1.0, 0.6, 0.3];

#[derive(Clone)]
pub struct Core {
    pub pts: Vec<P2>,
    /// 0 = void; 1..3 a camp.
    pub camp: i32,
    pub void: bool,
    pub r: f64,
    pub i: usize,
}

fn normal(rng: &mut Rng) -> f64 {
    let a = js::log(1.0 - rng.next());
    (-2.0 * a).sqrt() * js::cos(2.0 * PI * rng.next())
}

struct CampNoise {
    g: Vec<f64>,
    gx: usize,
    ox: f64,
    oy: f64,
}

impl CampNoise {
    fn new(seed: f64, camp: i64) -> CampNoise {
        let mut rng = rng_for(seed, &[900 + camp]);
        let step = 90.0;
        let gx = (W / step).ceil() as usize + 2;
        let gy = (H / step).ceil() as usize + 2;
        let g: Vec<f64> = (0..gx * gy).map(|_| rng.next()).collect();
        let ox = rng.next() * step;
        let oy = rng.next() * step;
        CampNoise { g, gx, ox, oy }
    }

    fn at(&self, x: f64, y: f64) -> f64 {
        let step = 90.0;
        let u = (x + self.ox) / step;
        let v = (y + self.oy) / step;
        let i = u.floor();
        let j = v.floor();
        let fu = u - i;
        let fv = v - j;
        let s = |t: f64| t * t * (3.0 - 2.0 * t);
        let (i, j, gx) = (i as usize, j as usize, self.gx);
        let (a, b, c, d) = (self.g[j * gx + i], self.g[j * gx + i + 1], self.g[(j + 1) * gx + i], self.g[(j + 1) * gx + i + 1]);
        (a + (b - a) * s(fu)) * (1.0 - s(fv)) + (c + (d - c) * s(fu)) * s(fv)
    }
}

/// The raw cores of `randomSheet`: points, kind void or attract (camp 'auto').
pub struct RawCore {
    pub pts: Vec<P2>,
    pub void: bool,
}

/// `resolveCores(cores, prm, seed)`.
pub fn resolve_cores(raw: &[RawCore], reach: f64, spread: f64, camps: usize, seed: f64) -> Vec<Core> {
    let noises = [None, Some(CampNoise::new(seed, 1)), Some(CampNoise::new(seed, 2)), Some(CampNoise::new(seed, 3))];
    raw.iter()
        .enumerate()
        .map(|(i, c)| {
            let mut rng = rng_for(seed, &[i as i64 + 1, 77]);
            let r = reach * clamp(js::exp(spread * normal(&mut rng)), 0.5, 4.0) * if c.void { 2.2 } else { 1.0 };
            let mut camp = 0;
            if !c.void {
                let [x, y] = centroid(&c.pts);
                let mut best = -1e9;
                for k in 1..=camps {
                    let s = noises[k].as_ref().unwrap().at(x, y) + js::log(CAMP_WEIGHT[k]) * 0.12 + (rng.next() - 0.5) * 0.2;
                    if s > best {
                        best = s;
                        camp = k as i32;
                    }
                }
            }
            Core { pts: c.pts.clone(), camp, void: c.void, r, i }
        })
        .collect()
}

const TYPES: [&str; 6] = ["arc", "hook", "zig", "loop", "scrawl", "line"];

/// `makeCore(type, L, x, y, a, rng)` (the rng is not used by the JS either).
pub fn make_core(ty: &str, l: f64, x: f64, y: f64, a: f64) -> Vec<P2> {
    let mut pts = Vec::new();
    let n = js::max(6.0, js::round(l / 1.5));
    let ca = js::cos(a);
    let sa = js::sin(a);
    let mut put = |u: f64, v: f64| pts.push([x + u * ca - v * sa, y + u * sa + v * ca]);
    let mut k = 0.0;
    while k <= n {
        let t = k / n;
        let u = (t - 0.5) * l;
        match ty {
            "arc" => put(u, js::sin(t * PI) * l * 0.28),
            "hook" => {
                let b = js::max(0.0, t - 0.65) / 0.35;
                put(u * (1.0 - b * 0.8), -b * b * l * 0.35)
            }
            "zig" => {
                let m = js::max(2.0, js::round(n / 5.0));
                put(u, ((k % m) / m - 0.5) * l * 0.22)
            }
            "loop" => {
                let th = t * PI * 2.0 * 1.15;
                put(js::cos(th) * l * 0.18 + u * 0.35, js::sin(th) * l * 0.18)
            }
            "scrawl" => put(u, js::sin(t * 17.0) * l * 0.07 + js::sin(t * 5.0) * l * 0.12),
            _ => put(u, 0.0),
        }
        k += 1.0;
    }
    smooth_pts(&pts, 1).into_iter().map(|[px, py]| [clamp(px, 4.0, W - 4.0), clamp(py, 4.0, H - 4.0)]).collect()
}

/// `randomSheet(seed)`: the cores and how many camps.
pub fn random_sheet(seed: f64) -> (Vec<RawCore>, usize) {
    let mut rng = Rng::mulberry(seed * 7919.0 + 13.0);
    let u = rng.next();
    let mix = if u < 0.4 { 2 } else if u < 0.8 { 3 } else { 1 };
    let n = 8 + (rng.next() * 5.0).floor() as usize;
    let mut cores = Vec::new();
    for _ in 0..n {
        let l = 8.0 + 95.0 * js::pow(rng.next(), 2.2);
        let ty = TYPES[(rng.next() * 6.0).floor() as usize];
        let x = 25.0 + rng.next() * (W - 50.0);
        let y = 20.0 + rng.next() * (H - 40.0);
        let a = rng.next() * PI * 2.0;
        cores.push(RawCore { pts: make_core(ty, l, x, y, a), void: false });
    }
    if mix == 1 {
        for _ in 0..2 {
            let at = 2 + (rng.next() * (cores.len() - 2) as f64).floor() as usize;
            let ty = TYPES[(rng.next() * 6.0).floor() as usize];
            let l = 30.0 + 60.0 * rng.next();
            let x = 40.0 + rng.next() * (W - 80.0);
            let y = 30.0 + rng.next() * (H - 60.0);
            let a = rng.next() * PI * 2.0;
            cores.insert(at, RawCore { pts: make_core(ty, l, x, y, a), void: true });
        }
    }
    (cores, mix)
}

// ---- the v2 territory: camp fields ----------------------------------------------------------

pub struct Territory {
    pub seed: f64,
    pub eps: f64,
    pub voids: bool,
    pub borders: bool,
    pub outer: bool,
    pub disregard: f64,
    pub s: [Vec<f64>; 4],
    pub present: [bool; 4],
    dist: HashMap<usize, Rc<Vec<f32>>>,
}

impl Territory {
    pub fn new(seed: f64, eps: f64, disregard: f64) -> Territory {
        Territory {
            seed,
            eps,
            voids: true,
            borders: true,
            outer: true,
            disregard,
            s: [vec![0.0; N], vec![0.0; N], vec![0.0; N], vec![0.0; N]],
            present: [false; 4],
            dist: HashMap::new(),
        }
    }

    fn core_dist(&mut self, core: &Core) -> Rc<Vec<f32>> {
        if let Some(d) = self.dist.get(&core.i) {
            return d.clone();
        }
        let mut m = vec![0u8; N];
        for [x, y] in resample(&core.pts, 0.5) {
            m[cell_of(x, y)] = 1;
        }
        let d = Rc::new(chamfer(&m));
        self.dist.insert(core.i, d.clone());
        d
    }

    pub fn add(&mut self, core: &Core) {
        let d = self.core_dist(core);
        let inv = BETA / (core.r * core.r);
        let s = &mut self.s[core.camp as usize];
        for c in 0..N {
            let dc = d[c] as f64;
            let g = dc * dc * inv;
            if g < 700.0 {
                s[c] += js::exp(-g);
            }
        }
        self.present[core.camp as usize] = true;
    }

    pub fn sub(&mut self, core: &Core) {
        let d = self.core_dist(core);
        let inv = BETA / (core.r * core.r);
        let s = &mut self.s[core.camp as usize];
        for c in 0..N {
            let dc = d[c] as f64;
            let g = dc * dc * inv;
            if g < 700.0 {
                s[c] = js::max(0.0, s[c] - js::exp(-g));
            }
        }
    }

    /// `arrive(core, cores, done)` as far as it shapes the fields (see the module docs).
    pub fn arrive(&mut self, core: &Core, done: &[Core]) {
        let mut rng = rng_for(self.seed, &[core.i as i64 + 1, 44]);
        self.add(core);
        if core.camp == 0 {
            return;
        }
        let rivals: Vec<&Core> = done.iter().filter(|o| o.camp > 0 && o.camp != core.camp).collect();
        if !rivals.is_empty() && rng.next() < self.disregard {
            let d = rivals[(rng.next() * rivals.len() as f64).floor() as usize].clone();
            self.sub(&d);
            self.add(&d);
        }
    }

    /// `labels(S)`.
    pub fn labels(&self) -> Vec<i8> {
        let thr = js::pow(self.eps, BETA);
        let s = &self.s;
        (0..N)
            .map(|c| {
                let (mut b, mut bv) = (0i8, thr);
                for k in 1..=3 {
                    if s[k][c] > bv {
                        bv = s[k][c];
                        b = k as i8;
                    }
                }
                if self.voids && s[0][c] > thr && s[0][c] * 3.0 > bv {
                    b = -1;
                }
                b
            })
            .collect()
    }

    /// `contours(S, L)`: borders between camps and outer limits; points carry their contest.
    pub fn contours(&self, l: &[i8]) -> Vec<Contour> {
        let s = &self.s;
        let mut out = Vec::new();
        let log_s = |k: usize| -> Vec<f32> { (0..N).map(|c| js::log(s[k][c] + 1e-300) as f32).collect() };
        let lg: Vec<Option<Vec<f32>>> = (0..4).map(|k| (k > 0 && self.present[k]).then(|| log_s(k))).collect();
        let inf = |k: usize, c: usize| js::pow(s[k][c], 1.0 / BETA);
        if self.borders {
            for k in 1..=3usize {
                let Some(lk) = lg[k].as_ref() else { continue };
                let others: Vec<usize> = (1..=3).filter(|&j| j != k && lg[j].is_some()).collect();
                if others.is_empty() {
                    continue;
                }
                let mut val = vec![0f32; N];
                let mut valid = vec![0u8; N];
                for c in 0..N {
                    if l[c] <= 0 {
                        continue;
                    }
                    let mut m = -1e30f64;
                    for &j in &others {
                        let v = lg[j].as_ref().unwrap()[c] as f64;
                        if v > m {
                            m = v;
                        }
                    }
                    val[c] = (lk[c] as f64 - m) as f32;
                    valid[c] = 1;
                }
                for line in isolines(&val, &valid, 0.0, 4.0) {
                    let pts = resample(&line.pts, 1.0)
                        .into_iter()
                        .map(|[x, y]| {
                            let c = cell_of(x, y);
                            let mut m = 0.0;
                            for &j in &others {
                                m = js::max(m, inf(j, c));
                            }
                            [x, y, js::min(inf(k, c), m)]
                        })
                        .collect();
                    out.push(Contour { outer: false, closed: line.closed, pts });
                }
            }
        }
        if self.outer {
            for k in 1..=3usize {
                let Some(lk) = lg[k].as_ref() else { continue };
                let mut val = vec![0f32; N];
                let mut valid = vec![0u8; N];
                let lv = BETA * js::log(TAU_OUT);
                for c in 0..N {
                    if l[c] == k as i8 || l[c] == 0 {
                        valid[c] = 1;
                        val[c] = (lk[c] as f64 - lv) as f32;
                    }
                }
                for line in isolines(&val, &valid, 0.0, 6.0) {
                    let pts = resample(&line.pts, 1.0).into_iter().map(|[x, y]| [x, y, TAU_OUT]).collect();
                    out.push(Contour { outer: true, closed: line.closed, pts });
                }
            }
        }
        out
    }
}

pub struct Contour {
    pub outer: bool,
    pub closed: bool,
    pub pts: Vec<[f64; 3]>,
}

/// `runTerritory` up to the render: resolve the cores and let them arrive, last drawn first.
pub fn territory(raw: &[RawCore], camps: usize, seed: f64, reach: f64, spread: f64, eps: f64, disregard: f64) -> (Territory, Vec<Core>) {
    let cores = resolve_cores(raw, reach, spread, camps, seed);
    let mut t = Territory::new(seed, eps, disregard);
    let mut done: Vec<Core> = Vec::new();
    for i in (0..cores.len()).rev() {
        t.arrive(&cores[i], &done);
        done.push(cores[i].clone());
    }
    (t, cores)
}

// ---- the hand -------------------------------------------------------------------------------

pub fn catmull_rom(p: &[P2], step: f64) -> Vec<P2> {
    if p.len() < 3 {
        return p.to_vec();
    }
    let mut out = Vec::new();
    for i in 0..p.len() - 1 {
        let p0 = p[i.saturating_sub(1)];
        let p1 = p[i];
        let p2 = p[i + 1];
        let p3 = p[(i + 2).min(p.len() - 1)];
        let n = js::max(1.0, (hypot(p2[0] - p1[0], p2[1] - p1[1]) / step).ceil());
        let mut k = 0.0;
        while k < n {
            let t = k / n;
            let t2 = t * t;
            let t3 = t2 * t;
            let f = |a: f64, b: f64, c: f64, d: f64| 0.5 * (2.0 * b + (-a + c) * t + (2.0 * a - 5.0 * b + 4.0 * c - d) * t2 + (-a + 3.0 * b - 3.0 * c + d) * t3);
            out.push([f(p0[0], p1[0], p2[0], p3[0]), f(p0[1], p1[1], p2[1], p3[1])]);
            k += 1.0;
        }
    }
    out.push(p[p.len() - 1]);
    out
}

#[derive(Clone, Copy, Debug)]
pub struct Hand {
    pub a: f64,
    pub l1: f64,
    pub l2: f64,
    pub gate: f64,
    pub over: f64,
    pub curl: f64,
    pub lift: f64,
    pub tremor: f64,
    pub step: f64,
}

/// `makeHands(seed, prm)`: loose and firm.
pub fn make_hands(seed: f64, sway: f64, overshoot: f64, lifts: f64, tremor: f64) -> (Hand, Hand) {
    let mut r = rng_for(seed, &[700]);
    let a = 0.45 * sway * (0.8 + 0.4 * r.next());
    let l1 = 25.0 + 35.0 * r.next();
    let l2 = 8.0 + 7.0 * r.next();
    let curl = 0.1 + 0.3 * r.next();
    let loose = Hand { a, l1, l2, gate: 1.0, over: 2.5 * overshoot, curl, lift: 0.3 * lifts, tremor: 0.0, step: 2.0 };
    let a = 0.18 * sway * (0.8 + 0.4 * r.next());
    let l1 = 25.0 + 35.0 * r.next();
    let l2 = 8.0 + 7.0 * r.next();
    let curl = 0.1 + 0.3 * r.next();
    let firm = Hand { a, l1, l2, gate: -1.0, over: 1.0 * overshoot, curl, lift: 0.15 * lifts, tremor: 0.03 * tremor, step: 2.0 };
    (loose, firm)
}

/// `handLine(P, hand, rng, closed = false)`.
pub fn hand_line(p: &[P2], hand: &Hand, rng: &mut Rng) -> Vec<Vec<P2>> {
    if p.len() < 2 || poly_len(p) < 1.5 {
        return Vec::new();
    }
    let ctrl = resample(p, hand.step);
    if ctrl.len() < 2 {
        return Vec::new();
    }
    let mut q = catmull_rom(&ctrl, 0.5);
    if hand.over > 0.1 && q.len() > 6 {
        let ext = |a: P2, b: P2, c: P2, rng: &mut Rng| -> Vec<P2> {
            let bend = wrap(js::atan2(c[1] - b[1], c[0] - b[0]) - js::atan2(b[1] - a[1], b[0] - a[0]));
            let sb = js::sign(bend);
            let sb = if sb == 0.0 || sb.is_nan() { 1.0 } else { sb };
            let sgn = if rng.next() < 0.7 { sb } else { -sb };
            let mut ang = js::atan2(c[1] - b[1], c[0] - b[0]);
            let [mut x, mut y] = c;
            let mut pts = Vec::new();
            let len = hand.over * (0.4 + 0.8 * rng.next());
            let mut t = 0.5;
            while t <= len {
                ang += sgn * hand.curl * (2.0 * t) * 0.5;
                x += js::cos(ang) * 0.5;
                y += js::sin(ang) * 0.5;
                pts.push([x, y]);
                t += 0.5;
            }
            pts
        };
        let n = q.len();
        let tail = ext(q[n - 5], q[n - 3], q[n - 1], rng);
        let mut head = ext(q[4], q[2], q[0], rng);
        head.reverse();
        head.extend_from_slice(&q);
        head.extend(tail);
        q = head;
    }
    let n = q.len();
    let mut kap = vec![0f32; n];
    for i in 2..n.saturating_sub(2) {
        let a = js::atan2(q[i][1] - q[i - 2][1], q[i][0] - q[i - 2][0]);
        let b = js::atan2(q[i + 2][1] - q[i][1], q[i + 2][0] - q[i][0]);
        kap[i] = (wrap(b - a).abs() / 2.0) as f32;
    }
    let ph = rng.next() * 100.0;
    let n1 = Noise1::new(rng);
    let n2 = Noise1::new(rng);
    let n3 = Noise1::new(rng);
    let mut s = 0.0;
    let out: Vec<P2> = (0..n)
        .map(|i| {
            let p = q[i];
            if i > 0 {
                s += hypot(p[0] - q[i - 1][0], p[1] - q[i - 1][1]);
            }
            let a = q[i.saturating_sub(1)];
            let b = q[(i + 1).min(n - 1)];
            let l = hypot(b[0] - a[0], b[1] - a[1]);
            let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
            let nx = -(b[1] - a[1]) / l;
            let ny = (b[0] - a[0]) / l;
            let g = smooth(0.0, 0.15, kap[i] as f64);
            let gate = if hand.gate > 0.0 { 1.0 - 0.7 * g } else { 0.3 + 0.7 * g };
            let d = hand.a * gate * (n1.at(ph + s / hand.l1) + 0.4 * n2.at(ph + s / hand.l2)) + hand.tremor * n3.at(ph + s / 1.5);
            [p[0] + nx * d, p[1] + ny * d]
        })
        .collect();
    if hand.lift > 0.0 && poly_len(&out) > 40.0 && rng.next() < hand.lift {
        let k = (out.len() as f64 * (0.3 + 0.4 * rng.next())).floor() as usize;
        let gap = js::round((1.5 + 1.5 * rng.next()) / 0.5) as usize;
        if k + gap + 4 < out.len() {
            let a_part = out[..k].to_vec();
            let back = (k + gap).saturating_sub(2);
            let a = out[back];
            let b = out[(back + 1).min(out.len() - 1)];
            let l = hypot(b[0] - a[0], b[1] - a[1]);
            let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
            let off = if rng.next() < 0.5 { -1.0 } else { 1.0 } * 0.3;
            let nx = -(b[1] - a[1]) / l * off;
            let ny = (b[0] - a[0]) / l * off;
            let b_part: Vec<P2> = out[back..].iter().map(|p| [p[0] + nx, p[1] + ny]).collect();
            return [a_part, b_part].into_iter().filter(|p| p.len() > 1).collect();
        }
    }
    vec![out]
}

// ---- the contour graph ----------------------------------------------------------------------

pub struct GNode {
    pub x: f64,
    pub y: f64,
    pub k: f64,
    pub edges: Vec<usize>,
}

pub struct GEdge {
    pub id: usize,
    pub pts: Vec<P2>,
    pub a: usize,
    pub b: usize,
    pub len: f64,
}

pub struct Graph {
    pub nodes: Vec<GNode>,
    pub edges: Vec<GEdge>,
}

/// `contourGraph(polys, snap)`.
pub fn contour_graph(polys: &[Vec<P2>], snap: f64) -> Graph {
    let p: Vec<Vec<P2>> = polys.iter().map(|q| resample(q, 1.0)).filter(|q| q.len() >= 3).collect();
    let cell = snap;
    let key = |x: f64, y: f64| hkey((x / cell).floor(), (y / cell).floor());
    let mut hash: HashMap<i64, Vec<(usize, usize)>> = HashMap::new();
    for (a, pl) in p.iter().enumerate() {
        for (i, q) in pl.iter().enumerate() {
            hash.entry(key(q[0], q[1])).or_default().push((a, i));
        }
    }
    let near = |x: f64, y: f64, r: f64, skip: usize| -> Option<(usize, usize)> {
        let mut best = None;
        let mut bd = r * r;
        let gx = (x / cell).floor();
        let gy = (y / cell).floor();
        for u in -1..=1 {
            for v in -1..=1 {
                for &(a, i) in hash.get(&hkey(gx + u as f64, gy + v as f64)).map(|b| b.as_slice()).unwrap_or(&[]) {
                    if a == skip {
                        continue;
                    }
                    let q = p[a][i];
                    let d = (q[0] - x) * (q[0] - x) + (q[1] - y) * (q[1] - y);
                    if d < bd {
                        bd = d;
                        best = Some((a, i));
                    }
                }
            }
        }
        best
    };
    // cuts as insertion-ordered sets (sorted afterwards, so the order is moot)
    let mut cuts: Vec<Vec<usize>> = p.iter().map(|_| Vec::new()).collect();
    let add_cut = |cuts: &mut Vec<Vec<usize>>, a: usize, i: usize| {
        if !cuts[a].contains(&i) {
            cuts[a].push(i);
        }
    };
    for (a, pl) in p.iter().enumerate() {
        add_cut(&mut cuts, a, 0);
        add_cut(&mut cuts, a, pl.len() - 1);
        for e in [0, pl.len() - 1] {
            if let Some((ha, hi)) = near(pl[e][0], pl[e][1], snap, a) {
                add_cut(&mut cuts, ha, hi);
            }
        }
    }
    let mut nodes: Vec<GNode> = Vec::new();
    let node_at = |nodes: &mut Vec<GNode>, x: f64, y: f64| -> usize {
        for (id, n) in nodes.iter_mut().enumerate() {
            if hypot(n.x - x, n.y - y) < snap {
                n.x = (n.x * n.k + x) / (n.k + 1.0);
                n.y = (n.y * n.k + y) / (n.k + 1.0);
                n.k += 1.0;
                return id;
            }
        }
        nodes.push(GNode { x, y, k: 1.0, edges: Vec::new() });
        nodes.len() - 1
    };
    let mut edges: Vec<GEdge> = Vec::new();
    for (a, pl) in p.iter().enumerate() {
        let mut cs = cuts[a].clone();
        cs.sort_unstable();
        for t in 0..cs.len().saturating_sub(1) {
            let (i0, i1) = (cs[t], cs[t + 1]);
            if i1 - i0 < 2 {
                continue;
            }
            let pts = pl[i0..=i1].to_vec();
            let n0 = node_at(&mut nodes, pts[0][0], pts[0][1]);
            let n1 = node_at(&mut nodes, pts[pts.len() - 1][0], pts[pts.len() - 1][1]);
            let id = edges.len();
            let len = poly_len(&pts);
            edges.push(GEdge { id, pts, a: n0, b: n1, len });
            nodes[n0].edges.push(id);
            if n1 != n0 {
                nodes[n1].edges.push(id);
            }
        }
    }
    Graph { nodes, edges }
}

/// `edgeFrom(g, eid, n)`: the edge's points oriented away from node n.
pub fn edge_from(g: &Graph, eid: usize, n: usize) -> Vec<P2> {
    let e = &g.edges[eid];
    if e.a == n {
        e.pts.clone()
    } else {
        let mut p = e.pts.clone();
        p.reverse();
        p
    }
}

pub fn other_end(g: &Graph, eid: usize, n: usize) -> usize {
    let e = &g.edges[eid];
    if e.a == n {
        e.b
    } else {
        e.a
    }
}
