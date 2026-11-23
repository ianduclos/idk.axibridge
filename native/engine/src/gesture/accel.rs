//! numpy's BLAS and LAPACK calls, made the way numpy makes them.
//!
//! The macOS numpy wheel (2.2.6) links Apple's Accelerate and calls its `$NEWLAPACK$ILP64`
//! entry points (`nm -u numpy/linalg/_umath_linalg*.so`, `numpy/_core/_multiarray_umath*.so`):
//! `cblas_ddot`, `cblas_dgemv`, `cblas_dgemm`, `dgesdd`, `dsyevd`, `dgesv`, `dgetrf`. Accelerate
//! is closed, so its bits cannot be reproduced from source, but they can be reproduced by calling
//! it: this module links the same framework and calls the same symbols with the arguments numpy
//! passes (its `matmul.c.src`, `arraytypes.c.src` and `umath_linalg.cpp`), so on this Mac the
//! results are numpy's bit for bit (`parity/gesture.py --linalg`).
//!
//! On any other OS the functions fall back to plain loops / a two-column Jacobi SVD: correct,
//! but not numpy's last bits (as libm on the Pi, PORTING rule 13).

#[cfg(target_os = "macos")]
mod ffi {
    pub type Int = i64;
    pub const COL_MAJOR: i32 = 102;
    pub const TRANS: i32 = 112;
    #[link(name = "Accelerate", kind = "framework")]
    extern "C" {
        #[link_name = "cblas_ddot$NEWLAPACK$ILP64"]
        pub fn cblas_ddot(n: Int, x: *const f64, incx: Int, y: *const f64, incy: Int) -> f64;
        #[link_name = "cblas_dgemv$NEWLAPACK$ILP64"]
        pub fn cblas_dgemv(order: i32, trans: i32, m: Int, n: Int, alpha: f64, a: *const f64, lda: Int,
                           x: *const f64, incx: Int, beta: f64, y: *mut f64, incy: Int);
        #[link_name = "cblas_dgemm$NEWLAPACK$ILP64"]
        pub fn cblas_dgemm(order: i32, ta: i32, tb: i32, m: Int, n: Int, k: Int, alpha: f64, a: *const f64, lda: Int,
                           b: *const f64, ldb: Int, beta: f64, c: *mut f64, ldc: Int);
        #[link_name = "cblas_dsyrk$NEWLAPACK$ILP64"]
        pub fn cblas_dsyrk(order: i32, uplo: i32, trans: i32, n: Int, k: Int, alpha: f64, a: *const f64, lda: Int,
                           beta: f64, c: *mut f64, ldc: Int);
        #[link_name = "dsyevd$NEWLAPACK$ILP64"]
        pub fn dsyevd(jobz: *const u8, uplo: *const u8, n: *const Int, a: *mut f64, lda: *const Int, w: *mut f64,
                      work: *mut f64, lwork: *const Int, iwork: *mut Int, liwork: *const Int, info: *mut Int);
        #[link_name = "dgetrf$NEWLAPACK$ILP64"]
        pub fn dgetrf(m: *const Int, n: *const Int, a: *mut f64, lda: *const Int, ipiv: *mut Int, info: *mut Int);
        #[link_name = "dgesv$NEWLAPACK$ILP64"]
        pub fn dgesv(n: *const Int, nrhs: *const Int, a: *mut f64, lda: *const Int, ipiv: *mut Int, b: *mut f64,
                     ldb: *const Int, info: *mut Int);
        #[link_name = "dgesdd$NEWLAPACK$ILP64"]
        pub fn dgesdd(jobz: *const u8, m: *const Int, n: *const Int, a: *mut f64, lda: *const Int, s: *mut f64,
                      u: *mut f64, ldu: *const Int, vt: *mut f64, ldvt: *const Int, work: *mut f64,
                      lwork: *const Int, iwork: *mut Int, info: *mut Int);
    }
}

