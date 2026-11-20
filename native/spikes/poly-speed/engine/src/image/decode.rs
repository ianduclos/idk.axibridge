//! `assets._open`: `ImageOps.exif_transpose(Image.open(io.BytesIO(data)))`.
//!
//! PNG goes through the `png` crate with NO transformations (raw samples), and
//! the samples are unpacked here the way Pillow's `PngImagePlugin._MODES` and
//! its unpackers do it:
//!
//! | PNG                | Pillow                    | here                        |
//! |--------------------|---------------------------|-----------------------------|
//! | gray 1             | `1` (0 / 255)             | `L` 0 / 255 (same `L`/`RGB`) |
//! | gray 2 / 4 / 8     | `L` (x 85 / x 17 / x 1)   | `L`, same scaling           |
//! | gray 16            | `I;16`                    | refused (its `convert("L")` clips, not ported) |
//! | RGB 8 / 16         | `RGB` (16: high byte)     | `RGB`                       |
//! | palette 1..8       | `P`                       | `RGB` through the palette (*) |
//! | gray+alpha 8 / 16  | `LA` / `RGBA` (r=g=b=L)   | `LA` (identical `L`, `RGB`, `A`) |
//! | RGBA 8 / 16        | `RGBA`                    | `RGBA`                      |
//!
//! (*) `p2l` is `L24(palette[i]) >> 16` and `p2rgb` is `palette[i]`: exactly
//! `rgb2l` / a copy applied to the expanded pixels. A `tRNS` chunk makes no
//! alpha band in Pillow (it stays `info["transparency"]`), so none here.
//!
//! JPEG (and MPO, whose first frame is a JPEG) goes through [`super::jpeg`].
//! Anything else (GIF, WebP, TIFF, BMP, fonts) is an error: Pillow decodes
//! several of those, so such an asset fails parity until ported.

use super::pil::{transpose, Transpose};
use super::{Image, Mode};

struct Raw {
    img: Image,
    exif: Option<Vec<u8>>,
    /// XMP packet (`info["XML:com.adobe.xmp"]` / `info["xmp"]`)
    xmp: Option<Vec<u8>>,
    /// PNG "Raw profile type exif" text (ImageMagick hex dump)
    raw_profile_exif: Option<String>,
}

/// Decode + EXIF orientation, as `assets._open`.
pub fn open(data: &[u8]) -> Result<Image, String> {
    let raw = if data.starts_with(b"\x89PNG\r\n\x1a\n") {
        decode_png(data)?
    } else if data.starts_with(&[0xFF, 0xD8, 0xFF]) {
        let j = super::jpeg::decode(data)?;
        let mode = if j.bands == 1 { Mode::L } else { Mode::RGB };
        Raw { img: Image::new(mode, j.w, j.h, j.pixels), exif: j.exif, xmp: j.xmp, raw_profile_exif: None }
    } else {
        return Err("cannot identify image file (only PNG and JPEG are ported)".into());
    };
    Ok(exif_transpose(raw))
}

/// `ImageOps.exif_transpose`: orientation 2..8 transposes, anything else is a copy.
fn exif_transpose(raw: Raw) -> Image {
    let exif = raw.exif.or_else(|| {
        // Image.getexif: "".join(text.split("\n")[3:]) as hex
        raw.raw_profile_exif.as_ref().and_then(|t| {
            let hex: String = t.split('\n').skip(3).collect();
            decode_hex(&hex)
        })
    });
    let mut orientation = exif.as_deref().and_then(exif_orientation);
    if orientation.is_none() {
        // XMP fallback: re.search(r'tiff:Orientation(="|>)([0-9])', xmp)
        orientation = raw.xmp.as_deref().and_then(xmp_orientation);
    }
    let method = match orientation.unwrap_or(1) {
        2 => Transpose::FlipLeftRight,
        3 => Transpose::Rotate180,
        4 => Transpose::FlipTopBottom,
        5 => Transpose::Transpose,
        6 => Transpose::Rotate270,
        7 => Transpose::Transverse,
        8 => Transpose::Rotate90,
        _ => return raw.img,
    };
    transpose(&raw.img, method)
}

fn decode_hex(s: &str) -> Option<Vec<u8>> {
    let s: Vec<u8> = s.bytes().filter(|b| !b.is_ascii_whitespace()).collect();
    if s.len() % 2 != 0 {
        return None;
    }
    s.chunks(2)
        .map(|c| u8::from_str_radix(std::str::from_utf8(c).ok()?, 16).ok())
        .collect()
}

