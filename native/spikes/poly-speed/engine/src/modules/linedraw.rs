//! `linedraw` <- axibridge/sources/linedraw.py (plotterfun's sketch portrait)
//!
//! Autocontrast, Sobel edges, edge-run midpoints chained into contours, the
//! O(n^2) end-joining pass, multi-density hatching, and plotterfun's
//! p5-style perlin wobble seeded from CPython's `random.Random(seed)`.
//! Every step is integer or plain double arithmetic in Python's order.

use std::collections::HashMap;

use crate::geom::{PathDocument, Pt};
use crate::image::tone::{apply_value, Tone};
use crate::modules::image_threshold::read_tone_tail;
use crate::modules::pixelgen::{luma_grid, pixel_doc, PixelGen};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, hypot, max, min, round};
use crate::pyrandom::PyRandom;
use crate::registry::SourceModule;

pub struct LinedrawParams {
    pub g: PixelGen,
    pub contours: bool,
    pub contour_detail: i64,
    pub hatching: bool,
    pub hatch_scale: i64,
    pub noise_scale: f64,
    pub seed: i64,
    pub resolution: f64,
    pub invert: bool,
    pub tone: Tone,
}

impl FromParams for LinedrawParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let g = PixelGen::read_base(r)?;
        let contours = r.bool("contours", true)?;
        let contour_detail = r.int("contour_detail", 8, ge_le(1.0, 16.0))?;
        let hatching = r.bool("hatching", true)?;
        let hatch_scale = r.int("hatch_scale", 8, ge_le(1.0, 24.0))?;
        let noise_scale = r.float_int_default("noise_scale", 1, ge_le(0.0, 2.0))?.v;
        let seed = r.int("seed", 0, ge_le(0.0, 9999.0))?;
        let resolution = r.float("resolution", 1.0, ge_le(1.0, 2.0))?;
        let invert = r.bool("invert", false)?;
        let (brightness, contrast, gamma, black_point, white_point) = read_tone_tail(r)?;
        Ok(LinedrawParams {
            g, contours, contour_detail, hatching, hatch_scale, noise_scale, seed, resolution, invert,
            tone: Tone { brightness, contrast, gamma, black_point, white_point },
        })
    }
}

const SIZE: i64 = 4095;

/// `_Perlin`: 4096 `random()` draws, four octaves of cosine-eased lattice noise.
struct Perlin {
    t: Vec<f64>,
}

impl Perlin {
    fn new(rng: &mut PyRandom) -> Perlin {
        Perlin { t: (0..=SIZE).map(|_| rng.random()).collect() }
    }

    fn at(&self, x: f64, y: f64, z: f64) -> f64 {
        let (x, y, z) = (x.abs(), y.abs(), z.abs());
        let (mut xi, mut yi, mut zi) = (x as i64, y as i64, z as i64);
        let (mut xf, mut yf, mut zf) = (x - xi as f64, y - yi as f64, z - zi as f64);
        let (mut r, mut ampl) = (0.0, 0.5);
        let cos_half = |i: f64| 0.5 * (1.0 - cos(i * std::f64::consts::PI));
        let t = |i: i64| self.t[(i & SIZE) as usize];
        for _ in 0..4 {
            let mut of = xi + (yi << 4) + (zi << 8);
            let (rxf, ryf) = (cos_half(xf), cos_half(yf));
            let mut n1 = t(of);
            n1 += rxf * (t(of + 1) - n1);
            let mut n2 = t(of + 16);
            n2 += rxf * (t(of + 17) - n2);
            n1 += ryf * (n2 - n1);
            of += 256;
            n2 = t(of);
            n2 += rxf * (t(of + 1) - n2);
            let mut n3 = t(of + 16);
            n3 += rxf * (t(of + 17) - n3);
            n2 += ryf * (n3 - n2);
            n1 += cos_half(zf) * (n2 - n1);
            r += n1 * ampl;
            ampl *= 0.5;
            xi <<= 1;
            xf *= 2.0;
            yi <<= 1;
            yf *= 2.0;
            zi <<= 1;
            zf *= 2.0;
            if xf >= 1.0 {
                xi += 1;
                xf -= 1.0;
            }
            if yf >= 1.0 {
                yi += 1;
                yf -= 1.0;
            }
            if zf >= 1.0 {
                zi += 1;
                zf -= 1.0;
            }
        }
        r
    }
}

