//! The frozen data, read in place: Gesture Studies' content-addressed library
//! (`_gesture_studies/library/`, `frozen_library.py` + the kit's `library.py`) and the Hand Drift
//! engine's own hands (`_hand_drift/hands/`, `hands.py`). Nothing is re-encoded; a kept layer's
//! pins choose the hash folder exactly as `FrozenLibrary.hash_of` does.

use std::collections::{BTreeMap, HashMap};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, OnceLock};

use serde_json::Value;

use crate::geom::Pt;

use super::handdrift::{tok_of, Grammar, Kind, Scale, Table, Tok};
use super::npz::{read_json_cached, read_json_gz, read_npz, Array};

/// `_hand_drift/hands.py`: the engine's own hand ids and tempo ids.
pub const HAND_IDS: [&str; 8] = ["matisse", "hokusai", "ingres", "shikasta", "nastaliq", "marden", "lichtenberg", "bubble"];
pub const TIMING_IDS: [&str; 6] = ["staccato", "levitation", "fluidity", "particles", "cmu_49_10", "cmu_55_mantis"];

const P7: f64 = 10_000_000.0;
const P5: f64 = 100_000.0;

/// Where the frozen data lives: `axibridge/sources` of a checkout.
#[derive(Clone, Debug)]
pub struct Data {
    pub sources: PathBuf,
}

impl Data {
    /// `AXENGINE_GESTURE_ROOT` (the `axibridge/sources` folder), else this crate's checkout.
    pub fn locate() -> Data {
        let sources = std::env::var_os("AXENGINE_GESTURE_ROOT").map(PathBuf::from).unwrap_or_else(|| {
            Path::new(env!("CARGO_MANIFEST_DIR")).join("../../axibridge/sources")
        });
        Data { sources }
    }

    pub fn library_root(&self) -> PathBuf {
        self.sources.join("_gesture_studies").join("library")
    }

    pub fn hands_dir(&self) -> PathBuf {
        self.sources.join("_hand_drift").join("hands")
    }

    /// `kit/FROZEN.json`'s `frozen_from` (the research commit in the source tag).
    pub fn kit_frozen_from(&self) -> Result<String, String> {
        let v = read_json_cached(&self.sources.join("_gesture_studies/kit/FROZEN.json"))?;
        v["frozen_from"].as_str().map(str::to_string).ok_or_else(|| "FROZEN.json: no frozen_from".into())
    }
}

fn hash_ok(s: &str) -> bool {
    s.len() == 12 && s.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
}

/// `FrozenLibrary(snapshot_id, pins)`.
pub struct FrozenLibrary {
    pub root: PathBuf,
    pub snapshot_id: String,
    entries: BTreeMap<String, BTreeMap<String, String>>,
    pins: HashMap<(String, String), String>,
    withdrawn: Vec<String>,
    generative: Mutex<HashMap<String, Vec<String>>>,
    /// the `river_stems` ids a run loaded (`sheet.meta["library"]`'s river stems, sorted)
    pub used_stems: Mutex<std::collections::BTreeSet<String>>,
}

impl FrozenLibrary {
    pub fn open(data: &Data, snapshot: Option<&str>, pins: &[(String, String, String)]) -> Result<FrozenLibrary, String> {
        let root = data.library_root();
        let index = read_json_cached(&root.join("index.json"))?;
        let sid = match snapshot {
            Some(s) => s.to_string(),
            None => index["current"].as_str().ok_or("library index: no current")?.to_string(),
        };
        if !hash_ok(&sid) {
            return Err(format!("library snapshot id {sid:?} is malformed"));
        }
        let p = root.join("snapshots").join(format!("{sid}.json"));
        if !p.exists() {
            return Err(format!("library snapshot {sid} is not in this app's frozen library"));
        }
        let snap = read_json_cached(&p)?;
        let mut entries = BTreeMap::new();
        if let Some(m) = snap["entries"].as_object() {
            for (kind, ids) in m {
                let mut e = BTreeMap::new();
                if let Some(ids) = ids.as_object() {
                    for (id, h) in ids {
                        e.insert(id.clone(), h.as_str().unwrap_or("").to_string());
                    }
                }
                entries.insert(kind.clone(), e);
            }
        }
        let mut pm = HashMap::new();
        for (kind, id, h) in pins {
            pm.insert((kind.clone(), id.clone()), h.clone());
        }
        for ((kind, id), h) in &pm {
            if !hash_ok(h) || !root.join(kind).join(id).join(h).join("entry.json").exists() {
                return Err(format!("pinned library entry {kind}/{id}@{h} is not in the frozen library"));
            }
        }
        let withdrawn = index["withdrawn"].as_array().map(|a| a.iter().filter_map(|v| v.as_str().map(str::to_string)).collect())
            .unwrap_or_default();
        Ok(FrozenLibrary { root, snapshot_id: sid, entries, pins: pm, withdrawn, generative: Mutex::new(HashMap::new()),
                           used_stems: Mutex::new(Default::default()) })
    }

