//! Pillow 12.3's 8-bit image operations, ported from its C source
//! (`src/libImaging/Convert.c`, `Geometry.c`, `Resample.c`, `BoxBlur.c`) and
//! the Python wrappers in `PIL/Image.py` that choose between them.
//!
//! Multi-band images are processed band by band: every operation used here
//! treats bands independently in C (Pillow stores RGB as RGBX and runs the
//! same arithmetic per byte), so per-plane processing gives the same bytes.

use super::{Image, Mode};

// ---------------------------------------------------------------------------
// convert
// ---------------------------------------------------------------------------

/// ITU-R 601-2 luma, `Convert.c`'s `L24(rgb) >> 16`:
/// `(r * 19595 + g * 38470 + b * 7471 + 0x8000) >> 16`.
#[inline(always)]
pub fn l24(r: u8, g: u8, b: u8) -> u8 {
    ((r as u32 * 19595 + g as u32 * 38470 + b as u32 * 7471 + 0x8000) >> 16) as u8
}

/// `img.convert("L")`: `rgb2l` (RGB and RGBA alike, alpha ignored), `la2l`
/// (the L band), or a copy.
pub fn convert_l(img: &Image) -> Image {
    let n = img.mode.bands();
    let data = match img.mode {
        Mode::L => img.data.clone(),
        Mode::LA => img.data.iter().step_by(2).copied().collect(),
        Mode::RGB | Mode::RGBA => img.data.chunks_exact(n).map(|p| l24(p[0], p[1], p[2])).collect(),
    };
    Image::new(Mode::L, img.w, img.h, data)
}

/// `img.convert("RGB")`: `l2rgb` / `la2rgb` replicate L, `rgba2rgb` drops A.
pub fn convert_rgb(img: &Image) -> Image {
    let n = img.mode.bands();
    let mut data = Vec::with_capacity(img.w * img.h * 3);
    match img.mode {
        Mode::L | Mode::LA => {
            for p in img.data.chunks_exact(n) {
                data.extend_from_slice(&[p[0], p[0], p[0]]);
            }
        }
        Mode::RGB => data.extend_from_slice(&img.data),
        Mode::RGBA => {
            for p in img.data.chunks_exact(4) {
                data.extend_from_slice(&p[..3]);
            }
        }
    }
    Image::new(Mode::RGB, img.w, img.h, data)
}

// ---------------------------------------------------------------------------
// transpose
// ---------------------------------------------------------------------------

/// `Image.Transpose` (PIL's constants; ROTATE_* are counter-clockwise).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Transpose {
    FlipLeftRight = 0,
    FlipTopBottom = 1,
    Rotate90 = 2,
    Rotate180 = 3,
    Rotate270 = 4,
    Transpose = 5,
    Transverse = 6,
}

impl Transpose {
    pub fn from_index(i: i64) -> Option<Transpose> {
        Some(match i {
            0 => Self::FlipLeftRight,
            1 => Self::FlipTopBottom,
            2 => Self::Rotate90,
            3 => Self::Rotate180,
            4 => Self::Rotate270,
            5 => Self::Transpose,
            6 => Self::Transverse,
            _ => return None,
        })
    }
}

/// `img.transpose(method)`: a pure pixel permutation (`Geometry.c`).
pub fn transpose(img: &Image, t: Transpose) -> Image {
    let (w, h, n) = (img.w, img.h, img.mode.bands());
    let swap = matches!(t, Transpose::Rotate90 | Transpose::Rotate270 | Transpose::Transpose | Transpose::Transverse);
    let (ow, oh) = if swap { (h, w) } else { (w, h) };
    let mut data = vec![0u8; img.data.len()];
    for y in 0..oh {
        for x in 0..ow {
            // source pixel of output (x, y)
            let (sx, sy) = match t {
                Transpose::FlipLeftRight => (w - 1 - x, y),
                Transpose::FlipTopBottom => (x, h - 1 - y),
                Transpose::Rotate90 => (w - 1 - y, x),
                Transpose::Rotate180 => (w - 1 - x, h - 1 - y),
                Transpose::Rotate270 => (y, h - 1 - x),
                Transpose::Transpose => (y, x),
                Transpose::Transverse => (w - 1 - y, h - 1 - x),
            };
            let (o, s) = ((y * ow + x) * n, (sy * w + sx) * n);
            data[o..o + n].copy_from_slice(&img.data[s..s + n]);
        }
    }
    Image::new(img.mode, ow, oh, data)
}