/// `x.dot(y)` / `np.dot` of two 1-D float64 arrays (`DOUBLE_dot`: `0.0 + cblas_ddot`).
pub fn dot(x: &[f64], y: &[f64]) -> f64 {
    assert_eq!(x.len(), y.len());
    #[cfg(target_os = "macos")]
    {
        if x.is_empty() {
            return 0.0;
        }
        // SAFETY: both slices hold n contiguous doubles
        0.0 + unsafe { ffi::cblas_ddot(x.len() as i64, x.as_ptr(), 1, y.as_ptr(), 1) }
    }
    #[cfg(not(target_os = "macos"))]
    {
        x.iter().zip(y).fold(0.0, |a, (p, q)| a + p * q)
    }
}

/// `np.linalg.norm(x)` of a 1-D float64 array: `sqrt(x.dot(x))`.
pub fn norm(x: &[f64]) -> f64 {
    dot(x, x).sqrt()
}

/// `a @ x` for a C-contiguous (m, n) matrix and a contiguous (n,) vector, m >= 2: numpy's
/// `matmul` matrix-vector case, `cblas_dgemv(ColMajor, Trans, n, m, 1, a, n, x, 1, 0, y, 1)`.
/// (m == 1 is numpy's `dot` case: [`dot`].)
pub fn matvec(a: &[f64], m: usize, n: usize, x: &[f64]) -> Vec<f64> {
    assert_eq!(a.len(), m * n);
    assert_eq!(x.len(), n);
    if m == 1 {
        return vec![dot(a, x)];
    }
    #[cfg(target_os = "macos")]
    {
        let mut y = vec![0.0; m];
        if m == 0 {
            return y;
        }
        // SAFETY: a is m * n doubles (lda n), x n, y m
        unsafe {
            ffi::cblas_dgemv(ffi::COL_MAJOR, ffi::TRANS, n as i64, m as i64, 1.0, a.as_ptr(), n as i64, x.as_ptr(), 1,
                             0.0, y.as_mut_ptr(), 1);
        }
        y
    }
    #[cfg(not(target_os = "macos"))]
    {
        (0..m).map(|i| (0..n).fold(0.0, |s, j| s + a[i * n + j] * x[j])).collect()
    }
}

/// `np.linalg.svd(a, full_matrices=False)` of a C-contiguous (m, n) matrix: (u (m, k), s (k),
/// vt (k, n)), k = min(m, n), all row-major. numpy's `svd_s` gufunc: the matrix copied to Fortran
/// order, `dgesdd('S')` with the workspace from a query, iwork 8k.
pub fn svd_thin(a: &[f64], m: usize, n: usize) -> Result<(Vec<f64>, Vec<f64>, Vec<f64>), String> {
    assert_eq!(a.len(), m * n);
    let k = m.min(n);
    #[cfg(target_os = "macos")]
    {
        let mut fa = vec![0.0; m * n];
        for i in 0..m {
            for j in 0..n {
                fa[i + j * m] = a[i * n + j];
            }
        }
        let (mi, ni, lda, ldu, ldvt) = (m as i64, n as i64, (m.max(1)) as i64, m as i64, k.max(1) as i64);
        let mut s = vec![0.0; k];
        let mut u = vec![0.0; m * k];
        let mut vt = vec![0.0; k * n];
        let mut iwork = vec![0i64; 8 * k];
        let mut info: i64 = 0;
        let mut q = 0.0f64;
        let jobz = b'S';
        // SAFETY: buffers sized as LAPACK documents for jobz = 'S'; the first call only queries
        unsafe {
            ffi::dgesdd(&jobz, &mi, &ni, fa.as_mut_ptr(), &lda, s.as_mut_ptr(), u.as_mut_ptr(), &ldu, vt.as_mut_ptr(),
                        &ldvt, &mut q, &-1, iwork.as_mut_ptr(), &mut info);
        }
        if info != 0 {
            return Err(format!("SVD workspace query failed ({info})"));
        }
        let mut lwork = q as i64;
        if lwork == 0 {
            lwork = 1;
        }
        let mut work = vec![0.0; lwork as usize];
        unsafe {
            ffi::dgesdd(&jobz, &mi, &ni, fa.as_mut_ptr(), &lda, s.as_mut_ptr(), u.as_mut_ptr(), &ldu, vt.as_mut_ptr(),
                        &ldvt, work.as_mut_ptr(), &lwork, iwork.as_mut_ptr(), &mut info);
        }
        if info != 0 {
            return Err("SVD did not converge".into());
        }
        // Fortran (m, k) / (k, n) to row-major
        let ur: Vec<f64> = (0..m * k).map(|idx| u[(idx / k) + (idx % k) * m]).collect();
        let vr: Vec<f64> = (0..k * n).map(|idx| vt[(idx / n) + (idx % n) * k]).collect();
        Ok((ur, s, vr))
    }
    #[cfg(not(target_os = "macos"))]
    {
        // a two-column one-sided Jacobi: V from the 2 x 2 Gram matrix's rotation
        if n != 2 {
            return Err("svd_thin: only (m, 2) off macOS".into());
        }
        let (mut p, mut q2, mut r) = (0.0, 0.0, 0.0);
        for i in 0..m {
            let (x, y) = (a[2 * i], a[2 * i + 1]);
            p += x * x;
            q2 += y * y;
            r += x * y;
        }
        let th = 0.5 * (2.0 * r).atan2(p - q2);
        let (c, sn) = (th.cos(), th.sin());
        let s1 = (p * c * c + 2.0 * r * c * sn + q2 * sn * sn).max(0.0).sqrt();
        let s2 = (p * sn * sn - 2.0 * r * c * sn + q2 * c * c).max(0.0).sqrt();
        let (vt, s) = if s1 >= s2 { (vec![c, sn, -sn, c], vec![s1, s2]) } else { (vec![-sn, c, c, sn], vec![s2, s1]) };
        let k = 2.min(m);
        let mut u = vec![0.0; m * k];
        for i in 0..m {
            for j in 0..k {
                let d = a[2 * i] * vt[2 * j] + a[2 * i + 1] * vt[2 * j + 1];
                u[i * k + j] = if s[j] > 0.0 { d / s[j] } else { 0.0 };
            }
        }
        Ok((u, s[..k].to_vec(), vt[..2 * k].to_vec()))
    }
}

