//! `eigen_fill` <- axibridge/effects/eigen_fill.py + effects/_eigenmode.py
//!
//! NOT bit-identical (RESULTS-rsfx2.md): the eigensolve is `eigensolve::lowest` (banded Cholesky
//! shift-invert + block Lanczos on Accelerate) instead of scipy's SuperLU + ARPACK, so the mode
//! vectors agree with Python's to solver precision, not to the bit. Everything around it is
//! Python's arithmetic step for step: the even-odd region (GEOS), the scanline raster (its
//! scanline origin fixed in both engines on 2026-11-24, see `slices`), scipy's exact feature transform for the held
//! extension, the generalised problem's mass sampler, the sign / peak pinning and float32 storage,
//! the degeneracy groups, the least-ink `_settle` sweep, the blend (float32 where numpy's weak
//! Python scalars keep float32), the padded Gaussian, the levels, marching squares and the clip.
//!
//! The solved basis is cached per process (as Python's `_CACHE`, keyed on the sampled mask, k,
//! pitch and density) so a Mode drag inside one k bucket is one solve. Python settles a
//! degenerate group in place in its cached basis, so its output can depend on which modes the
//! process drew before (a spread or chord partner outside the current mode's group is settled
//! only if visited earlier). The port is deterministic instead: the result is always that of a
//! fresh Python process, only the current mode's group settled.

use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock};

use crate::context::EffectContext;
use crate::geom::poly::{Buffer, Geom, GeomLike, GeomOps, LINESTRING, POLYGON};
use crate::geom::{is_closed, Path, Pt};
use crate::gesture::npmath;
use crate::gesture::nprandom::Rng;
use crate::gesture::scipy::{gaussian_filter2d, Mode};
use crate::image::assets::sample_rows;
use crate::image::tone::read_channel;
use crate::marching::trace_contours;
use crate::modules::eigensolve::{lowest, Band};
use crate::modules::image_threshold::read_rotate;
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::EffectModule;

const DENSITY_CONTRAST: f64 = 8.0;
const MAX_NODES: usize = 40_000;
const MAX_MODES: usize = 256;
const NODES_PER_MODE: usize = 12;
const K_BUCKET: usize = 16;
const EXTEND_CELLS: f64 = 2.0;
const EDGE_SMOOTH: f64 = 0.6;
const DEGENERACY_GAP: f64 = 0.25;
const GAP_WINDOW: usize = 9;
const CACHE_MAX_ENTRIES: usize = 16;

pub struct EigenFillParams {
    pub mode: i64,
    pub mix: f64,
    pub spread: i64,
    pub field: String,
    pub levels: i64,
    pub level_bias: f64,
    pub detail: f64,
    pub inset: f64,
    pub outline: bool,
    pub min_length: f64,
    pub density: f64,
    pub image: String,
    pub channel: String,
    pub black_generation: f64,
    pub rotate: i64,
    pub frame: f64,
}

impl FromParams for EigenFillParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let mode = r.int("mode", 6, ge_le(1.0, 200.0))?;
        let mix = r.float("mix", 0.0, ge_le(-1.0, 1.0))?;
        let spread = r.int("spread", 0, ge_le(0.0, 24.0))?;
        let field = r.choice("field", "displacement", &["displacement", "sand"])?;
        let levels = r.int("levels", 9, ge_le(1.0, 41.0))?;
        let level_bias = r.float("level_bias", 0.6, ge_le(0.0, 1.0))?;
        let detail = r.float("detail", 1.5, ge_le(0.5, 8.0))?;
        let inset = r.float("inset", 0.5, ge_le(0.0, 10.0))?;
        let outline = r.bool("outline", true)?;
        let min_length = r.float("min_length", 0.5, ge_le(0.0, 20.0))?;
        let density = r.float("density", 0.0, ge_le(0.0, 1.0))?;
        let image = r.str("image", "")?;
        let (channel, black_generation) = read_channel(r)?;
        let rotate = read_rotate(r)?;
        let frame = r.float("frame", 0.0, ge_le(0.0, 1.0))?;
        Ok(EigenFillParams { mode, mix, spread, field, levels, level_bias, detail, inset, outline, min_length,
                             density, image, channel, black_generation, rotate, frame })
    }
}

