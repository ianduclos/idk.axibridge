//! Versions (DOCUMENT.md L phase A; ruling D4: named snapshots plus a dated list that thins
//! out). Both live in the versions index (`package.rs`), each entry naming a state manifest:
//!
//! * **Named snapshots** are kept on purpose (`Document::keep_version`) and never trimmed:
//!   `{id, name, state, at, layers}`. Until the next save one is unkept work, like an edit: the
//!   document is dirty and a recovery point carries it.
//! * **The dated list** (`saves`) gets an entry at every Save, and one for a recovery point
//!   that was restored or saved over (`kind: "recovery"`). It is thinned at every save by
//!   [`thin`]: at most one entry per clock hour for the last day, one per day for the last 30
//!   days, none older; the newest entry always stays.
//!
//! Restoring a version (`Document::restore_version`) is one ordinary undoable edit: the
//! current state goes on the undo stack. Assets are outside history, as in Python; the
//! version's asset table is merged over the current one (the version's bytes win a name both
//! have), so the version draws as it did and no asset the document holds is dropped.

use std::collections::{BTreeMap, HashSet};
use std::path::PathBuf;

use serde_json::{json, Value};

use crate::ops::{random_id, Applied, Document};
use crate::package::{self, Version};
use crate::pieces::hex;

pub const HOUR: i64 = 3600;
pub const DAY: i64 = 86_400;
/// "The last month" of the dated list.
pub const MONTH: i64 = 30 * DAY;

/// Seconds since the epoch, now.
pub fn now_secs() -> i64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs() as i64)
}

/// `YYYY-MM-DDTHH:MM:SSZ` for `secs` since the epoch (UTC).
pub fn utc_of(secs: i64) -> String {
    let (days, rem) = (secs.div_euclid(DAY), secs.rem_euclid(DAY));
    // Howard Hinnant's civil_from_days.
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + if m <= 2 { 1 } else { 0 };
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", rem / 3600, rem % 3600 / 60, rem % 60)
}

