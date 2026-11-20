//! The package's content-addressed store (DOCUMENT.md D3, D4): every piece is a file named by
//! the SHA-256 of its bytes, `pieces/<first two hex>/<hex>.<ext>`, written once and never
//! modified. `put` writes a temporary file, syncs it and renames it to its hashed name (an
//! existing name is skipped: same name, same bytes); `get` checks the hash of what it reads.
//!
//! Also here: the binary geometry codec of D3 and the sync calls the atomic save needs
//! (`fsync`, macOS's `F_FULLFSYNC`, `flock`), declared directly against the C library the
//! process already links, so the crate takes no new dependency.
//!
//! SHA-256 is the engine's (`engine/src/sha256.rs`). Measured on `anand`'s largest block
//! before this file was written (RESULTS-stage2.md, "hash speed"): fast enough that a save
//! does not wait on it, so it was kept.

use std::collections::BTreeSet;
use std::fs::{self, File};
use std::io::Write;
use std::path::{Path as FsPath, PathBuf};

use axibridge_engine::sha256::sha256;
use axibridge_engine::Path;

/// A piece's name: the SHA-256 of its bytes.
pub type Hash = [u8; 32];

pub fn hex(h: &Hash) -> String {
    const D: &[u8; 16] = b"0123456789abcdef";
    let mut s = String::with_capacity(64);
    for b in h {
        s.push(D[(b >> 4) as usize] as char);
        s.push(D[(b & 15) as usize] as char);
    }
    s
}

pub fn parse_hex(s: &str) -> Result<Hash, String> {
    let b = s.as_bytes();
    if b.len() != 64 {
        return Err(format!("not a piece name (64 hex digits): '{s}'"));
    }
    let val = |c: u8| -> Result<u8, String> {
        match c {
            b'0'..=b'9' => Ok(c - b'0'),
            b'a'..=b'f' => Ok(c - b'a' + 10),
            _ => Err(format!("not a piece name (lower-case hex): '{s}'")),
        }
    };
    let mut h = [0u8; 32];
    for i in 0..32 {
        h[i] = val(b[2 * i])? << 4 | val(b[2 * i + 1])?;
    }
    Ok(h)
}

pub fn hash(bytes: &[u8]) -> Hash {
    sha256(bytes)
}

/// The extension a piece of an asset or upload keeps: the name's own extension when it is
/// 1-10 ASCII letters or digits, else `bin`. Assets keep theirs so Quick Look opens them
/// (D9); the reader derives it again from the same name, so a reference holds the hash only.
pub fn ext_of(name: &str) -> String {
    let base = name.rsplit('/').next().unwrap_or(name);
    match base.rsplit_once('.') {
        Some((stem, ext)) if !stem.is_empty() && (1..=10).contains(&ext.len()) && ext.bytes().all(|c| c.is_ascii_alphanumeric()) => {
            ext.to_string()
        }
        _ => "bin".to_string(),
    }
}

// -- sync calls --------------------------------------------------------------------------

#[cfg(unix)]
mod sys {
    use std::os::raw::c_int;
    extern "C" {
        pub fn fsync(fd: c_int) -> c_int;
        pub fn fcntl(fd: c_int, cmd: c_int, ...) -> c_int;
        pub fn flock(fd: c_int, op: c_int) -> c_int;
    }
    /// `<sys/fcntl.h>` on macOS.
    #[cfg(target_os = "macos")]
    pub const F_FULLFSYNC: c_int = 51;
    pub const LOCK_EX: c_int = 2;
    pub const LOCK_NB: c_int = 4;
}

/// A plain `fsync`: the file's data handed to the drive. On macOS this does not flush the
/// drive's own cache (that is [`full_sync`]); std's `sync_all` is not used because on Apple
/// platforms it already is the full flush, which costs a cache flush per piece.
pub fn sync(f: &File) -> Result<(), String> {
    #[cfg(unix)]
    {
        use std::os::unix::io::AsRawFd;
        if unsafe { sys::fsync(f.as_raw_fd()) } != 0 {
            return Err(format!("fsync: {}", std::io::Error::last_os_error()));
        }
        Ok(())
    }
    #[cfg(not(unix))]
    f.sync_all().map_err(|e| format!("fsync: {e}"))
}