    /// `ids(kind)`: the snapshot's ids, sorted.
    pub fn ids(&self, kind: &str) -> Vec<String> {
        self.entries.get(kind).map(|m| m.keys().cloned().collect()).unwrap_or_default()
    }

    pub fn hash_of(&self, kind: &str, id: &str) -> Option<String> {
        self.pins.get(&(kind.to_string(), id.to_string())).cloned()
            .or_else(|| self.entries.get(kind).and_then(|m| m.get(id)).cloned())
    }

    pub fn folder(&self, kind: &str, id: &str) -> PathBuf {
        match self.hash_of(kind, id) {
            Some(h) if !h.is_empty() => self.root.join(kind).join(id).join(h),
            _ => self.root.join(kind).join(id).join("_missing"),
        }
    }

    pub fn has(&self, kind: &str, id: &str) -> bool {
        self.folder(kind, id).join("entry.json").exists()
    }

    /// `Library.entry(kind, id)`.
    pub fn entry(&self, kind: &str, id: &str) -> Result<Value, String> {
        let p = self.folder(kind, id).join("entry.json");
        if !p.exists() {
            return Err(format!("no library entry {kind}/{id}; {kind} entries: {:?}", self.ids(kind)));
        }
        let e = (*read_json_cached(&p)?).clone();
        for k in ["id", "kind", "label", "version", "created", "provenance", "policy", "notes", "files", "size_bytes"] {
            if e.get(k).is_none() {
                return Err(format!("library entry {kind}/{id} lacks {k}"));
            }
        }
        Ok(e)
    }

    pub fn withdrawn(&self, kind: &str, id: &str) -> bool {
        self.withdrawn.iter().any(|w| *w == format!("{kind}/{id}"))
    }

    /// `FrozenLibrary.check(entry, "generate")` + `Library.check`.
    pub fn check_generate(&self, e: &Value) -> Result<(), String> {
        let kind = e["kind"].as_str().unwrap_or("");
        let id = e["id"].as_str().unwrap_or("");
        let tag = format!("{kind}/{id}");
        if self.withdrawn(kind, id) {
            return Err(format!("{tag} was withdrawn from generation by a later freeze (the research made it measure-only)"));
        }
        let policy = e["policy"].as_str().unwrap_or("");
        if policy != "generative" && policy != "measure-only" {
            return Err(format!("{tag}: unknown policy {policy:?} (treated as restricted)"));
        }
        if policy == "measure-only" {
            return Err(format!("{tag} is measure-only: statistics yes, generation never"));
        }
        if let Some(corpus) = e["provenance"]["corpus"].as_str().filter(|c| !c.is_empty()) {
            if self.has("corpus", corpus) {
                let ce = self.entry("corpus", corpus)?;
                if ce["policy"].as_str() == Some("measure-only") {
                    let sheets: Vec<String> = e["provenance"]["training_sheets"].as_array().map(|a| {
                        a.iter().filter_map(|s| s.as_str()).map(|s| s.split('#').next().unwrap_or("").to_string()).collect()
                    }).unwrap_or_default();
                    let allow: Vec<&str> = ce["generative_items"].as_array()
                        .map(|a| a.iter().filter_map(|v| v.as_str()).collect()).unwrap_or_default();
                    let bad = sheets.iter().any(|s| !allow.contains(&s.as_str()));
                    if bad || sheets.is_empty() {
                        return Err(format!("{tag} was learned from measure-only sheets of corpus {corpus}"));
                    }
                }
            }
        }
        Ok(())
    }

