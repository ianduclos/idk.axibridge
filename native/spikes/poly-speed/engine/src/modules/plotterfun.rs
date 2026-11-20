//! The plotterfun-family image generators (mitxela's plotterfun, via
//! `axibridge/sources/`), each a pure loop over `pixelgen::Sampler`:
//!
//! * `linescan`    <- linescan.py
//! * `subline`     <- subline.py
//! * `margins`     <- margins.py
//! * `squiggle_lr` <- squiggle_lr.py
//! * `longwave`    <- longwave.py
//! * `polyspiral`  <- polyspiral.py
//! * `waves`       <- waves.py
//! * `halftone`    <- halftone.py
//! * `dots`        <- dots.py (two CPython `random.Random` streams)
//!
//! Python ints that stand in for floats here (`x = p.sampling` when the
//! default `1` is an int, hysteresis clamped to an int bound) are small and
//! exact as doubles, so they compute the same values.

use std::f64::consts::TAU;

use crate::geom::{PathDocument, Pt};
use crate::modules::pixelgen::{circle, pixel_doc, PixelGen, Sampler};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, hypot, max, min, pow, radians, sin};
use crate::pyrandom::PyRandom;
use crate::registry::SourceModule;

// ---------------------------------------------------------------------------
// linescan
// ---------------------------------------------------------------------------

pub struct LinescanParams {
    pub g: PixelGen,
    pub spacing: i64,
    pub threshold: f64,
    pub min_length: i64,
    pub alternate: bool,
    pub direction: String,
}

impl FromParams for LinescanParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(LinescanParams {
            g: PixelGen::read(r)?,
            spacing: r.int("spacing", 5, ge_le(1.0, 20.0))?,
            threshold: r.float_int_default("threshold", 128, ge_le(0.0, 255.0))?.v,
            min_length: r.int("min_length", 1, ge_le(0.0, 32.0))?,
            alternate: r.bool("alternate", false)?,
            direction: r.choice("direction", "horizontal", &["horizontal", "vertical", "both"])?,
        })
    }
}

fn linescan_gen(p: &LinescanParams) -> Result<PathDocument, String> {
        let sam = Sampler::new(&p.g, 0.0)?;
        let mut lines: Vec<Vec<Pt>> = Vec::new();
        let mut pass = |vertical: bool| {
            let (along, across) = if vertical { (sam.h, sam.w) } else { (sam.w, sam.h) };
            let pt = |a: f64, b: f64| if vertical { (b, a) } else { (a, b) };
            let mut toggle = true;
            for j in (0..across).step_by(p.spacing as usize) {
                let jf = j as f64;
                let mut row: Vec<Vec<Pt>> = Vec::new();
                let mut start: Option<usize> = None;
                for i in 0..along {
                    let (x, y) = pt(i as f64, jf);
                    let dark = sam.at(x, y) > p.threshold;
                    if dark && start.is_none() {
                        start = Some(i);
                    } else if !dark {
                        if let Some(s) = start {
                            if (i - s) as i64 > p.min_length {
                                let seg = vec![pt(s as f64, jf), pt(i as f64, jf)];
                                row.push(if toggle { seg } else { seg.into_iter().rev().collect() });
                            }
                            start = None;
                        }
                    }
                }
                if let Some(s) = start {
                    if (along - s) as i64 > p.min_length {
                        let seg = vec![pt(s as f64, jf), pt(along as f64, jf)];
                        row.push(if toggle { seg } else { seg.into_iter().rev().collect() });
                    }
                }
                let nonempty = !row.is_empty();
                if toggle {
                    lines.extend(row);
                } else {
                    lines.extend(row.into_iter().rev());
                }
                if p.alternate && nonempty {
                    toggle = !toggle;
                }
            }
        };
        if p.direction == "horizontal" || p.direction == "both" {
            pass(false);
        }
        if p.direction == "vertical" || p.direction == "both" {
            pass(true);
        }
        Ok(pixel_doc(&p.g, sam.w, sam.h, lines, "linescan", format!("linescan {}", p.g.image), false))
}
pub struct Linescan;
impl SourceModule for Linescan {
    type P = LinescanParams;
    const ID: &'static str = "linescan";
    fn generate(p: &LinescanParams) -> PathDocument {
        linescan_gen(p).expect("linescan")
    }
    fn try_generate(p: &LinescanParams) -> Result<PathDocument, String> {
        linescan_gen(p)
    }
}