/// `fcntl(F_FULLFSYNC)` on macOS: everything handed to the drive so far reaches its platter
/// or flash before this returns. A file system that refuses it (some network volumes) gets a
/// plain `fsync`. Elsewhere a plain `fsync`.
pub fn full_sync(f: &File) -> Result<(), String> {
    #[cfg(target_os = "macos")]
    {
        use std::os::unix::io::AsRawFd;
        if unsafe { sys::fcntl(f.as_raw_fd(), sys::F_FULLFSYNC) } == 0 {
            return Ok(());
        }
    }
    sync(f)
}

/// `fsync` of a directory: its entries (a rename into it) reach the drive.
pub fn sync_dir(dir: &FsPath) -> Result<(), String> {
    let f = File::open(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    sync(&f).map_err(|e| format!("{}: {e}", dir.display()))
}

/// `flock(LOCK_EX | LOCK_NB)`: true when taken, false when another open file holds it.
/// Released when the file is closed, including when the process is killed.
pub fn try_lock(f: &File) -> Result<bool, String> {
    #[cfg(unix)]
    {
        use std::os::unix::io::AsRawFd;
        if unsafe { sys::flock(f.as_raw_fd(), sys::LOCK_EX | sys::LOCK_NB) } == 0 {
            return Ok(true);
        }
        let e = std::io::Error::last_os_error();
        if e.kind() == std::io::ErrorKind::WouldBlock {
            return Ok(false);
        }
        Err(format!("lock: {e}"))
    }
    #[cfg(not(unix))]
    {
        let _ = f;
        Ok(true)
    }
}

/// A name no other writer picks: time, process id and a counter, hashed.
pub fn random_name() -> String {
    use std::hash::{BuildHasher, Hasher};
    use std::sync::atomic::{AtomicU64, Ordering};
    static N: AtomicU64 = AtomicU64::new(0);
    let mut h = std::collections::hash_map::RandomState::new().build_hasher();
    h.write_u128(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |t| t.as_nanos()));
    h.write_u32(std::process::id());
    h.write_u64(N.fetch_add(1, Ordering::Relaxed));
    format!("{:016x}", h.finish())
}

// -- the store ---------------------------------------------------------------------------

/// The `pieces/` folder of one package.
pub struct Store {
    dir: PathBuf,
    /// Two-hex-digit folders a rename went into since the last [`Store::flush`].
    touched: BTreeSet<PathBuf>,
    /// Pieces written and skipped (already present), bytes written; `rewritten` counts
    /// pieces that were present with the wrong length and were written again.
    pub written: usize,
    pub skipped: usize,
    pub rewritten: usize,
    pub bytes: u64,
}

impl Store {
    /// The store of the package at `package` (its `pieces/` need not exist yet).
    pub fn new(package: &FsPath) -> Store {
        Store { dir: package.join("pieces"), touched: BTreeSet::new(), written: 0, skipped: 0, rewritten: 0, bytes: 0 }
    }

    pub fn dir(&self) -> &FsPath {
        &self.dir
    }

    pub fn path(&self, h: &Hash, ext: &str) -> PathBuf {
        let name = hex(h);
        self.dir.join(&name[..2]).join(format!("{name}.{ext}"))
    }

    pub fn has(&self, h: &Hash, ext: &str) -> bool {
        self.path(h, ext).is_file()
    }

    /// Stores `bytes` under their hash: a temporary file in `pieces/`, synced, renamed to its
    /// name. A name already present is skipped (pieces are immutable).
    pub fn put(&mut self, bytes: &[u8], ext: &str) -> Result<Hash, String> {
        let h = hash(bytes);
        self.put_hashed(&h, bytes, ext)?;
        Ok(h)
    }