/// `_autocontrast`: column-major (`cols[x * h + y]`) stretched luma.
fn autocontrast(rows: &[f64], w: usize, h: usize, cutoff: f64) -> Vec<f64> {
    let mut hist = [0i64; 256];
    for &v in rows {
        hist[((v + 0.5) as i64).min(255) as usize] += 1;
    }
    let cut = cutoff * w as f64 * h as f64;
    let (mut low, mut acc) = (0i64, 0i64);
    for i in 0..255 {
        acc += hist[i];
        if acc as f64 > cut {
            low = i as i64;
            break;
        }
    }
    let (mut high, mut acc) = (255i64, 255i64);
    for i in (2..=255).rev() {
        acc += hist[i];
        if acc as f64 >= cut {
            high = i as i64;
            break;
        }
    }
    let scale = if high != low { 255.0 / (high - low) as f64 } else { 1.0 };
    let mut cols = vec![0.0; w * h];
    for x in 0..w {
        for y in 0..h {
            cols[x * h + y] = min(255.0, max(0.0, (rows[y * w + x] - low as f64) * scale));
        }
    }
    cols
}

fn sobel(cols: &[f64], w: usize, h: usize) -> Vec<u8> {
    let (wi, hi) = (w as i64, h as i64);
    let g = |x: i64, y: i64| if 0 <= x && x < wi && 0 <= y && y < hi { cols[(x * hi + y) as usize] } else { 0.0 };
    let mut edges = vec![0u8; w * h];
    for x in 0..wi {
        for y in 0..hi {
            let px = -g(x - 1, y - 1) + g(x + 1, y - 1) - 2.0 * g(x - 1, y) + 2.0 * g(x + 1, y) - g(x - 1, y + 1)
                + g(x + 1, y + 1);
            let py = -g(x - 1, y - 1) - 2.0 * g(x, y - 1) - g(x + 1, y - 1) + g(x - 1, y + 1) + 2.0 * g(x, y + 1)
                + g(x + 1, y + 1);
            if px * px + py * py > 128.0 * 128.0 {
                edges[(x * hi + y) as usize] = 255;
            }
        }
    }
    edges
}

fn get_dots(edges: &[u8], w: usize, h: usize, vertical: bool) -> Vec<Vec<i64>> {
    let (outer, inner) = if vertical { (h - 1, w) } else { (w - 1, h) };
    let e = |s: usize, i: usize| if vertical { edges[i * h + s] } else { edges[s * h + i] };
    let mut dots = Vec::with_capacity(outer);
    for s in 0..outer {
        let mut row = Vec::new();
        let mut i = 1;
        while i < inner {
            if e(s, i) == 255 {
                let i0 = i;
                while i < inner && e(s, i) == 255 {
                    i += 1;
                }
                row.push(round((i + i0) as f64 / 2.0));
            } else {
                i += 1;
            }
        }
        dots.push(row);
    }
    dots
}

fn connect_dots(dots: &[Vec<i64>], vertical: bool) -> Vec<Vec<Pt>> {
    let mut contours: Vec<Vec<Pt>> = Vec::new();
    let mut open_ends: HashMap<(i64, i64), usize> = HashMap::new();
    let last_s = dots.len() as i64 - 1;
    let empty = Vec::new();
    for (s, row) in dots.iter().enumerate() {
        let s = s as i64;
        let prev = if s > 0 { &dots[s as usize - 1] } else { &empty };
        for &c in row {
            let (mut closest, mut cdist) = (-1i64, 10000i64);
            for &c0 in prev {
                let d = (c - c0).abs();
                if d < cdist {
                    closest = c0;
                    cdist = d;
                }
            }
            let pt = if vertical { (c as f64, s as f64) } else { (s as f64, c as f64) };
            let idx = if cdist <= 3 { open_ends.get(&(s - 1, closest)).copied() } else { None };
            let idx = match idx {
                None => {
                    contours.push(vec![pt]);
                    contours.len() - 1
                }
                Some(i) => {
                    contours[i].push(pt);
                    i
                }
            };
            open_ends.insert((s, c), idx);
        }
    }
    contours
        .into_iter()
        .filter(|c| {
            let last = c[c.len() - 1];
            let end = if vertical { last.1 } else { last.0 };
            c.len() >= 4 || end >= (last_s - 1) as f64
        })
        .collect()
}

