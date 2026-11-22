//! `axibridge/assets.py`'s `AssetStore` (image half) and `channels.sample_rows`.
//!
//! A process-wide store, like Python's `asset_store` singleton: modules get
//! only their params, and look assets up by name. Values come back exactly as
//! Python builds its rows: `byte / 255.0` for decoded planes, the CMYK / HSL
//! float maths for computed plates. Results are cached under the same keys
//! Python uses (the blur radius rounded to 2 decimals as `round(x, 2)`).

use std::collections::HashMap;
use std::path::{Path as FsPath, PathBuf};
use std::sync::{Arc, Mutex, OnceLock};

use super::pil::{convert_l, convert_rgb, gaussian_blur, resize_lanczos, transpose, Transpose};
use super::tone::{cmyk_plate, hsl_plate};
use super::{decode, Image};
use crate::pyfloat::{max, min, round, round_ndigits};

/// Rows of floats in [0, 1], row-major (`rows[y][x]` is `v[y * w + x]`).
#[derive(Debug, PartialEq)]
pub struct Plane {
    pub w: usize,
    pub h: usize,
    pub v: Vec<f64>,
}

impl Plane {
    #[inline(always)]
    pub fn at(&self, x: usize, y: usize) -> f64 {
        self.v[y * self.w + x]
    }

    fn from_bytes(img: &Image) -> Plane {
        Plane { w: img.w, h: img.h, v: img.data.iter().map(|&b| b as f64 / 255.0).collect() }
    }
}

#[derive(Clone)]
enum Src {
    Bytes(Arc<Vec<u8>>),
    /// read on demand (a project's `assets/` folder holds whole frame sequences)
    File(PathBuf),
}

type Size = Option<(usize, usize)>;

#[derive(Default)]
struct Inner {
    data: HashMap<String, Src>,
    seq: HashMap<String, Vec<String>>,
    gray: HashMap<(String, u64, i64, Size), Arc<Plane>>,
    alpha: HashMap<(String, i64, Size), Option<Arc<Plane>>>,
    channel: HashMap<(String, String, u64, u64, i64, Size), Arc<Plane>>,
    /// the last decoded + rotated image: Python decodes again for every
    /// plate it builds (a probe, the plate, the alpha); the bytes are the same,
    /// so one decode serves them all here. Output never depends on it.
    last_open: Option<((String, i64), Arc<Image>)>,
}

pub struct AssetStore {
    inner: Mutex<Inner>,
    /// `asset_store.version()`: bumped on every replace (cache keys use it)
    version: std::sync::atomic::AtomicU64,
}

/// The process-wide store (`assets.asset_store`).
pub fn store() -> &'static AssetStore {
    static S: OnceLock<AssetStore> = OnceLock::new();
    S.get_or_init(|| AssetStore { inner: Mutex::new(Inner::default()), version: Default::default() })
}

/// `SEQUENCE_FRAME_RE = r"^(.+#)\d{4,}\.[^.]+$"`: the prefix (with '#'), if any.
pub fn sequence_prefix(name: &str) -> Option<&str> {
    let dot = name.rfind('.')?;
    if dot + 1 >= name.len() {
        return None;
    }
    let stem = &name[..dot];
    let digits = stem.bytes().rev().take_while(|b| b.is_ascii_digit()).count();
    if digits < 4 {
        return None;
    }
    let hash = stem.len() - digits - 1;
    if hash < 1 || stem.as_bytes().get(hash) != Some(&b'#') {
        return None;
    }
    Some(&name[..hash + 1])
}

/// `round(max(blur_px, 0.0), 2)`
pub fn blur_key(blur_px: f64) -> f64 {
    round_ndigits(max(blur_px, 0.0), 2)
}

fn rotated(img: Image, rotate: i64) -> Image {
    // clockwise on paper; PIL's ROTATE_* are counter-clockwise
    match rotate {
        90 => transpose(&img, Transpose::Rotate270),
        180 => transpose(&img, Transpose::Rotate180),
        270 => transpose(&img, Transpose::Rotate90),
        _ => img,
    }
}

