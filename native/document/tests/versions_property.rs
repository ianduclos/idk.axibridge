//! The property test of DOCUMENT.md L task 5: seeded random sequences of edit, undo, redo,
//! save, keep version, restore version, recovery point, restore, discard and reopen, on one
//! package. After every save:
//!
//! * `verify` passes, with no unreferenced piece and no stray temporary file (garbage
//!   collection ran and swept everything nothing reaches, and nothing else);
//! * every state the versions index names (undo, redo, the dated list, the snapshots) reads
//!   back equal to what was recorded in memory when it was written;
//!
//! and every restore gives exactly the version's state (restore parity). The record is kept
//! by manifest name, so "equal" also means a name never came to stand for another state.
//!
//!     cargo test --release --test versions_property                 # 1,000 rounds
//!     cargo test --release --test versions_property -- --ignored    # 2 x 4,000 more

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use axibridge_document::model::{id_of, Obj, State};
use axibridge_document::ops::Asset;
use axibridge_document::package::{self, Resolved, Version};
use axibridge_document::resolve::Drawing;
use axibridge_document::{Coalesce, Document};
use axibridge_engine::context::Exactness;
use serde_json::{json, Value};

/// splitmix64: a seeded generator with no dependency.
struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        z ^ (z >> 31)
    }

    fn below(&mut self, n: usize) -> usize {
        (self.next() % n.max(1) as u64) as usize
    }

    fn chance(&mut self, p: f64) -> bool {
        (self.next() >> 11) as f64 / (1u64 << 53) as f64 <= p
    }
}

fn obj(v: Value) -> Obj {
    serde_json::from_value(v).unwrap()
}

/// What each manifest name was recorded as, when its state was in memory.
#[derive(Default)]
struct Record(HashMap<String, Value>);

impl Record {
    fn note(&mut self, st: &State, doc: &Document) {
        let v = Version { state: st.clone(), assets: doc.assets.clone(), unreadable: doc.unreadable.clone() };
        let name = axibridge_document::pieces::hex(&package::version_name(&v).unwrap());
        let e = package::export_version(&v).unwrap();
        if let Some(old) = self.0.get(&name) {
            assert_eq!(old, &e, "manifest {name} came to stand for another state");
        }
        self.0.insert(name, e);
    }

    /// The current state and both stacks, as a save or a recovery point writes them.
    fn note_all(&mut self, doc: &Document) {
        self.note(doc.state(), doc);
        let (undo, redo) = doc.stacks();
        for st in undo.into_iter().chain(redo) {
            self.note(st, doc);
        }
    }
}

/// The drawing a save keeps: each layer's source geometry, as the resolver would hand it over
/// for a layer with no effects and no transform (enough for the pieces it adds).
fn drawing(doc: &Document) -> Drawing {
    let st = doc.state();
    let layers = st.layers.iter().filter_map(|l| {
        let id = id_of(l).to_string();
        st.geometry.get(&id).map(|g| (id, Arc::new(g.paths.clone())))
    });
    Drawing { layers: layers.collect() }
}

fn check_package(path: &Path, record: &Record, round: usize) {
    let v = package::verify(path).unwrap();
    assert!(v.problems.is_empty(), "round {round}: verify: {:?}", v.problems);
    assert_eq!((v.unreferenced, v.stray), (0, 0), "round {round}: unreferenced or stray pieces after the save: {v:?}");
    let d: Value = serde_json::from_str(&std::fs::read_to_string(path.join("document.json")).unwrap()).unwrap();
    let store = axibridge_document::pieces::Store::new(path);
    let h = axibridge_document::pieces::parse_hex(d["versions"].as_str().unwrap()).unwrap();
    let index: Value = serde_json::from_slice(&store.get(&h, "json").unwrap()).unwrap();
    let mut names: Vec<String> = Vec::new();
    for k in ["undo", "redo"] {
        names.extend(index[k].as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()));
    }
    for k in ["saves", "snapshots"] {
        names.extend(index[k].as_array().unwrap().iter().map(|x| x["state"].as_str().unwrap().to_string()));
    }
    for name in names {
        let want = record.0.get(&name).unwrap_or_else(|| panic!("round {round}: the index names {name}, which was never in memory"));
        let (got, _) = package::read_version(&[path.to_path_buf()], &name).unwrap();
        assert_eq!(&package::export_version(&got).unwrap(), want, "round {round}: {name} reads back differently");
    }
}