fn hatch(cols: &[f64], w: usize, h: usize, sc: usize) -> Vec<Vec<Pt>> {
    let (wi, hi) = (w as i64, h as i64);
    let g = |x: i64, y: i64| if 0 <= x && x < wi && 0 <= y && y < hi { cols[(x * hi + y) as usize] } else { 0.0 };
    let mut lines: Vec<Vec<Pt>> = Vec::new();
    let mut run = |pts: &mut dyn Iterator<Item = (i64, i64)>, limit: f64| {
        let mut pendown = false;
        for (x, y) in pts {
            if g(x, y) <= limit {
                if !pendown {
                    lines.push(vec![(x as f64, y as f64)]);
                } else {
                    lines.last_mut().unwrap().push((x as f64, y as f64));
                }
                pendown = true;
            } else {
                pendown = false;
            }
        }
    };
    let sci = sc as i64;
    for y in (0..hi).step_by(sc) {
        run(&mut (0..wi).step_by(sc).map(|x| (x, y)), 144.0);
    }
    for y in (round(sc as f64 / 2.0)..hi).step_by(sc) {
        run(&mut (0..wi).step_by(sc).map(|x| (x, y)), 64.0);
    }
    // range(sy, 0, -sc): sy, sy - sc, ... > 0
    let down = |start: i64| (0..).map(move |k| start - k * sci).take_while(|&v| v > 0);
    for sy in (0..hi).step_by(sc) {
        run(&mut (0..wi).step_by(sc).zip(down(sy)), 16.0);
    }
    for sx in (0..wi).step_by(sc) {
        run(&mut (sx..wi).step_by(sc).zip(down(hi)), 16.0);
    }
    lines
}

fn gen(p: &LinedrawParams) -> Result<PathDocument, String> {
    if !p.contours && !p.hatching {
        return Err("enable contours, hatching, or both".into());
    }
    let (rows, w, h) = luma_grid(&p.g, p.resolution)?;
    let (base_w, _) = p.g.working_dims()?;
    let k = w as f64 / base_w as f64;
    let mut cols = autocontrast(&rows, w, h, 0.1);
    for v in cols.iter_mut() {
        *v = apply_value(*v / 255.0, &p.tone) * 255.0;
        if p.invert {
            *v = 255.0 - *v;
        }
    }
    let mut rng = PyRandom::new(p.seed as i128);
    let noise = Perlin::new(&mut rng);
    let add_noise = |lines: Vec<Vec<Pt>>, sc: f64| -> Vec<Vec<Pt>> {
        let sc = sc * p.noise_scale;
        lines
            .into_iter()
            .enumerate()
            .map(|(i, line)| {
                line.into_iter()
                    .enumerate()
                    .map(|(j, (x, y))| {
                        let (a, b) = (i as f64 * 0.5, j as f64 * 0.1);
                        (x + sc * noise.at(a, b, 1.0), y + sc * noise.at(a, b, 1.0))
                    })
                    .collect()
            })
            .collect()
    };
    let mut output: Vec<Vec<Pt>> = Vec::new();
    if p.contours {
        let edges = sobel(&cols, w, h);
        let mut contours = connect_dots(&get_dots(&edges, w, h, false), false);
        contours.extend(connect_dots(&get_dots(&edges, w, h, true), true));
        let sc = round(p.contour_detail as f64 * k).max(1);
        let n = contours.len();
        for i in 0..n {
            if contours[i].is_empty() {
                continue;
            }
            for j in 0..n {
                if i == j || contours[j].is_empty() {
                    continue;
                }
                let (ex, ey) = contours[i][contours[i].len() - 1];
                let (sx, sy) = contours[j][0];
                if hypot(ex - sx, ey - sy) < sc as f64 {
                    let tail = std::mem::take(&mut contours[j]);
                    contours[i].extend(tail);
                }
            }
        }
        let simplified: Vec<Vec<Pt>> = contours
            .into_iter()
            .filter(|c| !c.is_empty())
            .map(|c| c.into_iter().step_by(sc as usize).collect())
            .collect();
        output.extend(add_noise(simplified, 10.0 * k));
    }
    if p.hatching {
        let hatch_sc = round(p.hatch_scale as f64 * k).max(1);
        output.extend(add_noise(hatch(&cols, w, h, hatch_sc as usize), hatch_sc as f64));
    }
    Ok(pixel_doc(&p.g, w, h, output, "linedraw", format!("linedraw {}", p.g.image), false))
}

pub struct Linedraw;

impl SourceModule for Linedraw {
    type P = LinedrawParams;
    const ID: &'static str = "linedraw";
    fn generate(p: &LinedrawParams) -> PathDocument {
        gen(p).expect("linedraw")
    }
    fn try_generate(p: &LinedrawParams) -> Result<PathDocument, String> {
        gen(p)
    }
}
