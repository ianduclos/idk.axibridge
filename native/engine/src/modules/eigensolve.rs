//! The k lowest eigenpairs of a sparse symmetric positive definite matrix, for `eigen_fill`.
//!
//! Python solves with `scipy.sparse.linalg.eigsh(A, k, M, sigma=0, which="LM")`: SuperLU's
//! factorisation and ARPACK's implicitly restarted Lanczos. Those vectors cannot be reproduced bit
//! for bit, so this is a solver of the same kind: shift-invert at 0 (a banded Cholesky of the
//! matrix, Accelerate's `dpbtrf`), block Lanczos on the inverse with full reorthogonalisation
//! (block size 4, so eigenvalues repeated up to four times are found: a symmetric shape's degenerate
//! modes), Rayleigh-Ritz on the block tridiagonal (Accelerate's `dsyevd`) until every wanted Ritz
//! pair's residual is below 1e-12 of the largest. Converged vectors agree with ARPACK's to about
//! the residual over the eigenvalue gap; inside an exactly degenerate group any basis is as valid
//! as ARPACK's, which `eigen_fill` canonicalises afterwards (`_settle`) as Python does.
//!
//! Deterministic: the start block comes from a fixed numpy stream, and nothing here depends on
//! threads. Small matrices (n <= 400) are solved densely.

#[cfg(target_os = "macos")]
mod ffi {
    pub type Int = i64;
    #[link(name = "Accelerate", kind = "framework")]
    extern "C" {
        #[link_name = "dpbtrf$NEWLAPACK$ILP64"]
        pub fn dpbtrf(uplo: *const u8, n: *const Int, kd: *const Int, ab: *mut f64, ldab: *const Int, info: *mut Int);
        #[link_name = "dsyevd$NEWLAPACK$ILP64"]
        pub fn dsyevd(jobz: *const u8, uplo: *const u8, n: *const Int, a: *mut f64, lda: *const Int, w: *mut f64,
                      work: *mut f64, lwork: *const Int, iwork: *mut Int, liwork: *const Int, info: *mut Int);
        #[link_name = "cblas_dgemm$NEWLAPACK$ILP64"]
        pub fn cblas_dgemm(order: i32, ta: i32, tb: i32, m: Int, n: Int, k: Int, alpha: f64, a: *const f64, lda: Int,
                           b: *const f64, ldb: Int, beta: f64, c: *mut f64, ldc: Int);
    }
}

const COL_MAJOR: i32 = 102;
const NO_TRANS: i32 = 111;
const TRANS: i32 = 112;
const BLOCK: usize = 8;

/// A symmetric matrix in LAPACK's lower band storage: `ab[(i - j) + j * (kd + 1)] = A[i][j]`
/// for `j <= i <= j + kd`.
pub struct Band {
    pub n: usize,
    pub kd: usize,
    pub ab: Vec<f64>,
}

impl Band {
    pub fn new(n: usize, kd: usize) -> Band {
        Band { n, kd, ab: vec![0.0; n * (kd + 1)] }
    }
    pub fn add(&mut self, i: usize, j: usize, v: f64) {
        let (i, j) = if i >= j { (i, j) } else { (j, i) };
        debug_assert!(i - j <= self.kd);
        self.ab[(i - j) + j * (self.kd + 1)] += v;
    }
    fn get(&self, i: usize, j: usize) -> f64 {
        let (i, j) = if i >= j { (i, j) } else { (j, i) };
        if i - j > self.kd { 0.0 } else { self.ab[(i - j) + j * (self.kd + 1)] }
    }
}

