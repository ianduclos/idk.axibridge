//! Binary request/reply format shared with `parity/common.py` (little endian).
//!
//! Coordinates cross the boundary as raw f64 bits, never decimal text, so a
//! comparison is exact. Params and ctx travel as JSON text: that is the same
//! JSON the Python models accept, and the engine parses it the same way.
//!
//! ```text
//! request: b"AXEN0001" | u8 kind (0 source, 1 effect, 2 transform)
//!          | str module id | str params JSON | str ctx JSON (may be empty) | doc
//! doc:     u32 n_layers, per layer: i64 id, str name, str color, paths
//!          then f64 width, f64 height (NaN = None), str source
//! paths:   u64 count, per path: u8 filled, u64 n, n * (f64 x, f64 y)
//! str:     u32 byte length + UTF-8
//! ```
//! An effect's input is a doc of one layer (id 0) holding its paths; its reply
//! is the same shape. An optional trailing `str assets_dir` (absent or empty =
//! none) names a folder whose files become the asset store, as a project's
//! `assets/` folder does on load.

use crate::geom::{Layer, Path, PathDocument};

pub const MAGIC: &[u8; 8] = b"AXEN0001";

pub struct Reader<'a> {
    buf: &'a [u8],
    pos: usize,
}

impl<'a> Reader<'a> {
    pub fn new(buf: &'a [u8]) -> Self {
        Reader { buf, pos: 0 }
    }
    fn take(&mut self, n: usize) -> Result<&'a [u8], String> {
        if self.pos + n > self.buf.len() {
            return Err("truncated input".into());
        }
        let s = &self.buf[self.pos..self.pos + n];
        self.pos += n;
        Ok(s)
    }
    pub fn u8(&mut self) -> Result<u8, String> {
        Ok(self.take(1)?[0])
    }
    pub fn u32(&mut self) -> Result<u32, String> {
        Ok(u32::from_le_bytes(self.take(4)?.try_into().unwrap()))
    }
    pub fn u64(&mut self) -> Result<u64, String> {
        Ok(u64::from_le_bytes(self.take(8)?.try_into().unwrap()))
    }
    pub fn i64(&mut self) -> Result<i64, String> {
        Ok(i64::from_le_bytes(self.take(8)?.try_into().unwrap()))
    }
    pub fn f64(&mut self) -> Result<f64, String> {
        Ok(f64::from_le_bytes(self.take(8)?.try_into().unwrap()))
    }
    pub fn str(&mut self) -> Result<String, String> {
        let n = self.u32()? as usize;
        String::from_utf8(self.take(n)?.to_vec()).map_err(|e| e.to_string())
    }
    pub fn bytes(&mut self, n: usize) -> Result<&'a [u8], String> {
        self.take(n)
    }
}

pub fn read_paths(r: &mut Reader) -> Result<Vec<Path>, String> {
    let n = r.u64()? as usize;
    let mut out = Vec::with_capacity(n);
    for _ in 0..n {
        let filled = r.u8()? != 0;
        let m = r.u64()? as usize;
        let raw = r.bytes(16 * m)?;
        let pts = raw
            .chunks_exact(16)
            .map(|c| (f64::from_le_bytes(c[..8].try_into().unwrap()),
                      f64::from_le_bytes(c[8..].try_into().unwrap())))
            .collect();
        out.push(Path { points: pts, filled });
    }
    Ok(out)
}

pub fn read_doc(r: &mut Reader) -> Result<PathDocument, String> {
    let nl = r.u32()? as usize;
    let mut layers = Vec::with_capacity(nl);
    for _ in 0..nl {
        let id = r.i64()?;
        let name = r.str()?;
        let color = r.str()?;
        let paths = read_paths(r)?;
        layers.push(Layer { id, name, color, paths });
    }
    let w = r.f64()?;
    let h = r.f64()?;
    let source = r.str()?;
    Ok(PathDocument { layers, width: (!w.is_nan()).then_some(w), height: (!h.is_nan()).then_some(h), source })
}

fn put_str(out: &mut Vec<u8>, s: &str) {
    out.extend_from_slice(&(s.len() as u32).to_le_bytes());
    out.extend_from_slice(s.as_bytes());
}

pub fn write_paths(out: &mut Vec<u8>, paths: &[Path]) {
    out.extend_from_slice(&(paths.len() as u64).to_le_bytes());
    for p in paths {
        out.push(p.filled as u8);
        out.extend_from_slice(&(p.points.len() as u64).to_le_bytes());
        for &(x, y) in &p.points {
            out.extend_from_slice(&x.to_le_bytes());
            out.extend_from_slice(&y.to_le_bytes());
        }
    }
}

pub fn write_doc(out: &mut Vec<u8>, doc: &PathDocument) {
    out.extend_from_slice(&(doc.layers.len() as u32).to_le_bytes());
    for l in &doc.layers {
        out.extend_from_slice(&l.id.to_le_bytes());
        put_str(out, &l.name);
        put_str(out, &l.color);
        write_paths(out, &l.paths);
    }
    out.extend_from_slice(&doc.width.unwrap_or(f64::NAN).to_le_bytes());
    out.extend_from_slice(&doc.height.unwrap_or(f64::NAN).to_le_bytes());
    put_str(out, &doc.source);
}

/// A decoded request.
pub struct Request {
    pub kind: u8,
    pub module: String,
    pub params: String,
    pub ctx: String,
    pub doc: PathDocument,
    pub assets_dir: String,
}

pub fn read_request(buf: &[u8]) -> Result<Request, String> {
    let mut r = Reader::new(buf);
    if r.bytes(8)? != MAGIC {
        return Err("bad magic".into());
    }
    let kind = r.u8()?;
    let module = r.str()?;
    let params = r.str()?;
    let ctx = r.str()?;
    let doc = read_doc(&mut r)?;
    let assets_dir = if r.pos < buf.len() { r.str()? } else { String::new() };
    Ok(Request { kind, module, params, ctx, doc, assets_dir })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn doc_roundtrip() {
        let d = PathDocument {
            layers: vec![Layer::new(3, "n", "#123", vec![Path::new(vec![(1.5, -0.0), (f64::MIN_POSITIVE, 2.0)], true)])],
            width: Some(10.0),
            height: None,
            source: "src é".into(),
        };
        let mut b = Vec::new();
        write_doc(&mut b, &d);
        let back = read_doc(&mut Reader::new(&b)).unwrap();
        assert_eq!(back, d);
        assert!(back.layers[0].paths[0].points[0].1.is_sign_negative());
    }
}