// ---------------------------------------------------------------------------
// resize (Resample.c), LANCZOS on 8-bit images
// ---------------------------------------------------------------------------

/// `PRECISION_BITS = 32 - 8 - 2`
const PRECISION_BITS: u32 = 22;

/// `sinc_filter`: `M_PI` and the libm `sin` (kept out of line, see `pyfloat`).
#[inline]
fn sinc(x: f64) -> f64 {
    if x == 0.0 {
        return 1.0;
    }
    let x = x * std::f64::consts::PI;
    crate::pyfloat::sin(x) / x
}

/// `lanczos_filter`: truncated sinc, support 3.
#[inline]
fn lanczos(x: f64) -> f64 {
    if -3.0 <= x && x < 3.0 {
        sinc(x) * sinc(x / 3.0)
    } else {
        0.0
    }
}

/// `precompute_coeffs` for LANCZOS: `(ksize, bounds (xmin, xmax), kk)`.
///
/// `in0` / `in1` are the C `float` box edges. `center = in0 + (xx + 0.5) *
/// scale` may be compiled as one fused multiply-add in Pillow's wheel; with
/// `in0 == 0` (every resize here: the box is the whole image) a fused and an
/// unfused evaluation are the same rounded product, so the question is moot.
pub fn precompute_coeffs(in_size: usize, in0: f32, in1: f32, out_size: usize) -> (usize, Vec<(usize, usize)>, Vec<f64>) {
    let scale = (in1 - in0) as f64 / out_size as f64;
    let filterscale = if scale < 1.0 { 1.0 } else { scale };
    let support = 3.0 * filterscale;
    let ksize = (support.ceil() as i64 * 2 + 1) as usize;
    let mut kk = vec![0.0f64; out_size * ksize];
    let mut bounds = Vec::with_capacity(out_size);
    let inv_filterscale = 1.0 / filterscale;
    for xx in 0..out_size {
        let center = in0 as f64 + (xx as f64 + 0.5) * scale;
        let mut ww = 0.0;
        // C `(int)` truncates toward zero
        let mut xmin = (center - support + 0.5) as i64;
        if xmin < 0 {
            xmin = 0;
        }
        let mut xmax = (center + support + 0.5) as i64;
        if xmax > in_size as i64 {
            xmax = in_size as i64;
        }
        xmax -= xmin;
        let k = &mut kk[xx * ksize..(xx + 1) * ksize];
        for x in 0..xmax.max(0) as usize {
            // (x + xmin - center + 0.5): int sum first, then the doubles
            let w = lanczos((((x as i64 + xmin) as f64) - center + 0.5) * inv_filterscale);
            k[x] = w;
            ww += w;
        }
        if ww != 0.0 {
            for v in k.iter_mut().take(xmax.max(0) as usize) {
                *v /= ww;
            }
        }
        bounds.push((xmin as usize, xmax.max(0) as usize));
    }
    (ksize, bounds, kk)
}

/// `normalize_coeffs_8bpc`: doubles to fixed point, rounded half away from zero.
fn normalize_8bpc(kk: &[f64]) -> Vec<i32> {
    let one = (1u32 << PRECISION_BITS) as f64;
    kk.iter()
        .map(|&k| if k < 0.0 { (-0.5 + k * one) as i32 } else { (0.5 + k * one) as i32 })
        .collect()
}

/// `clip8`: `clip8_lookups[ss >> PRECISION_BITS]`, i.e. clamp to 0..255.
#[inline(always)]
fn clip8(ss: i32) -> u8 {
    (ss >> PRECISION_BITS).clamp(0, 255) as u8
}