/// `dsyevd('V', 'L')` of a dense column-major n x n matrix: (ascending values, vectors col-major).
pub fn syevd(mut a: Vec<f64>, n: usize) -> Option<(Vec<f64>, Vec<f64>)> {
    let mut w = vec![0.0; n];
    #[cfg(target_os = "macos")]
    unsafe {
        let ni = n as ffi::Int;
        let (mut wq, mut iq, mut info) = (0.0f64, 0 as ffi::Int, 0 as ffi::Int);
        let m1: ffi::Int = -1;
        ffi::dsyevd(b"V".as_ptr(), b"L".as_ptr(), &ni, a.as_mut_ptr(), &ni, w.as_mut_ptr(), &mut wq, &m1, &mut iq,
                    &m1, &mut info);
        let lw = wq as ffi::Int;
        let li = iq;
        let mut work = vec![0.0; lw.max(1) as usize];
        let mut iwork = vec![0 as ffi::Int; li.max(1) as usize];
        ffi::dsyevd(b"V".as_ptr(), b"L".as_ptr(), &ni, a.as_mut_ptr(), &ni, w.as_mut_ptr(), work.as_mut_ptr(), &lw,
                    iwork.as_mut_ptr(), &li, &mut info);
        if info != 0 {
            return None;
        }
    }
    #[cfg(not(target_os = "macos"))]
    {
        jacobi(&mut a, n, &mut w);
    }
    Some((w, a))
}

#[cfg(not(target_os = "macos"))]
fn jacobi(a: &mut Vec<f64>, n: usize, w: &mut [f64]) {
    // cyclic Jacobi; only for the non-macOS fallback
    let mut v = vec![0.0; n * n];
    for i in 0..n {
        v[i + i * n] = 1.0;
    }
    for _ in 0..60 {
        let mut off = 0.0;
        for p in 0..n {
            for q in p + 1..n {
                off += a[p + q * n] * a[p + q * n];
            }
        }
        if off < 1e-30 {
            break;
        }
        for p in 0..n {
            for q in p + 1..n {
                let apq = a[p + q * n];
                if apq.abs() < 1e-300 {
                    continue;
                }
                let theta = (a[q + q * n] - a[p + p * n]) / (2.0 * apq);
                let t = theta.signum() / (theta.abs() + (theta * theta + 1.0).sqrt());
                let t = if theta == 0.0 { 1.0 } else { t };
                let c = 1.0 / (t * t + 1.0).sqrt();
                let s = t * c;
                for k in 0..n {
                    let (akp, akq) = (a[k + p * n], a[k + q * n]);
                    a[k + p * n] = c * akp - s * akq;
                    a[k + q * n] = s * akp + c * akq;
                }
                for k in 0..n {
                    let (apk, aqk) = (a[p + k * n], a[q + k * n]);
                    a[p + k * n] = c * apk - s * aqk;
                    a[q + k * n] = s * apk + c * aqk;
                }
                for k in 0..n {
                    let (vkp, vkq) = (v[k + p * n], v[k + q * n]);
                    v[k + p * n] = c * vkp - s * vkq;
                    v[k + q * n] = s * vkp + c * vkq;
                }
            }
        }
    }
    let mut order: Vec<usize> = (0..n).collect();
    order.sort_by(|&i, &j| a[i + i * n].total_cmp(&a[j + j * n]));
    let mut out = vec![0.0; n * n];
    for (c, &i) in order.iter().enumerate() {
        w[c] = a[i + i * n];
        out[c * n..(c + 1) * n].copy_from_slice(&v[i * n..(i + 1) * n]);
    }
    *a = out;
}

/// `C = A B` (col-major), or `A^T B` with `ta`.
fn gemm(ta: bool, m: usize, nn: usize, k: usize, alpha: f64, a: &[f64], lda: usize, b: &[f64], ldb: usize, beta: f64,
        c: &mut [f64], ldc: usize) {
    #[cfg(target_os = "macos")]
    unsafe {
        ffi::cblas_dgemm(COL_MAJOR, if ta { TRANS } else { NO_TRANS }, NO_TRANS, m as i64, nn as i64, k as i64, alpha,
                         a.as_ptr(), lda as i64, b.as_ptr(), ldb as i64, beta, c.as_mut_ptr(), ldc as i64);
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = (COL_MAJOR, NO_TRANS, TRANS);
        for j in 0..nn {
            for i in 0..m {
                let mut s = 0.0;
                for l in 0..k {
                    let av = if ta { a[l + i * lda] } else { a[i + l * lda] };
                    s += av * b[l + j * ldb];
                }
                c[i + j * ldc] = alpha * s + if beta == 0.0 { 0.0 } else { beta * c[i + j * ldc] };
            }
        }
    }
}