fn run(seed: u64, rounds: usize) {
    let config = std::env::temp_dir().join(format!("axdoc-property-config-{seed}-{}", axibridge_document::pieces::random_name()));
    std::env::set_var("AXIBRIDGE_CONFIG_DIR", &config);
    let dir = std::env::temp_dir().join(format!("axdoc-property-{seed}-{}", axibridge_document::pieces::random_name()));
    let path: PathBuf = dir.join("p.axibridge");
    let mut rng = Rng(seed);
    let mut record = Record::default();
    let mut doc = Document::new(State::from_python_json(&json!({"name": "p"})).unwrap());
    doc.add_generator_layer("lissajous", &obj(json!({}))).unwrap();
    let mut counts: HashMap<&str, usize> = HashMap::new();
    for round in 0..rounds {
        let roll = rng.below(100);
        let what: &str = match roll {
            0..=37 => {
                let st = doc.state();
                let n = st.layers.len();
                let id = id_of(&st.layers[rng.below(n)]).to_string();
                let r = match rng.below(7) {
                    0 => doc.patch_layer(&id, &obj(json!({"name": format!("n{}", rng.below(5))}))),
                    1 => doc.patch_layer(&id, &obj(json!({"visible": rng.chance(0.5)}))),
                    2 => doc.patch_layer(&id, &obj(json!({"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": rng.below(50), "f": rng.below(9)}}))),
                    3 | 4 => doc.regenerate(&id, Some(obj(json!({"freq_x": 1 + rng.below(6), "points_per_turn": 64 * (1 + rng.below(8))}))), Coalesce::No),
                    5 if n < 4 => doc.add_generator_layer("lissajous", &obj(json!({"freq_y": 1 + rng.below(6)}))),
                    _ if n > 1 => doc.delete_layers(&[id], true),
                    _ => doc.patch_layer(&id, &obj(json!({"name": "solo"}))),
                };
                r.unwrap();
                if rng.chance(0.05) {
                    // An asset changes outside history.
                    doc.assets.insert(format!("a{}.png", rng.below(3)), Asset::held(Arc::new(vec![rng.below(4) as u8])));
                }
                "edit"
            }
            38..=45 => {
                let _ = doc.undo();
                "undo"
            }
            46..=50 => {
                let _ = doc.redo();
                "redo"
            }
            51..=64 => {
                let d = drawing(&doc);
                let resolved = Some(Resolved { drawing: &d, exactness: Exactness::Exact, current: true, held: Vec::new() });
                record.note_all(&doc);
                let rep = if doc.path().is_none() { doc.save_as(&path, true, resolved) } else { doc.save(resolved) }.unwrap();
                let gc = rep.gc.clone().unwrap();
                assert!(gc["cancelled"].is_null(), "round {round}: gc cancelled: {gc}");
                assert!(!doc.dirty(), "round {round}: dirty after a save");
                check_package(&path, &record, round);
                "save"
            }
            65..=71 => {
                let e = doc.keep_version(&format!("v{round}")).unwrap();
                record.note(doc.state(), &doc);
                assert!(doc.versions()["snapshots"][0]["id"] == e["id"]);
                "keep"
            }
            72..=79 => {
                let list = doc.versions();
                let rows: Vec<Value> = list["snapshots"].as_array().unwrap().iter().chain(list["dated"].as_array().unwrap()).cloned().collect();
                if rows.is_empty() {
                    "restore (none)"
                } else {
                    let row = &rows[rng.below(rows.len())];
                    assert_eq!(row["pieces_present"], json!(true), "round {round}: a listed version lacks pieces: {row}");
                    let undo_before = doc.stacks().0.len();
                    let a = doc.restore_version(row["id"].as_str().unwrap()).unwrap();
                    let want = &record.0[row["state"].as_str().unwrap()];
                    assert_eq!(package::export_one(doc.state()), want["state"], "round {round}: restore gave another state");
                    for (name, h) in want["assets"].as_object().unwrap() {
                        assert_eq!(doc.assets.get(name).map(|x| axibridge_document::pieces::hex(&x.hash().unwrap())).as_deref(), h.as_str(), "round {round}: asset {name}");
                    }
                    let steps = doc.stacks().0.len();
                    if a.answer["unchanged"] == json!(false) {
                        assert!(steps == undo_before + 1 || steps == 50, "round {round}: a restore is one undo step");
                    }
                    "restore"
                }
            }
            80..=87 if doc.path().is_some() => {
                record.note_all(&doc);
                doc.write_recovery_point().unwrap();
                "recovery point"
            }
            88..=95 if doc.path().is_some() => {
                let saved = doc.disk.saved;
                drop(doc);
                doc = Document::open(&path, Vec::new()).unwrap();
                assert!(!doc.disk.read_only);
                assert_eq!(doc.disk.saved, saved, "round {round}: the reopened package is not the saved state");
                if doc.disk.recovery.is_some() {
                    match rng.below(10) {
                        0..=4 => {
                            doc.restore_recovery().unwrap();
                            "reopen, restore"
                        }
                        5..=7 => {
                            doc.discard_recovery().unwrap();
                            "reopen, discard"
                        }
                        _ => "reopen, keep for later",
                    }
                } else {
                    "reopen"
                }
            }
            96..=99 if doc.path().is_some() => {
                doc.discard_recovery().unwrap();
                "discard"
            }
            _ => "skipped",
        };
        *counts.entry(what).or_default() += 1;
    }
    drop(doc);
    eprintln!("seed {seed}, {rounds} rounds: {counts:?}");
    assert!(counts.get("save").copied().unwrap_or(0) > rounds / 20, "too few saves to mean anything: {counts:?}");
    let _ = std::fs::remove_dir_all(&dir);
    let _ = std::fs::remove_dir_all(&config);
}

#[test]
fn versions_and_garbage_collection_hold_under_random_work() {
    run(20_261_122, 1_000);
}

#[test]
#[ignore]
fn versions_and_garbage_collection_hold_under_longer_random_work() {
    run(1, 4_000);
    run(0xa71b_2d6e, 4_000);
}