/// One plane through `ImagingResampleInner` (horizontal pass first over only
/// the rows the vertical pass will read, then the vertical pass).
fn resample_plane(src: &[u8], w: usize, h: usize, xsize: usize, ysize: usize, bx: [f32; 4]) -> Vec<u8> {
    let need_h = xsize != w || bx[0] != 0.0 || bx[2] != xsize as f32;
    let need_v = ysize != h || bx[1] != 0.0 || bx[3] != ysize as f32;
    let (ks_v, mut b_v, kk_v) = precompute_coeffs(h, bx[1], bx[3], ysize);
    let ybox_first = b_v[0].0;
    let ybox_last = b_v[ysize - 1].0 + b_v[ysize - 1].1;
    let half = 1i32 << (PRECISION_BITS - 1);

    let (mut cur, mut cw) = (std::borrow::Cow::Borrowed(src), w);
    if need_h {
        let (ks_h, b_h, kk_h) = precompute_coeffs(w, bx[0], bx[2], xsize);
        let k = normalize_8bpc(&kk_h);
        for b in b_v.iter_mut() {
            b.0 -= ybox_first;
        }
        let rows = ybox_last - ybox_first;
        let mut tmp = vec![0u8; xsize * rows];
        for yy in 0..rows {
            let line = &src[(yy + ybox_first) * w..(yy + ybox_first + 1) * w];
            let out = &mut tmp[yy * xsize..(yy + 1) * xsize];
            for (xx, o) in out.iter_mut().enumerate() {
                let (xmin, xmax) = b_h[xx];
                let kx = &k[xx * ks_h..xx * ks_h + xmax];
                let mut ss = half;
                for (x, &kv) in kx.iter().enumerate() {
                    ss = ss.wrapping_add((line[x + xmin] as i32).wrapping_mul(kv));
                }
                *o = clip8(ss);
            }
        }
        cur = std::borrow::Cow::Owned(tmp);
        cw = xsize;
    }
    if need_v {
        let k = normalize_8bpc(&kk_v);
        let mut out = vec![0u8; cw * ysize];
        for yy in 0..ysize {
            let (ymin, ymax) = b_v[yy];
            let ky = &k[yy * ks_v..yy * ks_v + ymax];
            let o = &mut out[yy * cw..(yy + 1) * cw];
            for (xx, ov) in o.iter_mut().enumerate() {
                let mut ss = half;
                for (y, &kv) in ky.iter().enumerate() {
                    ss = ss.wrapping_add((cur[(y + ymin) * cw + xx] as i32).wrapping_mul(kv));
                }
                *ov = clip8(ss);
            }
        }
        return out;
    }
    cur.into_owned()
}

/// `self.im.resize(size, LANCZOS, box)` (the C `_resize`), 8-bit modes.
fn core_resize(img: &Image, xsize: usize, ysize: usize, bx: [f32; 4]) -> Image {
    // `_resize`: integer box of exactly the requested size -> a crop
    if bx[0] - (bx[0] as i32) as f32 == 0.0 && bx[2] - bx[0] == xsize as f32
        && bx[1] - (bx[1] as i32) as f32 == 0.0 && bx[3] - bx[1] == ysize as f32
    {
        let (x0, y0) = (bx[0] as usize, bx[1] as usize);
        let n = img.mode.bands();
        let mut data = Vec::with_capacity(xsize * ysize * n);
        for y in y0..y0 + ysize {
            data.extend_from_slice(&img.data[(y * img.w + x0) * n..(y * img.w + x0 + xsize) * n]);
        }
        return Image::new(img.mode, xsize, ysize, data);
    }
    let planes: Vec<Vec<u8>> = img.planes().iter().map(|p| resample_plane(p, img.w, img.h, xsize, ysize, bx)).collect();
    Image::from_planes(img.mode, xsize, ysize, &planes)
}

/// `img.resize(size, Image.LANCZOS)` (`Image.resize`, no box, no
/// `reducing_gap`). `L` and `RGB` only: `LA` / `RGBA` go through premultiplied
/// `La` / `RGBa` in Pillow, which the sampler never resizes.
pub fn resize_lanczos(img: &Image, size: (usize, usize)) -> Result<Image, String> {
    let (xs, ys) = size;
    if xs < 1 || ys < 1 {
        return Err("height and width must be > 0".into());
    }
    if (img.w, img.h) == size {
        return Ok(img.clone());
    }
    if !matches!(img.mode, Mode::L | Mode::RGB) {
        return Err(format!("resize of mode {} is not ported", img.mode.name()));
    }
    let full = [0.0, 0.0, img.w as f32, img.h as f32];
    // very tall images: two steps (Image.resize)
    if img.h > img.w * 100 && ys < img.h {
        let im = core_resize(img, img.w, ys, [0.0, full[1], img.w as f32, full[3]]);
        return Ok(core_resize(&im, xs, ys, [full[0], 0.0, full[2], ys as f32]));
    }
    Ok(core_resize(img, xs, ys, full))
}

// ---------------------------------------------------------------------------
// box blur / Gaussian blur (BoxBlur.c)
// ---------------------------------------------------------------------------