pub struct EigenFill;

/// `_sampler`: node coordinates -> mass per node, or None for a uniform membrane.
struct Mass {
    grid: Arc<crate::image::assets::Plane>,
    minx: f64,
    miny: f64,
    span_x: f64,
    span_y: f64,
    contrast: f64,
}

impl Mass {
    fn at(&self, x: f64, y: f64) -> f64 {
        let (iw, ih) = (self.grid.w as i64, self.grid.h as i64);
        let cx = ((((x - self.minx) / self.span_x * iw as f64) as i64).max(0)).min(iw - 1);
        let cy = ((((y - self.miny) / self.span_y * ih as f64) as i64).max(0)).min(ih - 1);
        let v = self.grid.v[(cy * iw + cx) as usize];
        pyfloat::pow(self.contrast, 1.0 - 2.0 * v)
    }
}

fn sampler(p: &EigenFillParams, bounds: (f64, f64, f64, f64)) -> Result<Option<Mass>, String> {
    if p.density <= 0.0 || p.image.is_empty() {
        return Ok(None);
    }
    let Some(grid) = sample_rows(&p.image, p.frame, &p.channel, p.black_generation, p.rotate, 0.0, None)? else {
        return Ok(None);
    };
    let (minx, miny, maxx, maxy) = bounds;
    Ok(Some(Mass {
        grid,
        minx,
        miny,
        span_x: pyfloat::max(maxx - minx, 1e-6),
        span_y: pyfloat::max(maxy - miny, 1e-6),
        contrast: 1.0 + (DENSITY_CONTRAST - 1.0) * p.density,
    }))
}

impl EffectModule for EigenFill {
    type P = EigenFillParams;
    const ID: &'static str = "eigen_fill";

    fn apply(paths: &[Path], p: &EigenFillParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("eigen_fill")
    }

    fn try_apply(paths: &[Path], p: &EigenFillParams, _ctx: &EffectContext) -> Result<Vec<Path>, String> {
        let mut out: Vec<Path> = Vec::new();
        let mut shapes: Vec<Geom> = Vec::new();
        for path in paths {
            if !(path.filled && is_closed(&path.points)) {
                out.push(path.clone());
                continue;
            }
            if p.outline {
                out.push(path.clone());
            }
            let mut poly = Geom::polygon(&path.points)?;
            if !poly.is_valid()? {
                poly = poly.buffer(0.0, &Buffer::METHOD)?;
            }
            if !poly.is_empty() {
                shapes.push(poly);
            }
        }
        let mut it = shapes.into_iter();
        let Some(mut region) = it.next() else { return Ok(out) };
        for poly in it {
            region = region.symmetric_difference(&poly)?;
        }
        let mass = sampler(p, region.bounds())?;
        let sand = p.field == "sand";
        let parts = region.parts();
        for sub in parts {
            if sub.type_id() != POLYGON || sub.is_empty() {
                continue;
            }
            let Some(basis) = basis(&sub, p.detail, (p.mode + p.spread) as usize, mass.as_ref())? else { continue };
            let clip = if p.inset > 0.0 { sub.buffer(-p.inset, &Buffer::METHOD)? } else { sub.to_owned_geom() };
            if clip.is_empty() {
                continue;
            }
            let (field, (ox, oy)) = contour_field(&basis, p.mode, p.mix, p.spread, sand);
            for level in contour_levels(p.levels, p.level_bias, sand) {
                for lp in trace_contours(&field, level, basis.pitch) {
                    let pts: Vec<Pt> = lp.iter().map(|&(x, y)| (x + ox, y + oy)).collect();
                    let cut = Geom::line_string(&pts)?.intersection(&clip)?;
                    for part in cut.parts() {
                        if part.type_id() != LINESTRING || part.is_empty() {
                            continue;
                        }
                        if part.length() < p.min_length {
                            continue;
                        }
                        out.push(Path::new(part.coords(), false));
                    }
                }
            }
        }
        Ok(out)
    }
}

