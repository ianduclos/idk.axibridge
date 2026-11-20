//! `image_threshold` <- axibridge/sources/image_threshold.py
//!
//! Samples the asset through the ported image foundation (`crate::image`):
//! decode, EXIF orientation, rotation, the channel plate, Gaussian blur, all
//! byte-identical to PIL; then bilinear sampling onto the tracing lattice,
//! the shared tone curve, and marching squares (`crate::marching`), which are
//! plain float loops. Params validators: the legacy single `threshold` maps to
//! `threshold_max` (mode="before"), and a reversed band is swapped (mode="after").

use serde_json::Value;

use crate::geom::{Layer, Path, PathDocument};
use crate::image::assets::{sample_rows, store, Plane};
use crate::image::tone::{apply_value, read_channel, Tone};
use crate::marching::{shoelace, trace_contours};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{max, min};
use crate::registry::SourceModule;

pub struct ImageThresholdParams {
    pub image: String,
    pub channel: String,
    pub black_generation: f64,
    pub show_map: bool,
    pub rotate: i64,
    pub width: f64,
    pub threshold_min: f64,
    pub threshold_max: f64,
    pub smoothing: f64,
    pub frame: f64,
    pub invert: bool,
    pub tone: Tone,
    pub detail: f64,
    pub min_area: f64,
}

/// `Literal[0, 90, 180, 270]` in Pydantic's lax mode: an int or an integral
/// float in the set (`90.0` -> 90), `false` as 0; strings and `true` rejected.
pub fn read_rotate(r: &mut Params) -> Result<i64, String> {
    const CHOICES: [i64; 4] = [0, 90, 180, 270];
    let v = r.raw_choices("rotate", serde_json::json!(0), CHOICES.iter().map(|&c| serde_json::json!(c)).collect());
    let x = match v {
        None => return Ok(0),
        Some(Value::Number(n)) => match n.as_i64() {
            Some(i) => Some(i),
            None => n.as_f64().filter(|f| f.fract() == 0.0 && f.abs() < 1e15).map(|f| f as i64),
        },
        Some(Value::Bool(false)) => Some(0),
        _ => None,
    };
    match x {
        Some(i) if CHOICES.contains(&i) => Ok(i),
        _ => Err(format!("rotate: {} not one of {CHOICES:?}", v.unwrap())),
    }
}

/// The five shared tone fields (`image_processing_kwargs`), in this order.
pub fn read_tone_tail(r: &mut Params) -> Result<(f64, f64, f64, f64, f64), String> {
    Ok((
        r.float("brightness", 0.0, ge_le(-100.0, 100.0))?,
        r.float("contrast", 0.0, ge_le(-100.0, 100.0))?,
        r.float("gamma", 1.0, ge_le(0.1, 5.0))?,
        r.float("black_point", 0.0, ge_le(0.0, 1.0))?,
        r.float("white_point", 1.0, ge_le(0.0, 1.0))?,
    ))
}

impl FromParams for ImageThresholdParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        // mode="before": {"threshold": t} -> setdefault("threshold_max", t)
        let legacy = r.peek("threshold").cloned();
        let image = r.str("image", "")?;
        let (channel, black_generation) = read_channel(r)?;
        let show_map = r.bool("show_map", false)?;
        let rotate = read_rotate(r)?;
        let width = r.float("width", 150.0, ge_le(10.0, 400.0))?;
        let threshold_min = r.float("threshold_min", 0.0, ge_le(0.0, 1.0))?;
        let threshold_max = match (&legacy, r.peek("threshold_max").is_some()) {
            (Some(t), false) => r.float_from("threshold_max", 0.5, ge_le(0.0, 1.0), t)?,
            _ => r.float("threshold_max", 0.5, ge_le(0.0, 1.0))?,
        };
        let smoothing = r.float("smoothing", 1.0, ge_le(0.0, 20.0))?;
        let frame = r.float("frame", 0.0, ge_le(0.0, 1.0))?;
        let invert = r.bool("invert", false)?;
        let (brightness, contrast, gamma, black_point, white_point) = read_tone_tail(r)?;
        let detail = r.float("detail", 0.5, ge_le(0.15, 5.0))?;
        let min_area = r.float("min_area", 2.0, ge_le(0.0, 500.0))?;
        // mode="after": order the band
        let (threshold_min, threshold_max) = if threshold_min > threshold_max {
            (threshold_max, threshold_min)
        } else {
            (threshold_min, threshold_max)
        };
        Ok(ImageThresholdParams {
            image, channel, black_generation, show_map, rotate, width, threshold_min, threshold_max, smoothing,
            frame, invert, tone: Tone { brightness, contrast, gamma, black_point, white_point }, detail, min_area,
        })
    }
}

