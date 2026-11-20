//! `depth_displace` <- axibridge/effects/depth_displace.py
//!
//! The map comes from the ported asset store (`grayscale`, `alpha`), placed on
//! the paper (or riding the layer translation); paths are resampled with the
//! shared `noise::resample` (`coherent_jitter._resample`) and pushed by the
//! bilinearly sampled, tone-mapped brightness. A missing map, or no image,
//! passes the paths through, as Python does.

use crate::context::EffectContext;
use crate::geom::{is_closed, Path, Pt};
use crate::image::assets::{store, Plane};
use crate::image::tone::{apply_value, Tone};
use crate::modules::image_threshold::{read_rotate, read_tone_tail};
use crate::noise::resample;
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, hypot, radians, sin};
use crate::registry::EffectModule;

pub struct DepthDisplaceParams {
    pub image: String,
    pub show_map: bool,
    pub frame: f64,
    pub rotate: i64,
    pub anchor: String,
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub amplitude: f64,
    pub bias: f64,
    pub background: f64,
    pub crop: String,
    pub direction: String,
    pub angle_deg: f64,
    pub smoothing: f64,
    pub invert: bool,
    pub tone: Tone,
    pub step: f64,
}

impl FromParams for DepthDisplaceParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let image = r.str("image", "")?;
        let show_map = r.bool("show_map", false)?;
        let frame = r.float("frame", 0.0, ge_le(0.0, 1.0))?;
        let rotate = read_rotate(r)?;
        let anchor = r.choice("anchor", "layer", &["layer", "paper"])?;
        let x = r.float("x", 0.0, ge_le(-400.0, 400.0))?;
        let y = r.float("y", 0.0, ge_le(-400.0, 400.0))?;
        let width = r.float("width", 150.0, ge_le(5.0, 600.0))?;
        let amplitude = r.float("amplitude", 6.0, ge_le(0.0, 60.0))?;
        let bias = r.float("bias", 0.0, ge_le(0.0, 1.0))?;
        let background = r.float("background", 0.0, ge_le(0.0, 1.0))?;
        let crop = r.choice("crop", "off", &["off", "outside map", "transparent", "outside + transparent"])?;
        let direction = r.choice("direction", "fixed angle", &["fixed angle", "path normal"])?;
        let angle_deg = r.float("angle_deg", 90.0, ge_le(0.0, 360.0))?;
        let smoothing = r.float("smoothing", 1.0, ge_le(0.0, 20.0))?;
        let invert = r.bool("invert", false)?;
        let (brightness, contrast, gamma, black_point, white_point) = read_tone_tail(r)?;
        let step = r.float("step", 1.0, ge_le(0.1, 20.0))?;
        Ok(DepthDisplaceParams {
            image, show_map, frame, rotate, anchor, x, y, width, amplitude, bias, background, crop, direction,
            angle_deg, smoothing, invert, tone: Tone { brightness, contrast, gamma, black_point, white_point }, step,
        })
    }
}

pub struct DepthDisplace;

/// `lattice(px, py)`: integer corners and fractions, or None off the map.
struct Lat {
    x0: usize,
    y0: usize,
    x1: usize,
    y1: usize,
    tx: f64,
    ty: f64,
}

fn bilinear(g: &Plane, l: &Lat) -> f64 {
    let top = g.at(l.x0, l.y0) * (1.0 - l.tx) + g.at(l.x1, l.y0) * l.tx;
    let bot = g.at(l.x0, l.y1) * (1.0 - l.tx) + g.at(l.x1, l.y1) * l.tx;
    top * (1.0 - l.ty) + bot * l.ty
}

impl EffectModule for DepthDisplace {
    type P = DepthDisplaceParams;
    const ID: &'static str = "depth_displace";

    fn apply(paths: &[Path], p: &DepthDisplaceParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("depth_displace")
    }