// ---------------------------------------------------------------------------
// subline
// ---------------------------------------------------------------------------

pub struct SublineParams {
    pub g: PixelGen,
    pub line_count: i64,
    pub sublines: i64,
    pub amplitude: f64,
    pub sampling: f64,
}

impl FromParams for SublineParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(SublineParams {
            g: PixelGen::read(r)?,
            line_count: r.int("line_count", 50, ge_le(10.0, 200.0))?,
            sublines: r.int("sublines", 3, ge_le(1.0, 10.0))?,
            amplitude: r.float_int_default("amplitude", 1, ge_le(0.1, 5.0))?.v,
            sampling: r.float_int_default("sampling", 1, ge_le(0.5, 5.0))?.v,
        })
    }
}

fn subline_gen(p: &SublineParams) -> Result<PathDocument, String> {
        let sam = Sampler::new(&p.g, 0.0)?;
        let (w, h) = (sam.w, sam.h);
        let amp = p.amplitude / p.sublines as f64 / p.line_count as f64;
        let incr_y = ((h as i64) / p.line_count).max(1) as usize;
        let mut lines = Vec::new();
        for y in (0..h).step_by(incr_y) {
            let yf = y as f64;
            for j in 0..p.sublines {
                let mut line: Vec<Pt> = Vec::new();
                let mut x = 0.0;
                while x <= w as f64 {
                    line.push((x, yf + amp * j as f64 * sam.at(x, yf)));
                    x += p.sampling;
                }
                x = w as f64;
                while x >= 0.0 {
                    line.push((x, yf - amp * j as f64 * sam.at(x, yf)));
                    x -= p.sampling;
                }
                lines.push(line);
            }
        }
        Ok(pixel_doc(&p.g, w, h, lines, "subline", format!("subline {}", p.g.image), false))
}
pub struct Subline;
impl SourceModule for Subline {
    type P = SublineParams;
    const ID: &'static str = "subline";
    fn generate(p: &SublineParams) -> PathDocument {
        subline_gen(p).expect("subline")
    }
    fn try_generate(p: &SublineParams) -> Result<PathDocument, String> {
        subline_gen(p)
    }
}

// ---------------------------------------------------------------------------
// margins
// ---------------------------------------------------------------------------

pub struct MarginsParams {
    pub g: PixelGen,
    pub squiggles: i64,
    pub max_length: f64,
    pub min_arc: f64,
    pub max_arc: f64,
    pub rotation_factor: f64,
}

impl FromParams for MarginsParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(MarginsParams {
            g: PixelGen::read(r)?,
            squiggles: r.int("squiggles", 2000, ge_le(500.0, 10000.0))?,
            max_length: r.float_int_default("max_length", 10, ge_le(0.1, 20.0))?.v,
            min_arc: r.float_int_default("min_arc", 10, ge_le(0.0, 180.0))?.v,
            max_arc: r.float_int_default("max_arc", 120, ge_le(0.0, 180.0))?.v,
            rotation_factor: r.float("rotation_factor", 0.5, ge_le(-1.0, 1.0))?,
        })
    }
}

fn margins_gen(p: &MarginsParams) -> Result<PathDocument, String> {
    let sam = Sampler::new(&p.g, 0.0)?;
    let (w, h) = (sam.w as i64, sam.h as i64);
    let grid = (((w * h) as f64 / p.squiggles as f64).sqrt() as i64).max(1);
    let (min_arc, max_arc) = (radians(p.min_arc), radians(p.max_arc));
    let mut lines = Vec::new();
    let mut y = grid;
    while y < h - grid {
        let mut x = grid;
        while x < w - grid {
            let strength = sam.at(x as f64, y as f64) / 255.0;
            let arc = min_arc + (max_arc - min_arc) * strength;
            let base = p.rotation_factor * strength * TAU;
            lines.push(
                (0..5)
                    .map(|j| {
                        let theta = base - arc / 2.0 + arc * j as f64 / 4.0;
                        (x as f64 + cos(theta) * p.max_length, y as f64 + sin(theta) * p.max_length)
                    })
                    .collect(),
            );
            x += grid;
        }
        y += grid;
    }
    Ok(pixel_doc(&p.g, sam.w, sam.h, lines, "margins", format!("margins {}", p.g.image), false))
}
pub struct Margins;
impl SourceModule for Margins {
    type P = MarginsParams;
    const ID: &'static str = "margins";
    fn generate(p: &MarginsParams) -> PathDocument {
        margins_gen(p).expect("margins")
    }
    fn try_generate(p: &MarginsParams) -> Result<PathDocument, String> {
        margins_gen(p)
    }
}