/// The banded Cholesky factor (lower), `dpbtrf('L')`.
fn cholesky(mut b: Band) -> Option<Band> {
    #[cfg(target_os = "macos")]
    unsafe {
        let (n, kd, ld) = (b.n as ffi::Int, b.kd as ffi::Int, (b.kd + 1) as ffi::Int);
        let mut info = 0;
        ffi::dpbtrf(b"L".as_ptr(), &n, &kd, b.ab.as_mut_ptr(), &ld, &mut info);
        if info != 0 {
            return None;
        }
    }
    #[cfg(not(target_os = "macos"))]
    {
        let ld = b.kd + 1;
        for j in 0..b.n {
            let d = b.ab[j * ld];
            if d <= 0.0 {
                return None;
            }
            let d = d.sqrt();
            b.ab[j * ld] = d;
            let hi = (j + b.kd).min(b.n - 1);
            for i in j + 1..=hi {
                b.ab[(i - j) + j * ld] /= d;
            }
            for c in j + 1..=hi {
                let lcj = b.ab[(c - j) + j * ld];
                for i in c..=hi {
                    b.ab[(i - c) + c * ld] -= b.ab[(i - j) + j * ld] * lcj;
                }
            }
        }
    }
    Some(b)
}

/// Solve `L L^T X = X` in place for `W` right-hand sides stored interleaved (`x[i * W + c]`).
fn solve_lanes<const W: usize>(l: &Band, x: &mut [f64]) {
    let (n, kd, ld) = (l.n, l.kd, l.kd + 1);
    for j in 0..n {
        let col = &l.ab[j * ld..j * ld + ld];
        let inv = 1.0 / col[0];
        let mut xj = [0.0; W];
        for c in 0..W {
            xj[c] = x[j * W + c] * inv;
            x[j * W + c] = xj[c];
        }
        let hi = kd.min(n - 1 - j);
        for d in 1..=hi {
            let v = col[d];
            let row = &mut x[(j + d) * W..(j + d) * W + W];
            for c in 0..W {
                row[c] -= v * xj[c];
            }
        }
    }
    for j in (0..n).rev() {
        let col = &l.ab[j * ld..j * ld + ld];
        let hi = kd.min(n - 1 - j);
        let mut s = [0.0; W];
        for d in 1..=hi {
            let v = col[d];
            let row = &x[(j + d) * W..(j + d) * W + W];
            for c in 0..W {
                s[c] += v * row[c];
            }
        }
        let inv = 1.0 / col[0];
        for c in 0..W {
            x[j * W + c] = (x[j * W + c] - s[c]) * inv;
        }
    }
}

const HALF: usize = BLOCK / 2;

/// `OP W` for a block (n x BLOCK col-major, in place): the two halves on two threads (each
/// column's arithmetic is the same whatever the thread count).
fn solve_block(l: &Band, w: &mut [f64], xa: &mut [f64], xb: &mut [f64]) {
    let n = l.n;
    for c in 0..HALF {
        for i in 0..n {
            xa[i * HALF + c] = w[i + c * n];
            xb[i * HALF + c] = w[i + (c + HALF) * n];
        }
    }
    if n * l.kd > 200_000 {
        rayon::join(|| solve_lanes::<HALF>(l, xa), || solve_lanes::<HALF>(l, xb));
    } else {
        solve_lanes::<HALF>(l, xa);
        solve_lanes::<HALF>(l, xb);
    }
    for c in 0..HALF {
        for i in 0..n {
            w[i + c * n] = xa[i * HALF + c];
            w[i + (c + HALF) * n] = xb[i * HALF + c];
        }
    }
}

