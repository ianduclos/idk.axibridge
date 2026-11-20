//! `perspective` <- axibridge/effects/perspective.py
//!
//! Tilt the layer like a plane about its bbox centre and centrally project it
//! back. `math.radians/cos/sin` are libm calls in both languages.

use crate::context::EffectContext;
use crate::geom::Path;
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, max, min, radians, sin};
use crate::registry::EffectModule;

pub struct PerspectiveParams {
    pub tilt_x: f64,
    pub tilt_y: f64,
    pub distance: f64,
    pub pivot_dx: f64,
    pub pivot_dy: f64,
}

impl FromParams for PerspectiveParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(PerspectiveParams {
            tilt_x: r.float("tilt_x", 35.0, ge_le(-75.0, 75.0))?,
            tilt_y: r.float("tilt_y", 0.0, ge_le(-75.0, 75.0))?,
            distance: r.float("distance", 300.0, ge_le(50.0, 2000.0))?,
            pivot_dx: r.float("pivot_dx", 0.0, ge_le(-200.0, 200.0))?,
            pivot_dy: r.float("pivot_dy", 0.0, ge_le(-200.0, 200.0))?,
        })
    }
}

pub struct Perspective;

impl EffectModule for Perspective {
    type P = PerspectiveParams;
    const ID: &'static str = "perspective";

    fn apply(paths: &[Path], p: &PerspectiveParams, _ctx: &EffectContext) -> Vec<Path> {
        let mut all = paths.iter().flat_map(|q| q.points.iter());
        let Some(&first) = all.next() else {
            return paths.to_vec();
        };
        if p.tilt_x == 0.0 && p.tilt_y == 0.0 {
            return paths.to_vec();
        }
        // min(xs) / max(xs) over the whole list: first-wins on ties
        let (mut x0, mut x1, mut y0, mut y1) = (first.0, first.0, first.1, first.1);
        for &(x, y) in all {
            x0 = min(x0, x);
            x1 = max(x1, x);
            y0 = min(y0, y);
            y1 = max(y1, y);
        }
        let cx = (x0 + x1) / 2.0 + p.pivot_dx;
        let cy = (y0 + y1) / 2.0 + p.pivot_dy;
        let (ax, ay) = (radians(p.tilt_x), radians(p.tilt_y));
        let (cosx, sinx) = (cos(ax), sin(ax));
        let (cosy, siny) = (cos(ay), sin(ay));
        let d = p.distance;
        let project = |x: f64, y: f64| -> (f64, f64) {
            let (dx, dy) = (x - cx, y - cy);
            let (ry, rz) = (dy * cosx, dy * sinx);
            let rx = dx * cosy + rz * siny;
            let rz = -dx * siny + rz * cosy;
            let s = d / max(d - rz, d * 0.08);
            (cx + rx * s, cy + ry * s)
        };
        paths
            .iter()
            .map(|q| Path::new(q.points.iter().map(|&(x, y)| project(x, y)).collect(), q.filled))
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn zero_tilt_is_identity_and_pivot_fixed() {
        let p = PerspectiveParams { tilt_x: 0.0, tilt_y: 0.0, distance: 300.0, pivot_dx: 0.0, pivot_dy: 0.0 };
        let path = Path::open(vec![(0.0, 0.0), (10.0, 4.0)]);
        assert_eq!(Perspective::apply(&[path.clone()], &p, &EffectContext::default()), vec![path.clone()]);
        let p = PerspectiveParams { tilt_x: 30.0, ..p };
        let out = Perspective::apply(&[Path::open(vec![(0.0, 0.0), (5.0, 2.0), (10.0, 4.0)])], &p,
                                     &EffectContext::default());
        assert_eq!(out[0].points[1], (5.0, 2.0)); // the bbox centre does not move
    }
}