// ---------------------------------------------------------------------------
// squiggle_lr
// ---------------------------------------------------------------------------

pub struct SquiggleLRParams {
    pub g: PixelGen,
    pub frequency: f64,
    pub line_count: i64,
    pub amplitude: f64,
    pub sampling: f64,
    pub join_ends: bool,
}

impl FromParams for SquiggleLRParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(SquiggleLRParams {
            g: PixelGen::read(r)?,
            frequency: r.float_int_default("frequency", 150, ge_le(5.0, 256.0))?.v,
            line_count: r.int("line_count", 50, ge_le(10.0, 200.0))?,
            amplitude: r.float_int_default("amplitude", 1, ge_le(0.1, 5.0))?.v,
            sampling: r.float_int_default("sampling", 1, ge_le(0.5, 2.9))?.v,
            join_ends: r.bool("join_ends", false)?,
        })
    }
}

fn squiggle_gen(p: &SquiggleLRParams) -> Result<PathDocument, String> {
    let sam = Sampler::new(&p.g, 0.0)?;
    let (w, h) = (sam.w, sam.h);
    let wf = w as f64;
    let spacing = ((h as i64) / p.line_count).max(1) as usize;
    let mut lines: Vec<Vec<Pt>> = Vec::new();
    let mut joined: Vec<Pt> = Vec::new();
    let mut toggle = false;
    for y in (0..h).step_by(spacing) {
        let yf = y as f64;
        let mut a = 0.0;
        toggle = !toggle;
        let mut line: Vec<Pt> = vec![(if toggle { 0.0 } else { wf }, yf)];
        let mut x = if toggle { p.sampling } else { wf - p.sampling };
        while (toggle && x <= wf) || (!toggle && x >= 0.0) {
            let z = sam.at(x, yf);
            let r = p.amplitude * z / p.line_count as f64;
            a += z / p.frequency;
            line.push((x, yf + sin(a) * r));
            x += if toggle { p.sampling } else { -p.sampling };
        }
        if p.join_ends {
            joined.extend(line);
        } else {
            lines.push(line);
        }
    }
    if p.join_ends {
        lines = vec![joined];
    }
    Ok(pixel_doc(&p.g, w, h, lines, "squiggle", format!("squiggle_lr {}", p.g.image), false))
}
pub struct SquiggleLR;
impl SourceModule for SquiggleLR {
    type P = SquiggleLRParams;
    const ID: &'static str = "squiggle_lr";
    fn generate(p: &SquiggleLRParams) -> PathDocument {
        squiggle_gen(p).expect("squiggle_lr")
    }
    fn try_generate(p: &SquiggleLRParams) -> Result<PathDocument, String> {
        squiggle_gen(p)
    }
}

// ---------------------------------------------------------------------------
// longwave
// ---------------------------------------------------------------------------

pub struct LongwaveParams {
    pub g: PixelGen,
    pub wave_speed: f64,
    pub wave_amplitude: f64,
    pub step_size: f64,
    pub simplify: f64,
    pub depth: i64,
    pub direction: String,
}

impl FromParams for LongwaveParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(LongwaveParams {
            g: PixelGen::read(r)?,
            wave_speed: r.float_int_default("wave_speed", 20, ge_le(1.0, 100.0))?.v,
            wave_amplitude: r.float_int_default("wave_amplitude", 10, ge_le(0.0, 50.0))?.v,
            step_size: r.float_int_default("step_size", 5, ge_le(1.0, 20.0))?.v,
            simplify: r.float_int_default("simplify", 10, ge_le(1.0, 50.0))?.v,
            depth: r.int("depth", 1, ge_le(1.0, 8.0))?,
            direction: r.choice("direction", "vertical", &["vertical", "horizontal", "both"])?,
        })
    }
}