/// `np.cov(q.T)` of (N, 2) points: the column means as left folds / N, the centred copy, then
/// `dot(X, X.T)`, which numpy hands to `cblas_dsyrk(RowMajor, Upper, Trans, 2, N, 1, X, 2, 0, C, 2)`
/// (a matrix times its own transpose), the upper triangle copied down, times `1 / (N - 1)`.
pub fn cov2(q: &[(f64, f64)]) -> [f64; 4] {
    let n = q.len();
    let (mut mx, mut my) = (q[0].0, q[0].1);
    for p in &q[1..] {
        mx += p.0;
        my += p.1;
    }
    let (mx, my) = (mx / n as f64, my / n as f64);
    let x: Vec<f64> = q.iter().flat_map(|p| [p.0 - mx, p.1 - my]).collect();
    let mut c = [0.0f64; 4];
    #[cfg(target_os = "macos")]
    // SAFETY: x holds N rows of 2, c is 2 x 2
    unsafe {
        ffi::cblas_dsyrk(101, 121, ffi::TRANS, 2, n as i64, 1.0, x.as_ptr(), 2, 0.0, c.as_mut_ptr(), 2);
    }
    #[cfg(not(target_os = "macos"))]
    {
        for i in 0..2 {
            for j in i..2 {
                c[i * 2 + j] = (0..n).fold(0.0, |a, r| a + x[2 * r + i] * x[2 * r + j]);
            }
        }
    }
    c[2] = c[1];
    let f = 1.0 / (n as f64 - 1.0);
    c.map(|v| v * f)
}

/// `np.linalg.eigh(a)` of a symmetric 2 x 2 (row-major): (ascending eigenvalues, V row-major with the
/// eigenvectors as columns), through `dsyevd('V', 'L')` with the queried workspace, as numpy's
/// `umath_linalg` calls it.
pub fn eigh2(a: [f64; 4]) -> Result<([f64; 2], [f64; 4]), String> {
    syevd2(a, b'V')
}

/// `np.linalg.eigvalsh(a)` of a symmetric 2 x 2: `dsyevd('N', 'L')` (numpy's `eigvalsh_lo`), whose
/// values need not be `eigh`'s bits.
pub fn eigvalsh2(a: [f64; 4]) -> Result<[f64; 2], String> {
    Ok(syevd2(a, b'N')?.0)
}