/// Cholesky-QR of the block: `W = Q R` through the Gram matrix; None when it is not safely
/// positive definite (then the Gram-Schmidt path below handles lost directions).
fn chol_qr(w: &mut [f64], n: usize) -> Option<[f64; BLOCK * BLOCK]> {
    let mut g = [0.0; BLOCK * BLOCK];
    gemm(true, BLOCK, BLOCK, n, 1.0, w, n, w, n, 0.0, &mut g, BLOCK);
    let mut r = [0.0; BLOCK * BLOCK]; // upper: G = R^T R
    let gmax = (0..BLOCK).map(|i| g[i + i * BLOCK]).fold(0.0, f64::max);
    for j in 0..BLOCK {
        let mut d = g[j + j * BLOCK];
        for p in 0..j {
            d -= r[p + j * BLOCK] * r[p + j * BLOCK];
        }
        if !(d > 1e-20 * gmax) || !(d > 1e-280) {
            return None;
        }
        let rjj = d.sqrt();
        r[j + j * BLOCK] = rjj;
        for c in j + 1..BLOCK {
            let mut v = g[j + c * BLOCK];
            for p in 0..j {
                v -= r[p + j * BLOCK] * r[p + c * BLOCK];
            }
            r[j + c * BLOCK] = v / rjj;
        }
    }
    // W <- W R^{-1}, column by column
    for c in 0..BLOCK {
        for p in 0..c {
            let f = r[p + c * BLOCK];
            if f != 0.0 {
                let (lo, hi) = w.split_at_mut(c * n);
                let src = &lo[p * n..(p + 1) * n];
                for (x, s) in hi[..n].iter_mut().zip(src) {
                    *x -= f * s;
                }
            }
        }
        let inv = 1.0 / r[c + c * BLOCK];
        for x in w[c * n..(c + 1) * n].iter_mut() {
            *x *= inv;
        }
    }
    Some(r)
}

fn mat_mul_upper(a: &[f64; BLOCK * BLOCK], b: &[f64; BLOCK * BLOCK]) -> [f64; BLOCK * BLOCK] {
    let mut c = [0.0; BLOCK * BLOCK];
    for j in 0..BLOCK {
        for i in 0..=j {
            let mut s = 0.0;
            for p in i..=j {
                s += a[i + p * BLOCK] * b[p + j * BLOCK];
            }
            c[i + j * BLOCK] = s;
        }
    }
    c
}