fn longwave_gen(p: &LongwaveParams) -> Result<PathDocument, String> {
    let sam = Sampler::new(&p.g, 0.0)?;
    let (w, h) = (sam.w, sam.h);
    let spacing = 2.0 * p.step_size;
    let freq = pow(p.wave_speed, 0.8) / w as f64;
    let amp = p.wave_amplitude / 50.0 / freq;
    let t: Vec<f64> = (0..p.depth).map(|i| 128.0 + i as f64 * 128.0 / p.depth as f64).collect();
    let mut thresholds = t.clone();
    thresholds.extend(t[..t.len() - 1].iter().rev());
    let mut lines: Vec<Vec<Pt>> = Vec::new();
    let mut ln = 0usize;
    let mut pass = |vertical: bool, lines: &mut Vec<Vec<Pt>>| {
        let (across, along) = if vertical { (w, h) } else { (h, w) };
        let acr = across as f64;
        let mut s = -amp;
        while s <= acr + amp {
            let threshold = thresholds[ln % thresholds.len()];
            ln += 1;
            let mut hysteresis = 0.0;
            let mut line: Vec<Pt> = Vec::new();
            for i in 0..along {
                let n = s + sin(i as f64 * freq) * amp;
                let (x, y) = if vertical { (n, i as f64) } else { (i as f64, n) };
                hysteresis += if sam.at(x, y) > threshold { 1.0 } else { -1.0 };
                hysteresis = max(-p.simplify, min(p.simplify, hysteresis));
                if 0.0 < n && n < acr && hysteresis > 0.0 {
                    line.push((x, y));
                } else if !line.is_empty() {
                    lines.push(std::mem::take(&mut line));
                }
            }
            if !line.is_empty() {
                lines.push(line);
            }
            s += spacing;
        }
    };
    if p.direction == "vertical" || p.direction == "both" {
        pass(true, &mut lines);
    }
    if p.direction == "horizontal" || p.direction == "both" {
        pass(false, &mut lines);
    }
    Ok(pixel_doc(&p.g, w, h, lines, "longwave", format!("longwave {}", p.g.image), false))
}
pub struct Longwave;
impl SourceModule for Longwave {
    type P = LongwaveParams;
    const ID: &'static str = "longwave";
    fn generate(p: &LongwaveParams) -> PathDocument {
        longwave_gen(p).expect("longwave")
    }
    fn try_generate(p: &LongwaveParams) -> Result<PathDocument, String> {
        longwave_gen(p)
    }
}

// ---------------------------------------------------------------------------
// polyspiral
// ---------------------------------------------------------------------------

pub struct PolyspiralParams {
    pub g: PixelGen,
    pub sides: i64,
    pub frequency: f64,
    pub amplitude: f64,
    pub spacing: f64,
}

impl FromParams for PolyspiralParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(PolyspiralParams {
            g: PixelGen::read(r)?,
            sides: r.int("sides", 4, ge_le(3.0, 8.0))?,
            frequency: r.float_int_default("frequency", 150, ge_le(5.0, 256.0))?.v,
            amplitude: r.float_int_default("amplitude", 1, ge_le(0.1, 5.0))?.v,
            spacing: r.float_int_default("spacing", 1, ge_le(0.5, 5.0))?.v,
        })
    }
}

const MAX_POINTS: usize = 400_000;

fn polyspiral_gen(p: &PolyspiralParams) -> Result<PathDocument, String> {
    let sam = Sampler::new(&p.g, 0.0)?;
    let (w, h) = (sam.w as f64, sam.h as f64);
    let (cx, cy) = (w / 2.0, h / 2.0);
    let mut points: Vec<Pt> = vec![(cx, cy)];
    let (mut x, mut y) = (cx, cy);
    let (mut theta, mut a) = (0.0f64, 0.0f64);
    let (mut travelled, mut seg_len) = (0i64, 1i64);
    let incr_theta = TAU / p.sides as f64;
    let incr_len = (10.0 / p.sides as f64 + 0.5) as i64;
    let _max_r = hypot(w, h) / 2.0; // progress only
    while 0.0 < x && x < w && 0.0 < y && y < h && points.len() < MAX_POINTS {
        let z = sam.at(x, y);
        let r = p.amplitude * z * 0.02 * p.spacing;
        a += z / p.frequency;
        let disp = sin(a) * r;
        points.push((x - disp * sin(theta), y + disp * cos(theta)));
        travelled += 1;
        if travelled >= seg_len {
            travelled = 0;
            theta += incr_theta;
            seg_len += incr_len;
        }
        x += p.spacing * cos(theta);
        y += p.spacing * sin(theta);
    }
    Ok(pixel_doc(&p.g, sam.w, sam.h, vec![points], "polyspiral", format!("polyspiral {}", p.g.image), false))
}
pub struct Polyspiral;
impl SourceModule for Polyspiral {
    type P = PolyspiralParams;
    const ID: &'static str = "polyspiral";
    fn generate(p: &PolyspiralParams) -> PathDocument {
        polyspiral_gen(p).expect("polyspiral")
    }
    fn try_generate(p: &PolyspiralParams) -> Result<PathDocument, String> {
        polyspiral_gen(p)
    }
}