/// The inverse of [`utc_of`]; `None` for anything else.
pub fn parse_utc(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    if b.len() != 20 || b[4] != b'-' || b[7] != b'-' || b[10] != b'T' || b[13] != b':' || b[16] != b':' || b[19] != b'Z' {
        return None;
    }
    let num = |r: std::ops::Range<usize>| -> Option<i64> { s.get(r)?.parse::<i64>().ok() };
    let (y, m, d) = (num(0..4)?, num(5..7)?, num(8..10)?);
    let (hh, mm, ss) = (num(11..13)?, num(14..16)?, num(17..19)?);
    if !(1..=12).contains(&m) || !(1..=31).contains(&d) || hh > 23 || mm > 59 || ss > 60 {
        return None;
    }
    // Howard Hinnant's days_from_civil.
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let mp = (m + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146_097 + doe - 719_468;
    Some(days * DAY + hh * 3600 + mm * 60 + ss)
}

/// The dated list thinned at `now` (D4): walking from the newest entry (the last) back, an
/// entry is kept when it is the first seen of its clock hour (younger than a day), or of its
/// day (younger than [`MONTH`]); older ones go. The newest entry always stays, and so does an
/// entry whose date does not read (doubt keeps data). An entry dated in the future counts as
/// this hour's. Order is kept. A pure function of (entries, now).
pub fn thin(entries: &[Value], now: i64) -> Vec<Value> {
    let mut keep = vec![false; entries.len()];
    let mut seen: HashSet<(char, i64)> = HashSet::new();
    for (i, e) in entries.iter().enumerate().rev() {
        if i + 1 == entries.len() {
            keep[i] = true;
            if let Some(t) = e.get("at").and_then(Value::as_str).and_then(parse_utc) {
                seen.insert(bucket(t, now).unwrap_or(('h', t.div_euclid(HOUR))));
            }
            continue;
        }
        let Some(t) = e.get("at").and_then(Value::as_str).and_then(parse_utc) else {
            keep[i] = true;
            continue;
        };
        if let Some(b) = bucket(t, now) {
            keep[i] = seen.insert(b);
        }
    }
    entries.iter().zip(keep).filter(|(_, k)| *k).map(|(e, _)| e.clone()).collect()
}

/// The bucket an entry made at `t` competes in at `now`; `None` when it is too old to keep.
fn bucket(t: i64, now: i64) -> Option<(char, i64)> {
    let age = now - t;
    if age < DAY {
        Some(('h', t.div_euclid(HOUR)))
    } else if age < MONTH {
        Some(('d', t.div_euclid(DAY)))
    } else {
        None
    }
}

/// An entry's id: its own `id` (snapshots), else made from its state and date (dated
/// entries, which stage 2 wrote without one).
pub fn entry_id(e: &Value) -> String {
    if let Some(id) = e.get("id").and_then(Value::as_str) {
        return id.to_string();
    }
    let state = e.get("state").and_then(Value::as_str).unwrap_or("");
    format!("{}@{}", &state[..state.len().min(16)], e.get("at").and_then(Value::as_str).unwrap_or(""))
}

fn kind_of(e: &Value, snapshot: bool) -> &str {
    if snapshot {
        "snapshot"
    } else {
        e.get("kind").and_then(Value::as_str).unwrap_or("save")
    }
}

impl Document {
    /// Packages that may hold this document's versions: its own, those it was read from, its
    /// untitled package.
    pub fn version_dirs(&self) -> Vec<PathBuf> {
        let mut out: Vec<PathBuf> = Vec::new();
        for d in self.disk.path.iter().chain(self.file.sources.iter()).chain(self.disk.untitled.iter()) {
            if !out.contains(d) {
                out.push(d.clone());
            }
        }
        out
    }

    /// "Keep This Version…": the current state, with its asset table, as a named snapshot.
    /// Not an edit (no undo step, no revision); unkept work until the next save.
    pub fn keep_version(&mut self, name: &str) -> Result<Value, String> {
        let name = name.trim();
        if name.is_empty() {
            return Err("a kept version needs a name".into());
        }
        let v = Version { state: self.state().clone(), assets: self.assets.clone(), unreadable: self.unreadable.clone() };
        let state = hex(&package::version_name(&v)?);
        let mut id = format!("s{}", random_id());
        while self.file.snapshots.iter().any(|s| s.get("id").and_then(Value::as_str) == Some(id.as_str())) {
            id = format!("s{}", random_id());
        }
        let entry = json!({"id": id, "name": name, "state": state, "at": package::now_utc(), "layers": v.state.layers.len()});
        self.file.held.0.insert(state, v);
        self.file.snapshots.push(entry.clone());
        Ok(entry)
    }

    /// Both lists, newest first: `{snapshots: [...], dated: [...]}`, each entry `{id, kind,
    /// name, at, state, layers, pieces_present, held}`. `pieces_present` says the version's
    /// manifest and every piece it names are at hand (in memory, or in a package of
    /// [`Document::version_dirs`]); a version without them cannot be restored.
    pub fn versions(&self) -> Value {
        let dirs = self.version_dirs();
        let row = |e: &Value, snapshot: bool| -> Value {
            let state = e.get("state").and_then(Value::as_str).unwrap_or("");
            let held = self.file.held.0.get(state);
            let layers = e
                .get("layers")
                .and_then(Value::as_u64)
                .map(|n| n as usize)
                .or_else(|| held.map(|v| v.state.layers.len()))
                .or_else(|| package::version_layers(&dirs, state));
            let present = held.is_some() || package::version_missing(&dirs, state) == Some(0);
            json!({"id": entry_id(e), "kind": kind_of(e, snapshot), "name": e.get("name"), "at": e.get("at"),
                   "state": state, "layers": layers, "pieces_present": present, "held": held.is_some()})
        };
        json!({
            "snapshots": self.file.snapshots.iter().rev().map(|e| row(e, true)).collect::<Vec<_>>(),
            "dated": self.file.saves.iter().rev().map(|e| row(e, false)).collect::<Vec<_>>(),
        })
    }

    /// The entry `id` names (a snapshot first, then the dated list), or the newest whose state
    /// manifest is `id`.
    fn version_entry(&self, id: &str) -> Option<(Value, bool)> {
        let snaps = self.file.snapshots.iter().rev().map(|e| (e, true));
        let dated = self.file.saves.iter().rev().map(|e| (e, false));
        let all: Vec<(&Value, bool)> = snaps.chain(dated).collect();
        all.iter()
            .find(|(e, _)| entry_id(e) == id)
            .or_else(|| all.iter().find(|(e, _)| e.get("state").and_then(Value::as_str) == Some(id)))
            .map(|(e, s)| ((*e).clone(), *s))
    }

    /// Restores a version as one ordinary undoable edit: the version's state becomes current
    /// and the current one goes on the undo stack. Its asset table is merged over the current
    /// one (outside history, as every asset change), and so are its unreadable layers. A
    /// version equal to the current state is no step at all.
    pub fn restore_version(&mut self, id: &str) -> Result<Applied, String> {
        let (entry, snapshot) = self.version_entry(id).ok_or_else(|| format!("no version '{id}'"))?;
        let name = entry.get("state").and_then(Value::as_str).ok_or("that version names no state")?.to_string();
        let v = match self.file.held.0.get(&name) {
            Some(v) => v.clone(),
            None => package::read_version(&self.version_dirs(), &name)?.0,
        };
        let mut assets = self.assets.clone();
        for (k, a) in &v.assets {
            assets.insert(k.clone(), a.clone());
        }
        let mut unreadable: BTreeMap<String, String> = self.unreadable.iter().cloned().collect();
        unreadable.extend(v.unreadable.iter().cloned());
        let unreadable: Vec<(String, String)> = unreadable.into_iter().collect();
        let before = package::version_name(&Version { state: self.state().clone(), assets: assets.clone(), unreadable: unreadable.clone() })?;
        let after = package::version_name(&Version { state: v.state.clone(), assets: assets.clone(), unreadable: unreadable.clone() })?;
        let mut bytes = Vec::with_capacity(assets.len());
        for (k, a) in &assets {
            bytes.push((k.clone(), (*a.bytes()?).clone()));
        }
        axibridge_engine::image::assets::store().replace_all(bytes);
        self.assets = assets;
        self.unreadable = unreadable;
        let unchanged = before == after;
        if !unchanged {
            self.commit(v.state, None);
        }
        Ok(Applied {
            what: "restored version",
            select: None,
            answer: json!({"id": entry_id(&entry), "kind": kind_of(&entry, snapshot), "state": name, "unchanged": unchanged}),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(t: i64) -> Value {
        json!({"state": format!("{t:064x}"), "at": utc_of(t)})
    }

    fn kept(entries: &[Value], now: i64) -> Vec<i64> {
        thin(entries, now).iter().map(|e| parse_utc(e["at"].as_str().unwrap()).unwrap()).collect()
    }

    #[test]
    fn utc_round_trips() {
        for t in [0i64, 951_782_400, 1_763_769_600, 1_763_772_191, 4_102_444_799, -86_400] {
            assert_eq!(parse_utc(&utc_of(t)), Some(t), "{}", utc_of(t));
        }
        assert_eq!(utc_of(1_763_769_600), "2025-11-22T00:00:00Z");
        assert_eq!(parse_utc("2026-11-22T00:37:00Z").map(utc_of).as_deref(), Some("2026-11-22T00:37:00Z"));
        for bad in ["", "2026-11-22", "2026-13-01T00:00:00Z", "2026-11-22 00:37:00Z", "2026-11-22T24:00:00Z", "x026-11-22T00:37:00Z"] {
            assert_eq!(parse_utc(bad), None, "{bad}");
        }
    }

    /// Fixed clock: noon on a day well inside the calendar.
    const NOW: i64 = 1_763_812_800; // 2025-11-22T12:00:00Z

    #[test]
    fn one_per_hour_for_a_day() {
        // Saves every 10 minutes for the last 3 hours: one per clock hour, the newest of each.
        let entries: Vec<Value> = (0..18).rev().map(|k| at(NOW - k * 600)).collect();
        let got = kept(&entries, NOW);
        // NOW is 12:00: kept 09:50, 10:50, 11:50 and 12:00.
        assert_eq!(got, vec![NOW - 130 * 60, NOW - 70 * 60, NOW - 10 * 60, NOW]);
        // Every kept entry is the newest of its clock hour.
        for t in &got {
            let hour = t.div_euclid(HOUR);
            assert!(entries.iter().map(|e| parse_utc(e["at"].as_str().unwrap()).unwrap()).filter(|x| x.div_euclid(HOUR) == hour).all(|x| x <= *t));
        }
    }

    #[test]
    fn one_per_day_for_a_month_then_gone() {
        // Two saves a day (09:00 and 18:00) for 40 days, then one now.
        let mut entries = Vec::new();
        for d in (1..=40).rev() {
            let day = (NOW - d * DAY).div_euclid(DAY) * DAY;
            entries.push(at(day + 9 * HOUR));
            entries.push(at(day + 18 * HOUR));
        }
        entries.push(at(NOW));
        let got = kept(&entries, NOW);
        assert_eq!(*got.last().unwrap(), NOW, "the newest stays");
        // Yesterday 18:00 is 18 h old: hourly; yesterday 09:00 is 27 h old: daily, and its
        // day's bucket is still free (the 18:00 entry sits in an hour bucket).
        let older: Vec<i64> = got[..got.len() - 1].to_vec();
        for t in &older {
            assert!(NOW - t < MONTH, "nothing older than a month: {}", utc_of(*t));
        }
        let days: HashSet<i64> = older.iter().filter(|t| NOW - **t >= DAY).map(|t| t.div_euclid(DAY)).collect();
        assert_eq!(days.len(), older.iter().filter(|t| NOW - **t >= DAY).count(), "one per day");
        // Each kept daily entry is its day's newest older than a day.
        for t in older.iter().filter(|t| NOW - **t >= DAY) {
            assert_eq!(t.rem_euclid(DAY), if t.div_euclid(DAY) == (NOW - DAY).div_euclid(DAY) { 9 * HOUR } else { 18 * HOUR });
        }
        assert_eq!(days.len(), 30, "days 1 to 30 back each keep one");
    }

    #[test]
    fn the_newest_and_unreadable_dates_always_stay() {
        let old = at(NOW - 400 * DAY);
        assert_eq!(thin(&[old.clone()], NOW), vec![old.clone()]);
        let odd = json!({"state": "x", "at": "yesterday"});
        let none = json!({"state": "y"});
        let got = thin(&[old.clone(), odd.clone(), none.clone(), at(NOW - 2 * DAY), at(NOW)], NOW);
        assert_eq!(got, vec![odd, none, at(NOW - 2 * DAY), at(NOW)]);
        // A future date counts as this hour's: the newest of the hour wins.
        let got = thin(&[at(NOW + 120), at(NOW + 60)], NOW);
        assert_eq!(got, vec![at(NOW + 60)]);
        assert!(thin(&[], NOW).is_empty());
    }

    #[test]
    fn thinning_twice_is_thinning_once() {
        let entries: Vec<Value> = (0..200).rev().map(|k| at(NOW - k * 3 * HOUR - (k * 37) % 1000)).collect();
        let once = thin(&entries, NOW);
        assert_eq!(thin(&once, NOW), once);
        // A later clock only ever removes.
        let later = thin(&once, NOW + 5 * DAY);
        assert!(later.iter().all(|e| once.contains(e)));
    }

    // -- keep and restore, on packages --------------------------------------------------------

    use crate::model::{Obj, State};
    use crate::ops::{Asset, Coalesce};
    use crate::pieces::random_name;
    use std::path::Path as FsPath;
    use std::sync::Arc;

    fn obj(v: Value) -> Obj {
        serde_json::from_value(v).unwrap()
    }

    fn scratch(n: &str) -> PathBuf {
        std::env::temp_dir().join(format!("axdoc-versions-test-{n}-{}", random_name()))
    }

    /// A document with one lissajous layer (ported, so it regenerates in Rust).
    fn doc_with_curve(params: Value) -> Document {
        let mut d = Document::new(State::from_python_json(&json!({"name": "v"})).unwrap());
        d.add_generator_layer("lissajous", &obj(params)).unwrap();
        d.disk.saved = Some(package::content_id(&d).unwrap());
        d
    }

    fn layer0(d: &Document) -> String {
        crate::model::id_of(&d.state().layers[0]).to_string()
    }

    fn exported(d: &Document) -> Value {
        package::export_one(d.state())
    }

    fn asset_hash(d: &Document, name: &str) -> Option<String> {
        d.assets.get(name).map(|a| hex(&a.hash().unwrap()))
    }

    #[test]
    fn keep_and_restore_are_one_undoable_step() {
        let dir = scratch("restore");
        let path = dir.join("v.axibridge");
        let mut d = doc_with_curve(json!({}));
        d.assets.insert("a.png".into(), Asset::held(Arc::new(vec![1])));
        d.save_as(&path, false, None).unwrap();
        assert!(!d.dirty());
        let kept_state = exported(&d);
        let snap = d.keep_version("first").unwrap();
        assert!(d.dirty(), "a version kept and not saved is unkept work");
        assert!(d.keep_version("  ").is_err());
        let rep = d.save(None).unwrap();
        assert!(!d.dirty());
        assert!(rep.gc.as_ref().is_some_and(|g| g["cancelled"].is_null()), "{:?}", rep.gc);
        let id = layer0(&d);
        d.regenerate(&id, Some(obj(json!({"freq_x": 5}))), Coalesce::No).unwrap();
        // The asset changes outside history: replaced, and another added.
        d.assets.insert("a.png".into(), Asset::held(Arc::new(vec![2])));
        d.assets.insert("b.png".into(), Asset::held(Arc::new(vec![3])));
        d.save(None).unwrap();
        let edited = exported(&d);
        let list = d.versions();
        assert_eq!(list["snapshots"].as_array().unwrap().len(), 1);
        assert_eq!(list["snapshots"][0]["name"], json!("first"));
        assert_eq!(list["snapshots"][0]["pieces_present"], json!(true));
        assert_eq!(list["snapshots"][0]["layers"], json!(1));
        assert!(list["dated"].as_array().unwrap().len() >= 1);
        let (rev, undo_n) = (d.rev(), d.stacks().0.len());
        let a = d.restore_version(snap["id"].as_str().unwrap()).unwrap();
        assert_eq!(a.answer["unchanged"], json!(false));
        assert_eq!(exported(&d), kept_state, "restoring gives exactly the version's state");
        assert_eq!((d.rev(), d.stacks().0.len()), (rev + 1, undo_n + 1), "one undo step, one revision");
        assert_eq!(asset_hash(&d, "a.png"), Some(hex(&crate::pieces::hash(&[1]))), "the version's bytes win");
        assert!(asset_hash(&d, "b.png").is_some(), "no asset is dropped");
        d.undo().unwrap();
        assert_eq!(exported(&d), edited);
        d.redo().unwrap();
        assert_eq!(exported(&d), kept_state);
        // Restoring what is already current is no step.
        let n = d.stacks().0.len();
        assert_eq!(d.restore_version(snap["id"].as_str().unwrap()).unwrap().answer["unchanged"], json!(true));
        assert_eq!(d.stacks().0.len(), n);
        d.save(None).unwrap();
        drop(d);
        // After a reopen (and the garbage collections of three saves) every version still
        // restores, from the package alone.
        let mut o = Document::open(&path, Vec::new()).unwrap();
        o.restore_version("nothing-of-that-name").unwrap_err();
        for e in o.file.saves.clone() {
            o.restore_version(&entry_id(&e)).unwrap();
            let (v, _) = package::read_version(&[path.clone()], e["state"].as_str().unwrap()).unwrap();
            assert_eq!(exported(&o), package::export_one(&v.state));
        }
        o.restore_version(snap["id"].as_str().unwrap()).unwrap();
        assert_eq!(exported(&o), kept_state);
        let v = package::verify(&path).unwrap();
        assert!(v.problems.is_empty() && v.unreferenced == 0, "{v:?}");
        drop(o);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_kept_version_survives_a_crash_in_a_recovery_point() {
        let dir = scratch("point");
        let path = dir.join("p.axibridge");
        let mut d = doc_with_curve(json!({}));
        d.save_as(&path, false, None).unwrap();
        let snap = d.keep_version("before the crash").unwrap();
        assert!(d.write_recovery_point().unwrap().is_some(), "a kept version alone is unkept work");
        assert!(d.write_recovery_point().unwrap().is_none());
        drop(d);
        let mut o = Document::open(&path, Vec::new()).unwrap();
        assert!(o.disk.recovery.is_some(), "the point is offered although the state is the saved one");
        assert!(o.file.snapshots.is_empty());
        o.restore_recovery().unwrap();
        assert_eq!(o.file.snapshots.len(), 1);
        assert!(o.dirty());
        o.save(None).unwrap();
        let idx = o.versions();
        assert_eq!(idx["snapshots"][0]["id"], snap["id"]);
        assert_eq!(idx["snapshots"][0]["pieces_present"], json!(true));
        // The restored point is in the dated list, unless it is the state just saved.
        drop(o);
        let o = Document::open(&path, Vec::new()).unwrap();
        assert!(o.disk.recovery.is_none());
        assert_eq!(o.file.snapshots.len(), 1);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn the_stage2_fixture_opens_lists_restores_and_saves() {
        let dir = scratch("fixture");
        let path = dir.join("stage2-t1.axibridge");
        fn copy_dir(from: &FsPath, to: &FsPath) {
            std::fs::create_dir_all(to).unwrap();
            for e in std::fs::read_dir(from).unwrap() {
                let e = e.unwrap();
                if e.file_type().unwrap().is_dir() {
                    copy_dir(&e.path(), &to.join(e.file_name()));
                } else {
                    std::fs::copy(e.path(), to.join(e.file_name())).unwrap();
                }
            }
        }
        copy_dir(FsPath::new(concat!(env!("CARGO_MANIFEST_DIR"), "/tests/fixtures/stage2-t1.axibridge")), &path);
        let mut d = Document::open(&path, Vec::new()).unwrap();
        let before = package::export_state(&d, None).unwrap();
        let dated = d.versions()["dated"].as_array().unwrap().clone();
        assert_eq!(dated.len(), 2, "stage 2 kept every save");
        assert!(dated.iter().all(|e| e["kind"] == json!("save") && e["pieces_present"] == json!(true) && e["layers"] == json!(2)));
        assert!(d.versions()["snapshots"].as_array().unwrap().is_empty());
        let a = d.restore_version(dated[1]["id"].as_str().unwrap()).unwrap();
        assert_eq!(a.answer["unchanged"], json!(true), "both saves are of the open state");
        let undo = d.stacks().0.len();
        d.patch_layer(&layer0(&d), &obj(json!({"name": "stage three"}))).unwrap();
        let rep = d.save(None).unwrap();
        let g = rep.gc.clone().unwrap();
        assert!(g["cancelled"].is_null() && g["swept"].as_u64().unwrap() >= 1, "{g}");
        let v = package::verify(&path).unwrap();
        assert!(v.problems.is_empty() && v.unreferenced == 0, "{v:?}");
        assert_eq!(rep.saves.last().unwrap()["kind"], json!("save"));
        assert_eq!(rep.saves.last().unwrap()["state"], json!(rep.state));
        let after = package::export_state(&d, None).unwrap();
        drop(d);
        let o = Document::open(&path, Vec::new()).unwrap();
        assert_eq!(package::export_state(&o, None).unwrap(), after);
        assert_eq!((o.stacks().0.len(), o.stacks().1.len()), (undo + 1, 0), "the edit is one more undo step");
        assert_ne!(before, after);
        drop(o);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn the_cap_trims_the_oldest_undo_first_and_spares_snapshots() {
        let dir = scratch("cap");
        let path = dir.join("c.axibridge");
        let big = json!({"points_per_turn": 4096, "turns": 4});
        let mut d = doc_with_curve(big.clone());
        let id = layer0(&d);
        let mut p = big.as_object().unwrap().clone();
        p.insert("freq_x".into(), json!(2));
        d.regenerate(&id, Some(p.clone()), Coalesce::No).unwrap();
        let snap = d.keep_version("two").unwrap();
        let two = exported(&d);
        for k in 3..12 {
            p.insert("freq_x".into(), json!(k));
            d.regenerate(&id, Some(p.clone()), Coalesce::No).unwrap();
        }
        let in_memory = d.stacks().0.len();
        assert_eq!(in_memory, 11);
        std::fs::create_dir_all(&path).unwrap();
        let lock = package::lock(&path).unwrap().unwrap();
        let opts = package::WriteOptions { cap_floor: 0, ..Default::default() };
        let rep = package::write_with(&path, &d, None, &opts).unwrap();
        let cap = rep.cap.clone();
        let left_out = cap["undo_left_out"].as_u64().unwrap() as usize;
        assert!(left_out > 0, "{cap}");
        assert!(cap["history_bytes_written"].as_u64() <= cap["allowed_bytes"].as_u64() || left_out == in_memory - 1, "{cap}");
        assert_eq!(d.stacks().0.len(), in_memory, "in memory nothing is trimmed");
        // What was written is the newest part of the stack.
        crate::gc::gc(&path, &lock, false);
        drop(lock);
        let back = package::read(&path).unwrap();
        let written: Vec<Value> = back.stacks().0.iter().map(|s| package::export_one(s)).collect();
        let newest: Vec<Value> = d.stacks().0[left_out..].iter().map(|s| package::export_one(s)).collect();
        assert_eq!(written, newest);
        // The snapshot's state is outside the cap and restores after the sweep.
        let (v, _) = package::read_version(&[path.clone()], snap["state"].as_str().unwrap()).unwrap();
        assert_eq!(package::export_one(&v.state), two);
        // Without the cap, everything is written.
        let all = package::write_with(&path, &d, None, &package::WriteOptions { cap: false, ..Default::default() }).unwrap();
        assert!(all.cap.is_null());
        assert_eq!(package::read(&path).unwrap().stacks().0.len(), in_memory);
        // The default floor (1 MiB) lets more of this 2 MB history through, and no more.
        let floor = package::write_with(&path, &d, None, &package::WriteOptions::default()).unwrap();
        assert!((floor.cap["undo_left_out"].as_u64().unwrap() as usize) < left_out, "{}", floor.cap);
        assert!(floor.cap["history_bytes_written"].as_u64().unwrap() <= package::CAP_FLOOR, "{}", floor.cap);
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