fn syevd2(a: [f64; 4], jobz: u8) -> Result<([f64; 2], [f64; 4]), String> {
    #[cfg(target_os = "macos")]
    {
        // Fortran order: a is symmetric, so the copy is the same numbers in column order
        let mut fa = [a[0], a[2], a[1], a[3]];
        let (n, lda) = (2i64, 2i64);
        let mut w = [0.0f64; 2];
        let (mut qw, mut qi, mut info) = (0.0f64, 0i64, 0i64);
        let uplo = b'L';
        // SAFETY: the first call only queries the workspace sizes
        unsafe {
            ffi::dsyevd(&jobz, &uplo, &n, fa.as_mut_ptr(), &lda, w.as_mut_ptr(), &mut qw, &-1, &mut qi, &-1, &mut info);
        }
        if info != 0 {
            return Err(format!("eigh workspace query failed ({info})"));
        }
        let (lw, li) = (qw as i64, qi);
        let mut work = vec![0.0f64; lw.max(1) as usize];
        let mut iwork = vec![0i64; li.max(1) as usize];
        unsafe {
            ffi::dsyevd(&jobz, &uplo, &n, fa.as_mut_ptr(), &lda, w.as_mut_ptr(), work.as_mut_ptr(), &lw, iwork.as_mut_ptr(),
                        &li, &mut info);
        }
        if info != 0 {
            return Err("Eigenvalues did not converge".into());
        }
        Ok((w, [fa[0], fa[2], fa[1], fa[3]]))
    }
    #[cfg(not(target_os = "macos"))]
    {
        let (p, r, q) = (a[0], a[1], a[3]);
        let th = 0.5 * (2.0 * r).atan2(p - q);
        let (c, s) = (th.cos(), th.sin());
        let l1 = p * c * c + 2.0 * r * c * s + q * s * s;
        let l2 = p * s * s - 2.0 * r * c * s + q * c * c;
        Ok(if l1 <= l2 { ([l1, l2], [c, -s, s, c]) } else { ([l2, l1], [-s, c, c, s]) })
    }
}

/// `np.linalg.det` of a row-major 2 x 2: numpy's `det` gufunc, which is `sign * exp(logdet)` from
/// `dgetrf`'s factors (`slogdet_single_element`: the pivots' parity, then per diagonal element the
/// sign and `log(|u_ii|)` summed), NOT the product of the diagonal (12,195 of 20,000 random
/// matrices differ from `u00 * u11`; 0 from the slogdet form).
pub fn det2(a: [f64; 4]) -> f64 {
    #[cfg(target_os = "macos")]
    {
        let mut fa = [a[0], a[2], a[1], a[3]];
        let mut ipiv = [0i64; 2];
        let (n, mut info) = (2i64, 0i64);
        // SAFETY: a 2 x 2 in Fortran order, lda 2, ipiv 2
        unsafe { ffi::dgetrf(&n, &n, fa.as_mut_ptr(), &n, ipiv.as_mut_ptr(), &mut info) };
        if info != 0 {
            return 0.0 * f64::NEG_INFINITY.exp();
        }
        let mut sign = if (ipiv[0] != 1) ^ (ipiv[1] != 2) { -1.0 } else { 1.0 };
        let mut logdet = 0.0;
        for e in [fa[0], fa[3]] {
            let mut e = e;
            if e < 0.0 {
                sign = -sign;
                e = -e;
            }
            logdet += e.ln();
        }
        sign * logdet.exp()
    }
    #[cfg(not(target_os = "macos"))]
    {
        a[0] * a[3] - a[1] * a[2]
    }
}