/// IFD0 tag 0x0112 of a TIFF-structured EXIF block, when Pillow would read it
/// as an int: SHORT / LONG / SSHORT / SLONG with count 1 (a BYTE comes back as
/// `bytes`, a count > 1 as a tuple, neither of which selects a transpose).
fn exif_orientation(data: &[u8]) -> Option<i64> {
    let d = data.strip_prefix(b"Exif\0\0").unwrap_or(data);
    if d.len() < 8 {
        return None;
    }
    let le = match &d[..4] {
        b"II*\0" => true,
        b"MM\0*" => false,
        _ => return None,
    };
    let u16_at = |i: usize| -> Option<u32> {
        let b = d.get(i..i + 2)?;
        Some(if le { u16::from_le_bytes([b[0], b[1]]) } else { u16::from_be_bytes([b[0], b[1]]) } as u32)
    };
    let u32_at = |i: usize| -> Option<u32> {
        let b = d.get(i..i + 4)?;
        let a = [b[0], b[1], b[2], b[3]];
        Some(if le { u32::from_le_bytes(a) } else { u32::from_be_bytes(a) })
    };
    let ifd = u32_at(4)? as usize;
    let n = u16_at(ifd)? as usize;
    for k in 0..n {
        let e = ifd + 2 + 12 * k;
        if u16_at(e)? != 0x0112 {
            continue;
        }
        let (ty, count) = (u16_at(e + 2)?, u32_at(e + 4)?);
        if count != 1 {
            return None;
        }
        return match ty {
            3 => Some(u16_at(e + 8)? as i64),
            8 => Some(u16_at(e + 8)? as u16 as i16 as i64),
            4 => Some(u32_at(e + 8)? as i64),
            9 => Some(u32_at(e + 8)? as i32 as i64),
            _ => None,
        };
    }
    None
}

fn xmp_orientation(x: &[u8]) -> Option<i64> {
    let pat = b"tiff:Orientation";
    let mut i = 0;
    while i + pat.len() < x.len() {
        if &x[i..i + pat.len()] == pat {
            let rest = &x[i + pat.len()..];
            if rest.starts_with(b"=\"") && rest.len() > 2 && rest[2].is_ascii_digit() {
                return Some((rest[2] - b'0') as i64);
            }
            if rest.starts_with(b">") && rest.len() > 1 && rest[1].is_ascii_digit() {
                return Some((rest[1] - b'0') as i64);
            }
        }
        i += 1;
    }
    None
}

fn decode_png(data: &[u8]) -> Result<Raw, String> {
    use png::{BitDepth, ColorType, Transformations};
    let mut dec = png::Decoder::new(std::io::Cursor::new(data));
    dec.set_transformations(Transformations::IDENTITY);
    let mut reader = dec.read_info().map_err(|e| format!("PNG: {e}"))?;
    let size = reader.output_buffer_size().ok_or("PNG: image too large")?;
    let mut buf = vec![0u8; size];
    let fi = reader.next_frame(&mut buf).map_err(|e| format!("PNG: {e}"))?;
    let _ = reader.finish(); // trailing chunks (late eXIf / text), as Pillow's load_end
    let info = reader.info();
    let (w, h) = (fi.width as usize, fi.height as usize);
    let (ct, bd) = (info.color_type, info.bit_depth);
    let bits = bd as usize;
    let line = fi.line_size;
    // sample k of row y at `bits` per sample
    let sample = |y: usize, k: usize| -> u32 {
        let row = &buf[y * line..(y + 1) * line];
        match bits {
            8 => row[k] as u32,
            16 => row[2 * k] as u32, // high byte (Pillow's ";16B" unpackers)
            b => {
                let bit = k * b;
                ((row[bit / 8] >> (8 - b - bit % 8)) & ((1 << b) - 1) as u8) as u32
            }
        }
    };
    let img = match ct {
        ColorType::Grayscale => {
            if bd == BitDepth::Sixteen {
                return Err("PNG: 16-bit grayscale (Pillow mode I;16) is not ported".into());
            }
            let scale = match bits { 1 => 255, 2 => 0x55, 4 => 0x11, _ => 1 };
            let mut d = Vec::with_capacity(w * h);
            for y in 0..h {
                for x in 0..w {
                    d.push((sample(y, x) * scale) as u8);
                }
            }
            Image::new(Mode::L, w, h, d)
        }
        ColorType::Indexed => {
            let pal = info.palette.as_deref().ok_or("PNG: palette missing")?;
            let mut d = Vec::with_capacity(w * h * 3);
            for y in 0..h {
                for x in 0..w {
                    let i = sample(y, x) as usize * 3;
                    let e = pal.get(i..i + 3).unwrap_or(&[0, 0, 0]);
                    d.extend_from_slice(e);
                }
            }
            Image::new(Mode::RGB, w, h, d)
        }
        ColorType::Rgb | ColorType::GrayscaleAlpha | ColorType::Rgba => {
            let (mode, n) = match ct {
                ColorType::Rgb => (Mode::RGB, 3),
                ColorType::GrayscaleAlpha => (Mode::LA, 2),
                _ => (Mode::RGBA, 4),
            };
            let mut d = Vec::with_capacity(w * h * n);
            for y in 0..h {
                for k in 0..w * n {
                    d.push(sample(y, k) as u8);
                }
            }
            Image::new(mode, w, h, d)
        }
    };
    let mut xmp = None;
    let mut raw_profile_exif = None;
    for t in &info.utf8_text {
        if t.keyword == "XML:com.adobe.xmp" {
            xmp = t.get_text().ok().map(String::into_bytes);
        } else if t.keyword == "Raw profile type exif" {
            raw_profile_exif = t.get_text().ok();
        }
    }
    for t in &info.compressed_latin1_text {
        if t.keyword == "Raw profile type exif" {
            raw_profile_exif = t.get_text().ok();
        }
    }
    for t in &info.uncompressed_latin1_text {
        if t.keyword == "Raw profile type exif" {
            raw_profile_exif = Some(t.text.clone());
        }
    }
    let exif = info.exif_metadata.as_ref().map(|e| e.to_vec());
    Ok(Raw { img, exif, xmp, raw_profile_exif })
}
