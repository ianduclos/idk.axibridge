//! `multipass` <- axibridge/effects/multipass.py
//!
//! Retrace each path back and forth `count` times as one polyline.

use crate::context::EffectContext;
use crate::geom::Path;
use crate::params::{ge_le, FromParams, Params};
use crate::registry::EffectModule;

pub struct MultipassParams {
    pub count: i64,
}

impl FromParams for MultipassParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(MultipassParams { count: r.int("count", 2, ge_le(1.0, 20.0))? })
    }
}

pub struct Multipass;

impl EffectModule for Multipass {
    type P = MultipassParams;
    const ID: &'static str = "multipass";

    fn apply(paths: &[Path], p: &MultipassParams, _ctx: &EffectContext) -> Vec<Path> {
        paths
            .iter()
            .map(|path| {
                let pts = &path.points;
                let mut run = Vec::with_capacity(pts.len() * p.count as usize);
                run.extend_from_slice(pts);
                for i in 1..p.count {
                    // odd extra passes retrace backwards; [1:] skips the current point
                    if i % 2 == 1 {
                        run.extend(pts.iter().rev().skip(1));
                    } else {
                        run.extend(pts.iter().skip(1));
                    }
                }
                Path::new(run, path.filled)
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn three_passes() {
        let p = MultipassParams { count: 3 };
        let out = Multipass::apply(&[Path::open(vec![(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)])], &p,
                                   &EffectContext::default());
        let xs: Vec<f64> = out[0].points.iter().map(|q| q.0).collect();
        assert_eq!(xs, vec![0.0, 1.0, 2.0, 1.0, 0.0, 1.0, 2.0]);
    }
}
