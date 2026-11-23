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
