//! `drawing` <- axibridge/sources/drawing.py
//!
//! Captured pointer strokes `[x, y, t]`: clamp, arc-length resample (t rides
//! along), 3-point smoothing, then either the centreline or a velocity tube
//! (outline whose width follows drawing speed). The speed box filter averages
//! with Python's builtin `sum`, which is compensated (`pyfloat::sum`).

use serde_json::{json, Value};

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{as_list, coerce_float, ge_le, FromParams, Params};
use crate::pyfloat::{self, cos, dist, hypot, sin};
use crate::registry::SourceModule;

/// The default bed; a layer generates on its params' `bed_width`/`bed_height`, which the
/// document fills in from the project (`registry::with_bed`).
const BED_WIDTH: f64 = 300.0;
const BED_HEIGHT: f64 = 218.0;
const MAX_POINTS: usize = 50_000;

type P3 = (f64, f64, f64);

pub struct DrawingParams {
    pub strokes: Vec<Vec<P3>>,
    pub resample_mm: f64,
    pub smooth: i64,
    pub velocity_tube: bool,
    pub width_min: f64,
    pub width_max: f64,
    pub speed_smooth_mm: f64,
    pub keep_centerline: bool,
    pub bed_width: f64,
    pub bed_height: f64,
}

fn read_strokes(v: Option<&Value>) -> Result<Vec<Vec<P3>>, String> {
    let Some(v) = v else { return Ok(Vec::new()) };
    as_list("strokes", v)?
        .iter()
        .map(|s| {
            as_list("strokes", s)?
                .iter()
                .map(|p| {
                    let a = as_list("strokes", p)?;
                    if a.len() != 3 {
                        return Err(format!("strokes: a point needs 3 items, got {}", a.len()));
                    }
                    Ok((coerce_float("x", &a[0])?, coerce_float("y", &a[1])?, coerce_float("t", &a[2])?))
                })
                .collect()
        })
        .collect()
}

impl FromParams for DrawingParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let strokes = read_strokes(r.raw("strokes", "list", json!([])))?;
        Ok(DrawingParams {
            strokes,
            resample_mm: r.float("resample_mm", 0.8, ge_le(0.2, 5.0))?,
            smooth: r.int("smooth", 1, ge_le(0.0, 4.0))?,
            velocity_tube: r.choice("render", "centerline", &["centerline", "velocity_tube"])? == "velocity_tube",
            width_min: r.float("width_min", 1.0, ge_le(0.3, 10.0))?,
            width_max: r.float("width_max", 6.0, ge_le(1.0, 25.0))?,
            speed_smooth_mm: r.float("speed_smooth_mm", 8.0, ge_le(1.0, 30.0))?,
            keep_centerline: r.bool("keep_centerline", false)?,
            bed_width: r.float("bed_width", BED_WIDTH, ge_le(10.0, 1200.0))?,
            bed_height: r.float("bed_height", BED_HEIGHT, ge_le(10.0, 1200.0))?,
        })
    }
}

/// `_resample`: even arc-length steps, t interpolated, endpoints kept
fn resample(pts: &[P3], step: f64) -> Vec<P3> {
    if pts.len() < 2 {
        return pts.to_vec();
    }
    let mut out = vec![pts[0]];
    let mut acc = 0.0f64;
    for i in 0..pts.len() - 1 {
        let (mut x0, mut y0, mut t0) = pts[i];
        let (x1, y1, t1) = pts[i + 1];
        let mut seg = hypot(x1 - x0, y1 - y0);
        while seg > 0.0 && acc + seg >= step {
            let frac = (step - acc) / seg;
            let nx = x0 + (x1 - x0) * frac;
            let ny = y0 + (y1 - y0) * frac;
            let nt = t0 + (t1 - t0) * frac;
            out.push((nx, ny, nt));
            (x0, y0, t0) = (nx, ny, nt);
            seg = hypot(x1 - x0, y1 - y0);
            acc = 0.0;
        }
        acc += seg;
    }
    out.push(pts[pts.len() - 1]);
    out
}

/// `_smooth`: 3-point kernel on x/y, endpoints untouched
fn smooth(mut pts: Vec<P3>, passes: i64) -> Vec<P3> {
    for _ in 0..passes.max(0) {
        if pts.len() < 3 {
            break;
        }
        let n = pts.len();
        let mut nxt = Vec::with_capacity(n);
        nxt.push(pts[0]);
        for w in pts.windows(3) {
            let (a, b, c) = (w[0], w[1], w[2]);
            nxt.push(((a.0 + 2.0 * b.0 + c.0) / 4.0, (a.1 + 2.0 * b.1 + c.1) / 4.0, b.2));
        }
        nxt.push(pts[n - 1]);
        pts = nxt;
    }
    pts
}

