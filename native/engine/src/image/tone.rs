//! `axibridge/image_processing.py` and the plate maths of `axibridge/channels.py`.

use crate::params::{ge_le, Params};
use crate::pyfloat::{fmod, max, min, pow};

/// `image_processing_kwargs(params)`
#[derive(Clone, Copy, Debug)]
pub struct Tone {
    pub brightness: f64,
    pub contrast: f64,
    pub gamma: f64,
    pub black_point: f64,
    pub white_point: f64,
}

#[inline]
fn clamp01(v: f64) -> f64 {
    min(max(v, 0.0), 1.0)
}

/// `apply_image_processing_value(value, **tone)`
pub fn apply_value(value: f64, t: &Tone) -> f64 {
    let mut v = clamp01(value);
    let bp = clamp01(t.black_point);
    let wp = clamp01(t.white_point);
    let span = max(wp - bp, 1e-6);
    v = clamp01((v - bp) / span);
    let g = max(t.gamma, 1e-6);
    v = clamp01(pow(v, g));
    let c = min(max(t.contrast, -100.0), 100.0);
    let b = t.brightness;
    let mut byte = v * 255.0;
    if c != 0.0 {
        let cf = (259.0 * (c + 255.0)) / (255.0 * (259.0 - c));
        byte = cf * (byte - 128.0) + 128.0;
    }
    byte += b;
    clamp01(byte / 255.0)
}

/// `channels.ChannelName`, in declaration order.
pub const CHANNELS: [&str; 11] = ["luma", "c", "m", "y", "k", "r", "g", "b", "h", "s", "l"];

/// The `channel` + `black_generation` fields every image generator declares.
pub fn read_channel(r: &mut Params) -> Result<(String, f64), String> {
    Ok((r.choice("channel", "luma", &CHANNELS)?, r.float("black_generation", 1.0, ge_le(0.0, 1.0))?))
}

/// `cmyk_plate(r, g, b, channel, black_generation)`, in ink units.
pub fn cmyk_plate(r: f64, g: f64, b: f64, channel: &str, bg: f64) -> f64 {
    let k = bg * (1.0 - max(max(r, g), b));
    match channel {
        "k" => k,
        "c" => (1.0 - r) - k,
        "m" => (1.0 - g) - k,
        _ => (1.0 - b) - k,
    }
}

/// `hsl_plate(r, g, b, channel)`, already in plate polarity.
pub fn hsl_plate(r: f64, g: f64, b: f64, channel: &str) -> f64 {
    // Python max(r, g, b) / min(r, g, b): first extreme wins (values only here)
    let mx = max(max(r, g), b);
    let mn = min(min(r, g), b);
    let d = mx - mn;
    let lightness = (mx + mn) / 2.0;
    if channel == "l" {
        return lightness;
    }
    if d <= 1e-9 {
        return 1.0;
    }
    if channel == "s" {
        return 1.0 - min(d / max(1.0 - (2.0 * lightness - 1.0).abs(), 1e-9), 1.0);
    }
    let hue = if mx == r {
        fmod((g - b) / d, 6.0)
    } else if mx == g {
        (b - r) / d + 2.0
    } else {
        (r - g) / d + 4.0
    };
    hue / 6.0
}