    /// `studies.library_ids(lib, kind)`: generative, not withdrawn, in this snapshot.
    pub fn generative_ids(&self, kind: &str) -> Result<Vec<String>, String> {
        if let Some(v) = self.generative.lock().unwrap().get(kind) {
            return Ok(v.clone());
        }
        let mut out = Vec::new();
        for id in self.ids(kind) {
            if self.withdrawn(kind, &id) {
                continue;
            }
            if self.entry(kind, &id)?["policy"].as_str() == Some("generative") {
                out.push(id);
            }
        }
        self.generative.lock().unwrap().insert(kind.to_string(), out.clone());
        Ok(out)
    }
}

fn floats(a: &Array, scale: Option<f64>) -> Vec<f64> {
    match scale {
        Some(s) => a.data.iter().map(|v| v / s).collect(),
        None => a.data.clone(),
    }
}

fn kinds_of(a: &Array) -> Result<Vec<Kind>, String> {
    a.data.iter().map(|&c| Kind::from_nx(c)).collect()
}

fn rows_of(par: &[f64], nx: &[Kind]) -> Vec<Vec<f64>> {
    nx.iter().enumerate().map(|(i, &k)| {
        let r = &par[3 * i..3 * i + 3];
        if k == Kind::Corner { vec![r[0]] } else { r.to_vec() }
    }).collect()
}

/// `_derive_trans(nx, par, sid)`.
fn derive_trans(nx: &[Kind], par: &[Vec<f64>], sid: &[i64]) -> (Vec<Kind>, Vec<Kind>, Vec<Vec<f64>>, Vec<Vec<f64>>) {
    let (mut p1, mut p2, mut f1, mut f2) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
    for i in 0..nx.len() {
        if i >= 1 && sid[i - 1] == sid[i] {
            p1.push(nx[i - 1]);
            f1.push(par[i - 1].clone());
            if i >= 2 && sid[i - 2] == sid[i] {
                p2.push(nx[i - 2]);
                f2.push(par[i - 2].clone());
            } else {
                p2.push(Kind::Start);
                f2.push(Vec::new());
            }
        } else {
            p1.push(Kind::Start);
            f1.push(Vec::new());
            p2.push(Kind::Start);
            f2.push(Vec::new());
        }
    }
    (p1, p2, f1, f2)
}

fn scale_of(v: &Value) -> Result<Scale, String> {
    let g = |k: &str| v[k].as_f64().ok_or_else(|| format!("hand scale lacks {k}"));
    Ok(Scale { angle: g("angle")?, logl: g("logl")?, ak: g("ak")? })
}

fn spread_of(v: &Value) -> [f64; 5] {
    let mut s = [0.0; 5];
    for (slot, k) in [(1usize, "line"), (2, "arc"), (3, "clothoid"), (4, "corner")] {
        if let Some(x) = v.get(k).and_then(Value::as_f64) {
            s[slot] = x;
        }
    }
    s
}

fn slot_of(k: Kind) -> usize {
    k as usize
}

/// `hands._grammar_from_arrays(name, arrays, scale, spread)` for the engine's own hands.
fn engine_hand(dir: &Path, name: &str) -> Result<Grammar, String> {
    let cat = read_json_cached(&dir.join("hands.json"))?;
    let meta = &cat["hands"][name];
    let a = read_npz(&dir.join(format!("{name}.npz")))?;
    let get = |k: &str| a.get(k).ok_or_else(|| format!("{name}.npz lacks {k}"));
    let nx = kinds_of(get("nx")?)?;
    let par = rows_of(&floats(get("par")?, Some(P7)), &nx);
    let sid: Vec<i64> = get("sid")?.data.iter().map(|&v| v as i64).collect();
    let (p1, p2, f1, f2) = derive_trans(&nx, &par, &sid);
    let mut kp: [Vec<Vec<f64>>; 5] = Default::default();
    for ((k, row), s) in nx.iter().zip(&par).zip(&sid) {
        if s % 2 == 0 {
            kp[slot_of(*k)].push(row.clone());
        }
    }
    let t = Table { p1, p2, f1, f2, nx, par, rem: floats(get("rem")?, Some(P7)), u: floats(get("u")?, Some(P5)), sid };
    Ok(Grammar::new(name, t, floats(get("stroke_lengths")?, Some(P7)), scale_of(&meta["scale"])?, spread_of(&meta["spread"]), kp))
}

