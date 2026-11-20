//! `flowfield` <- axibridge/sources/flowfield.py
//!
//! Jobard-Lefer evenly-spaced streamlines: bidirectional RK2 through the
//! coherent-jitter fbm field, an occupancy hash for spacing. Python details
//! reproduced: the hash cell key is float `//` (CPython `_float_div_mod`, not
//! `floor(x / c)`), `(a - b) ** 2` is libm `pow(d, 2.0)` (`pyfloat::pow`,
//! which is NOT always `d * d` on macOS), and seeds are sorted by tuple then
//! stably by distance from the centre.

use crate::fasthash::FxHashMap;

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::noise::fbm;
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, floordiv, pow, sin};
use crate::registry::SourceModule;

const MAX_POINTS: usize = 400_000;

pub struct FlowFieldParams {
    pub width: f64,
    pub height: f64,
    pub separation: f64,
    pub wavelength: f64,
    pub detail: i64,
    pub swirl: f64,
    pub step: f64,
    pub max_length: f64,
    pub seed: i64,
    pub margin: f64,
}

impl FromParams for FlowFieldParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(FlowFieldParams {
            width: r.float_int_default("width", 200, ge_le(10.0, 400.0))?.v,
            height: r.float_int_default("height", 150, ge_le(10.0, 400.0))?.v,
            separation: r.float("separation", 2.5, ge_le(0.5, 20.0))?,
            wavelength: r.float("wavelength", 60.0, ge_le(5.0, 400.0))?,
            detail: r.int("detail", 2, ge_le(1.0, 4.0))?,
            swirl: r.float("swirl", 1.0, ge_le(0.25, 3.0))?,
            step: r.float("step", 0.8, ge_le(0.2, 5.0))?,
            max_length: r.float("max_length", 400.0, ge_le(10.0, 2000.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
            margin: r.float_int_default("margin", 15, ge_le(0.0, 100.0))?.v,
        })
    }
}

/// `_SpacingGrid`: occupancy hash, cell size = test radius
struct SpacingGrid {
    r2: f64,
    cell: f64,
    cells: FxHashMap<(i64, i64), Vec<Pt>>,
}

impl SpacingGrid {
    fn new(radius: f64) -> Self {
        SpacingGrid { r2: radius * radius, cell: radius, cells: FxHashMap::default() }
    }

    #[inline]
    fn key(&self, x: f64, y: f64) -> (i64, i64) {
        (floordiv(x, self.cell) as i64, floordiv(y, self.cell) as i64)
    }

    fn too_close(&self, x: f64, y: f64) -> bool {
        let (kx, ky) = self.key(x, y);
        for i in [kx - 1, kx, kx + 1] {
            for j in [ky - 1, ky, ky + 1] {
                if let Some(pts) = self.cells.get(&(i, j)) {
                    for &(px, py) in pts {
                        if pow(px - x, 2.0) + pow(py - y, 2.0) < self.r2 {
                            return true;
                        }
                    }
                }
            }
        }
        false
    }

    fn add(&mut self, x: f64, y: f64) {
        let k = self.key(x, y);
        self.cells.entry(k).or_default().push((x, y));
    }
}

pub struct FlowField;

impl SourceModule for FlowField {
    type P = FlowFieldParams;
    const ID: &'static str = "flowfield";

    fn generate(p: &FlowFieldParams) -> PathDocument {
        let seed = (p.seed * 31 + 9176) & 0x7FFF_FFFF;
        let inv_wl = 1.0 / p.wavelength;
        let angle = |x: f64, y: f64| p.swirl * std::f64::consts::PI * fbm(x * inv_wl, y * inv_wl, seed, p.detail);
        let mut grid = SpacingGrid::new(p.separation * 0.5);
        let inside = |x: f64, y: f64| 0.0 <= x && x <= p.width && 0.0 <= y && y <= p.height;
        let max_steps = (p.max_length / p.step).trunc() as i64;

        let trace = |grid: &SpacingGrid, sx: f64, sy: f64, direction: f64| -> Vec<Pt> {
            let mut pts = Vec::new();
            let (mut x, mut y) = (sx, sy);
            for _ in 0..max_steps {
                let a = angle(x, y);
                let mx = x + direction * 0.5 * p.step * cos(a);
                let my = y + direction * 0.5 * p.step * sin(a);
                let a = angle(mx, my);
                x += direction * p.step * cos(a);
                y += direction * p.step * sin(a);
                if !inside(x, y) || grid.too_close(x, y) {
                    break;
                }
                pts.push((x, y));
            }
            pts
        };

        let mut paths = Vec::new();
        let mut total = 0usize;
        let nx = std::cmp::max((p.width / p.separation).trunc() as i64, 1);
        let ny = std::cmp::max((p.height / p.separation).trunc() as i64, 1);
        let mut seeds: Vec<Pt> = Vec::with_capacity((nx * ny) as usize);
        for i in 0..nx {
            for j in 0..ny {
                seeds.push(((i as f64 + 0.5) * p.width / nx as f64, (j as f64 + 0.5) * p.height / ny as f64));
            }
        }
        // sorted(tuples), then a stable sort by squared distance from the centre
        seeds.sort_by(|a, b| a.partial_cmp(b).unwrap());
        let (hw, hh) = (p.width / 2.0, p.height / 2.0);
        let key = |s: &Pt| pow(s.0 - hw, 2.0) + pow(s.1 - hh, 2.0);
        seeds.sort_by(|a, b| key(a).partial_cmp(&key(b)).unwrap());

        for &(sx, sy) in &seeds {
            if total >= MAX_POINTS {
                break;
            }
            if grid.too_close(sx, sy) {
                continue;
            }
            let back = trace(&grid, sx, sy, -1.0);
            let fwd = trace(&grid, sx, sy, 1.0);
            let mut pts: Vec<Pt> = Vec::with_capacity(back.len() + 1 + fwd.len());
            pts.extend(back.iter().rev());
            pts.push((sx, sy));
            pts.extend_from_slice(&fwd);
            // (len - 1) * step: int * float
            if pts.len() < 4 || (pts.len() - 1) as f64 * p.step < p.separation * 2.0 {
                continue;
            }
            for &(x, y) in &pts {
                grid.add(x, y);
            }
            total += pts.len();
            paths.push(Path::open(pts.iter().map(|&(x, y)| (x + p.margin, y + p.margin)).collect()));
        }

        PathDocument {
            layers: vec![Layer::new(1, "flow field", "#1a3a5c", paths)],
            width: Some(p.width + 2.0 * p.margin),
            height: Some(p.height + 2.0 * p.margin),
            source: format!("flowfield seed={}", p.seed),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn spacing_grid() {
        let mut g = SpacingGrid::new(1.0);
        g.add(5.0, 5.0);
        assert!(g.too_close(5.5, 5.5));
        assert!(!g.too_close(6.0, 6.0));
        assert!(!g.too_close(-5.0, -5.0));
    }

    #[test]
    fn small_field_is_inside_margin() {
        let p = FlowFieldParams::from_json(&serde_json::json!({"width": 40, "height": 30})).unwrap();
        let d = FlowField::generate(&p);
        assert!(!d.layers[0].paths.is_empty());
        let (x0, y0, x1, y1) = d.bounds().unwrap();
        assert!(x0 >= 15.0 && y0 >= 15.0 && x1 <= 55.0 && y1 <= 45.0);
    }
}
