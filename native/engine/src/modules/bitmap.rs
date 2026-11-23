//! `bitmap` <- axibridge/effects/bitmap.py
//!
//! `lines`: every vertex path snapped to a grid anchored at the layer
//! translation, consecutive nodes joined by axis-aligned steps only.
//! `blocks`: the lit cells of the marched paths (plus interior cells of filled
//! closed shapes) unioned into filled staircase rings. The cells reach
//! `unary_union` in CPython `set` iteration order, so [`PyTupleSet`] keeps
//! that order (tuple hash + `setobject.c` probing): GEOS's result depends on
//! the order of its inputs.

use crate::context::EffectContext;
use crate::geom::poly::{self, Geom, GeomLike, GeomOps, MULTIPOLYGON, POLYGON};
use crate::geom::{Path, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::EffectModule;

const MAX_FILL_CELLS: i64 = 150_000;

pub struct BitmapParams {
    pub blocks: bool,
    pub cell: f64,
    pub solid: bool,
}

impl FromParams for BitmapParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(BitmapParams {
            blocks: r.choice("style", "lines", &["lines", "blocks"])? == "blocks",
            cell: r.float("cell", 2.0, ge_le(0.5, 25.0))?,
            solid: r.bool("solid", true)?,
        })
    }
}

/// CPython `hash(int)` for an i64 (`long_hash`: modulo 2**61 - 1, sign kept,
/// -1 -> -2), as the unsigned `Py_uhash_t`.
fn int_hash(x: i64) -> u64 {
    const M: u64 = (1u64 << 61) - 1;
    let a = x.unsigned_abs() % M;
    let mut h = if x < 0 { -(a as i64) } else { a as i64 };
    if h == -1 {
        h = -2;
    }
    h as u64
}

/// CPython 3.8+ `tuplehash` (xxHash-based) of `(a, b)` ints.
fn tuple_hash(a: i64, b: i64) -> u64 {
    const P1: u64 = 11400714785074694791;
    const P2: u64 = 14029467366897019727;
    const P5: u64 = 2870177450012600261;
    let mut acc = P5;
    for lane in [int_hash(a), int_hash(b)] {
        acc = acc.wrapping_add(lane.wrapping_mul(P2));
        acc = acc.rotate_left(31);
        acc = acc.wrapping_mul(P1);
    }
    acc = acc.wrapping_add(2 ^ (P5 ^ 3527539));
    if acc == u64::MAX {
        return 1546275796;
    }
    acc
}

/// A CPython `set` of `(int, int)` (add + membership only, as the module
/// uses it), iterating in CPython's table order.
struct PyTupleSet {
    table: Vec<Option<(u64, (i64, i64))>>,
    fill: usize,
    used: usize,
}

const LINEAR_PROBES: usize = 9;
const PERTURB_SHIFT: u32 = 5;

impl PyTupleSet {
    fn new() -> Self {
        PyTupleSet { table: vec![None; 8], fill: 0, used: 0 }
    }

    fn next_i(i: usize, perturb: &mut u64, mask: usize) -> usize {
        *perturb >>= PERTURB_SHIFT;
        ((i as u64).wrapping_mul(5).wrapping_add(1).wrapping_add(*perturb) as usize) & mask
    }

    /// `set_add_entry`: Some(slot) of the key, or None if absent (with the
    /// first empty slot reached, for an insert).
    fn find(&self, key: (i64, i64), hash: u64) -> Result<usize, usize> {
        let mask = self.table.len() - 1;
        let mut perturb = hash;
        let mut i = hash as usize & mask;
        loop {
            let probes = if i + LINEAR_PROBES <= mask { LINEAR_PROBES } else { 0 };
            for j in 0..=probes {
                match self.table[i + j] {
                    None => return Err(i + j),
                    Some((h, k)) if h == hash && k == key => return Ok(i + j),
                    _ => {}
                }
            }
            i = Self::next_i(i, &mut perturb, mask);
        }
    }

    fn contains(&self, key: (i64, i64)) -> bool {
        self.find(key, tuple_hash(key.0, key.1)).is_ok()
    }

