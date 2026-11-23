//! The compositor's memo (`compose.py`'s shaped cache + `OcclusionCache`),
//! held by a [`crate::compose::Resolver`] across resolves.
//!
//! Python keys geometry by object IDENTITY (`id(list)`, kept sound by strong
//! references, because its lists are replaced wholesale on every change).
//! Here geometry is keyed by CONTENT: a 128-bit hash of every path's
//! `filled` flag, length and coordinate bits ([`hash_paths`]). That is at least
//! as strict (equal content, equal result: modules are pure) and needs no
//! identity discipline from the caller. Everything else in a key is what
//! Python puts in its keys (`_shape_key`, the mask / union / clip keys), plus
//! the resolve's [`crate::context::Exactness`] (and the retrace policy) where
//! a Fast route can change the result.
//!
//! Memory: one byte budget over every entry, least-recently-used eviction
//! (Python uses per-kind point budgets with LRU; one budget is simpler and
//! bounds the same thing). An entry's size is an estimate: 16 bytes per
//! coordinate plus per-path overhead; GEOS geometries count their coordinates
//! twice (GEOS keeps its own envelope, sequence and node overhead).

use std::collections::HashMap;
use std::sync::Arc;

use crate::geom::Path;

/// A 128-bit content hash (two independent 64-bit multiply-xorshift lanes,
/// murmur3's `fmix64` finaliser). Not cryptographic: the inputs are the
/// owner's own geometry, not an adversary's; 2^-128 per pair is the risk.
#[derive(Clone)]
pub struct Hasher128 {
    a: u64,
    b: u64,
    n: u64,
}

const P1: u64 = 0x9E37_79B9_7F4A_7C15;
const P2: u64 = 0xC2B2_AE3D_27D4_EB4F;
const P3: u64 = 0x1656_67B1_9E37_79F9;
const P4: u64 = 0x85EB_CA77_C2B2_AE63;

fn fmix(mut k: u64) -> u64 {
    k ^= k >> 33;
    k = k.wrapping_mul(0xff51_afd7_ed55_8ccd);
    k ^= k >> 33;
    k = k.wrapping_mul(0xc4ce_b9fe_1a85_ec53);
    k ^= k >> 33;
    k
}

impl Default for Hasher128 {
    fn default() -> Self {
        Hasher128 { a: 0x243F_6A88_85A3_08D3, b: 0x1319_8A2E_0370_7344, n: 0 }
    }
}

impl Hasher128 {
    pub fn new() -> Self {
        Self::default()
    }
    #[inline]
    pub fn u64(&mut self, w: u64) -> &mut Self {
        self.a = (self.a ^ w.wrapping_mul(P1)).rotate_left(31).wrapping_mul(P2);
        self.b = (self.b ^ w.wrapping_mul(P3)).rotate_left(27).wrapping_mul(P4).wrapping_add(self.a);
        self.n += 1;
        self
    }
    pub fn f64(&mut self, x: f64) -> &mut Self {
        self.u64(x.to_bits())
    }
    pub fn bytes(&mut self, s: &[u8]) -> &mut Self {
        self.u64(s.len() as u64);
        for c in s.chunks(8) {
            let mut b = [0u8; 8];
            b[..c.len()].copy_from_slice(c);
            self.u64(u64::from_le_bytes(b));
        }
        self
    }
    pub fn str(&mut self, s: &str) -> &mut Self {
        self.bytes(s.as_bytes())
    }
    pub fn key(&mut self, k: Key) -> &mut Self {
        self.u64(k.0 as u64).u64((k.0 >> 64) as u64)
    }
    pub fn finish(&self) -> Key {
        let a = fmix(self.a ^ self.n);
        let b = fmix(self.b.wrapping_add(a));
        Key(((b as u128) << 64) | a as u128)
    }
}

/// A content key.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct Key(pub u128);

/// The content hash of a path list (order, `filled`, lengths, coordinate bits).
pub fn hash_paths(paths: &[Path]) -> Key {
    let mut h = Hasher128::new();
    h.u64(paths.len() as u64);
    for p in paths {
        h.u64(((p.points.len() as u64) << 1) | p.filled as u64);
        for &(x, y) in &p.points {
            h.f64(x).f64(y);
        }
    }
    h.finish()
}

/// bytes an entry of these paths holds (estimate)
pub fn paths_bytes(paths: &[Path]) -> usize {
    paths.iter().map(|p| 48 + 16 * p.points.len()).sum::<usize>() + 64
}

/// Hits and misses of one kind of entry.
#[derive(Clone, Copy, Debug, Default)]
pub struct Counts {
    pub hits: u64,
    pub misses: u64,
}

