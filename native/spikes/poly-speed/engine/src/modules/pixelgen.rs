//! `axibridge/sources/_pixelgen.py`: the shared scaffolding of the
//! plotterfun-family image generators (`plotterfun.rs`).
//!
//! Params: `ImageBaseParams` + `PixelGenParams`, in declaration order (the
//! module's own fields follow). Several `float` fields have int defaults
//! (`brightness: float = 0`); they are read as such for the schema check, and
//! their int-ness never reaches output (no module prints them).

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::image::assets::{sample_rows, store};
use crate::image::tone::{apply_value, read_channel, Tone};
use crate::modules::image_threshold::read_rotate;
use crate::params::{ge_le, Params};
use crate::pyfloat::{cos, max, min, round, sin};

/// plotterfun's canvas width
pub const WORK_W: i64 = 800;
/// very tall images cap here instead
pub const MAX_H: i64 = 1600;

pub struct PixelGen {
    pub image: String,
    pub channel: String,
    pub black_generation: f64,
    pub rotate: i64,
    pub width: f64,
    pub frame: f64,
    pub show_map: bool,
    pub invert: bool,
    pub tone: Tone,
    pub min_brightness: f64,
    pub max_brightness: f64,
    pub tone_from: f64,
    pub tone_to: f64,
    pub tone_rescale: bool,
}

impl PixelGen {
    /// The `ImageBaseParams` fields alone, in order (tone fields left neutral).
    pub fn read_base(r: &mut Params) -> Result<PixelGen, String> {
        let image = r.str("image", "")?;
        let (channel, black_generation) = read_channel(r)?;
        let rotate = read_rotate(r)?;
        let width = r.float("width", 150.0, ge_le(10.0, 400.0))?;
        let frame = r.float("frame", 0.0, ge_le(0.0, 1.0))?;
        let show_map = r.bool("show_map", false)?;
        Ok(PixelGen {
            image, channel, black_generation, rotate, width, frame, show_map, invert: false,
            tone: Tone { brightness: 0.0, contrast: 0.0, gamma: 1.0, black_point: 0.0, white_point: 1.0 },
            min_brightness: 0.0, max_brightness: 255.0, tone_from: 0.0, tone_to: 1.0, tone_rescale: false,
        })
    }

    /// The `ImageBaseParams` + `PixelGenParams` fields, in order.
    pub fn read(r: &mut Params) -> Result<PixelGen, String> {
        let PixelGen { image, channel, black_generation, rotate, width, frame, show_map, .. } = Self::read_base(r)?;
        let invert = r.bool("invert", false)?;
        let brightness = r.float_int_default("brightness", 0, ge_le(-100.0, 100.0))?.v;
        let contrast = r.float_int_default("contrast", 0, ge_le(-100.0, 100.0))?.v;
        let gamma = r.float("gamma", 1.0, ge_le(0.1, 5.0))?;
        let black_point = r.float("black_point", 0.0, ge_le(0.0, 1.0))?;
        let white_point = r.float("white_point", 1.0, ge_le(0.0, 1.0))?;
        Ok(PixelGen {
            image, channel, black_generation, rotate, width, frame, show_map, invert,
            tone: Tone { brightness, contrast, gamma, black_point, white_point },
            min_brightness: r.float_int_default("min_brightness", 0, ge_le(0.0, 255.0))?.v,
            max_brightness: r.float_int_default("max_brightness", 255, ge_le(0.0, 255.0))?.v,
            tone_from: r.float("tone_from", 0.0, ge_le(0.0, 1.0))?,
            tone_to: r.float("tone_to", 1.0, ge_le(0.0, 1.0))?,
            tone_rescale: r.bool("tone_rescale", false)?,
        })
    }

    /// `working_dims(p)`: WORK_W wide, aspect kept, height capped at MAX_H.
    pub fn working_dims(&self) -> Result<(usize, usize), String> {
        if self.image.is_empty() {
            return Err("upload an image asset and pick it in 'Image'".into());
        }
        let s = store();
        let image = s.resolve_frame(&self.image, self.frame);
        let probe = s.grayscale(&image, 0.0, self.rotate, None)?.ok_or_else(|| format!("no asset named {image:?}"))?;
        let (iw, ih) = (probe.w as f64, probe.h as f64);
        let mut w = WORK_W;
        let mut h = round(w as f64 * ih / iw).max(2);
        if h > MAX_H {
            h = MAX_H;
            w = round(h as f64 * iw / ih).max(2);
        }
        Ok((w as usize, h as usize))
    }

