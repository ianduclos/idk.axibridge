//! `fast_marching_topo` and `fast_marching_contours`
//! <- axibridge/sources/fast_marching_topo.py, fast_marching_contours.py
//!
//! NOT a bit-identical port (the one experiment that is not; see `crate::fm`):
//! the same params with the same meaning, the same pipeline (luma, alpha over
//! white, millimetre blur, tone LUT, speed, travel time, iso-lines, alpha clip,
//! threading, min length), with the solver, blur and contour tracer written
//! for speed. Registered by default; `AXENGINE_RSFM=0` opts out (`crate::fm::enabled`).

use crate::fm::{self, thread::thread_boundary, Queue};
use crate::geom::{PathDocument, Pt};
use crate::image::assets::store;
use crate::image::tone::apply_value;
use crate::modules::pixelgen::{luma_grid, pixel_doc, PixelGen};
use crate::params::{ge_le, FromParams, Params};
use crate::registry::SourceModule;

/// Image base + the module's own fields + the five tone fields, in the Python order.
pub struct TopoParams {
    pub base: PixelGen,
    pub line_count: i64,
    pub speed_offset: f64,
    pub seed_x: f64,
    pub seed_y: f64,
    pub smoothing: f64,
    pub resolution: f64,
    pub clip_transparent: bool,
    pub queue: Queue,
}

pub struct ContoursParams {
    pub base: PixelGen,
    pub line_count: i64,
    pub source_edge: String,
    pub max_speed_ratio: f64,
    pub threading: String,
    pub max_join: f64,
    pub min_length: f64,
    pub smoothing: f64,
    pub field_smoothing: f64,
    pub resolution: f64,
    pub clip_transparent: bool,
    pub queue: Queue,
}

fn read_tone(r: &mut Params, base: &mut PixelGen) -> Result<(), String> {
    base.invert = r.bool("invert", false)?;
    base.tone.brightness = r.float("brightness", 0.0, ge_le(-100.0, 100.0))?;
    base.tone.contrast = r.float("contrast", 0.0, ge_le(-100.0, 100.0))?;
    base.tone.gamma = r.float("gamma", 1.0, ge_le(0.1, 5.0))?;
    base.tone.black_point = r.float("black_point", 0.0, ge_le(0.0, 1.0))?;
    base.tone.white_point = r.float("white_point", 1.0, ge_le(0.0, 1.0))?;
    Ok(())
}

/// Not a Python field: the harness's handle on the queue (`"_queue": "untidy"`).
/// Read without recording a field spec, so the schema stays Python's.
fn read_queue(r: &Params) -> Result<Queue, String> {
    match r.peek("_queue").and_then(|v| v.as_str()) {
        None => Ok(fm::DEFAULT_QUEUE),
        Some(s) => Queue::parse(s),
    }
}

impl FromParams for TopoParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let mut base = PixelGen::read_base(r)?;
        let line_count = r.int("line_count", 200, ge_le(10.0, 500.0))?;
        let speed_offset = r.float("speed_offset", 0.1, ge_le(0.01, 1.0))?;
        let seed_x = r.float("seed_x", 0.5, ge_le(0.0, 1.0))?;
        let seed_y = r.float("seed_y", 0.5, ge_le(0.0, 1.0))?;
        let smoothing = r.float("smoothing", 0.0, ge_le(0.0, 20.0))?;
        let resolution = r.float("resolution", 1.0, ge_le(0.25, 2.0))?;
        let clip_transparent = r.bool("clip_transparent", true)?;
        read_tone(r, &mut base)?;
        let queue = read_queue(r)?;
        Ok(TopoParams { base, line_count, speed_offset, seed_x, seed_y, smoothing, resolution, clip_transparent, queue })
    }
}

impl FromParams for ContoursParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let mut base = PixelGen::read_base(r)?;
        let line_count = r.int("line_count", 200, ge_le(10.0, 500.0))?;
        let source_edge = r.choice("source_edge", "top", &["top", "bottom", "left", "right"])?;
        let max_speed_ratio = r.float("max_speed_ratio", 100.0, ge_le(2.0, 200.0))?;
        let threading = r.choice("threading", "boundary", &["off", "boundary"])?;
        let max_join = r.float("max_join", 30.0, ge_le(0.0, 100.0))?;
        let min_length = r.float("min_length", 0.5, ge_le(0.0, 50.0))?;
        let smoothing = r.float("smoothing", 1.3, ge_le(0.0, 20.0))?;
        let field_smoothing = r.float("field_smoothing", 0.0, ge_le(0.0, 10.0))?;
        let resolution = r.float("resolution", 1.0, ge_le(0.25, 2.0))?;
        let clip_transparent = r.bool("clip_transparent", true)?;
        read_tone(r, &mut base)?;
        let queue = read_queue(r)?;
        Ok(ContoursParams {
            base, line_count, source_edge, max_speed_ratio, threading, max_join, min_length, smoothing,
            field_smoothing, resolution, clip_transparent, queue,
        })
    }
}