    fn try_apply(paths: &[Path], p: &DepthDisplaceParams, ctx: &EffectContext) -> Result<Vec<Path>, String> {
        let s = store();
        let image = s.resolve_frame(&p.image, p.frame);
        let mut decoded = None;
        if !p.image.is_empty() {
            let mut blur_px = 0.0;
            let probe = s.grayscale(&image, 0.0, p.rotate, None)?;
            if let Some(pr) = &probe {
                if p.smoothing > 0.0 {
                    blur_px = p.smoothing * pr.w as f64 / p.width;
                }
            }
            decoded = s.grayscale(&image, blur_px, p.rotate, None)?;
        }
        let Some(rows) = decoded.filter(|_| !(p.amplitude == 0.0 && p.crop == "off")) else {
            return Ok(paths.to_vec());
        };
        let (iw, ih) = (rows.w, rows.h);
        let alpha = s.alpha(&image, p.rotate, None)?;
        let map_h = p.width * ih as f64 / iw as f64;
        let sx = iw as f64 / p.width;
        let sy = ih as f64 / map_h;
        let (tx, ty) = if p.anchor == "layer" { ctx.translation } else { (0.0, 0.0) };
        let (map_x, map_y) = (p.x + tx, p.y + ty);
        let dirx = cos(radians(p.angle_deg));
        let diry = sin(radians(p.angle_deg));
        let along_normal = p.direction == "path normal";
        let crop_outside = p.crop == "outside map" || p.crop == "outside + transparent";
        let crop_alpha = alpha.is_some() && (p.crop == "transparent" || p.crop == "outside + transparent");
        let bg_depth = (p.background - p.bias) * p.amplitude;
        let (iwf, ihf) = (iw as f64, ih as f64);

        let lattice = |px: f64, py: f64| -> Option<Lat> {
            let fx = (px - map_x) * sx - 0.5;
            let fy = (py - map_y) * sy - 0.5;
            if fx < -0.5 || fy < -0.5 || fx > iwf - 0.5 || fy > ihf - 0.5 {
                return None;
            }
            let (x0, y0) = (fx.floor() as i64, fy.floor() as i64);
            Some(Lat {
                x0: x0.max(0) as usize,
                y0: y0.max(0) as usize,
                x1: (x0 + 1).min(iw as i64 - 1) as usize,
                y1: (y0 + 1).min(ih as i64 - 1) as usize,
                tx: fx - x0 as f64,
                ty: fy - y0 as f64,
            })
        };
        let probe_point = |px: f64, py: f64| -> (f64, bool) {
            let Some(lat) = lattice(px, py) else { return (bg_depth, !crop_outside) };
            if let Some(a) = &alpha {
                if bilinear(a, &lat) < 0.5 {
                    return (bg_depth, !crop_alpha);
                }
            }
            let mut v = apply_value(bilinear(&rows, &lat), &p.tone);
            if p.invert {
                v = 1.0 - v;
            }
            ((v - p.bias) * p.amplitude, true)
        };

        let mut out = Vec::new();
        for path in paths {
            let closed = is_closed(&path.points);
            let pts = resample(&path.points, p.step);
            let n = pts.len();
            let mut moved: Vec<Option<Pt>> = Vec::with_capacity(n);
            let mut cropped_any = false;
            for (i, &(px, py)) in pts.iter().enumerate() {
                let (d, keep) = probe_point(px, py);
                if !keep {
                    moved.push(None);
                    cropped_any = true;
                    continue;
                }
                if along_normal {
                    let ((ax, ay), (bx, by)) = if closed {
                        // Python's pts[i - 1] / pts[1] wrap past the seam point
                        (if i > 0 { pts[i - 1] } else { pts[n - 2] }, if i < n - 1 { pts[i + 1] } else { pts[1] })
                    } else {
                        (pts[i.saturating_sub(1)], pts[(i + 1).min(n - 1)])
                    };
                    let (tx, ty) = (bx - ax, by - ay);
                    let h = hypot(tx, ty);
                    let norm = if h != 0.0 { h } else { 1.0 };
                    moved.push(Some((px - d * ty / norm, py + d * tx / norm)));
                } else {
                    moved.push(Some((px + d * dirx, py + d * diry)));
                }
            }
            if !cropped_any {
                let mut m: Vec<Pt> = moved.into_iter().map(|q| q.unwrap()).collect();
                if closed && m.len() > 1 {
                    let (last, first) = (m.len() - 1, m[0]);
                    m[last] = first;
                }
                out.push(Path::new(m, path.filled));
                continue;
            }
            let mut run: Vec<Pt> = Vec::new();
            for q in moved.into_iter().chain(std::iter::once(None)) {
                match q {
                    Some(pt) => run.push(pt),
                    None => {
                        if run.len() >= 2 {
                            out.push(Path::new(std::mem::take(&mut run), false));
                        } else {
                            run.clear();
                        }
                    }
                }
            }
        }
        Ok(out)
    }
}