    /// [`Store::put`] with the hash already known (a block's hash is computed once).
    ///
    /// A piece already present is skipped only when its length is right. Its rename followed
    /// a plain `fsync`, so after a power cut the name can be on disk with short or missing
    /// content, and every later save would keep skipping it; such a file is written again
    /// (the same temporary-file-and-rename way, which replaces it atomically).
    pub fn put_hashed(&mut self, h: &Hash, bytes: &[u8], ext: &str) -> Result<(), String> {
        let target = self.path(h, ext);
        if let Ok(meta) = fs::metadata(&target) {
            if meta.is_file() && meta.len() == bytes.len() as u64 {
                self.skipped += 1;
                return Ok(());
            }
            self.rewritten += 1;
        }
        let sub = target.parent().expect("a piece has a folder").to_path_buf();
        fs::create_dir_all(&sub).map_err(|e| format!("{}: {e}", sub.display()))?;
        let tmp = self.dir.join(format!("tmp-{}", random_name()));
        let write = || -> Result<(), String> {
            let mut f = File::create(&tmp).map_err(|e| format!("{}: {e}", tmp.display()))?;
            f.write_all(bytes).map_err(|e| format!("{}: {e}", tmp.display()))?;
            sync(&f)?;
            fs::rename(&tmp, &target).map_err(|e| format!("{}: {e}", target.display()))
        };
        if let Err(e) = write() {
            let _ = fs::remove_file(&tmp);
            return Err(e);
        }
        self.touched.insert(sub);
        self.written += 1;
        self.bytes += bytes.len() as u64;
        Ok(())
    }

    /// The piece's bytes, refused when they no longer hash to their name.
    pub fn get(&self, h: &Hash, ext: &str) -> Result<Vec<u8>, String> {
        let p = self.path(h, ext);
        let bytes = fs::read(&p).map_err(|e| format!("piece {}.{ext}: {e}", hex(h)))?;
        if hash(&bytes) != *h {
            return Err(format!("piece {}.{ext} is damaged: its bytes no longer match its name", hex(h)));
        }
        Ok(bytes)
    }

    /// Whether the piece is present with `len` bytes (a cheaper [`Store::has`] for callers
    /// that know the length without encoding).
    pub fn has_len(&self, h: &Hash, ext: &str, len: u64) -> bool {
        fs::metadata(self.path(h, ext)).is_ok_and(|m| m.is_file() && m.len() == len)
    }

    /// Every folder a piece was renamed into gets an `fsync`, then one full flush of the
    /// drive (D5 step 3): the commit must not reach the disk before the pieces it names.
    pub fn flush(&mut self) -> Result<(), String> {
        for d in &self.touched {
            sync_dir(d)?;
        }
        self.touched.clear();
        if self.dir.is_dir() {
            sync_dir(&self.dir)?;
            let f = File::open(&self.dir).map_err(|e| format!("{}: {e}", self.dir.display()))?;
            full_sync(&f)?;
        }
        Ok(())
    }
}

// -- JSON pieces -------------------------------------------------------------------------

/// A JSON piece: compact `serde_json` text (insertion order kept, so the same value always
/// gives the same bytes and the same name).
pub fn json_bytes(v: &serde_json::Value) -> Vec<u8> {
    serde_json::to_vec(v).expect("a JSON value serialises")
}

pub fn json_of(bytes: &[u8], what: &str) -> Result<serde_json::Value, String> {
    serde_json::from_slice(bytes).map_err(|e| format!("{what}: {e}"))
}

// -- geometry codec (D3) -----------------------------------------------------------------

pub const GEOM_MAGIC: &[u8; 8] = b"AXGEOM\0\x01";
/// `flags` bit 0: body compressed. Reserved; format 1 writes 0 and refuses anything else.
pub const GEOM_COMPRESSED: u32 = 1;

