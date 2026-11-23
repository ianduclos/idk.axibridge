//! The IPR (`axibridge/model.py`): what modules read and write.
//!
//! Points are `(f64, f64)` millimetres in the machine frame (x right, y down).
//! A closed path repeats its first point exactly as its last ([`is_closed`]);
//! `filled` is compose-side metadata (a solid occlusion mask) that every
//! effect must carry through unchanged.

pub mod fast;
pub mod poly;
pub mod rpoly;

pub type Pt = (f64, f64);

/// `axibridge.model.Path`: one pen-down polyline (Python requires >= 1 point).
#[derive(Clone, Debug, PartialEq)]
pub struct Path {
    pub points: Vec<Pt>,
    pub filled: bool,
}

impl Path {
    pub fn new(points: Vec<Pt>, filled: bool) -> Self {
        Path { points, filled }
    }

    pub fn open(points: Vec<Pt>) -> Self {
        Path { points, filled: false }
    }

    /// `Path.is_closed`: see [`is_closed`].
    pub fn is_closed(&self) -> bool {
        is_closed(&self.points)
    }

    /// `Path.length()`: pen-down distance, `sum(math.dist(a, b) ...)` with
    /// CPython's compensated builtin `sum` (see [`crate::pyfloat::sum`]).
    pub fn length(&self) -> f64 {
        crate::pyfloat::sum(self.points.windows(2).map(|w| crate::pyfloat::dist(w[0], w[1])))
    }
}

/// `axibridge.model.is_closed`: at least 4 points and first == last, exactly.
pub fn is_closed(points: &[Pt]) -> bool {
    points.len() >= 4 && points[0] == points[points.len() - 1]
}

/// `axibridge.model.Layer`
#[derive(Clone, Debug, PartialEq)]
pub struct Layer {
    pub id: i64,
    pub name: String,
    pub color: String,
    pub paths: Vec<Path>,
}

impl Layer {
    pub fn new(id: i64, name: &str, color: &str, paths: Vec<Path>) -> Self {
        Layer { id, name: name.into(), color: color.into(), paths }
    }
}

/// `axibridge.model.PathDocument`
#[derive(Clone, Debug, PartialEq, Default)]
pub struct PathDocument {
    pub layers: Vec<Layer>,
    pub width: Option<f64>,
    pub height: Option<f64>,
    pub source: String,
}

impl PathDocument {
    pub fn iter_paths(&self) -> impl Iterator<Item = (&Layer, &Path)> {
        self.layers.iter().flat_map(|l| l.paths.iter().map(move |p| (l, p)))
    }

    /// (xmin, ymin, xmax, ymax) over all points, or None if empty.
    pub fn bounds(&self) -> Option<(f64, f64, f64, f64)> {
        let mut it = self.iter_paths().flat_map(|(_, p)| p.points.iter());
        let first = it.next()?;
        let (mut x0, mut y0, mut x1, mut y1) = (first.0, first.1, first.0, first.1);
        for &(x, y) in it {
            // Python min()/max() over the full list: first-wins on ties
            x0 = crate::pyfloat::min(x0, x);
            y0 = crate::pyfloat::min(y0, y);
            x1 = crate::pyfloat::max(x1, x);
            y1 = crate::pyfloat::max(y1, y);
        }
        Some((x0, y0, x1, y1))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn closure_definition() {
        assert!(!is_closed(&[(0.0, 0.0), (1.0, 0.0), (0.0, 0.0)]));
        assert!(is_closed(&[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]));
        assert!(!is_closed(&[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1e-300)]));
    }

    #[test]
    fn length_and_bounds() {
        let p = Path::open(vec![(0.0, 0.0), (3.0, 4.0), (3.0, 0.0)]);
        assert_eq!(p.length(), 9.0);
        let d = PathDocument { layers: vec![Layer::new(1, "a", "#000", vec![p])], ..Default::default() };
        assert_eq!(d.bounds(), Some((0.0, 0.0, 3.0, 4.0)));
    }
}
