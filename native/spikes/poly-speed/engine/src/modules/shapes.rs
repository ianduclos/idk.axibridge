//! The simple shape generators:
//!
//! * `polygon`   <- axibridge/sources/polygon.py
//! * `rectangle` <- axibridge/sources/rectangle.py
//! * `grid`      <- axibridge/sources/grid.py
//! * `lissajous` <- axibridge/sources/lissajous.py
//!
//! Several `float` fields have int defaults (`default=40`); Pydantic leaves an
//! unvalidated default an int, so where a value reaches the `source` string it
//! is read as a [`PyNum`] to print as Python does (`3` vs `3.0`). Arithmetic is
//! unaffected: small ints are exact doubles.

use crate::geom::{Layer, Path, PathDocument};
use crate::params::{ge_le, FromParams, Params, PyNum};
use crate::pyfloat::{cos, radians, sin};
use crate::registry::SourceModule;
use std::f64::consts::PI;

// ---------------------------------------------------------------------------
// polygon
// ---------------------------------------------------------------------------

pub struct PolygonParams {
    pub sides: i64,
    pub radius: f64,
    pub star_ratio: f64,
    pub rotation_deg: f64,
    pub rings: i64,
    pub ring_gap: f64,
    pub filled: bool,
}

impl FromParams for PolygonParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(PolygonParams {
            sides: r.int("sides", 6, ge_le(3.0, 64.0))?,
            radius: r.float_int_default("radius", 40, ge_le(1.0, 200.0))?.v,
            star_ratio: r.float("star_ratio", 1.0, ge_le(0.1, 1.0))?,
            rotation_deg: r.float_int_default("rotation_deg", 0, ge_le(0.0, 360.0))?.v,
            rings: r.int("rings", 1, ge_le(1.0, 40.0))?,
            ring_gap: r.float_int_default("ring_gap", 3, ge_le(0.2, 30.0))?.v,
            filled: r.bool("filled", true)?,
        })
    }
}

pub struct Polygon;

impl SourceModule for Polygon {
    type P = PolygonParams;
    const ID: &'static str = "polygon";

    fn generate(p: &PolygonParams) -> PathDocument {
        let c = p.radius + 2.0;
        let (cx, cy) = (c, c);
        let n = p.sides * if p.star_ratio < 1.0 { 2 } else { 1 };
        let mut paths = Vec::new();
        for ring in 0..p.rings {
            let r_outer = p.radius - ring as f64 * p.ring_gap;
            if r_outer <= 0.1 {
                break;
            }
            let mut pts = Vec::with_capacity(n as usize + 1);
            for i in 0..=n {
                // radians(rot) + 2*pi*i/n - pi/2, left to right
                let t = radians(p.rotation_deg) + 2.0 * PI * i as f64 / n as f64 - PI / 2.0;
                let r = if p.star_ratio >= 1.0 || i % 2 == 0 { r_outer } else { r_outer * p.star_ratio };
                pts.push((cx + r * cos(t), cy + r * sin(t)));
            }
            let last = pts.len() - 1;
            pts[last] = pts[0];
            paths.push(Path::new(pts, p.filled && ring == 0));
        }
        let side = 2.0 * (p.radius + 2.0);
        PathDocument {
            layers: vec![Layer::new(1, "polygon", "#26241f", paths)],
            width: Some(side),
            height: Some(side),
            source: format!("polygon {}", p.sides),
        }
    }
}

// ---------------------------------------------------------------------------
// rectangle
// ---------------------------------------------------------------------------

pub struct RectangleParams {
    pub width: f64,
    pub height: f64,
    pub margin: f64,
    pub filled: bool,
}

impl FromParams for RectangleParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(RectangleParams {
            width: r.float("width", 100.0, ge_le(1.0, 400.0))?,
            height: r.float("height", 70.0, ge_le(1.0, 400.0))?,
            margin: r.float("margin", 0.0, ge_le(0.0, 100.0))?,
            filled: r.bool("filled", true)?,
        })
    }
}

pub struct Rectangle;

impl SourceModule for Rectangle {
    type P = RectangleParams;
    const ID: &'static str = "rectangle";

    fn generate(p: &RectangleParams) -> PathDocument {
        let (x0, y0) = (p.margin, p.margin);
        let x1 = x0 + p.width;
        let y1 = y0 + p.height;
        let pts = vec![(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)];
        PathDocument {
            layers: vec![Layer::new(1, "rectangle", "#26241f", vec![Path::new(pts, p.filled)])],
            width: Some(p.width + 2.0 * p.margin),
            height: Some(p.height + 2.0 * p.margin),
            source: format!("rectangle {}x{}", crate::pyfloat::format_g(p.width),
                            crate::pyfloat::format_g(p.height)),
        }
    }
}

// ---------------------------------------------------------------------------
// grid
// ---------------------------------------------------------------------------

pub struct GridParams {
    pub width: f64,
    pub height: f64,
    pub cells_x: i64,
    pub cells_y: i64,
    pub trim: i64,
    pub overshoot_mm: f64,
    pub margin: f64,
}