// -- rasterising the domain --------------------------------------------------------

/// `_slices`: strict inside-the-interval mask for `count` scanlines. `lo`/`hi` bound the scan
/// axis (the line's extent); the scanline at row r sits at `base + r * pitch` on the other axis,
/// `base` being that axis's minimum (miny for the horizontal pass, minx for the vertical one).
/// Fixed in both engines on 2026-11-24 (Ian): it sat at `lo + r * pitch`, the scan axis's own
/// minimum, so only shapes with minx == miny rasterised right (RESULTS-rsfx2.md, finding 1).
fn slices<T: GeomOps>(poly: &T, lo: f64, hi: f64, at: &[f64], count: usize, pitch: f64, vertical: bool, base: f64)
          -> Result<Vec<Vec<bool>>, String> {
    let mut out = vec![vec![false; at.len()]; count];
    let eps = pitch * 1e-6;
    for (r, row) in out.iter_mut().enumerate() {
        let c = base + r as f64 * pitch;
        let line = if vertical {
            Geom::line_string(&[(c, lo - 1.0), (c, hi + 1.0)])?
        } else {
            Geom::line_string(&[(lo - 1.0, c), (hi + 1.0, c)])?
        };
        let hit = poly.intersection(&line)?;
        if hit.is_empty() {
            continue;
        }
        for part in hit.parts() {
            if part.type_id() != LINESTRING || part.is_empty() {
                continue;
            }
            let (x0, y0, x1, y1) = part.bounds();
            let (a, b) = if vertical { (y0, y1) } else { (x0, x1) };
            for (i, &v) in at.iter().enumerate() {
                if v > a + eps && v < b - eps {
                    row[i] = true;
                }
            }
        }
    }
    Ok(out)
}

struct Raster {
    mask: Vec<bool>,
    ny: usize,
    nx: usize,
    pitch: f64,
    origin: (f64, f64),
}

fn rasterise<T: GeomOps>(poly: &T, pitch0: f64) -> Result<Raster, String> {
    let (minx, miny, maxx, maxy) = poly.bounds();
    let (width, height) = (maxx - minx, maxy - miny);
    let mut pitch = pitch0;
    let mut last = Raster { mask: vec![false], ny: 1, nx: 1, pitch, origin: (minx, miny) };
    for _ in 0..8 {
        let nx = (width / pitch + 1e-9).floor() as i64 + 1;
        let ny = (height / pitch + 1e-9).floor() as i64 + 1;
        if nx < 3 || ny < 3 {
            let (ny, nx) = (ny.max(1) as usize, nx.max(1) as usize);
            return Ok(Raster { mask: vec![false; ny * nx], ny, nx, pitch, origin: (minx, miny) });
        }
        let (nx, ny) = (nx as usize, ny as usize);
        let xs: Vec<f64> = (0..nx).map(|i| minx + i as f64 * pitch).collect();
        let ys: Vec<f64> = (0..ny).map(|i| miny + i as f64 * pitch).collect();
        let rows = slices(poly, minx, maxx, &xs, ny, pitch, false, miny)?;
        let cols = slices(poly, miny, maxy, &ys, nx, pitch, true, minx)?;
        let mut mask = vec![false; ny * nx];
        let mut count = 0usize;
        for j in 0..ny {
            for i in 0..nx {
                let v = rows[j][i] && cols[i][j];
                mask[j * nx + i] = v;
                count += v as usize;
            }
        }
        last = Raster { mask, ny, nx, pitch, origin: (minx, miny) };
        if count <= MAX_NODES {
            return Ok(last);
        }
        pitch *= 1.05 * (count as f64 / MAX_NODES as f64).sqrt();
    }
    last.pitch = pitch;
    Ok(last)
}