fn kinds_json(v: &Value) -> Result<Vec<Kind>, String> {
    v.as_array().ok_or("trans column is not a list")?.iter()
        .map(|s| Kind::parse(s.as_str().ok_or("token kind is not a string")?)).collect()
}

fn rows_json(v: &Value) -> Result<Vec<Vec<f64>>, String> {
    v.as_array().ok_or("trans column is not a list")?.iter()
        .map(|r| r.as_array().ok_or("a row is not a list".to_string())
            .map(|r| r.iter().map(|x| x.as_f64().unwrap_or(f64::NAN)).collect()))
        .collect()
}

/// `engine._hd_grammar(lib, name)`: a library hand in the Hand Drift engine's grammar form
/// (`decode_hand_json` + the per-kind params of its training strokes).
fn library_hand(lib: &FrozenLibrary, name: &str) -> Result<Grammar, String> {
    let e = lib.entry("hand", name)?;
    lib.check_generate(&e)?;
    let folder = lib.folder("hand", name);
    let a = read_npz(&folder.join(e["files"]["tables"].as_str().ok_or("entry: files.tables")?))?;
    let sheet = read_json_gz(&folder.join(e["files"]["sheet"].as_str().ok_or("entry: files.sheet")?))?;
    let enc = &sheet["_enc"];
    let sc = |k: &str| enc.get(k).and_then(Value::as_f64);
    let get = |k: &str| a.get(k).ok_or_else(|| format!("{name} tables lack {k}"));
    let nx = kinds_of(get("nx")?)?;
    let par = rows_of(&floats(get("par")?, sc("par")), &nx);
    let sid: Vec<i64> = get("sid")?.data.iter().map(|&v| v as i64).collect();
    let (p1, p2, f1, f2) = match sheet.get("_trans_ctx").filter(|v| !v.is_null()) {
        Some(c) => (kinds_json(&c["p1"])?, kinds_json(&c["p2"])?, rows_json(&c["f1"])?, rows_json(&c["f2"])?),
        None => derive_trans(&nx, &par, &sid),
    };
    // training strokes: `_strokes` verbatim, else the even-sid records grouped by stroke
    let mut kp: [Vec<Vec<f64>>; 5] = Default::default();
    let mut strokes: Vec<Vec<Tok>> = Vec::new();
    match sheet.get("_strokes").filter(|v| !v.is_null()) {
        Some(st) => {
            for toks in st.as_array().ok_or("_strokes")? {
                let mut one = Vec::new();
                for t in toks.as_array().ok_or("_strokes")? {
                    let t = t.as_array().ok_or("_strokes")?;
                    let k = Kind::parse(t[0].as_str().ok_or("_strokes kind")?)?;
                    let row: Vec<f64> = t[1..].iter().map(|x| x.as_f64().unwrap_or(f64::NAN)).collect();
                    one.push(tok_of(k, &row));
                    kp[slot_of(k)].push(row);
                }
                strokes.push(one);
            }
        }
        None => {
            let n = sheet["_n_strokes"].as_u64().unwrap_or(0) as usize;
            let mut rec: BTreeMap<i64, Vec<(Kind, Vec<f64>)>> = BTreeMap::new();
            for ((k, row), s) in nx.iter().zip(&par).zip(&sid) {
                if s % 2 == 0 {
                    rec.entry(s / 2).or_default().push((*k, row.clone()));
                }
            }
            for i in 0..n as i64 {
                let mut one = Vec::new();
                for (k, row) in rec.get(&i).map(Vec::as_slice).unwrap_or(&[]) {
                    one.push(tok_of(*k, row));
                    kp[slot_of(*k)].push(row.clone());
                }
                strokes.push(one);
            }
        }
    }
    let t = Table { p1, p2, f1, f2, nx, par, rem: floats(get("rem")?, sc("rem")), u: floats(get("u")?, sc("u")), sid };
    let lengths = floats(get("stroke_lengths")?, sc("stroke_lengths"));
    let mut g = Grammar::new(name, t, lengths, scale_of(&sheet["scale"])?, spread_of(&sheet["spread"]), kp);
    g.strokes = strokes;
    Ok(g)
}