/// Header (magic, flags, n_paths, n_points) and counts, then the `filled` bitset (bit i of
/// byte i / 8 is path i, least significant bit first), then zero bytes until the offset is a
/// multiple of 8, so the coordinates start 8-aligned within the piece; then x, y as raw
/// IEEE-754 f64, little endian. Closure is not stored: first point equal to last.
pub fn encode(paths: &[Path]) -> Result<Vec<u8>, String> {
    let n_points: usize = paths.iter().map(|p| p.points.len()).sum();
    let n = paths.len();
    let bits = n.div_ceil(8);
    let head = 8 + 4 + 8 + 8 + 4 * n + bits;
    let pad = (8 - head % 8) % 8;
    let mut out = Vec::with_capacity(head + pad + 16 * n_points);
    out.extend_from_slice(GEOM_MAGIC);
    out.extend_from_slice(&0u32.to_le_bytes());
    out.extend_from_slice(&(n as u64).to_le_bytes());
    out.extend_from_slice(&(n_points as u64).to_le_bytes());
    for p in paths {
        let c = u32::try_from(p.points.len()).map_err(|_| "a path has more than 2^32 points".to_string())?;
        out.extend_from_slice(&c.to_le_bytes());
    }
    let mut bitset = vec![0u8; bits];
    for (i, p) in paths.iter().enumerate() {
        if p.filled {
            bitset[i / 8] |= 1 << (i % 8);
        }
    }
    out.extend_from_slice(&bitset);
    out.resize(out.len() + pad, 0);
    for p in paths {
        for &(x, y) in &p.points {
            out.extend_from_slice(&x.to_le_bytes());
            out.extend_from_slice(&y.to_le_bytes());
        }
    }
    Ok(out)
}

/// The length [`encode`] gives `paths`, without encoding them.
pub fn encoded_len(paths: &[Path]) -> usize {
    let n = paths.len();
    let head = 28 + 4 * n + n.div_ceil(8);
    head + (8 - head % 8) % 8 + 16 * paths.iter().map(|p| p.points.len()).sum::<usize>()
}