// -- scipy's exact feature transform (`distance_transform_edt(~mask, return_indices=True)`) --

/// `_VoronoiFT` along dimension `d` of one line: `f` holds each element's feature (y, x), y < 0
/// for none; `coor` the line's fixed coordinates.
fn voronoi_ft(f: &mut [[i64; 2]], d: usize, coor: [i64; 2]) {
    let len = f.len();
    let src: Vec<[i64; 2]> = f.to_vec();
    let mut g: Vec<usize> = vec![0; len];
    let mut l: i64 = -1;
    let o = 1 - d;
    for ii in 0..len {
        if src[ii][0] >= 0 {
            let fd = src[ii][d] as f64;
            let tw = (src[ii][o] - coor[o]) as f64;
            let wr = tw * tw;
            while l >= 1 {
                let idx1 = g[l as usize];
                let idx2 = g[l as usize - 1];
                let f1 = src[idx1][d] as f64;
                let a = f1 - src[idx2][d] as f64;
                let b = fd - f1;
                let c = a + b;
                let tu = (src[idx2][o] - coor[o]) as f64;
                let tv = (src[idx1][o] - coor[o]) as f64;
                let (ur, vr) = (tu * tu, tv * tv);
                if c * vr - b * ur - a * wr - a * b * c <= 0.0 {
                    break;
                }
                l -= 1;
            }
            l += 1;
            g[l as usize] = ii;
        }
    }
    let maxl = l;
    if maxl >= 0 {
        let mut l = 0usize;
        for (ii, out) in f.iter_mut().enumerate() {
            let dist = |k: usize| -> f64 {
                let fe = src[g[k]];
                let mut s = 0.0;
                for jj in 0..2 {
                    let t = if jj == d { (fe[jj] - ii as i64) as f64 } else { (fe[jj] - coor[jj]) as f64 };
                    s += t * t;
                }
                s
            };
            let mut delta1 = dist(l);
            while (l as i64) < maxl {
                let delta2 = dist(l + 1);
                if delta1 <= delta2 {
                    break;
                }
                delta1 = delta2;
                l += 1;
            }
            *out = src[g[l]];
        }
    }
}

/// The nearest interior node (y, x) of every lattice node, scipy's tie choice.
fn feature_transform(mask: &[bool], ny: usize, nx: usize) -> Vec<[i64; 2]> {
    let mut ft = vec![[0i64; 2]; ny * nx];
    // d = 0 for each column x: features along y, then Voronoi along y
    for x in 0..nx {
        let mut line: Vec<[i64; 2]> = (0..ny).map(|y| if mask[y * nx + x] { [y as i64, x as i64] } else { [-1, x as i64] }).collect();
        voronoi_ft(&mut line, 0, [0, x as i64]);
        for y in 0..ny {
            ft[y * nx + x] = line[y];
        }
    }
    // then along x for each row
    for y in 0..ny {
        let mut line: Vec<[i64; 2]> = ft[y * nx..(y + 1) * nx].to_vec();
        voronoi_ft(&mut line, 1, [y as i64, 0]);
        ft[y * nx..(y + 1) * nx].copy_from_slice(&line);
    }
    ft
}

// -- the basis ------------------------------------------------------------------

pub struct Basis {
    ny: usize,
    nx: usize,
    mask: Vec<bool>,
    /// row-major lattice position of each interior node
    nodes: Vec<usize>,
    extend: Vec<i64>,
    pitch: f64,
    origin: (f64, f64),
    values: Vec<f64>,
    /// n x k col-major, float32 as Python stores them
    vectors: Vec<f32>,
    groups: Vec<(usize, usize)>,
    settled: Mutex<HashMap<usize, Arc<Vec<f32>>>>,
}