type Memo = Mutex<HashMap<String, Arc<Grammar>>>;

fn memo() -> &'static Memo {
    static M: OnceLock<Memo> = OnceLock::new();
    M.get_or_init(|| Mutex::new(HashMap::new()))
}

/// `run_hand_drift`'s `load_hand`: the engine's own hand when it has one, else the library's
/// (through the policy gate), cached per process by (root, id, content hash).
pub fn load_hand(data: &Data, lib: &FrozenLibrary, name: &str) -> Result<Arc<Grammar>, String> {
    let key = if HAND_IDS.contains(&name) {
        format!("{}|engine|{name}", data.hands_dir().display())
    } else {
        // the policy gate runs on every load, as Python's `lib.check` does before its cache
        let e = lib.entry("hand", name)?;
        lib.check_generate(&e)?;
        format!("{}|lib|{name}|{}", lib.root.display(), lib.hash_of("hand", name).unwrap_or_default())
    };
    if let Some(g) = memo().lock().unwrap().get(&key) {
        return Ok(g.clone());
    }
    let g = Arc::new(if HAND_IDS.contains(&name) { engine_hand(&data.hands_dir(), name)? } else { library_hand(lib, name)? });
    Ok(memo().lock().unwrap().entry(key).or_insert(g).clone())
}

/// The kit's `ctx.use("hand", id)` (`FrozenLibrary.load`): always the library's entry, through the
/// policy gate, even for an id the Hand Drift engine also has; cached as [`load_hand`] caches it.
pub fn load_library_hand(lib: &FrozenLibrary, name: &str) -> Result<Arc<Grammar>, String> {
    let e = lib.entry("hand", name)?;
    lib.check_generate(&e)?;
    let key = format!("{}|lib|{name}|{}", lib.root.display(), lib.hash_of("hand", name).unwrap_or_default());
    if let Some(g) = memo().lock().unwrap().get(&key) {
        return Ok(g.clone());
    }
    let g = Arc::new(library_hand(lib, name)?);
    Ok(memo().lock().unwrap().entry(key).or_insert(g).clone())
}

type TimingMemo = Mutex<HashMap<String, Arc<super::prosody::Timing>>>;

fn timing_memo() -> &'static TimingMemo {
    static M: OnceLock<TimingMemo> = OnceLock::new();
    M.get_or_init(|| Mutex::new(HashMap::new()))
}

/// `run_hand_drift`'s `load_timing`: the engine's own tempo (`hands.load_timing`: `timing.npz`,
/// `t = arange(n) / fps`) when it has one, else the library's (`engine._hd_timing`).
/// The kit's `ctx.use("tempo", id)`: always the library entry (`library.decode_tempo`).
pub fn load_library_tempo(lib: &FrozenLibrary, name: &str) -> Result<Arc<super::prosody::Timing>, String> {
    let e = lib.entry("tempo", name)?;
    lib.check_generate(&e)?;
    let key = format!("{}|lib|{name}|{}", lib.root.display(), lib.hash_of("tempo", name).unwrap_or_default());
    if let Some(t) = timing_memo().lock().unwrap().get(&key) {
        return Ok(t.clone());
    }
    let folder = lib.folder("tempo", name);
    let a = read_npz(&folder.join(e["files"]["profile"].as_str().ok_or("entry: files.profile")?))?;
    let get = |k: &str| a.get(k).map(|x| x.data.clone()).ok_or_else(|| format!("tempo lacks {k}"));
    let t = get("t")?;
    let fps = 1.0 / (t[1] - t[0]);
    let t = Arc::new(super::prosody::Timing { speed: get("speed")?, phi: get("phi")?, jitter: get("jitter")?, t, fps });
    Ok(timing_memo().lock().unwrap().entry(key).or_insert(t).clone())
}

