//! Reading the frozen data files as they are: `.npz` (a zip of `.npy` arrays, stored or deflated,
//! as `np.savez` / `np.savez_compressed` write them, zip64 headers included) and `.json.gz`.
//!
//! Only what the frozen hands and the library use: little-endian integers and float64, booleans,
//! C order. Values come back as `f64` (exact for every integer the files hold: all are below 2^53)
//! plus the shape.

use std::collections::HashMap;
use std::path::Path;

use serde_json::Value;

/// One `.npy` array: shape and values in C order, as f64.
#[derive(Clone, Debug)]
pub struct Array {
    pub shape: Vec<usize>,
    pub data: Vec<f64>,
    /// numpy's dtype string (`<i8`, `<f8`, `|i1`, ...)
    pub dtype: String,
}

impl Array {
    pub fn len(&self) -> usize {
        self.data.len()
    }

    pub fn is_empty(&self) -> bool {
        self.data.is_empty()
    }

    /// Row `i` of a 2-D array.
    pub fn row(&self, i: usize) -> &[f64] {
        let w = self.shape.get(1).copied().unwrap_or(1);
        &self.data[i * w..(i + 1) * w]
    }

    pub fn is_int(&self) -> bool {
        self.dtype.as_bytes().get(1).is_some_and(|c| *c == b'i' || *c == b'u' || *c == b'b')
    }
}

fn u16_at(b: &[u8], o: usize) -> Result<u16, String> {
    b.get(o..o + 2).map(|s| u16::from_le_bytes([s[0], s[1]])).ok_or_else(|| "zip: truncated".to_string())
}

fn u32_at(b: &[u8], o: usize) -> Result<u32, String> {
    b.get(o..o + 4).map(|s| u32::from_le_bytes(s.try_into().unwrap())).ok_or_else(|| "zip: truncated".to_string())
}

fn u64_at(b: &[u8], o: usize) -> Result<u64, String> {
    b.get(o..o + 8).map(|s| u64::from_le_bytes(s.try_into().unwrap())).ok_or_else(|| "zip: truncated".to_string())
}

/// The members of a zip file: name -> uncompressed bytes.
pub fn unzip(b: &[u8]) -> Result<HashMap<String, Vec<u8>>, String> {
    // end of central directory: the last "PK\x05\x06"
    let eocd = (0..b.len().saturating_sub(21)).rev().find(|&i| b[i..i + 4] == [0x50, 0x4b, 0x05, 0x06])
        .ok_or("zip: no end of central directory")?;
    let mut n = u16_at(b, eocd + 10)? as u64;
    let mut cd = u32_at(b, eocd + 16)? as u64;
    if n == 0xFFFF || cd == 0xFFFF_FFFF {
        // zip64 end of central directory locator just before
        let loc = eocd.checked_sub(20).ok_or("zip64: no locator")?;
        if b[loc..loc + 4] != [0x50, 0x4b, 0x06, 0x07] {
            return Err("zip64: bad locator".into());
        }
        let z = u64_at(b, loc + 8)? as usize;
        n = u64_at(b, z + 32)?;
        cd = u64_at(b, z + 48)?;
    }
    let mut out = HashMap::new();
    let mut p = cd as usize;
    for _ in 0..n {
        if u32_at(b, p)? != 0x0201_4b50 {
            return Err("zip: bad central directory entry".into());
        }
        let method = u16_at(b, p + 10)?;
        let mut csize = u32_at(b, p + 20)? as u64;
        let mut usize_ = u32_at(b, p + 24)? as u64;
        let nlen = u16_at(b, p + 28)? as usize;
        let xlen = u16_at(b, p + 30)? as usize;
        let clen = u16_at(b, p + 32)? as usize;
        let mut off = u32_at(b, p + 42)? as u64;
        let name = String::from_utf8_lossy(&b[p + 46..p + 46 + nlen]).to_string();
        // zip64 extra: the fields that are 0xFFFFFFFF, in order
        let mut x = p + 46 + nlen;
        let xend = x + xlen;
        while x + 4 <= xend {
            let id = u16_at(b, x)?;
            let sz = u16_at(b, x + 2)? as usize;
            if id == 0x0001 {
                let mut q = x + 4;
                if usize_ == 0xFFFF_FFFF {
                    usize_ = u64_at(b, q)?;
                    q += 8;
                }
                if csize == 0xFFFF_FFFF {
                    csize = u64_at(b, q)?;
                    q += 8;
                }
                if off == 0xFFFF_FFFF {
                    off = u64_at(b, q)?;
                }
            }
            x += 4 + sz;
        }
        let lo = off as usize;
        if u32_at(b, lo)? != 0x0403_4b50 {
            return Err(format!("zip: bad local header for {name}"));
        }
        let data_at = lo + 30 + u16_at(b, lo + 26)? as usize + u16_at(b, lo + 28)? as usize;
        let raw = b.get(data_at..data_at + csize as usize).ok_or("zip: truncated member")?;
        let bytes = match method {
            0 => raw.to_vec(),
            8 => miniz_oxide::inflate::decompress_to_vec(raw).map_err(|e| format!("zip: inflate {name}: {e:?}"))?,
            m => return Err(format!("zip: compression method {m} not supported ({name})")),
        };
        if bytes.len() as u64 != usize_ {
            return Err(format!("zip: {name}: size {} != {}", bytes.len(), usize_));
        }
        out.insert(name, bytes);
        p += 46 + nlen + xlen + clen;
    }
    Ok(out)
}

