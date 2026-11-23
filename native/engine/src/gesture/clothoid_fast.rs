//! The fast mode's clothoid knot search (`gfast`, AXENGINE_GFAST=1): `Model::sse` without
//! Accelerate. The exact path builds the dense (n, m + nf) design matrix for every candidate knot
//! set and solves its normal equations through `cblas_dsyrk` and `dgesv`, as numpy does. A greedy
//! move changes one or two knots, so almost every column, and so almost every entry of the Gram
//! matrix, is the previous candidate's. Here the Gram entries between the model's cached unit
//! columns are memoised by the columns' keys, the system is solved by a Cholesky factorisation in
//! Rust, and only the residual is formed from the columns. Same normal equations, other rounding.

use crate::fasthash::FxHashMap;

use super::{Knots, Model};

type ColKey = (bool, usize, bool, bool, bool, i64, i64, i64);

/// Gram entries between the model's columns, per model. A greedy move changes a knot or two, so
/// the next candidate shares almost every column with the previous one (its entries are copied
/// from the previous Gram); the few new columns mostly recur from earlier candidates (their
/// entries come from the pair memo, by column id).
#[derive(Default)]
pub(super) struct Memo {
    /// every column seen: its id
    ids: FxHashMap<ColKey, u32>,
    /// per id: (column . yw, column . every fixed column)
    side: Vec<(f64, Vec<f64>)>,
    /// (id a << 32 | id b), a <= b: column a . column b
    pairs: FxHashMap<u64, f64>,
    /// the previous candidate: its column ids, their positions, its m x m Gram
    prev_ids: Vec<u32>,
    prev_at: FxHashMap<u32, usize>,
    prev_g: Vec<f64>,
    /// fixed . fixed, fixed . yw, the fixed columns
    fixed: Option<(Vec<f64>, Vec<f64>, Vec<Vec<f64>>)>,
}

fn dot(a: &[f64], b: &[f64]) -> f64 {
    // four accumulators: the compiler vectorises it; the order is not numpy's (fast mode)
    let mut s = [0.0f64; 4];
    let n = a.len() - a.len() % 4;
    let mut i = 0;
    while i < n {
        for k in 0..4 {
            s[k] += a[i + k] * b[i + k];
        }
        i += 4;
    }
    let mut t = (s[0] + s[1]) + (s[2] + s[3]);
    while i < a.len() {
        t += a[i] * b[i];
        i += 1;
    }
    t
}

/// Solve the symmetric positive definite `g x = b` (row-major k x k); None if not positive definite.
fn cholesky_solve(g: &[f64], k: usize, b: &[f64]) -> Option<Vec<f64>> {
    // L row by row (row-major), so every inner product is over two contiguous row prefixes
    let mut l = vec![0.0; k * k];
    for i in 0..k {
        for j in 0..=i {
            let s = g[i * k + j] - dot(&l[i * k..i * k + j], &l[j * k..j * k + j]);
            if i == j {
                if !(s > 0.0) {
                    return None;
                }
                l[i * k + i] = s.sqrt();
            } else {
                l[i * k + j] = s / l[j * k + j];
            }
        }
    }
    let mut y = vec![0.0; k];
    for i in 0..k {
        y[i] = (b[i] - dot(&l[i * k..i * k + i], &y[..i])) / l[i * k + i];
    }
    // back substitution on L^T: column access, so accumulate into x instead
    let mut x = y;
    for i in (0..k).rev() {
        x[i] /= l[i * k + i];
        let xi = x[i];
        for p in 0..i {
            x[p] -= l[i * k + p] * xi;
        }
    }
    Some(x)
}

impl Model {
    fn col_key(p: usize, k: &[i64], j: usize) -> ColKey {
        let l = k.len();
        (true, p, l == 1, j == 0, j == l - 1, k[j.saturating_sub(1)], k[j], k[(j + 1).min(l - 1)])
    }

    fn fixed_col(&self, f: usize) -> Vec<f64> {
        (0..self.n).map(|i| self.fixed_n[i * self.nf + f]).collect()
    }