// ---------------------------------------------------------------------------
// waves
// ---------------------------------------------------------------------------

pub struct WavesParams {
    pub g: PixelGen,
    pub angle: f64,
    pub step_size: f64,
}

impl FromParams for WavesParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(WavesParams {
            g: PixelGen::read(r)?,
            angle: r.float_int_default("angle", 0, ge_le(0.0, 360.0))?.v,
            step_size: r.float_int_default("step_size", 5, ge_le(1.0, 20.0))?.v,
        })
    }
}

fn waves_gen(p: &WavesParams) -> Result<PathDocument, String> {
    let sam = Sampler::new(&p.g, 0.0)?;
    let (w, h) = (sam.w as f64, sam.h as f64);
    let a = p.step_size;
    let (cs, sn) = (cos(radians(p.angle)), sin(radians(p.angle)));
    let big_l = ((sam.w * sam.w + sam.h * sam.h) as f64).sqrt() as i64;
    let inside = |x: f64, y: f64| 0.0 <= x && x < w && 0.0 <= y && y < h;
    let pix = |x: f64, y: f64| if inside(x, y) { (255.0 - sam.at(x, y)) * a / 255.0 } else { 0.0 };
    let mut first = Vec::with_capacity(big_l as usize);
    let (mut x, mut y) = ((w - big_l as f64 * cs) / 2.0, (h - big_l as f64 * sn) / 2.0);
    for _ in 0..big_l {
        x += cs;
        y += sn;
        first.push((x, y));
    }
    let half = (big_l as f64 / 2.0 / a) as i64;
    let march = |start: &Vec<Pt>, sign: f64| -> Vec<Vec<Pt>> {
        let mut out: Vec<Vec<Pt>> = Vec::new();
        let mut last = start.clone();
        for _ in 0..half {
            let line: Vec<Pt> = last
                .iter()
                .map(|&(lx, ly)| {
                    let nx = lx + sign * sn * a;
                    let ny = ly - sign * cs * a;
                    let z = pix(nx, ny);
                    (nx + sign * sn * z, ny - sign * cs * z)
                })
                .collect();
            out.push(line.clone());
            last = line;
        }
        out
    };
    let mut left = vec![first.clone()];
    left.extend(march(&first, 1.0));
    let right = march(&first, -1.0);
    let ordered = right.into_iter().rev().chain(left);
    let mut lines = Vec::new();
    for line in ordered {
        let mut run: Vec<Pt> = Vec::new();
        for pt in line {
            if inside(pt.0, pt.1) {
                run.push(pt);
            } else if run.len() > 1 {
                lines.push(std::mem::take(&mut run));
            } else {
                run.clear();
            }
        }
        if run.len() > 1 {
            lines.push(run);
        }
    }
    Ok(pixel_doc(&p.g, sam.w, sam.h, lines, "waves", format!("waves {}", p.g.image), false))
}
pub struct Waves;
impl SourceModule for Waves {
    type P = WavesParams;
    const ID: &'static str = "waves";
    fn generate(p: &WavesParams) -> PathDocument {
        waves_gen(p).expect("waves")
    }
    fn try_generate(p: &WavesParams) -> Result<PathDocument, String> {
        waves_gen(p)
    }
}

// ---------------------------------------------------------------------------
// halftone
// ---------------------------------------------------------------------------

pub struct HalftoneParams {
    pub g: PixelGen,
    pub divisions: i64,
    pub factor: f64,
    pub cutoff: f64,
    pub interlaced: bool,
    pub diamond: bool,
}

impl FromParams for HalftoneParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(HalftoneParams {
            g: PixelGen::read(r)?,
            divisions: r.int("divisions", 25, ge_le(10.0, 100.0))?,
            factor: r.float_int_default("factor", 100, ge_le(10.0, 400.0))?.v,
            cutoff: r.float_int_default("cutoff", 0, ge_le(0.0, 254.0))?.v,
            interlaced: r.bool("interlaced", false)?,
            diamond: r.bool("diamond", false)?,
        })
    }
}