    fn add(&mut self, key: (i64, i64)) {
        let hash = tuple_hash(key.0, key.1);
        if let Err(slot) = self.find(key, hash) {
            self.table[slot] = Some((hash, key));
            self.fill += 1;
            self.used += 1;
            let mask = self.table.len() - 1;
            if self.fill * 5 >= mask * 3 {
                self.resize(if self.used > 50000 { self.used * 2 } else { self.used * 4 });
            }
        }
    }

    fn resize(&mut self, minused: usize) {
        let mut newsize = 8usize;
        while newsize <= minused {
            newsize <<= 1;
        }
        let old = std::mem::replace(&mut self.table, vec![None; newsize]);
        let mask = newsize - 1;
        for (hash, key) in old.into_iter().flatten() {
            // `set_insert_clean`
            let mut perturb = hash;
            let mut i = hash as usize & mask;
            'probe: loop {
                let probes = if i + LINEAR_PROBES <= mask { LINEAR_PROBES } else { 0 };
                for j in 0..=probes {
                    if self.table[i + j].is_none() {
                        self.table[i + j] = Some((hash, key));
                        break 'probe;
                    }
                }
                i = Self::next_i(i, &mut perturb, mask);
            }
        }
        self.fill = self.used;
    }

    fn is_empty(&self) -> bool {
        self.used == 0
    }

    fn iter(&self) -> impl Iterator<Item = (i64, i64)> + '_ {
        self.table.iter().filter_map(|e| e.map(|(_, k)| k))
    }
}

/// `_march(points, step)`
fn march(points: &[Pt], step: f64, mut f: impl FnMut(Pt)) {
    if points.is_empty() {
        return;
    }
    f(points[0]);
    for w in points.windows(2) {
        let ((x0, y0), (x1, y1)) = (w[0], w[1]);
        let seg = pyfloat::dist((x0, y0), (x1, y1));
        let n = 1i64.max((seg / step).ceil() as i64);
        for k in 1..=n {
            let t = k as f64 / n as f64;
            f((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t));
        }
    }
}

fn lines(paths: &[Path], p: &BitmapParams, ctx: &EffectContext) -> Vec<Path> {
    let cell = p.cell;
    let (ox, oy) = ctx.translation;
    let snap = |x: f64, y: f64| -> Pt {
        (ox + pyfloat::round((x - ox) / cell) as f64 * cell, oy + pyfloat::round((y - oy) / cell) as f64 * cell)
    };
    let mut out = Vec::with_capacity(paths.len());
    for path in paths {
        let first = path.points[0];
        let mut pts: Vec<Pt> = vec![snap(first.0, first.1)];
        let push = |pts: &mut Vec<Pt>, q: Pt| {
            if *pts.last().unwrap() != q {
                pts.push(q);
            }
        };
        for w in path.points.windows(2) {
            let ((ax, ay), (bx, by)) = (w[0], w[1]);
            let x_first = (bx - ax).abs() >= (by - ay).abs();
            let seg = pyfloat::dist((ax, ay), (bx, by));
            let n = 1i64.max((seg / (cell / 3.0)).ceil() as i64);
            for k in 1..=n {
                let t = k as f64 / n as f64;
                let (qx, qy) = snap(ax + (bx - ax) * t, ay + (by - ay) * t);
                let (px, py) = *pts.last().unwrap();
                if (qx, qy) == (px, py) {
                    continue;
                }
                if qx != px && qy != py {
                    push(&mut pts, if x_first { (qx, py) } else { (px, qy) });
                }
                push(&mut pts, (qx, qy));
            }
        }
        out.push(Path::new(pts, path.filled));
    }
    out
}