impl Basis {
    fn n(&self) -> usize {
        self.nodes.len()
    }
    fn k(&self) -> usize {
        self.values.len()
    }
    fn col(&self, c: usize) -> &[f32] {
        &self.vectors[c * self.n()..(c + 1) * self.n()]
    }
}

type Cache = Mutex<Vec<(Vec<u8>, Arc<Basis>)>>;

fn cache() -> &'static Cache {
    static C: OnceLock<Cache> = OnceLock::new();
    C.get_or_init(|| Mutex::new(Vec::new()))
}

fn probe(n: usize, which: u128) -> Vec<f64> {
    let mut r = Rng::from_int(20260821 + which);
    (0..n).map(|_| r.standard_normal()).collect()
}

fn pin_sign_peak(v: &mut [f64]) {
    let mut peak = 0;
    for i in 1..v.len() {
        if v[i].abs() > v[peak].abs() {
            peak = i;
        }
    }
    if v[peak] < 0.0 {
        for x in v.iter_mut() {
            *x *= -1.0;
        }
    }
    let big = v[peak].abs();
    if big > 0.0 {
        for x in v.iter_mut() {
            *x /= big;
        }
    }
}

fn basis<T: GeomOps>(poly: &T, pitch: f64, wanted: usize, mass: Option<&Mass>) -> Result<Option<Arc<Basis>>, String> {
    let ras = rasterise(poly, pitch)?;
    let (ny, nx) = (ras.ny, ras.nx);
    let nodes: Vec<usize> = (0..ny * nx).filter(|&i| ras.mask[i]).collect();
    let n = nodes.len();
    if n < 9 {
        return Ok(None);
    }
    let mut index = vec![-1i64; ny * nx];
    for (r, &i) in nodes.iter().enumerate() {
        index[i] = r as i64;
    }
    let ft = feature_transform(&ras.mask, ny, nx);
    let extend: Vec<i64> = (0..ny * nx).map(|i| {
        let (y, x) = ((i / nx) as i64, (i % nx) as i64);
        let [fy, fx] = ft[i];
        let (dy, dx) = ((fy - y) as f64, (fx - x) as f64);
        let dist = (dy * dy + dx * dx).sqrt();
        if dist <= EXTEND_CELLS { index[(fy as usize) * nx + fx as usize] } else { -1 }
    }).collect();

    let rho: Option<Vec<f64>> = mass.map(|m| nodes.iter().map(|&i| {
        let (j, ii) = (i / nx, i % nx);
        let x = ras.origin.0 + ii as f64 * ras.pitch;
        let y = ras.origin.1 + j as f64 * ras.pitch;
        m.at(x, y).clamp(1e-3, 1e3)
    }).collect());

    let ceiling = MAX_MODES.min(4usize.max(n / NODES_PER_MODE)).min(n - 2);
    let k = ceiling.min(K_BUCKET * (wanted.max(2) as f64 / K_BUCKET as f64).ceil() as usize);

    // the cache key: the sampled arrays themselves
    let mut key: Vec<u8> = ras.mask.iter().map(|&b| b as u8).collect();
    for v in [ny as i64, nx as i64, k as i64] {
        key.extend_from_slice(&v.to_le_bytes());
    }
    key.extend_from_slice(&ras.pitch.to_le_bytes());
    if let Some(r) = &rho {
        for v in r {
            key.extend_from_slice(&(*v as f32).to_le_bytes());
        }
    }
    let key = crate::blake2b::blake2b(&key, 16);
    {
        let mut c = cache().lock().unwrap();
        if let Some(pos) = c.iter().position(|(k2, _)| *k2 == key) {
            let hit = c.remove(pos);
            let b = hit.1.clone();
            c.push(hit);
            return Ok(Some(b));
        }
    }

    // the operator, in a band ordering along the lattice's shorter side
    let by_cols = nx > ny;
    let mut order: Vec<usize> = (0..n).collect();
    if by_cols {
        order.sort_by_key(|&r| (nodes[r] % nx, nodes[r] / nx));
    }
    let mut pos = vec![0usize; n];
    for (b, &r) in order.iter().enumerate() {
        pos[r] = b;
    }
    let s = 1.0 / (ras.pitch * ras.pitch);
    let scale: Vec<f64> = match &rho { Some(r) => r.iter().map(|v| 1.0 / v.sqrt()).collect(), None => vec![1.0; n] };
    let mut kd = 0usize;
    let mut entries: Vec<(usize, usize, f64)> = Vec::with_capacity(3 * n);
    for (r, &i) in nodes.iter().enumerate() {
        entries.push((pos[r], pos[r], 4.0 * s * scale[r] * scale[r]));
        let (y, x) = (i / nx, i % nx);
        let mut nb = |j: usize| {
            let t = index[j];
            if t >= 0 && (t as usize) > r {
                let t = t as usize;
                let (a, b) = (pos[r], pos[t]);
                kd = kd.max(a.abs_diff(b));
                entries.push((a, b, -1.0 * s * scale[r] * scale[t]));
            }
        };
        if x + 1 < nx {
            nb(i + 1);
        }
        if y + 1 < ny {
            nb(i + nx);
        }
    }
    let mut band = Band::new(n, kd);
    for (a, b, v) in entries {
        band.add(a, b, v);
    }
    let mut start = Rng::from_int(20260821);
    let Some((values, vecs)) = lowest(&band, k, &mut || start.standard_normal()) else { return Ok(None) };
    let kk = values.len();
    let mut vectors = vec![0.0f32; n * kk];
    for c in 0..kk {
        let mut v: Vec<f64> = (0..n).map(|r| vecs[c * n + pos[r]] * scale[r]).collect();
        pin_sign_peak(&mut v);
        for r in 0..n {
            vectors[c * n + r] = v[r] as f32;
        }
    }
    let groups = groups(&values);
    let out = Arc::new(Basis { ny, nx, mask: ras.mask, nodes, extend, pitch: ras.pitch, origin: ras.origin, values,
                               vectors, groups, settled: Mutex::new(HashMap::new()) });
    let mut c = cache().lock().unwrap();
    c.push((key, out.clone()));
    let mult = std::env::var("AXIBRIDGE_CACHE_BUDGET").ok().and_then(|v| v.parse::<f64>().ok())
        .filter(|k| k.is_finite() && *k >= 0.0).unwrap_or(1.0);
    let budget = (12_000_000.0 * mult) as usize;
    while c.len() > CACHE_MAX_ENTRIES || (c.len() > 1 && c.iter().map(|(_, b)| b.vectors.len()).sum::<usize>() > budget) {
        c.remove(0);
    }
    Ok(Some(out))
}