fn header_field<'a>(h: &'a str, key: &str) -> Result<&'a str, String> {
    let k = format!("'{key}':");
    let i = h.find(&k).ok_or_else(|| format!("npy: no {key}"))? + k.len();
    Ok(h[i..].trim_start())
}

/// One `.npy` file.
pub fn parse_npy(b: &[u8]) -> Result<Array, String> {
    if b.len() < 10 || &b[..6] != b"\x93NUMPY" {
        return Err("npy: bad magic".into());
    }
    let (hlen, start) = if b[6] == 1 { (u16_at(b, 8)? as usize, 10) } else { (u32_at(b, 8)? as usize, 12) };
    let h = std::str::from_utf8(&b[start..start + hlen]).map_err(|_| "npy: header")?;
    let descr = header_field(h, "descr")?;
    let descr = descr.trim_start_matches('\'');
    let descr = &descr[..descr.find('\'').ok_or("npy: descr")?];
    if header_field(h, "fortran_order")?.starts_with("True") {
        return Err("npy: fortran order".into());
    }
    let shp = header_field(h, "shape")?;
    let shp = &shp[1..shp.find(')').ok_or("npy: shape")?];
    let shape: Vec<usize> = shp.split(',').map(str::trim).filter(|s| !s.is_empty())
        .map(|s| s.parse::<usize>().map_err(|_| "npy: shape".to_string())).collect::<Result<_, _>>()?;
    let count: usize = shape.iter().product();
    let body = &b[start + hlen..];
    let width = descr[2..].parse::<usize>().map_err(|_| format!("npy: dtype {descr}"))?;
    if body.len() < count * width {
        return Err("npy: truncated".into());
    }
    let kind = descr.as_bytes()[1];
    if width > 1 && descr.as_bytes()[0] == b'>' {
        return Err(format!("npy: big-endian {descr}"));
    }
    let data: Vec<f64> = (0..count)
        .map(|i| {
            let s = &body[i * width..(i + 1) * width];
            match (kind, width) {
                (b'f', 8) => Ok(f64::from_le_bytes(s.try_into().unwrap())),
                (b'f', 4) => Ok(f32::from_le_bytes(s.try_into().unwrap()) as f64),
                (b'i', 8) => Ok(i64::from_le_bytes(s.try_into().unwrap()) as f64),
                (b'i', 4) => Ok(i32::from_le_bytes(s.try_into().unwrap()) as f64),
                (b'i', 2) => Ok(i16::from_le_bytes(s.try_into().unwrap()) as f64),
                (b'i', 1) => Ok(s[0] as i8 as f64),
                (b'u', 1) | (b'b', 1) => Ok(s[0] as f64),
                (b'u', 2) => Ok(u16::from_le_bytes(s.try_into().unwrap()) as f64),
                (b'u', 4) => Ok(u32::from_le_bytes(s.try_into().unwrap()) as f64),
                _ => Err(format!("npy: dtype {descr} not supported")),
            }
        })
        .collect::<Result<_, _>>()?;
    Ok(Array { shape, data, dtype: descr.to_string() })
}