/// `ImagingLineBoxBlur8`, verbatim, in unsigned 32-bit wrapping arithmetic
/// (the accumulator goes "negative" between steps exactly as the C one does).
fn line_box_blur8(out: &mut [u8], inp: &[u8], radius: i32, edge_a: i32, edge_b: i32, ww: u32, fw: u32) {
    let lastx = inp.len() as i32 - 1;
    let px = |i: i32| inp[i as usize] as u32;
    let mut acc: u32 = px(0).wrapping_mul((radius + 1) as u32);
    for x in 0..edge_a - 1 {
        acc = acc.wrapping_add(px(x));
    }
    acc = acc.wrapping_add(px(lastx).wrapping_mul((radius - edge_a + 1) as u32));
    let mut step = |x: i32, sub: i32, add: i32, left: i32, right: i32, acc: &mut u32| {
        *acc = acc.wrapping_add(px(add).wrapping_sub(px(sub)));
        let bulk = acc.wrapping_mul(ww).wrapping_add((px(left) + px(right)).wrapping_mul(fw));
        out[x as usize] = (bulk.wrapping_add(1 << 23) >> 24) as u8;
    };
    if edge_a <= edge_b {
        for x in 0..edge_a {
            step(x, 0, x + radius, 0, x + radius + 1, &mut acc);
        }
        for x in edge_a..edge_b {
            step(x, x - radius - 1, x + radius, x - radius - 1, x + radius + 1, &mut acc);
        }
        for x in edge_b..=lastx {
            step(x, x - radius - 1, lastx, x - radius - 1, lastx, &mut acc);
        }
    } else {
        for x in 0..edge_b {
            step(x, 0, x + radius, 0, x + radius + 1, &mut acc);
        }
        for x in edge_b..edge_a {
            step(x, 0, lastx, 0, lastx, &mut acc);
        }
        for x in edge_a..=lastx {
            step(x, x - radius - 1, lastx, x - radius - 1, lastx, &mut acc);
        }
    }
}

/// `ImagingHorizontalBoxBlur` over the lines of one plane (rows of length
/// `len`). `ww` is computed in C `float`: `(UINT32)(1 << 24) / (r * 2 + 1)`.
fn box_blur_lines(lines: &mut [u8], len: usize, radius_f: f32) {
    let radius = radius_f as i32;
    let ww = (16777216.0f32 / (radius_f * 2.0 + 1.0)) as u32;
    let fw = (16777216u32.wrapping_sub(((radius * 2 + 1) as u32).wrapping_mul(ww))) / 2;
    let edge_a = (radius + 1).min(len as i32);
    let edge_b = (len as i32 - radius - 1).max(0);
    let mut out = vec![0u8; len];
    for line in lines.chunks_exact_mut(len) {
        line_box_blur8(&mut out, line, radius, edge_a, edge_b, ww, fw);
        line.copy_from_slice(&out);
    }
}

fn transpose_plane(p: &[u8], w: usize, h: usize) -> Vec<u8> {
    let mut t = vec![0u8; p.len()];
    for y in 0..h {
        for x in 0..w {
            t[x * h + y] = p[y * w + x];
        }
    }
    t
}

/// `ImagingBoxBlur(out, in, xradius, yradius, n)` on one plane.
fn box_blur_plane(p: &[u8], w: usize, h: usize, xr: f32, yr: f32, n: u32) -> Vec<u8> {
    let mut cur = p.to_vec();
    if xr != 0.0 {
        for _ in 0..n {
            box_blur_lines(&mut cur, w, xr);
        }
    }
    if yr != 0.0 {
        let mut t = transpose_plane(&cur, w, h);
        for _ in 0..n {
            box_blur_lines(&mut t, h, yr);
        }
        cur = transpose_plane(&t, h, w);
    }
    cur
}

fn box_blur_image(img: &Image, xr: f32, yr: f32, n: u32) -> Image {
    if img.w == 0 || img.h == 0 {
        return img.clone();
    }
    let planes: Vec<Vec<u8>> = img.planes().iter().map(|p| box_blur_plane(p, img.w, img.h, xr, yr, n)).collect();
    Image::from_planes(img.mode, img.w, img.h, &planes)
}

/// `_gaussian_blur_radius(radius, passes)`, in C `float` where the C is.
///
/// A C compiler may contract `l * (l + 1) - 3 * sigma2` and
/// `sigma2 - (l + 1) * (l + 1)` into fused multiply-adds. Fusing the exact
/// integer products changes nothing, but fusing `3 * sigma2` does: 39 of the
/// 40,000 two-decimal radii up to 400 then land on a different box
/// (`ww` off by one). `parity/image.py` ("blur contraction") feeds Pillow
/// one-pass pixel windows that separate the two forms: the shipped wheel
/// computes the UNFUSED form, which is what this is (Rust never contracts).
pub fn gaussian_blur_radius(radius: f32, passes: i32) -> f32 {
    let sigma2: f32 = radius * radius / passes as f32;
    let big_l: f32 = (12.0 * sigma2 as f64 + 1.0).sqrt() as f32;
    let l: f32 = ((big_l as f64 - 1.0) / 2.0).floor() as f32;
    let mut a: f32 = (2.0 * l + 1.0) * (l * (l + 1.0) - 3.0 * sigma2);
    a /= 6.0 * (sigma2 - (l + 1.0) * (l + 1.0));
    l + a
}