/// The inverse of [`encode`]; every length is checked against the header.
pub fn decode(bytes: &[u8]) -> Result<Vec<Path>, String> {
    let bad = |why: &str| format!("geometry piece: {why}");
    if bytes.len() < 28 || &bytes[..8] != GEOM_MAGIC {
        return Err(bad("not a geometry piece (magic)"));
    }
    let u32_at = |o: usize| u32::from_le_bytes(bytes[o..o + 4].try_into().unwrap());
    let u64_at = |o: usize| u64::from_le_bytes(bytes[o..o + 8].try_into().unwrap());
    let flags = u32_at(8);
    if flags & GEOM_COMPRESSED != 0 {
        return Err(bad("compressed body (not in format 1)"));
    }
    if flags != 0 {
        return Err(bad("unknown flags"));
    }
    let n = usize::try_from(u64_at(12)).map_err(|_| bad("path count"))?;
    let n_points = usize::try_from(u64_at(20)).map_err(|_| bad("point count"))?;
    let bits = n.checked_add(7).ok_or_else(|| bad("path count"))? / 8;
    let head = n.checked_mul(4).and_then(|c| c.checked_add(28 + bits)).ok_or_else(|| bad("path count"))?;
    let pad = (8 - head % 8) % 8;
    let total = n_points.checked_mul(16).and_then(|b| b.checked_add(head + pad)).ok_or_else(|| bad("point count"))?;
    if bytes.len() != total {
        return Err(bad("length does not match its header"));
    }
    let counts: Vec<usize> = (0..n).map(|i| u32_at(28 + 4 * i) as usize).collect();
    if counts.iter().sum::<usize>() != n_points {
        return Err(bad("path lengths do not add up to the point count"));
    }
    let bitset = &bytes[28 + 4 * n..28 + 4 * n + bits];
    let mut xy = bytes[head + pad..].chunks_exact(16);
    let mut paths = Vec::with_capacity(n);
    for (i, &c) in counts.iter().enumerate() {
        let mut points = Vec::with_capacity(c);
        for _ in 0..c {
            let q = xy.next().expect("length checked");
            points.push((f64::from_le_bytes(q[..8].try_into().unwrap()), f64::from_le_bytes(q[8..].try_into().unwrap())));
        }
        paths.push(Path { points, filled: (bitset[i / 8] >> (i % 8)) & 1 == 1 });
    }
    Ok(paths)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample() -> Vec<Path> {
        let mut v = Vec::new();
        for i in 0..11 {
            let pts: Vec<(f64, f64)> = (0..(i % 4 + 1)).map(|k| (k as f64 * 0.1 + i as f64, -0.0 + f64::EPSILON * k as f64)).collect();
            v.push(Path { points: pts, filled: i % 3 == 0 });
        }
        v.push(Path { points: vec![(f64::MAX, f64::MIN_POSITIVE)], filled: true });
        v
    }

    #[test]
    fn codec_round_trip_is_bit_exact() {
        for paths in [Vec::new(), sample()] {
            let bytes = encode(&paths).unwrap();
            assert_eq!(bytes.len(), encoded_len(&paths));
            let back = decode(&bytes).unwrap();
            assert_eq!(back.len(), paths.len());
            for (a, b) in paths.iter().zip(&back) {
                assert_eq!(a.filled, b.filled);
                assert_eq!(a.points.len(), b.points.len());
                for (p, q) in a.points.iter().zip(&b.points) {
                    assert_eq!(p.0.to_bits(), q.0.to_bits());
                    assert_eq!(p.1.to_bits(), q.1.to_bits());
                }
            }
        }
    }

    #[test]
    fn coordinates_start_aligned() {
        for n in 0..20 {
            let paths: Vec<Path> = (0..n).map(|_| Path { points: vec![(1.0, 2.0)], filled: false }).collect();
            let bytes = encode(&paths).unwrap();
            assert_eq!((bytes.len() - 16 * n) % 8, 0, "n = {n}");
        }
    }

    #[test]
    fn decode_refuses_damage() {
        let bytes = encode(&sample()).unwrap();
        assert!(decode(&bytes[..bytes.len() - 1]).is_err());
        let mut b = bytes.clone();
        b[8] = 1;
        assert!(decode(&b).unwrap_err().contains("compressed"));
        let mut b = bytes.clone();
        b[0] = b'x';
        assert!(decode(&b).is_err());
    }

    #[test]
    fn store_names_by_hash_and_checks_reads() {
        let dir = std::env::temp_dir().join(format!("axdoc-pieces-test-{}", random_name()));
        let mut s = Store::new(&dir);
        let h = s.put(b"hello", "json").unwrap();
        assert_eq!(hex(&h), "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824");
        assert_eq!(s.put(b"hello", "json").unwrap(), h);
        assert_eq!((s.written, s.skipped), (1, 1));
        s.flush().unwrap();
        assert_eq!(s.get(&h, "json").unwrap(), b"hello");
        fs::write(s.path(&h, "json"), b"hellO").unwrap();
        assert!(s.get(&h, "json").unwrap_err().contains("damaged"));
        assert_eq!(parse_hex(&hex(&h)).unwrap(), h);
        assert!(fs::read_dir(s.dir()).unwrap().all(|e| !e.unwrap().file_name().to_string_lossy().starts_with("tmp-")));
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_short_piece_left_by_a_power_cut_is_written_again() {
        let dir = std::env::temp_dir().join(format!("axdoc-pieces-short-{}", random_name()));
        let mut s = Store::new(&dir);
        let h = s.put(b"0123456789", "geom").unwrap();
        // What a power cut after the rename can leave: the name, with its content cut short.
        fs::write(s.path(&h, "geom"), b"01234").unwrap();
        let mut again = Store::new(&dir);
        assert_eq!(again.put(b"0123456789", "geom").unwrap(), h);
        assert_eq!((again.written, again.skipped, again.rewritten), (1, 0, 1));
        assert_eq!(again.get(&h, "geom").unwrap(), b"0123456789");
        // An empty file with the name, likewise.
        fs::write(s.path(&h, "geom"), b"").unwrap();
        let mut third = Store::new(&dir);
        third.put(b"0123456789", "geom").unwrap();
        assert_eq!(third.rewritten, 1);
        // The right length is trusted (a full check is `verify`'s job).
        let mut fourth = Store::new(&dir);
        fourth.put(b"0123456789", "geom").unwrap();
        assert_eq!((fourth.written, fourth.skipped), (0, 1));
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn extensions() {
        assert_eq!(ext_of("clip#0001.jpg"), "jpg");
        assert_eq!(ext_of("sources/upload-a.svg"), "svg");
        assert_eq!(ext_of("noext"), "bin");
        assert_eq!(ext_of(".hidden"), "bin");
        assert_eq!(ext_of("a.we ird"), "bin");
    }
}