impl FromParams for GridParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(GridParams {
            width: r.float_int_default("width", 160, ge_le(5.0, 400.0))?.v,
            height: r.float_int_default("height", 120, ge_le(5.0, 400.0))?.v,
            cells_x: r.int("cells_x", 8, ge_le(1.0, 200.0))?,
            cells_y: r.int("cells_y", 6, ge_le(1.0, 200.0))?,
            trim: r.int("trim", 0, ge_le(0.0, 40.0))?,
            overshoot_mm: r.float("overshoot_mm", 0.0, ge_le(0.0, 30.0))?,
            margin: r.float_int_default("margin", 15, ge_le(0.0, 100.0))?.v,
        })
    }
}

pub struct Grid;

impl SourceModule for Grid {
    type P = GridParams;
    const ID: &'static str = "grid";

    fn generate(p: &GridParams) -> PathDocument {
        let x0 = p.margin + p.overshoot_mm;
        let y0 = x0;
        let ov = p.overshoot_mm;
        let mut paths = Vec::new();
        let mut flip = false;
        for i in p.trim..(p.cells_x + 1 - p.trim) {
            let x = x0 + p.width * i as f64 / p.cells_x as f64;
            let ys = if flip { (y0 + p.height + ov, y0 - ov) } else { (y0 - ov, y0 + p.height + ov) };
            paths.push(Path::open(vec![(x, ys.0), (x, ys.1)]));
            flip = !flip;
        }
        flip = false;
        for j in p.trim..(p.cells_y + 1 - p.trim) {
            let y = y0 + p.height * j as f64 / p.cells_y as f64;
            let xs = if flip { (x0 + p.width + ov, x0 - ov) } else { (x0 - ov, x0 + p.width + ov) };
            paths.push(Path::open(vec![(xs.0, y), (xs.1, y)]));
            flip = !flip;
        }
        PathDocument {
            layers: vec![Layer::new(1, "grid", "#444444", paths)],
            width: Some(p.width + 2.0 * (p.margin + ov)),
            height: Some(p.height + 2.0 * (p.margin + ov)),
            source: format!("grid {}x{}", p.cells_x, p.cells_y),
        }
    }
}

// ---------------------------------------------------------------------------
// lissajous
// ---------------------------------------------------------------------------

pub struct LissajousParams {
    pub freq_x: PyNum,
    pub freq_y: PyNum,
    pub phase_deg: f64,
    pub damping: f64,
    pub turns: f64,
    pub size: f64,
    pub margin: f64,
    pub points_per_turn: i64,
}

impl FromParams for LissajousParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(LissajousParams {
            freq_x: r.float_int_default("freq_x", 3, ge_le(1.0, 32.0))?,
            freq_y: r.float_int_default("freq_y", 4, ge_le(1.0, 32.0))?,
            phase_deg: r.float_int_default("phase_deg", 90, ge_le(0.0, 360.0))?.v,
            damping: r.float("damping", 0.0, ge_le(0.0, 2.0))?,
            turns: r.float_int_default("turns", 1, ge_le(0.1, 60.0))?.v,
            size: r.float_int_default("size", 120, ge_le(10.0, 400.0))?.v,
            margin: r.float_int_default("margin", 20, ge_le(0.0, 100.0))?.v,
            points_per_turn: r.int("points_per_turn", 720, ge_le(32.0, 4096.0))?,
        })
    }
}

pub struct Lissajous;

impl SourceModule for Lissajous {
    type P = LissajousParams;
    const ID: &'static str = "lissajous";

    fn generate(p: &LissajousParams) -> PathDocument {
        let n = std::cmp::max((p.points_per_turn as f64 * p.turns).trunc() as i64, 2);
        let r = p.size / 2.0;
        let c = p.margin + r;
        let (cx, cy) = (c, c);
        let phase = radians(p.phase_deg);
        let mut pts = Vec::with_capacity(n as usize + 1);
        for i in 0..=n {
            let t = (i as f64 / n as f64) * p.turns * 2.0 * PI;
            let decay = (-p.damping * t / (2.0 * PI)).exp();
            let x = cx + r * decay * sin(p.freq_x.v * t + phase);
            let y = cy + r * decay * sin(p.freq_y.v * t);
            pts.push((x, y));
        }
        let side = p.size + 2.0 * p.margin;
        PathDocument {
            layers: vec![Layer::new(1, "lissajous", "#0066cc", vec![Path::open(pts)])],
            width: Some(side),
            height: Some(side),
            source: format!("lissajous {}:{}", p.freq_x.repr(), p.freq_y.repr()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn defaults_and_source_strings() {
        let d = Lissajous::generate(&LissajousParams::from_json(&json!({})).unwrap());
        assert_eq!(d.source, "lissajous 3:4");
        let d = Lissajous::generate(&LissajousParams::from_json(&json!({"freq_x": 3})).unwrap());
        assert_eq!(d.source, "lissajous 3.0:4");
        let d = Rectangle::generate(&RectangleParams::from_json(&json!({})).unwrap());
        assert_eq!(d.source, "rectangle 100x70");
        assert!(d.layers[0].paths[0].is_closed());
        let d = Polygon::generate(&PolygonParams::from_json(&json!({"rings": 3})).unwrap());
        assert_eq!(d.layers[0].paths.len(), 3);
        assert!(d.layers[0].paths[0].filled && !d.layers[0].paths[1].filled);
        let g = Grid::generate(&GridParams::from_json(&json!({"trim": 1})).unwrap());
        assert_eq!(g.layers[0].paths.len(), 7 + 5);
    }
}