/// `_groups`: index ranges of near-degenerate modes.
fn groups(values: &[f64]) -> Vec<(usize, usize)> {
    let k = values.len();
    if k < 2 {
        return vec![(0, k)];
    }
    let gaps: Vec<f64> = values.windows(2).map(|w| w[1] - w[0]).collect();
    let half = GAP_WINDOW / 2;
    let mut out = Vec::new();
    let mut start = 0;
    for (i, &gap) in gaps.iter().enumerate() {
        let lo = i.saturating_sub(half);
        let hi = (i + half + 1).min(gaps.len());
        let local = &gaps[lo..hi];
        let median = if local.is_empty() { 0.0 } else { npmath::median(local) };
        if gap > DEGENERACY_GAP * median {
            out.push((start, i + 1));
            start = i + 1;
        }
    }
    out.push((start, k));
    out
}

/// `_crossings(b, u)`: lattice edges the zero set crosses.
fn crossings(b: &Basis, u: &[f64]) -> usize {
    let (ny, nx) = (b.ny, b.nx);
    let mut s = vec![0i8; ny * nx];
    for (r, &i) in b.nodes.iter().enumerate() {
        s[i] = if u[r] > 0.0 { 1 } else if u[r] < 0.0 { -1 } else { 0 };
    }
    let mut c = 0;
    for y in 0..ny {
        for x in 0..nx {
            let v = s[y * nx + x];
            if x + 1 < nx && v * s[y * nx + x + 1] < 0 {
                c += 1;
            }
            if y + 1 < ny && v * s[(y + 1) * nx + x] < 0 {
                c += 1;
            }
        }
    }
    c
}