    /// `_tone_lut(p)`: byte luma -> darkness 0..255.
    pub fn tone_lut(&self) -> [f64; 256] {
        let (lo, hi) = (min(self.tone_from, self.tone_to), max(self.tone_from, self.tone_to));
        let windowed = (lo, hi) != (0.0, 1.0);
        let span = max(hi - lo, 1e-6);
        let top_closed = hi >= 1.0;
        let mut out = [0.0; 256];
        for (v, o) in out.iter_mut().enumerate() {
            let mut b = apply_value(v as f64 / 255.0, &self.tone) * 255.0;
            b = if self.invert { min(255.0 - self.min_brightness, 255.0 - b) } else { max(self.min_brightness, b) };
            let mut d = max(self.max_brightness - b, 0.0);
            if windowed {
                let frac = d / 255.0;
                let inside = frac >= lo && if top_closed { frac <= hi } else { frac < hi };
                if !inside {
                    d = 0.0;
                } else if self.tone_rescale {
                    d = min((frac - lo) / span, 1.0) * 255.0;
                }
            }
            *o = d;
        }
        out
    }
}

/// `luma_grid(p, blur_px=0, scale)`: working-resolution luma in 0..255
/// (255 = white), no tone; `scale` multiplies the canvas (0.25..2, capped).
pub fn luma_grid(p: &PixelGen, scale: f64) -> Result<(Vec<f64>, usize, usize), String> {
    let (mut w, mut h) = p.working_dims()?;
    if scale != 1.0 {
        let s = max(0.25, min(scale, 2.0));
        w = (round(w as f64 * s) as usize).min(2 * WORK_W as usize);
        h = (round(h as f64 * s) as usize).min(2 * MAX_H as usize);
    }
    let rows = sample_rows(&p.image, p.frame, &p.channel, p.black_generation, p.rotate, 0.0, Some((w, h)))?
        .ok_or_else(|| format!("no asset named {:?}", p.image))?;
    Ok((rows.v.iter().map(|v| v * 255.0).collect(), rows.w, rows.h))
}

/// `ImageSampler(p, blur_px)`: (x, y) -> darkness 0..255 over the working canvas.
pub struct Sampler {
    pub w: usize,
    pub h: usize,
    grid: Vec<f64>,
}

impl Sampler {
    pub fn new(p: &PixelGen, blur_px: f64) -> Result<Sampler, String> {
        let (w, h) = p.working_dims()?;
        let rows = sample_rows(&p.image, p.frame, &p.channel, p.black_generation, p.rotate, blur_px, Some((w, h)))?
            .ok_or_else(|| format!("no asset named {:?}", p.image))?;
        let lut = p.tone_lut();
        let grid = rows.v.iter().map(|&v| lut[(v * 255.0 + 0.5) as usize]).collect();
        Ok(Sampler { w: rows.w, h: rows.h, grid })
    }

    /// `sam.grid`, row-major
    pub fn grid(&self) -> &[f64] {
        &self.grid
    }

    /// `sam(x, y)`: `math.floor` both, 0 outside.
    #[inline]
    pub fn at(&self, x: f64, y: f64) -> f64 {
        let (xi, yi) = (x.floor(), y.floor());
        if 0.0 <= xi && xi < self.w as f64 && 0.0 <= yi && yi < self.h as f64 {
            self.grid[yi as usize * self.w + xi as usize]
        } else {
            0.0
        }
    }
}

/// `pixel_doc(p, work_w, work_h, lines, name, source)`
pub fn pixel_doc(p: &PixelGen, work_w: usize, work_h: usize, lines: Vec<Vec<Pt>>, name: &str, source: String,
                 filled: bool) -> PathDocument {
    let s = p.width / work_w as f64;
    let paths = lines
        .into_iter()
        .filter(|l| l.len() >= 2)
        .map(|l| Path::new(l.into_iter().map(|(x, y)| (x * s, y * s)).collect(), filled))
        .collect();
    PathDocument {
        layers: vec![Layer::new(1, name, "#26241f", paths)],
        width: Some(p.width),
        height: Some(work_h as f64 * s),
        source,
    }
}

/// `circle(cx, cy, r, min_seg=10)`: closed, segment count following radius.
pub fn circle(cx: f64, cy: f64, r: f64) -> Vec<Pt> {
    let r = max(r, 0.001);
    let n = 10i64.max(((r * 3.0) as i64).min(64));
    let mut pts: Vec<Pt> = (0..n)
        .map(|i| {
            let t = 2.0 * std::f64::consts::PI * i as f64 / n as f64;
            (cx + r * cos(t), cy + r * sin(t))
        })
        .collect();
    pts.push(pts[0]);
    pts
}