/// Orthonormalise the `BLOCK` columns of `w` (n x BLOCK col-major) against the `m` columns of `q`
/// (twice, classical Gram-Schmidt through dgemm) and then among themselves (modified
/// Gram-Schmidt). Returns the upper-triangular factor (BLOCK x BLOCK col-major); a column that
/// vanishes is replaced by a fresh random direction (its factor column stays zero).
fn orthonormalise(q: &[f64], n: usize, m: usize, w: &mut [f64], fresh: &mut dyn FnMut() -> f64) -> [f64; BLOCK * BLOCK] {
    let mut r = [0.0; BLOCK * BLOCK];
    let mut h = vec![0.0; m.max(1) * BLOCK];
    let project = |w: &mut [f64], h: &mut [f64]| {
        if m > 0 {
            gemm(true, m, BLOCK, n, 1.0, q, n, w, n, 0.0, h, m);
            gemm(false, n, BLOCK, m, -1.0, q, n, h, m, 1.0, w, n);
        }
    };
    let colnorms = |w: &[f64]| -> Vec<f64> { (0..BLOCK).map(|c| w[c * n..(c + 1) * n].iter().map(|v| v * v).sum::<f64>().sqrt()).collect() };
    let orig = colnorms(w);
    project(w, &mut h);
    // "twice is enough": a second pass only when the first removed most of a column
    let after = colnorms(w);
    if m > 0 && orig.iter().zip(&after).any(|(o, a)| *a < 0.7 * o) {
        project(w, &mut h);
    }
    let after = colnorms(w);
    if orig.iter().zip(&after).all(|(o, a)| *a > 1e-6 * o) {
        let keep = w.to_vec();
        if let Some(r1) = chol_qr(w, n) {
            if let Some(r2) = chol_qr(w, n) {
                return mat_mul_upper(&r2, &r1);
            }
        }
        w.copy_from_slice(&keep);
    }
    for c in 0..BLOCK {
        let mut tries = 0;
        loop {
            let before = if tries == 0 { orig[c] } else { 1.0 };
            for p in 0..c {
                let d: f64 = (0..n).map(|i| w[i + p * n] * w[i + c * n]).sum();
                if tries == 0 {
                    r[p + c * BLOCK] += d;
                }
                for i in 0..n {
                    w[i + c * n] -= d * w[i + p * n];
                }
            }
            let nrm = w[c * n..(c + 1) * n].iter().map(|v| v * v).sum::<f64>().sqrt();
            if nrm > 1e-8 * before && nrm > 1e-300 {
                if tries == 0 {
                    r[c + c * BLOCK] = nrm;
                }
                for i in 0..n {
                    w[i + c * n] /= nrm;
                }
                break;
            }
            // a lost direction: replace it, orthogonal to everything so far
            tries += 1;
            if tries == 1 {
                for p in 0..c {
                    r[p + c * BLOCK] = 0.0;
                }
            }
            for i in 0..n {
                w[i + c * n] = fresh();
            }
            let mut one = vec![0.0; n];
            one.copy_from_slice(&w[c * n..(c + 1) * n]);
            if m > 0 {
                let mut hh = vec![0.0; m];
                for _ in 0..2 {
                    gemm(true, m, 1, n, 1.0, q, n, &one, n, 0.0, &mut hh, m);
                    let mut tmp = one.clone();
                    gemm(false, n, 1, m, -1.0, q, n, &hh, m, 1.0, &mut tmp, n);
                    one = tmp;
                }
            }
            w[c * n..(c + 1) * n].copy_from_slice(&one);
            if tries > 4 {
                break;
            }
        }
    }
    r
}