    /// `solve(knots, None)[0]` in the fast mode; None when the memoised system is not positive
    /// definite (the caller then takes the exact solve).
    pub(super) fn sse_fast(&mut self, knots: &Knots) -> Option<f64> {
        let (n, nf) = (self.n, self.nf);
        let mut keys = Vec::new();
        for (p, k) in knots.iter().enumerate() {
            for j in 0..k.len() {
                keys.push(Self::col_key(p, k, j));
            }
        }
        let cols = self.cols(knots, true);
        let m = cols.len();
        let kk = m + nf;
        if self.fm.fixed.is_none() {
            let fc: Vec<Vec<f64>> = (0..nf).map(|f| self.fixed_col(f)).collect();
            let mut ff = vec![0.0; nf * nf];
            for a in 0..nf {
                for b in 0..nf {
                    ff[a * nf + b] = dot(&fc[a], &fc[b]);
                }
            }
            let fy = fc.iter().map(|c| dot(c, &self.yw)).collect();
            self.fm.fixed = Some((ff, fy, fc));
        }
        if self.fm.pairs.len() > 2_000_000 {
            self.fm.pairs.clear();
        }
        let mut ids = Vec::with_capacity(m);
        for (a, k) in keys.iter().enumerate() {
            let id = match self.fm.ids.get(k) {
                Some(&id) => id,
                None => {
                    let fc = &self.fm.fixed.as_ref().unwrap().2;
                    let sd = (dot(&cols[a].0, &self.yw), fc.iter().map(|c| dot(&cols[a].0, c)).collect());
                    let id = self.fm.side.len() as u32;
                    self.fm.side.push(sd);
                    self.fm.ids.insert(*k, id);
                    id
                }
            };
            ids.push(id);
        }
        let prev: Vec<Option<usize>> = ids.iter().map(|i| self.fm.prev_at.get(i).copied()).collect();
        let pm = self.fm.prev_ids.len();
        let mut g = vec![0.0; kk * kk];
        let mut rhs = vec![0.0; kk];
        let mut gcols = vec![0.0; m * m];
        for a in 0..m {
            let sd = &self.fm.side[ids[a] as usize];
            rhs[a] = sd.0;
            for f in 0..nf {
                g[a * kk + m + f] = sd.1[f];
                g[(m + f) * kk + a] = sd.1[f];
            }
            for b in a..m {
                let v = match (prev[a], prev[b]) {
                    (Some(i), Some(j)) => self.fm.prev_g[i * pm + j],
                    _ => {
                        let (x, y) = if ids[a] <= ids[b] { (ids[a], ids[b]) } else { (ids[b], ids[a]) };
                        let key = (x as u64) << 32 | y as u64;
                        match self.fm.pairs.get(&key) {
                            Some(&v) => v,
                            None => {
                                let v = dot(&cols[a].0, &cols[b].0);
                                self.fm.pairs.insert(key, v);
                                v
                            }
                        }
                    }
                };
                g[a * kk + b] = v;
                g[b * kk + a] = v;
                gcols[a * m + b] = v;
                gcols[b * m + a] = v;
            }
        }
        self.fm.prev_at = ids.iter().enumerate().map(|(i, &id)| (id, i)).collect();
        self.fm.prev_ids = ids;
        self.fm.prev_g = gcols;
        let (ff, fy, _) = self.fm.fixed.as_ref().unwrap();
        for a in 0..nf {
            rhs[m + a] = fy[a];
            for b in 0..nf {
                g[(m + a) * kk + m + b] = ff[a * nf + b];
            }
        }
        let mut pd = vec![0.0; kk];
        for (gi, c) in cols.iter().enumerate() {
            pd[gi] = self.prior / (c.1 * c.1);
        }
        for i in 0..kk {
            g[i * kk + i] += pd[i] + 1e-13;
        }
        let c = cholesky_solve(&g, kk, &rhs)?;
        if !c.iter().all(|v| v.is_finite()) {
            return None;
        }
        let mut r = self.yw.clone();
        for (a, col) in cols.iter().enumerate() {
            let ca = c[a];
            for (ri, v) in r.iter_mut().zip(col.0.iter()) {
                *ri -= ca * v;
            }
        }
        for f in 0..nf {
            let cf = c[m + f];
            for i in 0..n {
                r[i] -= cf * self.fixed_n[i * nf + f];
            }
        }
        Some(dot(&r, &r) + (0..kk).map(|i| pd[i] * c[i] * c[i]).sum::<f64>())
    }
}