fn blocks(paths: &[Path], p: &BitmapParams, ctx: &EffectContext) -> Result<Vec<Path>, String> {
    let cell = p.cell;
    let (ox, oy) = ctx.translation;
    let cell_of = |x: f64, y: f64| -> (i64, i64) {
        (((x - ox) / cell).floor() as i64, ((y - oy) / cell).floor() as i64)
    };
    let mut lit = PyTupleSet::new();
    for path in paths {
        march(&path.points, cell / 3.0, |(x, y)| lit.add(cell_of(x, y)));
        if !(p.solid && path.filled && path.is_closed()) {
            continue;
        }
        let mut shape = Geom::polygon(&path.points)?;
        if !shape.is_valid()? {
            shape = shape.make_valid()?;
        }
        let (minx, miny, maxx, maxy) = shape.bounds();
        let (i0, j0) = cell_of(minx, miny);
        let (i1, j1) = cell_of(maxx, maxy);
        if (i1 - i0 + 1) * (j1 - j0 + 1) > MAX_FILL_CELLS {
            continue;
        }
        // `prep(shape)`: prepared in place
        shape.prepare();
        let fast = &shape;
        for i in i0..=i1 {
            for j in j0..=j1 {
                if lit.contains((i, j)) {
                    continue;
                }
                let pt = Geom::point(ox + (i as f64 + 0.5) * cell, oy + (j as f64 + 0.5) * cell);
                if fast.contains(&pt)? {
                    lit.add((i, j));
                }
            }
        }
    }
    if lit.is_empty() {
        return Ok(Vec::new());
    }
    let boxes: Vec<Geom> = lit.iter().map(|(i, j)| {
        Geom::rect(ox + i as f64 * cell, oy + j as f64 * cell, ox + (i + 1) as f64 * cell, oy + (j + 1) as f64 * cell)
    }).collect();
    let merged = poly::unary_union(&boxes)?;
    let mut geoms = if merged.type_id() == MULTIPOLYGON { merged.parts() } else { vec![merged.view()] };
    // sort(key=(bounds[1], bounds[0])): stable
    geoms.sort_by(|a, b| {
        let (ba, bb) = (a.bounds(), b.bounds());
        (ba.1, ba.0).partial_cmp(&(bb.1, bb.0)).unwrap_or(std::cmp::Ordering::Equal)
    });
    let mut out = Vec::new();
    for g in geoms {
        if g.type_id() != POLYGON {
            return Err("AttributeError: geometry has no exterior".into());
        }
        out.push(Path::new(g.exterior().coords(), true));
        for ring in g.interiors() {
            out.push(Path::new(ring.coords(), true));
        }
    }
    Ok(out)
}

pub struct Bitmap;

impl EffectModule for Bitmap {
    type P = BitmapParams;
    const ID: &'static str = "bitmap";

    fn apply(paths: &[Path], p: &BitmapParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("bitmap")
    }

    fn try_apply(paths: &[Path], p: &BitmapParams, ctx: &EffectContext) -> Result<Vec<Path>, String> {
        if p.blocks { blocks(paths, p, ctx) } else { Ok(lines(paths, p, ctx)) }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tuple_hash_is_cpythons() {
        // hash((0, 0)), hash((1, 2)), hash((-1, 5)), hash((-3, -7)) in CPython 3.13
        assert_eq!(tuple_hash(0, 0) as i64, -8458139203682520985);
        assert_eq!(tuple_hash(1, 2) as i64, -3550055125485641917);
        assert_eq!(tuple_hash(-1, 5) as i64, 7913930892179122687);
        assert_eq!(tuple_hash(-3, -7) as i64, -1940411642962402509);
        assert_eq!(tuple_hash(1 << 62, -(1 << 62)) as i64, 3070960072220142017);
    }

    /// `list(s)` after `s.add(k)` for each k, from a JSON file written by
    /// CPython (`[[seq, order], ...]`); skipped without the env var.
    #[test]
    fn set_order_is_cpythons() {
        let Ok(f) = std::env::var("AXENGINE_SETORDER_JSON") else { return };
        let v: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(f).unwrap()).unwrap();
        let pair = |x: &serde_json::Value| (x[0].as_i64().unwrap(), x[1].as_i64().unwrap());
        for case in v.as_array().unwrap() {
            let mut s = PyTupleSet::new();
            for k in case[0].as_array().unwrap() {
                s.add(pair(k));
            }
            let want: Vec<(i64, i64)> = case[1].as_array().unwrap().iter().map(pair).collect();
            assert_eq!(s.iter().collect::<Vec<_>>(), want);
        }
    }
}