/// `_tangents`: unit tangent per point (identical copy in parasite_line.py)
pub(crate) fn tangents(xy: &[Pt]) -> Vec<Pt> {
    let n = xy.len();
    (0..n)
        .map(|i| {
            let a = if i > 0 { xy[i - 1] } else { xy[i] };
            let b = if i < n - 1 { xy[i + 1] } else { xy[i] };
            let (dx, dy) = (b.0 - a.0, b.1 - a.1);
            let d = hypot(dx, dy);
            if d > 1e-12 { (dx / d, dy / d) } else { (1.0, 0.0) }
        })
        .collect()
}

/// `_smooth_along_arclength`: sliding box filter over arc length
fn smooth_along_arclength(values: &[f64], cum: &[f64], window_mm: f64) -> Vec<f64> {
    let n = values.len();
    if window_mm <= 0.0 || n < 2 {
        return values.to_vec();
    }
    let half = window_mm / 2.0;
    let (mut lo, mut hi) = (0usize, 0usize);
    let mut out = Vec::with_capacity(n);
    for i in 0..n {
        while cum[i] - cum[lo] > half {
            lo += 1;
        }
        while hi < n - 1 && cum[hi + 1] - cum[i] <= half {
            hi += 1;
        }
        let window = &values[lo..=hi];
        out.push(pyfloat::sum(window.iter().copied()) / window.len() as f64);
    }
    out
}

/// Python `min(list)` / `max(list)`: first-wins scans
fn py_min(v: &[f64]) -> f64 {
    v[1..].iter().fold(v[0], |a, &b| pyfloat::min(a, b))
}
fn py_max(v: &[f64]) -> f64 {
    v[1..].iter().fold(v[0], |a, &b| pyfloat::max(a, b))
}

/// `_velocity_widths`
fn velocity_widths(xy: &[Pt], ts: &[f64], cum: &[f64], wmin: f64, wmax: f64, window: f64) -> Vec<f64> {
    let n = xy.len();
    let mid = (wmin + wmax) / 2.0;
    if n < 3 || (py_max(ts) - py_min(ts)) < 1e-6 {
        return vec![mid; n];
    }
    let seg_speed: Vec<Option<f64>> = (0..n - 1)
        .map(|i| {
            let dt = ts[i + 1] - ts[i];
            let d = cum[i + 1] - cum[i];
            if dt > 1e-6 { Some(d / dt) } else { None }
        })
        .collect();
    let Some(mut last_valid) = seg_speed.iter().flatten().next().copied() else {
        return vec![mid; n];
    };
    let filled: Vec<f64> = seg_speed
        .iter()
        .map(|v| {
            if let Some(v) = v {
                last_valid = *v;
            }
            last_valid
        })
        .collect();
    let mut point_speed = Vec::with_capacity(n);
    point_speed.push(filled[0]);
    for i in 1..n - 1 {
        point_speed.push((filled[i - 1] + filled[i]) / 2.0);
    }
    point_speed.push(filled[filled.len() - 1]);
    let smoothed = smooth_along_arclength(&point_speed, cum, window);
    let (lo, hi) = (py_min(&smoothed), py_max(&smoothed));
    if hi - lo < 1e-9 {
        return vec![mid; n];
    }
    smoothed.iter().map(|&v| wmax - (wmax - wmin) * (v - lo) / (hi - lo)).collect()
}

const N_CAP: i64 = 10;

/// the semicircular cap from +normal to -normal, bulging `sign * tangent`
fn cap(c: Pt, t: Pt, nrm: Pt, hw: f64, sign: f64) -> Vec<Pt> {
    (1..N_CAP)
        .map(|k| {
            let theta = std::f64::consts::PI * k as f64 / N_CAP as f64;
            let (ct, st) = (cos(theta), sin(theta));
            (c.0 + hw * (ct * nrm.0 + st * sign * t.0), c.1 + hw * (ct * nrm.1 + st * sign * t.1))
        })
        .collect()
}