/// Per-kind counters (since the Resolver was made or last cleared).
#[derive(Clone, Copy, Debug, Default)]
pub struct Stats {
    pub shaped: Counts,
    pub masks: Counts,
    pub unions: Counts,
    pub clips: Counts,
    pub tweens: Counts,
    pub entries: usize,
    pub bytes: usize,
    pub evicted: u64,
}

/// What kind of entry a key names (one namespace per kind).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Kind {
    Shaped,
    Mask,
    Union,
    Clip,
    /// a tween layer's materialised geometry (`tween::materialize_all_memo`)
    Tween,
}

struct Entry<V> {
    value: V,
    bytes: usize,
    stamp: u64,
}

/// One LRU store over every kind, bounded by `budget` bytes.
pub struct Store<V: Clone> {
    map: HashMap<(Kind, Key), Entry<V>>,
    clock: u64,
    bytes: usize,
    pub budget: usize,
    pub stats: Stats,
}

impl<V: Clone> Store<V> {
    pub fn new(budget: usize) -> Self {
        Store { map: HashMap::new(), clock: 0, bytes: 0, budget, stats: Stats::default() }
    }

    fn counts(&mut self, k: Kind) -> &mut Counts {
        match k {
            Kind::Shaped => &mut self.stats.shaped,
            Kind::Mask => &mut self.stats.masks,
            Kind::Union => &mut self.stats.unions,
            Kind::Clip => &mut self.stats.clips,
            Kind::Tween => &mut self.stats.tweens,
        }
    }

    pub fn get(&mut self, kind: Kind, key: Key) -> Option<V> {
        self.clock += 1;
        let clock = self.clock;
        let hit = self.map.get_mut(&(kind, key)).map(|e| {
            e.stamp = clock;
            e.value.clone()
        });
        if hit.is_some() { self.counts(kind).hits += 1 } else { self.counts(kind).misses += 1 }
        hit
    }

    pub fn put(&mut self, kind: Kind, key: Key, value: V, bytes: usize) {
        self.clock += 1;
        if let Some(old) = self.map.insert((kind, key), Entry { value, bytes, stamp: self.clock }) {
            self.bytes -= old.bytes;
        }
        self.bytes += bytes;
        self.evict(Some((kind, key)));
    }

    /// LRU eviction down to the budget; `protect` (the entry just made) stays
    /// even when it alone exceeds the budget, as Python's `_evict_shaped` does.
    fn evict(&mut self, protect: Option<(Kind, Key)>) {
        while self.bytes > self.budget && self.map.len() > 1 {
            let victim = self.map.iter().filter(|(k, _)| Some(**k) != protect)
                .min_by_key(|(_, e)| e.stamp).map(|(k, _)| *k);
            let Some(v) = victim else { break };
            let e = self.map.remove(&v).unwrap();
            self.bytes -= e.bytes;
            self.stats.evicted += 1;
        }
        self.stats.entries = self.map.len();
        self.stats.bytes = self.bytes;
    }

    pub fn set_budget(&mut self, budget: usize) {
        self.budget = budget;
        self.evict(None);
    }

    pub fn clear(&mut self) {
        self.map.clear();
        self.bytes = 0;
        self.stats = Stats::default();
    }
}

/// A shaped layer (or a clip result): the paths and their content hash.
#[derive(Clone)]
pub struct Hashed {
    pub paths: Arc<Vec<Path>>,
    pub key: Key,
}

impl Hashed {
    pub fn new(paths: Vec<Path>) -> Self {
        let key = hash_paths(&paths);
        Hashed { paths: Arc::new(paths), key }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn content_keys() {
        let a = vec![Path::open(vec![(0.0, 0.0), (1.0, 1.0)])];
        let mut b = a.clone();
        assert_eq!(hash_paths(&a), hash_paths(&b));
        b[0].filled = true;
        assert_ne!(hash_paths(&a), hash_paths(&b));
        let c = vec![Path::open(vec![(0.0, 0.0)]), Path::open(vec![(1.0, 1.0)])];
        assert_ne!(hash_paths(&a), hash_paths(&c));
        assert_ne!(hash_paths(&[Path::open(vec![(0.0, 0.0)])]), hash_paths(&[Path::open(vec![(-0.0, 0.0)])]));
    }

    #[test]
    fn lru_budget() {
        let mut s: Store<u32> = Store::new(100);
        s.put(Kind::Mask, Key(1), 1, 60);
        s.put(Kind::Mask, Key(2), 2, 30);
        assert_eq!(s.get(Kind::Mask, Key(1)), Some(1));
        s.put(Kind::Mask, Key(3), 3, 30); // over budget: 2 is the least recently used
        assert_eq!(s.get(Kind::Mask, Key(2)), None);
        assert_eq!(s.get(Kind::Mask, Key(1)), Some(1));
        assert_eq!(s.stats.evicted, 1);
    }
}