/// `np.linalg.solve(a, b)` of a row-major 2 x 2 and a 2-vector (`solve1`: `dgesv`, nrhs 1); Err
/// when singular (numpy raises `LinAlgError`).
pub fn solve2(a: [f64; 4], b: [f64; 2]) -> Result<[f64; 2], String> {
    #[cfg(target_os = "macos")]
    {
        let mut fa = [a[0], a[2], a[1], a[3]];
        let mut fb = b;
        let mut ipiv = [0i64; 2];
        let (n, one, mut info) = (2i64, 1i64, 0i64);
        // SAFETY: a 2 x 2 in Fortran order, one right-hand side of 2
        unsafe { ffi::dgesv(&n, &one, fa.as_mut_ptr(), &n, ipiv.as_mut_ptr(), fb.as_mut_ptr(), &n, &mut info) };
        if info != 0 {
            return Err("Singular matrix".into());
        }
        Ok(fb)
    }
    #[cfg(not(target_os = "macos"))]
    {
        let d = a[0] * a[3] - a[1] * a[2];
        if d == 0.0 {
            return Err("Singular matrix".into());
        }
        Ok([(b[0] * a[3] - a[1] * b[1]) / d, (a[0] * b[1] - a[2] * b[0]) / d])
    }
}

/// `A.T @ A` of a C-contiguous (n, k) matrix: numpy's matmul sees one buffer and its transpose and
/// calls `cblas_dsyrk(RowMajor, Upper, Trans, k, n, 1, A, k, 0, C, k)`, then copies the upper
/// triangle down. Row-major k x k.
pub fn gram(a: &[f64], n: usize, k: usize) -> Vec<f64> {
    assert_eq!(a.len(), n * k);
    let mut c = vec![0.0; k * k];
    #[cfg(target_os = "macos")]
    // SAFETY: a is n rows of k, c is k x k
    unsafe {
        ffi::cblas_dsyrk(101, 121, ffi::TRANS, k as i64, n as i64, 1.0, a.as_ptr(), k as i64, 0.0, c.as_mut_ptr(), k as i64);
    }
    #[cfg(not(target_os = "macos"))]
    for i in 0..k {
        for j in i..k {
            c[i * k + j] = (0..n).fold(0.0, |s, r| s + a[r * k + i] * a[r * k + j]);
        }
    }
    for i in 0..k {
        for j in i + 1..k {
            c[j * k + i] = c[i * k + j];
        }
    }
    c
}

/// `A.T @ x` for a C-contiguous (n, k) matrix: numpy's matrix-vector case on the transposed view,
/// `cblas_dgemv(RowMajor, Trans, n, k, 1, A, k, x, 1, 0, y, 1)`.
pub fn matvec_t(a: &[f64], n: usize, k: usize, x: &[f64]) -> Vec<f64> {
    assert_eq!(a.len(), n * k);
    assert_eq!(x.len(), n);
    let mut y = vec![0.0; k];
    #[cfg(target_os = "macos")]
    // SAFETY: a is n rows of k, x n, y k
    unsafe {
        ffi::cblas_dgemv(101, ffi::TRANS, n as i64, k as i64, 1.0, a.as_ptr(), k as i64, x.as_ptr(), 1, 0.0, y.as_mut_ptr(), 1);
    }
    #[cfg(not(target_os = "macos"))]
    for j in 0..k {
        y[j] = (0..n).fold(0.0, |s, r| s + a[r * k + j] * x[r]);
    }
    y
}

/// `A.T @ B` for two C-contiguous (n, 2) matrices (different buffers): numpy's `cblas_dgemm(RowMajor,
/// Trans, NoTrans, 2, 2, n, 1, A, 2, B, 2, 0, C, 2)`. Row-major 2 x 2.
pub fn gemm_tn2(a: &[f64], b: &[f64]) -> [f64; 4] {
    assert_eq!(a.len(), b.len());
    let n = a.len() / 2;
    let mut c = [0.0; 4];
    #[cfg(target_os = "macos")]
    // SAFETY: a and b are n rows of 2, c is 2 x 2
    unsafe {
        ffi::cblas_dgemm(101, ffi::TRANS, 111, 2, 2, n as i64, 1.0, a.as_ptr(), 2, b.as_ptr(), 2, 0.0, c.as_mut_ptr(), 2);
    }
    #[cfg(not(target_os = "macos"))]
    for i in 0..2 {
        for j in 0..2 {
            c[i * 2 + j] = (0..n).fold(0.0, |s, r| s + a[r * 2 + i] * b[r * 2 + j]);
        }
    }
    c
}