/// `_velocity_outline`
fn velocity_outline(pts: &[P3], wmin: f64, wmax: f64, window: f64) -> Option<Path> {
    if pts.len() < 2 {
        return None;
    }
    let xy: Vec<Pt> = pts.iter().map(|&(x, y, _)| (x, y)).collect();
    let ts: Vec<f64> = pts.iter().map(|&(_, _, t)| t).collect();
    let mut cum = vec![0.0f64];
    for w in xy.windows(2) {
        let last = cum[cum.len() - 1];
        cum.push(last + dist(w[0], w[1]));
    }
    if cum[cum.len() - 1] < 1e-9 {
        return None;
    }
    let widths = velocity_widths(&xy, &ts, &cum, wmin, wmax, window);
    let tang = tangents(&xy);
    let mut left = Vec::with_capacity(xy.len());
    let mut right = Vec::with_capacity(xy.len());
    for ((&(x, y), &(tx, ty)), &w) in xy.iter().zip(&tang).zip(&widths) {
        let (nx, ny) = (-ty, tx);
        let hw = w / 2.0;
        left.push((x + nx * hw, y + ny * hw));
        right.push((x - nx * hw, y - ny * hw));
    }
    let (tl, tf) = (tang[tang.len() - 1], tang[0]);
    let end_cap = cap(xy[xy.len() - 1], tl, (-tl.1, tl.0), widths[widths.len() - 1] / 2.0, 1.0);
    let start_cap = cap(xy[0], tf, (tf.1, -tf.0), widths[0] / 2.0, -1.0);
    let mut outline = left;
    outline.extend(end_cap);
    outline.extend(right.into_iter().rev());
    outline.extend(start_cap);
    outline.push(outline[0]);
    Some(Path::open(outline))
}

pub struct Drawing;

impl SourceModule for Drawing {
    type P = DrawingParams;
    const ID: &'static str = "drawing";

    fn generate(p: &DrawingParams) -> PathDocument {
        Self::try_generate(p).expect("drawing")
    }

    fn try_generate(p: &DrawingParams) -> Result<PathDocument, String> {
        // _prepare_strokes
        let total: usize = p.strokes.iter().map(Vec::len).sum();
        if total > MAX_POINTS {
            return Err(format!("drawing too dense: {total} points (max {MAX_POINTS})"));
        }
        let strokes: Vec<Vec<P3>> = p
            .strokes
            .iter()
            .filter(|s| !s.is_empty())
            .map(|s| {
                s.iter()
                    .map(|&(x, y, t)| {
                        (pyfloat::min(p.bed_width, pyfloat::max(0.0, x)),
                         pyfloat::min(p.bed_height, pyfloat::max(0.0, y)),
                         pyfloat::max(0.0, t))
                    })
                    .collect()
            })
            .collect();
        if strokes.is_empty() {
            return Ok(PathDocument { layers: vec![], width: Some(p.bed_width), height: Some(p.bed_height),
                                     source: "drawing (empty)".into() });
        }
        let mut paths = Vec::new();
        for stroke in &strokes {
            let pts = smooth(resample(stroke, p.resample_mm), p.smooth);
            let centre = || Path::open(pts.iter().map(|&(x, y, _)| (x, y)).collect());
            if p.velocity_tube {
                if p.keep_centerline {
                    paths.push(centre());
                }
                if let Some(o) = velocity_outline(&pts, p.width_min, p.width_max, p.speed_smooth_mm) {
                    paths.push(o);
                }
            } else {
                paths.push(centre());
            }
        }
        let n = paths.len();
        Ok(PathDocument {
            layers: vec![Layer::new(1, "drawing", "#0066cc", paths)],
            width: Some(p.bed_width),
            height: Some(p.bed_height),
            source: format!("drawing {n} stroke(s)"),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resample_keeps_endpoints_and_t() {
        let r = resample(&[(0.0, 0.0, 0.0), (2.0, 0.0, 1.0)], 0.5);
        assert_eq!(r.len(), 6); // 0, .5, 1, 1.5, 2 (by steps), then the endpoint again
        assert_eq!(r[1], (0.5, 0.0, 0.25));
        assert_eq!(*r.last().unwrap(), (2.0, 0.0, 1.0));
    }

    #[test]
    fn box_filter() {
        let v = smooth_along_arclength(&[1.0, 2.0, 3.0, 4.0], &[0.0, 1.0, 2.0, 3.0], 2.0);
        assert_eq!(v, vec![1.5, 2.0, 3.0, 3.5]);
    }

    #[test]
    fn tube_is_closed() {
        let p = DrawingParams::from_json(&json!({"render": "velocity_tube", "strokes": [
            [[10, 10, 0], [20, 10, 0.1], [30, 15, 0.5], [40, 15, 0.55]]]})).unwrap();
        let d = Drawing::try_generate(&p).unwrap();
        assert!(d.layers[0].paths[0].is_closed());
    }
}