impl AssetStore {
    fn lock(&self) -> std::sync::MutexGuard<'_, Inner> {
        self.inner.lock().unwrap_or_else(|e| e.into_inner())
    }

    fn set(&self, data: HashMap<String, Src>) {
        let mut seq: HashMap<String, Vec<String>> = HashMap::new();
        for name in data.keys() {
            if let Some(p) = sequence_prefix(name) {
                seq.entry(p.to_string()).or_default().push(name.clone());
            }
        }
        for frames in seq.values_mut() {
            frames.sort();
        }
        *self.lock() = Inner { data, seq, ..Default::default() };
        self.version.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    }

    /// a counter that changes whenever the store's contents are replaced
    pub fn version(&self) -> u64 {
        self.version.load(std::sync::atomic::Ordering::SeqCst)
    }

    /// `replace_all(assets)`
    pub fn replace_all(&self, assets: Vec<(String, Vec<u8>)>) {
        self.set(assets.into_iter().map(|(n, b)| (n, Src::Bytes(Arc::new(b)))).collect());
    }

    /// `put(name, data)`: one asset added or replaced, every other kept (an upload).
    pub fn put(&self, name: &str, bytes: Vec<u8>) {
        let mut data = self.lock().data.clone();
        data.insert(name.to_string(), Src::Bytes(Arc::new(bytes)));
        self.set(data);
    }

    /// The stored names, sorted.
    pub fn names(&self) -> Vec<String> {
        let mut names: Vec<String> = self.lock().data.keys().cloned().collect();
        names.sort();
        names
    }

    /// `replace_all` with every file of a project's `assets/` folder
    /// (`project_io.load_project`: name = file name), read lazily.
    pub fn load_dir(&self, dir: &FsPath) -> Result<(), String> {
        let mut data = HashMap::new();
        for e in std::fs::read_dir(dir).map_err(|e| format!("{}: {e}", dir.display()))? {
            let e = e.map_err(|e| e.to_string())?;
            if e.file_type().map_err(|e| e.to_string())?.is_file() {
                data.insert(e.file_name().to_string_lossy().into_owned(), Src::File(e.path()));
            }
        }
        self.set(data);
        Ok(())
    }

    /// An asset's bytes (`None`: no such name).
    pub fn bytes(&self, name: &str) -> Result<Option<Arc<Vec<u8>>>, String> {
        let src = self.lock().data.get(name).cloned();
        match src {
            None => Ok(None),
            Some(Src::Bytes(b)) => Ok(Some(b)),
            Some(Src::File(p)) => std::fs::read(&p).map(|b| Some(Arc::new(b))).map_err(|e| e.to_string()),
        }
    }

    /// `is_sequence(name)`: a known frame-sequence prefix (`clip#`) with frames
    pub fn is_sequence(&self, name: &str) -> bool {
        self.lock().seq.get(name).map_or(false, |f| !f.is_empty())
    }

    /// `resolve_frame(name, frame)`
    pub fn resolve_frame(&self, name: &str, frame: f64) -> String {
        let g = self.lock();
        match g.seq.get(name) {
            Some(frames) if !frames.is_empty() => {
                let f = min(max(frame, 0.0), 1.0);
                frames[round(f * (frames.len() - 1) as f64) as usize].clone()
            }
            _ => name.to_string(),
        }
    }

    fn open_rotated(&self, name: &str, rotate: i64) -> Result<Option<Arc<Image>>, String> {
        let key = (name.to_string(), rotate);
        if let Some((k, img)) = &self.lock().last_open {
            if *k == key {
                return Ok(Some(img.clone()));
            }
        }
        match self.bytes(name)? {
            None => Ok(None),
            Some(b) => {
                let img = Arc::new(rotated(decode::open(&b)?, rotate));
                self.lock().last_open = Some((key, img.clone()));
                Ok(Some(img))
            }
        }
    }

    /// `grayscale(name, blur_px, rotate, size)`: None when there is no such asset.
    pub fn grayscale(&self, name: &str, blur_px: f64, rotate: i64, size: Size) -> Result<Option<Arc<Plane>>, String> {
        let blur = blur_key(blur_px);
        let rot = rotate.rem_euclid(360);
        let key = (name.to_string(), blur.to_bits(), rot, size);
        if let Some(p) = self.lock().gray.get(&key) {
            return Ok(Some(p.clone()));
        }
        let Some(img) = self.open_rotated(name, rot)? else { return Ok(None) };
        let mut img = convert_l(&img);
        if let Some(s) = size {
            if (img.w, img.h) != s {
                img = resize_lanczos(&img, s)?;
            }
        }
        if blur > 0.0 {
            img = gaussian_blur(&img, blur);
        }
        let p = Arc::new(Plane::from_bytes(&img));
        self.lock().gray.insert(key, p.clone());
        Ok(Some(p))
    }

    /// `alpha(name, rotate, size)`: None when absent, or present but all opaque.
    pub fn alpha(&self, name: &str, rotate: i64, size: Size) -> Result<Option<Arc<Plane>>, String> {
        let rot = rotate.rem_euclid(360);
        let key = (name.to_string(), rot, size);
        if let Some(p) = self.lock().alpha.get(&key) {
            return Ok(p.clone());
        }
        let Some(img) = self.open_rotated(name, rot)? else { return Ok(None) };
        let mut rows = None;
        if img.mode.has_alpha() {
            let mut a = img.band(img.mode.bands() - 1);
            if let Some(s) = size {
                if (a.w, a.h) != s {
                    a = resize_lanczos(&a, s)?;
                }
            }
            if a.data.iter().any(|&v| v < 255) {
                rows = Some(Arc::new(Plane::from_bytes(&a)));
            }
        }
        self.lock().alpha.insert(key, rows.clone());
        Ok(rows)
    }

    /// `channel(name, channel, black_generation=, blur_px=, rotate=, size=)`
    pub fn channel(&self, name: &str, channel: &str, black_generation: f64, blur_px: f64, rotate: i64, size: Size)
                   -> Result<Option<Arc<Plane>>, String> {
        if channel == "luma" {
            return self.grayscale(name, blur_px, rotate, size);
        }
        let ink = matches!(channel, "c" | "m" | "y" | "k");
        let plane_idx = match channel {
            "r" => Some(0),
            "g" => Some(1),
            "b" => Some(2),
            _ => None,
        };
        if !ink && plane_idx.is_none() && !matches!(channel, "h" | "s" | "l") {
            return Err(format!("unknown channel {channel:?}"));
        }
        let bg = min(max(black_generation, 0.0), 1.0);
        let blur = blur_key(blur_px);
        let rot = rotate.rem_euclid(360);
        let bg_key = if ink { round_ndigits(bg, 3) } else { 0.0 };
        let key = (name.to_string(), channel.to_string(), bg_key.to_bits(), blur.to_bits(), rot, size);
        if let Some(p) = self.lock().channel.get(&key) {
            return Ok(Some(p.clone()));
        }
        let Some(img) = self.open_rotated(name, rot)? else { return Ok(None) };
        let mut img = convert_rgb(&img);
        if let Some(s) = size {
            if (img.w, img.h) != s {
                img = resize_lanczos(&img, s)?;
            }
        }
        if blur > 0.0 {
            img = gaussian_blur(&img, blur);
        }
        let (w, h) = (img.w, img.h);
        let mut plane = plane_idx.map(|i| i as i64);
        if ink && bg == 0.0 {
            plane = match channel { "c" => Some(0), "m" => Some(1), "y" => Some(2), _ => Some(-1) };
        }
        let p = match plane {
            Some(-1) => Plane { w, h, v: vec![1.0; w * h] },
            Some(i) => Plane::from_bytes(&img.band(i as usize)),
            None => {
                let mut v = Vec::with_capacity(w * h);
                for px in img.data.chunks_exact(3) {
                    let (r, g, b) = (px[0] as f64 / 255.0, px[1] as f64 / 255.0, px[2] as f64 / 255.0);
                    let x = if ink { 1.0 - cmyk_plate(r, g, b, channel, bg) } else { hsl_plate(r, g, b, channel) };
                    v.push(min(max(x, 0.0), 1.0));
                }
                Plane { w, h, v }
            }
        };
        let p = Arc::new(p);
        self.lock().channel.insert(key, p.clone());
        Ok(Some(p))
    }
}

/// `channels.sample_rows(params, blur_px, size)`: the selected plate of the
/// params' image (a sequence prefix resolved at `frame` first).
pub fn sample_rows(image: &str, frame: f64, channel: &str, black_generation: f64, rotate: i64, blur_px: f64,
                   size: Size) -> Result<Option<Arc<Plane>>, String> {
    let s = store();
    let name = s.resolve_frame(image, frame);
    s.channel(&name, channel, black_generation, blur_px, rotate, size)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sequence_names() {
        assert_eq!(sequence_prefix("clip#0000.jpg"), Some("clip#"));
        assert_eq!(sequence_prefix("a#b#12345.png"), Some("a#b#"));
        assert_eq!(sequence_prefix("a#1#2345.png"), Some("a#1#"));
        assert_eq!(sequence_prefix("#0001.jpg"), None);
        assert_eq!(sequence_prefix("clip#001.jpg"), None);
        assert_eq!(sequence_prefix("clip#0001."), None);
        assert_eq!(sequence_prefix("clip0001.jpg"), None);
        assert_eq!(sequence_prefix("x#0001.tar.gz"), None);
    }
}