/// `_settle(b, group)`, returning the group's settled columns (g x n, float32).
fn settle(b: &Basis, group: usize) -> Arc<Vec<f32>> {
    if let Some(v) = b.settled.lock().unwrap().get(&group) {
        return v.clone();
    }
    let (lo, hi) = b.groups[group];
    let g = hi - lo;
    let n = b.n();
    let mut v: Vec<Vec<f64>> = (lo..hi).map(|c| b.col(c).iter().map(|&x| x as f64).collect()).collect();
    if g >= 2 {
        let rotate = |v: &Vec<Vec<f64>>, a: usize, c: usize, theta: f64| -> (Vec<f64>, Vec<f64>) {
            let (cs, sn) = (pyfloat::cos(theta), pyfloat::sin(theta));
            let x = (0..n).map(|i| cs * v[a][i] + sn * v[c][i]).collect();
            let y = (0..n).map(|i| -sn * v[a][i] + cs * v[c][i]).collect();
            (x, y)
        };
        let pi = std::f64::consts::PI;
        for _ in 0..3 {
            let mut moved = false;
            for a in 0..g - 1 {
                for c in a + 1..g {
                    let mut best: Option<usize> = None;
                    let mut best_theta = 0.0;
                    for (step, span, centre) in [(pi / 36.0, pi / 2.0, Some(0.0)), (pi / 360.0, pi / 18.0, None)] {
                        let origin = centre.unwrap_or(best_theta);
                        let mut theta = origin - span / 2.0;
                        while theta <= origin + span / 2.0 + 1e-12 {
                            let (x, y) = rotate(&v, a, c, theta);
                            let score = crossings(b, &x) + crossings(b, &y);
                            if best.is_none_or(|bs| score < bs) {
                                best = Some(score);
                                best_theta = theta;
                            }
                            theta += step;
                        }
                    }
                    if best_theta.abs() > 1e-6 {
                        let (x, y) = rotate(&v, a, c, best_theta);
                        v[a] = x;
                        v[c] = y;
                        moved = true;
                    }
                }
            }
            if !moved {
                break;
            }
        }
        let pr = probe(n, 1);
        let keys: Vec<(usize, f64)> = v.iter().map(|col| (crossings(b, col), -crate::gesture::accel::dot(col, &pr).abs())).collect();
        let mut rank: Vec<usize> = (0..g).collect();
        rank.sort_by(|&i, &j| keys[i].0.cmp(&keys[j].0).then(keys[i].1.total_cmp(&keys[j].1)));
        v = rank.iter().map(|&i| v[i].clone()).collect();
        for col in v.iter_mut() {
            pin_sign_peak(col);
        }
    }
    let flat: Vec<f32> = v.iter().flat_map(|col| col.iter().map(|&x| x as f32)).collect();
    let flat = Arc::new(flat);
    b.settled.lock().unwrap().insert(group, flat.clone());
    flat
}