pub struct ImageThreshold;

impl SourceModule for ImageThreshold {
    type P = ImageThresholdParams;
    const ID: &'static str = "image_threshold";

    fn generate(p: &ImageThresholdParams) -> PathDocument {
        Self::try_generate(p).expect("image_threshold")
    }

    fn try_generate(p: &ImageThresholdParams) -> Result<PathDocument, String> {
        if p.image.is_empty() {
            return Err("upload an image asset (Compose tab) and pick it in 'Image'".into());
        }
        let s = store();
        let image = s.resolve_frame(&p.image, p.frame);
        let probe = s.grayscale(&image, 0.0, p.rotate, None)?.ok_or_else(|| format!("no asset named {image:?}"))?;
        let blur_px = if p.smoothing > 0.0 { p.smoothing * probe.w as f64 / p.width } else { 0.0 };
        let rows = sample_rows(&p.image, p.frame, &p.channel, p.black_generation, p.rotate, blur_px, None)?
            .ok_or_else(|| format!("no asset named {image:?}"))?;
        let alpha = s.alpha(&image, p.rotate, None)?;
        let (iw, ih) = (rows.w, rows.h);
        let (w_mm, h_mm) = (p.width, p.width * ih as f64 / iw as f64);
        let (sx, sy) = (iw as f64 / w_mm, ih as f64 / h_mm);
        let outside = 2.0;

        let bilinear = |g: &Plane, px: f64, py: f64| -> f64 {
            let fx = min(max(px * sx - 0.5, 0.0), iw as f64 - 1.0);
            let fy = min(max(py * sy - 0.5, 0.0), ih as f64 - 1.0);
            let (x0, y0) = (fx as usize, fy as usize);
            let (x1, y1) = ((x0 + 1).min(iw - 1), (y0 + 1).min(ih - 1));
            let (tx, ty) = (fx - x0 as f64, fy - y0 as f64);
            let top = g.at(x0, y0) * (1.0 - tx) + g.at(x1, y0) * tx;
            let bot = g.at(x0, y1) * (1.0 - tx) + g.at(x1, y1) * tx;
            top * (1.0 - ty) + bot * ty
        };

        let nx = ((w_mm / p.detail).ceil() as i64 + 1).max(2) as usize;
        let ny = ((h_mm / p.detail).ceil() as i64 + 1).max(2) as usize;
        let mut field = vec![vec![outside; nx + 2]; ny + 2];
        for j in 0..ny {
            let py = min(j as f64 * p.detail, h_mm);
            let frow = &mut field[j + 1];
            for i in 0..nx {
                let px = min(i as f64 * p.detail, w_mm);
                if let Some(a) = &alpha {
                    if bilinear(a, px, py) < 0.5 {
                        continue;
                    }
                }
                let v = apply_value(bilinear(&rows, px, py), &p.tone);
                frow[i + 1] = if p.invert { 1.0 - v } else { v };
            }
        }
        let t_max = if p.threshold_max < 1.0 { p.threshold_max } else { 1.0 + 1e-6 };
        let mut loops = trace_contours(&field, p.threshold_min, p.detail);
        loops.extend(trace_contours(&field, t_max, p.detail));
        let paths = loops
            .into_iter()
            .filter(|lp| shoelace(lp) >= p.min_area)
            .map(|lp| Path::new(lp.into_iter().map(|(x, y)| (x - p.detail, y - p.detail)).collect(), true))
            .collect();
        Ok(PathDocument {
            layers: vec![Layer::new(1, "image threshold", "#26241f", paths)],
            width: Some(w_mm),
            height: Some(h_mm),
            source: format!("image_threshold {}", p.image),
        })
    }
}