pub fn load_timing(data: &Data, lib: &FrozenLibrary, name: &str) -> Result<Arc<super::prosody::Timing>, String> {
    let own = TIMING_IDS.contains(&name);
    let key = if own {
        format!("{}|engine|{name}", data.hands_dir().display())
    } else {
        let e = lib.entry("tempo", name)?;
        lib.check_generate(&e)?;
        format!("{}|lib|{name}|{}", lib.root.display(), lib.hash_of("tempo", name).unwrap_or_default())
    };
    if let Some(t) = timing_memo().lock().unwrap().get(&key) {
        return Ok(t.clone());
    }
    let t = if own {
        let dir = data.hands_dir();
        let cat = read_json_cached(&dir.join("hands.json"))?;
        let fps = cat["timing"][name]["fps"].as_f64().ok_or("hands.json: timing fps")?;
        let a = read_npz(&dir.join("timing.npz"))?;
        let get = |k: String| a.get(&k).map(|x| x.data.clone()).ok_or_else(|| format!("timing.npz lacks {k}"));
        let speed = get(format!("{name}_speed"))?;
        let t: Vec<f64> = (0..speed.len()).map(|i| i as f64 / fps).collect();
        super::prosody::Timing { t, speed, phi: get(format!("{name}_phi"))?, jitter: get(format!("{name}_jitter"))?, fps }
    } else {
        let e = lib.entry("tempo", name)?;
        let folder = lib.folder("tempo", name);
        let a = read_npz(&folder.join(e["files"]["profile"].as_str().ok_or("entry: files.profile")?))?;
        let get = |k: &str| a.get(k).map(|x| x.data.clone()).ok_or_else(|| format!("tempo lacks {k}"));
        let t = get("t")?;
        // engine._hd_timing: `getattr(tm, "fps")` is Timing.fps = 1 / (t[1] - t[0])
        let fps = 1.0 / (t[1] - t[0]);
        super::prosody::Timing { speed: get("speed")?, phi: get("phi")?, jitter: get("jitter")?, t, fps }
    };
    let t = Arc::new(t);
    Ok(timing_memo().lock().unwrap().entry(key).or_insert(t).clone())
}

/// A frozen `river_stems` entry (`arrangers_oehlen_found._load_river_stems`): the stem count per
/// tile, and per (tile, rank) (GRWL segment, channel width in metres, points in metres).
pub struct RiverStems {
    pub n: HashMap<String, i64>,
    pub stems: HashMap<(String, i64), (i64, f64, Vec<Pt>)>,
}

type StemMemo = Mutex<HashMap<String, Arc<RiverStems>>>;

fn stem_memo() -> &'static StemMemo {
    static M: OnceLock<StemMemo> = OnceLock::new();
    M.get_or_init(|| Mutex::new(HashMap::new()))
}

/// `ctx.use("river_stems", id)`: through the policy gate, memoised per pinned hash.
pub fn load_river_stems(lib: &FrozenLibrary, name: &str) -> Result<Arc<RiverStems>, String> {
    let e = lib.entry("river_stems", name)?;
    lib.check_generate(&e)?;
    lib.used_stems.lock().unwrap().insert(name.to_string());
    let key = format!("{}|{name}|{}", lib.root.display(), lib.hash_of("river_stems", name).unwrap_or_default());
    if let Some(t) = stem_memo().lock().unwrap().get(&key) {
        return Ok(t.clone());
    }
    let folder = lib.folder("river_stems", name);
    let z = read_npz(&folder.join(e["files"]["stems"].as_str().ok_or("entry: files.stems")?))?;
    let meta = &e["stems"];
    let n = meta["n_stems"].as_object().ok_or("entry: stems.n_stems")?.iter()
        .map(|(t, k)| (t.clone(), k.as_i64().unwrap_or(0))).collect();
    let mut stems = HashMap::new();
    for s in meta["frozen"].as_array().ok_or("entry: stems.frozen")? {
        let a = z.get(s["array"].as_str().unwrap_or("")).ok_or("river_stems: a missing array")?;
        let pts = a.data.chunks(2).map(|c| (c[0], c[1])).collect();
        stems.insert((s["tile"].as_str().unwrap_or("").to_string(), s["rank"].as_i64().unwrap_or(0)),
                     (s["segment"].as_i64().unwrap_or(0), s["channel_w_m"].as_f64().unwrap_or(0.0), pts));
    }
    let t = Arc::new(RiverStems { n, stems });
    Ok(stem_memo().lock().unwrap().entry(key).or_insert(t).clone())
}