/// `mix_group` + the blend's column reads: (m, partner, settled group of m with its range).
fn blend(b: &Basis, mode: i64, mix: f64, spread: i64) -> Vec<f64> {
    let k = b.k();
    let n = b.n();
    let m = (mode - 1).min(k as i64 - 1).max(0) as usize;
    let mut partner = m.min(k - 1);
    let mut settled: Option<(usize, usize, Arc<Vec<f32>>)> = None;
    for (gi, &(lo, hi)) in b.groups.iter().enumerate() {
        if lo <= m && m < hi {
            settled = Some((lo, hi, settle(b, gi)));
            partner = if m + 1 < hi { m + 1 } else { (m + 1).min(k - 1) };
            break;
        }
    }
    let col = |c: usize| -> &[f32] {
        if let Some((lo, hi, s)) = &settled {
            if *lo <= c && c < *hi {
                let o = (c - lo) * n;
                // SAFETY of the borrow: `s` lives as long as `settled`
                return &s[o..o + n];
            }
        }
        b.col(c)
    };
    let theta = mix.clamp(-1.0, 1.0) * (std::f64::consts::PI / 4.0);
    let (ct, st) = (pyfloat::cos(theta), pyfloat::sin(theta));
    let vm = col(m);
    let mut u: Vec<f64> = vm.iter().map(|&x| ct * x as f64).collect();
    if partner != m {
        // `math.sin(theta) * vectors[:, partner]`: a float32 product (numpy's weak Python scalar)
        let sf = st as f32;
        for (ui, &x) in u.iter_mut().zip(col(partner)) {
            *ui += (sf * x) as f64;
        }
    }
    for j in 1..=spread.max(0) as usize {
        let c = m + j;
        if c >= k {
            break;
        }
        let d = 1.0 + j as f64;
        for (ui, &x) in u.iter_mut().zip(col(c)) {
            *ui += x as f64 / d;
        }
    }
    let mut peak = 0.0f64;
    for &x in &u {
        let a = x.abs();
        if a > peak || a.is_nan() {
            peak = a;
        }
    }
    if peak > 0.0 {
        for x in u.iter_mut() {
            *x /= peak;
        }
    }
    u
}

/// `contour_levels(count, bias, magnitude)`.
fn contour_levels(count: i64, bias: f64, magnitude: bool) -> Vec<f64> {
    let mut count = count.max(1);
    if !magnitude && count % 2 == 0 {
        count += 1;
    }
    let power = 1.0 + 3.0 * bias.clamp(0.0, 1.0);
    if magnitude {
        return (0..count).map(|i| pyfloat::pow((i + 1) as f64 / (count + 1) as f64, power)).collect();
    }
    if count == 1 {
        return vec![0.0];
    }
    let sp = npmath::linspace(-1.0, 1.0, count as usize + 2);
    sp[1..sp.len() - 1].iter().map(|&s| pyfloat::pow(s.abs(), power).copysign(s)).collect()
}

/// `contour_field`: the padded, held, smoothed field and the mm position of its (0, 0) cell.
fn contour_field(b: &Basis, mode: i64, mix: f64, spread: i64, magnitude: bool) -> (Vec<Vec<f64>>, (f64, f64)) {
    let u = blend(b, mode, mix, spread);
    let (ny, nx) = (b.ny, b.nx);
    let pad = 2;
    let (ry, rx) = (ny + 2 * pad, nx + 2 * pad);
    let mut padded = vec![0.0; ry * rx];
    for y in 0..ny {
        for x in 0..nx {
            let e = b.extend[y * nx + x];
            padded[(y + pad) * rx + x + pad] = if e >= 0 { u[e as usize] } else { 0.0 };
        }
    }
    let mut padded = gaussian_filter2d(&padded, ry, rx, EDGE_SMOOTH, Mode::Reflect);
    if magnitude {
        for v in padded.iter_mut() {
            *v = v.abs();
        }
    }
    for x in 0..rx {
        padded[x] = 0.0;
        padded[(ry - 1) * rx + x] = 0.0;
    }
    for y in 0..ry {
        padded[y * rx] = 0.0;
        padded[y * rx + rx - 1] = 0.0;
    }
    let rows = (0..ry).map(|y| padded[y * rx..(y + 1) * rx].to_vec()).collect();
    let _ = &b.mask;
    (rows, (b.origin.0 - pad as f64 * b.pitch, b.origin.1 - pad as f64 * b.pitch))
}
