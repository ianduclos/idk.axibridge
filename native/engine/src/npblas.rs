//! numpy's `matmul` of two row-major point arrays, `a @ b.T` for `a` (m, k) and `b` (n, k), made
//! the way numpy 2.2.6's `DOUBLE_matmul` makes it on this Mac (`umath/matmul.c.src`).
//!
//! Accelerate picks a different kernel by shape: for k = 2 a product comes out as
//! `fma(a1, b1, a0 * b0)` for most (m, n), as plain `a0 * b0 + a1 * b1` for others, and mixed
//! within one result for small ones (measured, `parity/` notes in RESULTS-rsgen.md). So the only
//! exact port is to call Accelerate with numpy's arguments, as `gesture::accel` does for
//! `dgemv` / `ddot` (that module belongs to the Gesture Studies port, so the `dgemm` entry point
//! lives here). numpy's dispatch for `a @ b.T` with both C-contiguous (`b.T` strides (8, 8k)):
//!
//! * m == 1 and n == 1: `DOUBLE_dot` (`0.0 + cblas_ddot`);
//! * n == 1: matrix-vector, `cblas_dgemv(ColMajor, Trans, k, m, 1, a, k, b, 1, 0, y, 1)`;
//! * m == 1: vector-matrix, the same with `b` as the matrix and `a` as the vector;
//! * otherwise `cblas_dgemm(RowMajor, NoTrans, Trans, m, n, k, 1, a, k, b, k, 0, c, n)`.
//!
//! Off macOS the products fall back to plain loops: correct, not numpy's last bits.

#[cfg(target_os = "macos")]
mod ffi {
    pub type Int = i64;
    pub const ROW_MAJOR: i32 = 101;
    pub const COL_MAJOR: i32 = 102;
    pub const NO_TRANS: i32 = 111;
    pub const TRANS: i32 = 112;
    #[link(name = "Accelerate", kind = "framework")]
    extern "C" {
        #[link_name = "cblas_ddot$NEWLAPACK$ILP64"]
        pub fn cblas_ddot(n: Int, x: *const f64, incx: Int, y: *const f64, incy: Int) -> f64;
        #[link_name = "cblas_dgemv$NEWLAPACK$ILP64"]
        pub fn cblas_dgemv(order: i32, trans: i32, m: Int, n: Int, alpha: f64, a: *const f64, lda: Int,
                           x: *const f64, incx: Int, beta: f64, y: *mut f64, incy: Int);
        #[link_name = "cblas_dgemm$NEWLAPACK$ILP64"]
        pub fn cblas_dgemm(order: i32, ta: i32, tb: i32, m: Int, n: Int, k: Int, alpha: f64, a: *const f64,
                           lda: Int, b: *const f64, ldb: Int, beta: f64, c: *mut f64, ldc: Int);
    }
}

/// `a @ b.T`: `a` is m rows of k, `b` n rows of k, both row-major; the result is (m, n) row-major.
pub fn matmul_bt(a: &[f64], m: usize, b: &[f64], n: usize, k: usize) -> Vec<f64> {
    assert_eq!(a.len(), m * k);
    assert_eq!(b.len(), n * k);
    let mut c = vec![0.0; m * n];
    if m == 0 || n == 0 {
        return c;
    }
    #[cfg(target_os = "macos")]
    // SAFETY: a holds m * k doubles, b n * k, c m * n; the leading dimensions match
    unsafe {
        let (mi, ni, ki) = (m as i64, n as i64, k as i64);
        if m == 1 && n == 1 {
            c[0] = 0.0 + ffi::cblas_ddot(ki, a.as_ptr(), 1, b.as_ptr(), 1);
        } else if n == 1 {
            ffi::cblas_dgemv(ffi::COL_MAJOR, ffi::TRANS, ki, mi, 1.0, a.as_ptr(), ki, b.as_ptr(), 1, 0.0,
                             c.as_mut_ptr(), 1);
        } else if m == 1 {
            ffi::cblas_dgemv(ffi::COL_MAJOR, ffi::TRANS, ki, ni, 1.0, b.as_ptr(), ki, a.as_ptr(), 1, 0.0,
                             c.as_mut_ptr(), 1);
        } else {
            ffi::cblas_dgemm(ffi::ROW_MAJOR, ffi::NO_TRANS, ffi::TRANS, mi, ni, ki, 1.0, a.as_ptr(), ki,
                             b.as_ptr(), ki, 0.0, c.as_mut_ptr(), ni);
        }
    }
    #[cfg(not(target_os = "macos"))]
    for i in 0..m {
        for j in 0..n {
            c[i * n + j] = (0..k).fold(0.0, |s, t| s + a[i * k + t] * b[j * k + t]);
        }
    }
    c
}