/// `img.filter(ImageFilter.GaussianBlur(radius))`: three extended-box passes
/// per axis. `radius` crosses into C as a `float` (`PyArg_ParseTuple "(ff)"`).
pub fn gaussian_blur(img: &Image, radius: f64) -> Image {
    let r = radius as f32;
    let br = gaussian_blur_radius(r, 3);
    box_blur_image(img, br, br, 3)
}

/// `im.im.gaussian_blur((xr, yr), passes)`, the C entry point with its pass count
/// (the parity tests drive single passes to observe the radius maths).
pub fn gaussian_blur_xy(img: &Image, xr: f64, yr: f64, passes: i32) -> Image {
    let (bx, by) = (gaussian_blur_radius(xr as f32, passes), gaussian_blur_radius(yr as f32, passes));
    box_blur_image(img, bx, by, passes as u32)
}

/// `img.filter(ImageFilter.BoxBlur(radius))` (one pass; for the parity tests).
pub fn box_blur(img: &Image, radius: f64, passes: u32) -> Image {
    let r = radius as f32;
    box_blur_image(img, r, r, passes)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn transposes_compose() {
        let img = Image::new(Mode::L, 3, 2, vec![1, 2, 3, 4, 5, 6]);
        let r90 = transpose(&img, Transpose::Rotate90);
        assert_eq!((r90.w, r90.h), (2, 3));
        assert_eq!(r90.data, vec![3, 6, 2, 5, 1, 4]); // CCW: top-right comes to top-left
        let back = transpose(&r90, Transpose::Rotate270);
        assert_eq!(back, img);
        assert_eq!(transpose(&transpose(&img, Transpose::Rotate180), Transpose::Rotate180), img);
        assert_eq!(transpose(&img, Transpose::Transpose).data, vec![1, 4, 2, 5, 3, 6]);
    }

    /// What the blur actually uses from the radius: (int radius, ww, fw).
    fn box_params(r: f32) -> (i32, u32, u32) {
        let radius = r as i32;
        let ww = (16777216.0f32 / (r * 2.0 + 1.0)) as u32;
        (radius, ww, (16777216u32.wrapping_sub(((radius * 2 + 1) as u32).wrapping_mul(ww))) / 2)
    }

    /// The other contraction a C compiler may pick for `l * (l + 1) - 3 * sigma2`.
    fn gaussian_blur_radius_fused(radius: f32, passes: i32) -> f32 {
        let sigma2: f32 = radius * radius / passes as f32;
        let big_l: f32 = (12.0 * sigma2 as f64 + 1.0).sqrt() as f32;
        let l: f32 = ((big_l as f64 - 1.0) / 2.0).floor() as f32;
        let mut a: f32 = (2.0 * l + 1.0) * (-3.0f32).mul_add(sigma2, l * (l + 1.0));
        a /= 6.0 * (-(l + 1.0)).mul_add(l + 1.0, sigma2);
        l + a
    }

    /// The contraction question is real: 39 of the 40,000 radii the sampler
    /// can ask for (0.01..400.00) give a different box under the fused form.
    /// `parity/image.py` ("blur contraction") feeds Pillow pixel windows that
    /// separate the two forms; Pillow agrees with the unfused one every time.
    #[test]
    fn the_fused_form_differs_for_some_radii() {
        let differ = (1..=40000)
            .filter(|&k| {
                let r = (k as f64 / 100.0) as f32;
                box_params(gaussian_blur_radius(r, 3)) != box_params(gaussian_blur_radius_fused(r, 3))
            })
            .count();
        assert_eq!(differ, 39);
    }

    #[test]
    fn identity_box_blur_radius() {
        // a radius of 0 is a copy
        let img = Image::new(Mode::L, 4, 1, vec![0, 255, 0, 9]);
        assert_eq!(box_blur(&img, 0.0, 1), img);
        assert_eq!(gaussian_blur_radius(0.0, 3), 0.0);
    }
}