fn halftone_gen(p: &HalftoneParams) -> Result<PathDocument, String> {
    let (w, h) = p.g.working_dims()?;
    let (wf, hf) = (w as f64, h as f64);
    let major = (w + h) as f64 / p.divisions as f64 / 2.0;
    let sam = Sampler::new(&p.g, major / 2.0)?;
    let hm = major / 2.0;
    let mut lines = Vec::new();
    let mut tog = false;
    let mut y = hm;
    while y < hf {
        tog = !tog;
        let mut x = hm + if p.interlaced && tog { major / 2.0 } else { 0.0 };
        while x < wf {
            let z = sam.at(x, y);
            if z >= p.cutoff {
                let r = z * hm / 255.0 * p.factor / 100.0;
                if p.diamond {
                    lines.push(vec![(x - r, y), (x, y - r), (x + r, y), (x, y + r), (x - r, y)]);
                } else {
                    lines.push(circle(x - hm / 2.0, y - hm / 2.0, r));
                }
            }
            x += major;
        }
        y += major;
    }
    Ok(pixel_doc(&p.g, w, h, lines, "halftone", format!("halftone {}", p.g.image), false))
}
pub struct Halftone;
impl SourceModule for Halftone {
    type P = HalftoneParams;
    const ID: &'static str = "halftone";
    fn generate(p: &HalftoneParams) -> PathDocument {
        halftone_gen(p).expect("halftone")
    }
    fn try_generate(p: &HalftoneParams) -> Result<PathDocument, String> {
        halftone_gen(p)
    }
}

// ---------------------------------------------------------------------------
// dots
// ---------------------------------------------------------------------------

pub struct DotsParams {
    pub g: PixelGen,
    pub resolution: i64,
    pub line_direction: f64,
    pub random_direction: bool,
    pub seed: i64,
}

impl FromParams for DotsParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(DotsParams {
            g: PixelGen::read(r)?,
            resolution: r.int("resolution", 2, ge_le(1.0, 20.0))?,
            line_direction: r.float_int_default("line_direction", 0, ge_le(0.0, 180.0))?.v,
            random_direction: r.bool("random_direction", false)?,
            seed: r.int("seed", 50, ge_le(0.0, 9999.0))?,
        })
    }
}

fn dots_gen(p: &DotsParams) -> Result<PathDocument, String> {
    let sam = Sampler::new(&p.g, 0.0)?;
    let sp = p.resolution;
    let spf = sp as f64;
    let mut dot_rand = PyRandom::new(p.seed as i128);
    let mut dir_rand = PyRandom::new(p.seed as i128 + 1);
    let (x_off, y_off) = if p.line_direction < 90.0 {
        (p.line_direction / 90.0 * spf, spf)
    } else {
        (spf, spf - (p.line_direction - 90.0) / 90.0 * spf)
    };
    let (sw, sh) = (sam.w as i64, sam.h as i64);
    let mut lines = Vec::new();
    let mut y = 0;
    while y < sh - sp {
        let mut x = 0;
        while x < sw - sp + 1 {
            let (xf, yf) = (x as f64, y as f64);
            let prob = pow(sam.at(xf, yf) / 255.0, 3.0) * 0.5 * spf;
            if prob > dot_rand.random() {
                if p.random_direction {
                    let d = dir_rand.random();
                    if dir_rand.random() > 0.5 {
                        lines.push(vec![(xf + d * spf, yf), (xf + spf - d * spf, yf + spf)]);
                    } else {
                        lines.push(vec![(xf, yf + d * spf), (xf + spf, yf + spf - d * spf)]);
                    }
                } else {
                    lines.push(vec![(xf + x_off, yf + y_off), (xf + spf - x_off, yf + spf - y_off)]);
                }
            }
            x += sp;
        }
        y += sp;
    }
    Ok(pixel_doc(&p.g, sam.w, sam.h, lines, "dots", format!("dots {}", p.g.image), false))
}
pub struct Dots;
impl SourceModule for Dots {
    type P = DotsParams;
    const ID: &'static str = "dots";
    fn generate(p: &DotsParams) -> PathDocument {
        dots_gen(p).expect("dots")
    }
    fn try_generate(p: &DotsParams) -> Result<PathDocument, String> {
        dots_gen(p)
    }
}