/// The shared front half: luma (0..1) with alpha composited over white,
/// blurred `smoothing` mm, toned through the 256-entry LUT, inverted if asked.
/// Returns (toned, alpha, w, h).
fn toned_field(base: &PixelGen, resolution: f64, smoothing: f64) -> Result<(Vec<f64>, Option<Vec<f64>>, usize, usize), String> {
    let (rows, w, h) = luma_grid(base, resolution)?;
    let s = store();
    let image = s.resolve_frame(&base.image, base.frame);
    let alpha = s.alpha(&image, base.rotate, Some((w, h)))?.map(|p| p.v.clone());
    let mut luma: Vec<f64> = rows.iter().map(|v| v / 255.0).collect();
    if let Some(a) = &alpha {
        for (l, &av) in luma.iter_mut().zip(a) {
            *l = *l * av + (1.0 - av);
        }
    }
    let blur_px = smoothing * w as f64 / base.width;
    if blur_px > 0.0 {
        luma = fm::gaussian(&luma, w, h, blur_px);
    }
    let lut: Vec<f64> = (0..256).map(|v| apply_value(v as f64 / 255.0, &base.tone)).collect();
    let toned = luma
        .iter()
        .map(|&l| {
            let byte = (l * 255.0).round_ties_even().clamp(0.0, 255.0) as usize;
            let t = lut[byte];
            if base.invert { 1.0 - t } else { t }
        })
        .collect();
    Ok((toned, alpha, w, h))
}

fn line_length(l: &[Pt]) -> f64 {
    l.windows(2).map(|s| (s[1].0 - s[0].0).hypot(s[1].1 - s[0].1)).sum()
}

pub struct FastMarchingTopo;

impl SourceModule for FastMarchingTopo {
    type P = TopoParams;
    const ID: &'static str = "fast_marching_topo";

    fn generate(_: &TopoParams) -> PathDocument {
        unreachable!("try_generate")
    }

    fn try_generate(p: &TopoParams) -> Result<PathDocument, String> {
        let (toned, alpha, w, h) = toned_field(&p.base, p.resolution, p.smoothing)?;
        let speed: Vec<f64> = toned.iter().map(|t| t + p.speed_offset).collect();
        let sx = (crate::pyfloat::round(p.seed_x * (w as f64 - 1.0)).max(0) as usize).min(w - 1);
        let sy = (crate::pyfloat::round(p.seed_y * (h as f64 - 1.0)).max(0) as usize).min(h - 1);
        let times = fm::travel_time(&speed, w, h, &[sy * w + sx], p.queue);
        let levels = fm::levels_for(&times, p.line_count);
        let mut lines: Vec<Vec<Pt>> = fm::iso_levels(&times, w, h, &levels).into_iter().flatten().collect();
        if p.clip_transparent {
            if let Some(a) = &alpha {
                lines = fm::clip_to_alpha(lines, a, w, h);
            }
        }
        Ok(pixel_doc(&p.base, w, h, lines, "fast marching topo", format!("fast_marching_topo {}", p.base.image), false))
    }
}

pub struct FastMarchingContours;

impl SourceModule for FastMarchingContours {
    type P = ContoursParams;
    const ID: &'static str = "fast_marching_contours";

    fn generate(_: &ContoursParams) -> PathDocument {
        unreachable!("try_generate")
    }

    fn try_generate(p: &ContoursParams) -> Result<PathDocument, String> {
        let (toned, alpha, w, h) = toned_field(&p.base, p.resolution, p.smoothing)?;
        let floor = 1.0 / p.max_speed_ratio;
        let speed: Vec<f64> = toned.iter().map(|t| 1.0 / (1.0 - t).max(floor)).collect();
        let seeds: Vec<usize> = match p.source_edge.as_str() {
            "top" => (0..w).collect(),
            "bottom" => (0..w).map(|x| (h - 1) * w + x).collect(),
            "left" => (0..h).map(|y| y * w).collect(),
            _ => (0..h).map(|y| y * w + w - 1).collect(),
        };
        let mut times = fm::travel_time(&speed, w, h, &seeds, p.queue);
        if p.field_smoothing > 0.0 {
            let finite: Vec<bool> = times.iter().map(|t| t.is_finite()).collect();
            if finite.iter().all(|&f| f) {
                times = fm::gaussian(&times, w, h, p.field_smoothing);
            } else if finite.iter().any(|&f| f) {
                let fill = times.iter().copied().filter(|t| t.is_finite()).fold(f64::NEG_INFINITY, f64::max);
                let filled: Vec<f64> = times.iter().map(|&t| if t.is_finite() { t } else { fill }).collect();
                let blurred = fm::gaussian(&filled, w, h, p.field_smoothing);
                for (t, (b, f)) in times.iter_mut().zip(blurred.into_iter().zip(finite)) {
                    if f {
                        *t = b;
                    }
                }
            }
        }
        let levels = fm::levels_for(&times, p.line_count);
        let mut groups = fm::iso_levels(&times, w, h, &levels);
        if p.clip_transparent {
            if let Some(a) = &alpha {
                groups = groups.into_iter().map(|g| fm::clip_to_alpha(g, a, w, h)).collect();
            }
        }
        let px_per_mm = w as f64 / p.base.width;
        let mut lines = if p.threading == "boundary" {
            let axis = if p.source_edge == "top" || p.source_edge == "bottom" { 'x' } else { 'y' };
            thread_boundary(groups, w, h, p.max_join * px_per_mm, 1.5, Some(axis))
        } else {
            groups.into_iter().flatten().collect()
        };
        if p.min_length > 0.0 {
            let min_px = p.min_length * px_per_mm;
            lines.retain(|l| line_length(l) >= min_px);
        }
        Ok(pixel_doc(&p.base, w, h, lines, "fast marching contours",
                     format!("fast_marching_contours {}", p.base.image), false))
    }
}