/// `np.linalg.svd(a)` of a row-major 2 x 2 (`full_matrices=True`: `dgesdd('A')`): (u, s, vt), row-major.
pub fn svd2_full(a: [f64; 4]) -> Result<([f64; 4], [f64; 2], [f64; 4]), String> {
    #[cfg(target_os = "macos")]
    {
        let mut fa = [a[0], a[2], a[1], a[3]];
        let (two, mut info) = (2i64, 0i64);
        let (mut s, mut u, mut vt) = ([0.0; 2], [0.0; 4], [0.0; 4]);
        let mut iwork = [0i64; 16];
        let mut q = 0.0f64;
        let jobz = b'A';
        // SAFETY: a 2 x 2 in Fortran order; the first call only queries the workspace
        unsafe {
            ffi::dgesdd(&jobz, &two, &two, fa.as_mut_ptr(), &two, s.as_mut_ptr(), u.as_mut_ptr(), &two, vt.as_mut_ptr(),
                        &two, &mut q, &-1, iwork.as_mut_ptr(), &mut info);
        }
        if info != 0 {
            return Err(format!("SVD workspace query failed ({info})"));
        }
        let lwork = (q as i64).max(1);
        let mut work = vec![0.0; lwork as usize];
        unsafe {
            ffi::dgesdd(&jobz, &two, &two, fa.as_mut_ptr(), &two, s.as_mut_ptr(), u.as_mut_ptr(), &two, vt.as_mut_ptr(),
                        &two, work.as_mut_ptr(), &lwork, iwork.as_mut_ptr(), &mut info);
        }
        if info != 0 {
            return Err("SVD did not converge".into());
        }
        // Fortran (column-major) out -> row-major
        Ok(([u[0], u[2], u[1], u[3]], s, [vt[0], vt[2], vt[1], vt[3]]))
    }
    #[cfg(not(target_os = "macos"))]
    {
        let (u, s, vt) = svd_thin(&a, 2, 2)?;
        Ok(([u[0], u[1], u[2], u[3]], [s[0], s[1]], [vt[0], vt[1], vt[2], vt[3]]))
    }
}

/// `np.linalg.solve(a, b)` of a row-major k x k and a k-vector (`solve1`: the matrix copied to
/// Fortran order, `dgesv`, nrhs 1). Err when singular.
pub fn solve_n(a: &[f64], k: usize, b: &[f64]) -> Result<Vec<f64>, String> {
    assert_eq!(a.len(), k * k);
    assert_eq!(b.len(), k);
    #[cfg(target_os = "macos")]
    {
        let mut fa = vec![0.0; k * k];
        for i in 0..k {
            for j in 0..k {
                fa[i + j * k] = a[i * k + j];
            }
        }
        let mut fb = b.to_vec();
        let mut ipiv = vec![0i64; k];
        let (n, one, mut info) = (k as i64, 1i64, 0i64);
        // SAFETY: a k x k in Fortran order, one right-hand side of k
        unsafe { ffi::dgesv(&n, &one, fa.as_mut_ptr(), &n, ipiv.as_mut_ptr(), fb.as_mut_ptr(), &n, &mut info) };
        if info != 0 {
            return Err("Singular matrix".into());
        }
        Ok(fb)
    }
    #[cfg(not(target_os = "macos"))]
    {
        // Gaussian elimination with partial pivoting
        let mut m = a.to_vec();
        let mut x = b.to_vec();
        for c in 0..k {
            let p = (c..k).max_by(|&i, &j| m[i * k + c].abs().partial_cmp(&m[j * k + c].abs()).unwrap()).unwrap();
            if m[p * k + c] == 0.0 {
                return Err("Singular matrix".into());
            }
            for j in 0..k {
                m.swap(c * k + j, p * k + j);
            }
            x.swap(c, p);
            for r in c + 1..k {
                let f = m[r * k + c] / m[c * k + c];
                for j in c..k {
                    m[r * k + j] -= f * m[c * k + j];
                }
                x[r] -= f * x[c];
            }
        }
        for c in (0..k).rev() {
            let s = (c + 1..k).fold(x[c], |s, j| s - m[c * k + j] * x[j]);
            x[c] = s / m[c * k + c];
        }
        Ok(x)
    }
}
