//! The image foundation: what `axibridge/assets.py` and `channels.py` do with
//! PIL, ported exactly.
//!
//! * [`decode`]   PNG (the `png` crate) and JPEG ([`jpeg`]) into PIL's modes, plus
//!                `ImageOps.exif_transpose`
//! * [`jpeg`]     a baseline JPEG decoder reproducing libjpeg-turbo's pixels
//!                (ISLOW IDCT, fancy upsampling, fixed-point YCbCr->RGB)
//! * [`pil`]      Pillow 12.3's `convert`, `transpose`, `resize(LANCZOS)`,
//!                `GaussianBlur` / `BoxBlur` on 8-bit images, from its C source
//! * [`assets`]   `AssetStore`: names, frame sequences, `grayscale` / `alpha` /
//!                `channel`, with the same caches
//! * [`tone`]     `image_processing.apply_image_processing_value`, the CMYK/HSL
//!                plate maths of `channels.py`
//!
//! Everything here is integer arithmetic copied from C, except the few float
//! steps Pillow takes in single precision (the blur radius) or double (the
//! resampling coefficients); each is commented where it happens.

pub mod assets;
pub mod decode;
pub mod jpeg;
pub mod pil;
pub mod tone;

/// PIL image modes the sampler meets. `P` (palette) images are expanded to
/// `RGB` at decode: PIL's `p2l` / `p2rgb` read the same palette entries
/// through the same formulas, so the result is identical (see `decode`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    L,
    LA,
    RGB,
    RGBA,
}

impl Mode {
    pub fn bands(self) -> usize {
        match self {
            Mode::L => 1,
            Mode::LA => 2,
            Mode::RGB => 3,
            Mode::RGBA => 4,
        }
    }

    pub fn name(self) -> &'static str {
        match self {
            Mode::L => "L",
            Mode::LA => "LA",
            Mode::RGB => "RGB",
            Mode::RGBA => "RGBA",
        }
    }

    pub fn from_name(s: &str) -> Option<Mode> {
        Some(match s {
            "L" => Mode::L,
            "LA" => Mode::LA,
            "RGB" => Mode::RGB,
            "RGBA" => Mode::RGBA,
            _ => return None,
        })
    }

    /// `"A" in img.getbands()`
    pub fn has_alpha(self) -> bool {
        matches!(self, Mode::LA | Mode::RGBA)
    }
}

/// An 8-bit image, bands interleaved, rows top to bottom (PIL's `tobytes()`).
#[derive(Clone, Debug, PartialEq)]
pub struct Image {
    pub mode: Mode,
    pub w: usize,
    pub h: usize,
    pub data: Vec<u8>,
}

impl Image {
    pub fn new(mode: Mode, w: usize, h: usize, data: Vec<u8>) -> Self {
        assert_eq!(data.len(), w * h * mode.bands(), "image data size");
        Image { mode, w, h, data }
    }

    /// One band as an `L` image (`img.split()[i]` / `getchannel`).
    pub fn band(&self, i: usize) -> Image {
        let n = self.mode.bands();
        Image::new(Mode::L, self.w, self.h, self.data.iter().skip(i).step_by(n).copied().collect())
    }

    /// Every band as a plane (row-major `w * h` bytes).
    pub fn planes(&self) -> Vec<Vec<u8>> {
        (0..self.mode.bands()).map(|i| self.band(i).data).collect()
    }

    /// Re-interleave planes of equal size.
    pub fn from_planes(mode: Mode, w: usize, h: usize, planes: &[Vec<u8>]) -> Image {
        let n = mode.bands();
        assert_eq!(planes.len(), n);
        if n == 1 {
            return Image::new(mode, w, h, planes[0].clone());
        }
        let mut data = vec![0u8; w * h * n];
        for (b, p) in planes.iter().enumerate() {
            for (i, &v) in p.iter().enumerate() {
                data[i * n + b] = v;
            }
        }
        Image::new(mode, w, h, data)
    }
}