/// The `k` lowest eigenpairs of the SPD band matrix `a`: (values ascending, vectors n x k
/// col-major, each of unit 2-norm). `start` gives the start block's entries in order.
pub fn lowest(a: &Band, k: usize, start: &mut dyn FnMut() -> f64) -> Option<(Vec<f64>, Vec<f64>)> {
    let n = a.n;
    if k == 0 || k > n {
        return None;
    }
    if n <= 400 {
        let mut d = vec![0.0; n * n];
        for j in 0..n {
            for i in j..(j + a.kd + 1).min(n) {
                let v = a.get(i, j);
                d[i + j * n] = v;
                d[j + i * n] = v;
            }
        }
        let (w, v) = syevd(d, n)?;
        return Some((w[..k].to_vec(), v[..n * k].to_vec()));
    }
    let stats = std::env::var_os("AXENGINE_EIGEN_STATS").is_some();
    let t0 = std::time::Instant::now();
    let (mut t_solve, mut t_orth, mut t_rr, mut n_rr) = (0.0, 0.0, 0.0, 0);
    let l = cholesky(Band { n, kd: a.kd, ab: a.ab.clone() })?;
    let t_chol = t0.elapsed().as_secs_f64();
    let cap = n.min(6 * k + 240);
    let mut target = (k + 24 + 10 * ((k as f64).sqrt().ceil() as usize)).min(cap);
    let mut q: Vec<f64> = Vec::with_capacity(n * (cap + BLOCK));
    let mut alphas: Vec<[f64; BLOCK * BLOCK]> = Vec::new();
    let mut betas: Vec<[f64; BLOCK * BLOCK]> = Vec::new();
    let mut w = vec![0.0; n * BLOCK];
    for c in 0..BLOCK {
        for i in 0..n {
            w[i + c * n] = start();
        }
    }
    let _ = orthonormalise(&q, n, 0, &mut w, start);
    q.extend_from_slice(&w);
    let (mut xa, mut xb) = (vec![0.0; n * HALF], vec![0.0; n * HALF]);
    loop {
        // grow to `target` dimensions
        while q.len() / n < target + BLOCK && q.len() / n + BLOCK <= n {
            let m = q.len() / n;
            let qj = &q[(m - BLOCK) * n..m * n];
            w.copy_from_slice(qj);
            let ts = std::time::Instant::now();
            solve_block(&l, &mut w, &mut xa, &mut xb);
            t_solve += ts.elapsed().as_secs_f64();
            let mut aj = [0.0; BLOCK * BLOCK];
            gemm(true, BLOCK, BLOCK, n, 1.0, qj, n, &w, n, 0.0, &mut aj, BLOCK);
            for r in 0..BLOCK {
                for c in r + 1..BLOCK {
                    let s = 0.5 * (aj[r + c * BLOCK] + aj[c + r * BLOCK]);
                    aj[r + c * BLOCK] = s;
                    aj[c + r * BLOCK] = s;
                }
            }
            alphas.push(aj);
            // the three-term recurrence first, so the full reorthogonalisation only removes the
            // small drift (and its second pass is rarely needed)
            gemm(false, n, BLOCK, BLOCK, -1.0, qj, n, &aj, BLOCK, 1.0, &mut w, n);
            if m >= 2 * BLOCK {
                let bp = betas[betas.len() - 1];
                let mut bt = [0.0; BLOCK * BLOCK];
                for r in 0..BLOCK {
                    for c in 0..BLOCK {
                        bt[c + r * BLOCK] = bp[r + c * BLOCK];
                    }
                }
                gemm(false, n, BLOCK, BLOCK, -1.0, &q[(m - 2 * BLOCK) * n..(m - BLOCK) * n], n, &bt, BLOCK, 1.0, &mut w, n);
            }
            let ts = std::time::Instant::now();
            let bj = orthonormalise(&q, n, m, &mut w, start);
            t_orth += ts.elapsed().as_secs_f64();
            betas.push(bj);
            q.extend_from_slice(&w);
        }
        // Rayleigh-Ritz on the block tridiagonal of the first nb blocks
        let nb = alphas.len();
        let mdim = nb * BLOCK;
        let mut t = vec![0.0; mdim * mdim];
        for (j, aj) in alphas.iter().enumerate() {
            for r in 0..BLOCK {
                for c in 0..BLOCK {
                    t[(j * BLOCK + r) + (j * BLOCK + c) * mdim] = aj[r + c * BLOCK];
                }
            }
            if j + 1 < nb {
                let bj = &betas[j];
                for r in 0..BLOCK {
                    for c in 0..BLOCK {
                        // T[j+1 block, j block] = B_j, and its transpose above
                        t[((j + 1) * BLOCK + r) + (j * BLOCK + c) * mdim] = bj[r + c * BLOCK];
                        t[(j * BLOCK + c) + ((j + 1) * BLOCK + r) * mdim] = bj[r + c * BLOCK];
                    }
                }
            }
        }
        let ts = std::time::Instant::now();
        let (theta, s) = syevd(t, mdim)?;
        t_rr += ts.elapsed().as_secs_f64();
        n_rr += 1;
        // the largest theta are the smallest eigenvalues of `a`
        let blast = &betas[nb - 1];
        let top = theta[mdim - 1].abs();
        let kk = k.min(mdim);
        let mut ok = true;
        for i in 0..kk {
            let col = mdim - 1 - i;
            let mut res = 0.0;
            for r in 0..BLOCK {
                let mut v = 0.0;
                for c in 0..BLOCK {
                    v += blast[r + c * BLOCK] * s[(mdim - BLOCK + c) + col * mdim];
                }
                res += v * v;
            }
            if res.sqrt() > 1e-12 * top {
                ok = false;
                break;
            }
        }
        let full = q.len() / n + BLOCK > n || target >= cap;
        if (ok && kk == k) || full {
            if kk < 2 {
                return None;
            }
            // Ritz vectors of the k largest theta, ascending eigenvalue = descending theta
            let mut sk = vec![0.0; mdim * kk];
            for i in 0..kk {
                let col = mdim - 1 - i;
                sk[i * mdim..(i + 1) * mdim].copy_from_slice(&s[col * mdim..(col + 1) * mdim]);
            }
            let mut x = vec![0.0; n * kk];
            gemm(false, n, kk, mdim, 1.0, &q[..n * mdim], n, &sk, mdim, 0.0, &mut x, n);
            let vals: Vec<f64> = (0..kk).map(|i| 1.0 / theta[mdim - 1 - i]).collect();
            if stats {
                eprintln!("eigensolve n {n} kd {} k {k} dims {mdim} converged {ok} chol {t_chol:.3}s solves {t_solve:.3}s \
                           orth {t_orth:.3}s rr {t_rr:.3}s x{n_rr} total {:.3}s", a.kd, t0.elapsed().as_secs_f64());
            }
            return Some((vals, x));
        }
        target = (target + (target / 3).max(24)).min(cap);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// the 1-D Dirichlet Laplacian's known spectrum: 2 - 2 cos(pi j / (n + 1))
    #[test]
    fn path_laplacian() {
        for &n in &[50usize, 900] {
            let mut a = Band::new(n, 1);
            for i in 0..n {
                a.add(i, i, 2.0);
                if i + 1 < n {
                    a.add(i + 1, i, -1.0);
                }
            }
            let mut r = crate::gesture::nprandom::Rng::from_int(7);
            let (vals, vecs) = lowest(&a, 12, &mut || r.standard_normal()).unwrap();
            for (j, v) in vals.iter().enumerate() {
                let want = 2.0 - 2.0 * (std::f64::consts::PI * (j + 1) as f64 / (n + 1) as f64).cos();
                assert!((v - want).abs() < 1e-9 * want.max(1e-3), "n {n} j {j}: {v} vs {want}");
            }
            // A x = lambda x
            for j in 0..12 {
                let x = &vecs[j * n..(j + 1) * n];
                let mut res: f64 = 0.0;
                for i in 0..n {
                    let ax = 2.0 * x[i] - if i > 0 { x[i - 1] } else { 0.0 } - if i + 1 < n { x[i + 1] } else { 0.0 };
                    res = res.max((ax - vals[j] * x[i]).abs());
                }
                assert!(res < 1e-8, "n {n} residual {res}");
            }
        }
    }

    /// a square lattice: exactly repeated eigenvalues are all found
    #[test]
    fn square_degenerate() {
        let s = 30usize;
        let n = s * s;
        let mut a = Band::new(n, s);
        for y in 0..s {
            for x in 0..s {
                let i = y * s + x;
                a.add(i, i, 4.0);
                if x + 1 < s {
                    a.add(i + 1, i, -1.0);
                }
                if y + 1 < s {
                    a.add(i + s, i, -1.0);
                }
            }
        }
        let mut r = crate::gesture::nprandom::Rng::from_int(3);
        let (vals, _) = lowest(&a, 20, &mut || r.standard_normal()).unwrap();
        let mu = |j: usize| 2.0 - 2.0 * (std::f64::consts::PI * j as f64 / (s + 1) as f64).cos();
        let mut want: Vec<f64> = (1..=8).flat_map(|i| (1..=8).map(move |j| (i, j))).map(|(i, j)| mu(i) + mu(j)).collect();
        want.sort_by(f64::total_cmp);
        for (j, v) in vals.iter().enumerate() {
            assert!((v - want[j]).abs() < 1e-9, "j {j}: {v} vs {}", want[j]);
        }
    }
}