/// `np.load(path)` of an `.npz`: array name (without `.npy`) -> array.
pub fn read_npz(path: &Path) -> Result<HashMap<String, Array>, String> {
    let b = std::fs::read(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut out = HashMap::new();
    for (name, bytes) in unzip(&b)? {
        let key = name.strip_suffix(".npy").unwrap_or(&name).to_string();
        out.insert(key, parse_npy(&bytes).map_err(|e| format!("{}: {name}: {e}", path.display()))?);
    }
    Ok(out)
}

/// A gzip member's bytes (RFC 1952: header, optional fields, deflate, trailer).
pub fn gunzip(b: &[u8]) -> Result<Vec<u8>, String> {
    if b.len() < 18 || b[0] != 0x1f || b[1] != 0x8b || b[2] != 8 {
        return Err("gzip: bad header".into());
    }
    let flg = b[3];
    let mut p = 10;
    if flg & 4 != 0 {
        p += 2 + u16_at(b, p)? as usize;
    }
    for bit in [8u8, 16] {
        if flg & bit != 0 {
            p += b[p..].iter().position(|&c| c == 0).ok_or("gzip: header string")? + 1;
        }
    }
    if flg & 2 != 0 {
        p += 2;
    }
    let out = miniz_oxide::inflate::decompress_to_vec(&b[p..b.len() - 8]).map_err(|e| format!("gzip: {e:?}"))?;
    if u32_at(b, b.len() - 4)? as usize != out.len() & 0xFFFF_FFFF {
        return Err("gzip: size mismatch".into());
    }
    Ok(out)
}

/// `json.loads(gzip.open(path).read())`.
pub fn read_json_gz(path: &Path) -> Result<Value, String> {
    let b = std::fs::read(path).map_err(|e| format!("{}: {e}", path.display()))?;
    serde_json::from_slice(&gunzip(&b)?).map_err(|e| format!("{}: {e}", path.display()))
}

/// `json.loads(path.read_text())`.
pub fn read_json(path: &Path) -> Result<Value, String> {
    let t = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    serde_json::from_str(&t).map_err(|e| format!("{}: {e}", path.display()))
}

/// `read_json`, read once per process. Only for files that never change under a running app:
/// content-addressed library entries (`<kind>/<id>/<hash12>/entry.json`), snapshots, and the
/// files Python itself caches for the process (`index.json`, `FROZEN.json`, the built-in
/// studies, `hands.json`: `lru_cache` in `frozen_library.py`, `studies.py`, `hands.py`).
pub fn read_json_cached(path: &Path) -> Result<std::sync::Arc<Value>, String> {
    use std::sync::{Arc, Mutex, OnceLock};
    static M: OnceLock<Mutex<HashMap<std::path::PathBuf, Arc<Value>>>> = OnceLock::new();
    let m = M.get_or_init(|| Mutex::new(HashMap::new()));
    if let Some(v) = m.lock().unwrap().get(path) {
        return Ok(v.clone());
    }
    let v = Arc::new(read_json(path)?);
    Ok(m.lock().unwrap().entry(path.to_path_buf()).or_insert(v).clone())
}
