//! The tray (`Session` "staging tray": `capture_to_staging`, `rename_capture_group`,
//! `delete_capture_group`, `duplicate_capture_group`, `reorder_capture_groups`,
//! `rebake_capture_group`, `insert_staged_sheet`, `staged_document`), each one undo step,
//! validate-then-commit.
//!
//! The tray keeps Python's shape: `project.staging` is the list of capture groups
//! (`{id, name, kind, format, sheets: [{id, name, file, passes: [{pen_id, name, color, paths,
//! points, pen_down_distance}]}], snapshot, source_capture_ids, warnings}`) and each sheet's frozen
//! drawing is a layered SVG in `State::staged` under its `file` (`staging/<group>-<sheet>.svg`), one
//! layer per pass in pass order. So a package saves the tray as it saves the web app's, the web
//! app reads a tray exported for it, and an old project's tray opens and plots here when its SVGs
//! are in the form the engine reads (the web app writes them through vpype; those it cannot read
//! are kept verbatim and say so).
//!
//! Differences from Python, deliberate:
//! * a capture made here carries no snapshot (`snapshot: null`): the snapshot only feeds the web
//!   app's relayout and A/B interpolation, which this app does not offer; re-bake (against the
//!   live document) needs only the format, so it works;
//! * the frozen geometry is not pen-compensated (`sheets` module docs): `format.compensated` is
//!   `false` on captures made here, and the plot dialog applies registration at plot time.

use std::collections::BTreeMap;
use std::sync::Arc;

use axibridge_engine::Path;
use serde_json::{json, Map, Value};

use crate::model::{get_str, Obj, State};
use crate::ops::{Applied, Document};
use crate::sheets::{self, Pass, Spec};

fn groups(state: &State) -> Vec<Value> {
    state.meta.get("staging").and_then(Value::as_array).cloned().unwrap_or_default()
}

fn find(state: &State, gid: &str) -> Result<(usize, Value), String> {
    groups(state)
        .into_iter()
        .enumerate()
        .find(|(_, g)| g.get("id").and_then(Value::as_str) == Some(gid))
        .ok_or_else(|| format!("unknown capture group: '{gid}'"))
}

/// A group as the web app's `GET /api/staging` lists it (no snapshot).
pub fn public(group: &Value) -> Value {
    let mut g = group.clone();
    if let Some(o) = g.as_object_mut() {
        o.remove("snapshot");
    }
    g
}

/// Every group, without snapshots.
pub fn list(state: &State) -> Vec<Value> {
    groups(state).iter().map(public).collect()
}

fn sheet_of<'a>(group: &'a Value, sid: Option<&str>) -> Result<&'a Value, String> {
    let sheets = group.get("sheets").and_then(Value::as_array).ok_or("capture has no sheets")?;
    match sid {
        None => sheets.first().ok_or_else(|| "capture has no sheets".to_string()),
        Some(sid) => sheets.iter().find(|s| s.get("id").and_then(Value::as_str) == Some(sid)).ok_or_else(|| format!("unknown staged sheet: '{sid}'")),
    }
}

/// `staged_document(group, sheet)`: a tray sheet's passes (pen and frozen geometry), in pass order.
pub fn staged(state: &State, gid: &str, sid: Option<&str>) -> Result<Vec<Pass>, String> {
    let (_, group) = find(state, gid)?;
    let sheet = sheet_of(&group, sid)?;
    let file = sheet.get("file").and_then(Value::as_str).filter(|f| !f.is_empty()).ok_or("staged sheet geometry is missing")?;
    let bytes = state.staged.get(file).ok_or("staged sheet geometry is missing")?;
    let text = std::str::from_utf8(bytes).map_err(|_| "staged sheet: not UTF-8 text".to_string())?;
    let layers = match axibridge_engine::svg::read_svg(text) {
        Ok(l) => l,
        // The web app writes its tray sheets through vpype: lines in px under a cm-sized page.
        Err(e) => read_vpype(text).map(|v| v.into_iter().enumerate().map(|(i, p)| (i as i64 + 1, p)).collect()).map_err(|e2| {
            format!("this tray sheet was written in a form this app cannot read yet ({e}; as vpype's: {e2}); it is kept as it is")
        })?,
    };
    let passes = sheet.get("passes").and_then(Value::as_array).cloned().unwrap_or_default();
    Ok(layers
        .into_iter()
        .enumerate()
        .map(|(i, (_, paths))| Pass { pen_id: passes.get(i).and_then(|p| p.get("pen_id")).and_then(Value::as_str).unwrap_or("").to_string(), paths })
        .collect())
}

fn attr<'a>(tag: &'a str, name: &str) -> Option<&'a str> {
    let key = format!(" {name}=\"");
    let at = tag.find(&key)? + key.len();
    let end = tag[at..].find('"')? + at;
    Some(&tag[at..end])
}

fn length_mm(v: &str) -> Option<f64> {
    let v = v.trim();
    for (unit, k) in [("mm", 1.0), ("cm", 10.0), ("in", 25.4), ("px", 25.4 / 96.0)] {
        if let Some(n) = v.strip_suffix(unit) {
            return n.trim().parse::<f64>().ok().map(|x| x * k);
        }
    }
    v.parse::<f64>().ok().map(|x| x * 25.4 / 96.0)
}

fn numbers(s: &str) -> Vec<f64> {
    s.split(|c: char| c == ',' || c.is_whitespace()).filter(|t| !t.is_empty()).filter_map(|t| t.parse::<f64>().ok()).collect()
}

/// vpype's `write_svg` output (the web app's tray sheets): each top-level `<g>` a layer of
/// `<polyline>`, `<polygon>`, `<line>` and absolute `M`/`L`/`Z` `<path>`s, in viewBox units under
/// a page sized in cm, mm, in or px. Lines only (vpype writes no fills). Within a micrometre of
/// Python's reading (vpype writes four decimals of a pixel).
pub fn read_vpype(text: &str) -> Result<Vec<Vec<Path>>, String> {
    let root_at = text.find("<svg").ok_or("no <svg>")?;
    let root_end = text[root_at..].find('>').ok_or("no <svg> end")? + root_at;
    let root = &text[root_at..root_end];
    let w = attr(root, "width").and_then(length_mm).ok_or("no page width")?;
    let h = attr(root, "height").and_then(length_mm).ok_or("no page height")?;
    let vb = attr(root, "viewBox").map(numbers).filter(|v| v.len() == 4).unwrap_or_else(|| vec![0.0, 0.0, w, h]);
    let (sx, sy) = (w / vb[2], h / vb[3]);
    let pt = |x: f64, y: f64| ((x - vb[0]) * sx, (y - vb[1]) * sy);
    let mut layers: Vec<Vec<Path>> = Vec::new();
    let mut depth = 0usize;
    let mut rest = &text[root_end..];
    while let Some(open) = rest.find('<') {
        let close = rest[open..].find('>').ok_or("an unclosed tag")? + open;
        let tag = &rest[open..=close];
        rest = &rest[close + 1..];
        if tag.starts_with("</g") {
            depth = depth.saturating_sub(1);
            continue;
        }
        if tag.starts_with("<g") && (tag.as_bytes().get(2) == Some(&b' ') || tag.as_bytes().get(2) == Some(&b'>')) {
            if !tag.ends_with("/>") {
                depth += 1;
                if depth == 1 {
                    layers.push(Vec::new());
                }
            }
            continue;
        }
        let name: String = tag[1..].chars().take_while(|c| c.is_ascii_alphanumeric()).collect();
        let mut add = |points: Vec<(f64, f64)>| {
            if points.len() >= 2 {
                if layers.is_empty() {
                    layers.push(Vec::new());
                }
                layers.last_mut().unwrap().push(Path { points, filled: false });
            }
        };
        match name.as_str() {
            "polyline" | "polygon" => {
                let n = numbers(attr(tag, "points").unwrap_or(""));
                let mut points: Vec<(f64, f64)> = n.chunks_exact(2).map(|c| pt(c[0], c[1])).collect();
                if name == "polygon" && points.len() > 2 && points.first() != points.last() {
                    points.push(points[0]);
                }
                add(points);
            }
            "line" => {
                let g = |k: &str| attr(tag, k).and_then(|v| v.trim().parse::<f64>().ok()).unwrap_or(0.0);
                add(vec![pt(g("x1"), g("y1")), pt(g("x2"), g("y2"))]);
            }
            "path" => {
                let d = attr(tag, "d").unwrap_or("");
                let mut cur: Vec<(f64, f64)> = Vec::new();
                let mut done: Vec<Vec<(f64, f64)>> = Vec::new();
                let spaced: String = d.chars().flat_map(|c| if c.is_ascii_alphabetic() && c != 'e' && c != 'E' { vec![' ', c, ' '] } else { vec![c] }).collect();
                let mut cmd = 'M';
                let mut nums: Vec<f64> = Vec::new();
                let flush = |cmd: char, nums: &mut Vec<f64>, cur: &mut Vec<(f64, f64)>, done: &mut Vec<Vec<(f64, f64)>>| -> Result<(), String> {
                    match cmd {
                        'M' | 'L' => {
                            for (i, c) in nums.chunks_exact(2).enumerate() {
                                if cmd == 'M' && i == 0 && !cur.is_empty() {
                                    done.push(std::mem::take(cur));
                                }
                                cur.push(pt(c[0], c[1]));
                            }
                        }
                        'Z' | 'z' => {
                            if let Some(&first) = cur.first() {
                                if cur.last() != Some(&first) {
                                    cur.push(first);
                                }
                            }
                        }
                        other => return Err(format!("path command {other} not read")),
                    }
                    nums.clear();
                    Ok(())
                };
                for tok in spaced.split(|c: char| c == ',' || c.is_whitespace()).filter(|t| !t.is_empty()) {
                    if let Some(c) = tok.chars().next().filter(|c| c.is_ascii_alphabetic() && tok.len() == 1) {
                        flush(cmd, &mut nums, &mut cur, &mut done)?;
                        cmd = c;
                    } else {
                        nums.push(tok.parse::<f64>().map_err(|_| format!("a number in a path: {tok}"))?);
                    }
                }
                flush(cmd, &mut nums, &mut cur, &mut done)?;
                done.push(cur);
                for p in done {
                    add(p);
                }
            }
            _ => {}
        }
    }
    Ok(layers.into_iter().filter(|l| !l.is_empty()).collect())
}

/// Whether a tray group's geometry was stored with the pen registration already applied (the web
/// app's captures): plotting it again with calibration on would shift it twice.
pub fn compensated(group: &Value) -> bool {
    group.get("format").and_then(|f| f.get("compensated")).and_then(Value::as_bool).unwrap_or(true)
}

fn pass_stats(state: &State, library: &[Value], p: &Pass) -> Value {
    let (name, color) = sheets::pen_label(state, library, &p.pen_id);
    let points: usize = p.paths.iter().map(|x| x.points.len()).sum();
    let length = axibridge_engine::pyfloat::sum(p.paths.iter().map(Path::length));
    json!({"pen_id": p.pen_id, "name": name, "color": color, "paths": p.paths.len(), "points": points, "pen_down_distance": length})
}

/// The sheets of a capture of `fmt` from the live document, without committing anything.
fn render(doc: &Document, fmt: &Value) -> Result<Vec<Vec<Pass>>, String> {
    let state = doc.state();
    let never = || false;
    let quiet = |_: usize, _: usize| {};
    match fmt.get("kind").and_then(Value::as_str) {
        Some("sheet") => {
            let spec = Spec::from_json(fmt)?;
            let all = sheets::frames(state, &doc.pens, &doc.unreadable, &spec, &never, &quiet)?;
            (0..spec.pages()).map(|page| sheets::page_of(state, &all, &spec, page).map(|p| p.passes)).collect()
        }
        Some("frame") => {
            let fp = sheets::fingerprint(state, &doc.pens);
            let t = fmt.get("master_t").and_then(Value::as_f64).unwrap_or(0.0);
            Ok(vec![sheets::grouped(state, &*sheets::frame(state, &doc.pens, &doc.unreadable, fp, Some(t))?)])
        }
        Some("plot") => {
            let fp = sheets::fingerprint(state, &doc.pens);
            Ok(vec![sheets::grouped(state, &*sheets::frame(state, &doc.pens, &doc.unreadable, fp, None)?)])
        }
        Some(other) => Err(format!("unknown capture format kind: '{other}'")),
        None => Err("kind must be plot, frame, or sheet".into()),
    }
}

/// The sheets of a group (ids, names, files, pass stats) and their staged SVGs, for `docs`.
fn sheets_for(doc: &mut Document, gid: &str, docs: &[Vec<Pass>]) -> (Vec<Value>, Vec<(String, Arc<Vec<u8>>)>) {
    let mut out = Vec::new();
    let mut files = Vec::new();
    for (i, passes) in docs.iter().enumerate() {
        let sid = doc.new_id();
        let file = format!("staging/{gid}-{sid}.svg");
        let svg = crate::export::passes_svg(doc.state(), &doc.pens, passes, false);
        let stats: Vec<Value> = passes.iter().map(|p| pass_stats(doc.state(), &doc.pens, p)).collect();
        out.push(json!({"id": sid, "name": format!("sheet {}", i + 1), "file": file, "passes": stats}));
        files.push((file, Arc::new(svg.into_bytes())));
    }
    (out, files)
}

fn set_groups(p: &mut State, list: Vec<Value>) {
    Arc::make_mut(&mut p.meta).insert("staging".into(), Value::Array(list));
}

fn has_geometry(docs: &[Vec<Pass>]) -> bool {
    docs.iter().flatten().any(|p| !p.paths.is_empty())
}

impl Document {
    /// `capture_to_staging(kind, name, ...)`: freezes the live drawing (`plot`), the drawing at a
    /// master time (`frame`, `master_t`), or every page of a grid sheet (`sheet`, the spec's
    /// fields) into a new tray group. `params` holds the request's fields as the web app's body.
    pub fn capture_to_staging(&mut self, params: &Obj) -> Result<Applied, String> {
        let kind = params.get("kind").and_then(Value::as_str).unwrap_or("");
        let fmt = match kind {
            "sheet" => {
                let spec = Spec::from_json(&Value::Object(params.clone()))?;
                spec.validate()?;
                if let Some(c) = params.get("crop").and_then(Value::as_str) {
                    sheets::Crop::parse(c)?;
                }
                let mut f = spec.to_json();
                let o = f.as_object_mut().unwrap();
                o.insert("kind".into(), json!("sheet"));
                o.insert("target".into(), json!("all"));
                o.insert("pages".into(), json!(spec.pages()));
                f
            }
            "frame" => {
                let mt = params.get("master_t").and_then(Value::as_f64).unwrap_or(0.0);
                if !(0.0..=1.0).contains(&mt) {
                    return Err("master_t must be 0..1".into());
                }
                json!({"kind": "frame", "target": "all", "master_t": mt})
            }
            "plot" => json!({"kind": "plot", "target": "all"}),
            _ => return Err("kind must be plot, frame, or sheet".into()),
        };
        let mut fmt = fmt;
        fmt.as_object_mut().unwrap().insert("compensated".into(), json!(false));
        let docs = render(self, &fmt)?;
        if !has_geometry(&docs) {
            return Err("nothing to capture (no staged geometry)".into());
        }
        let gid = self.new_id();
        let (sheet_list, files) = sheets_for(self, &gid, &docs);
        let name = params.get("name").and_then(Value::as_str).map(str::trim).filter(|n| !n.is_empty()).map(String::from).unwrap_or_else(|| format!("{kind} capture"));
        let group = json!({"id": gid, "name": name, "kind": kind, "format": fmt, "sheets": sheet_list, "snapshot": null, "source_capture_ids": [], "warnings": []});
        let mut p = self.state().clone();
        let mut list = groups(&p);
        list.push(group.clone());
        set_groups(&mut p, list);
        let staged = Arc::make_mut(&mut p.staged);
        for (f, b) in files {
            staged.insert(f, b);
        }
        self.commit(p, None);
        Ok(Applied { what: "captured", select: None, answer: json!({"group": public(&group)}) })
    }

    /// `rename_capture_group`: an empty name keeps the old one.
    pub fn rename_capture_group(&mut self, gid: &str, name: &str) -> Result<Applied, String> {
        let (i, mut group) = find(self.state(), gid)?;
        let trimmed = name.trim();
        if !trimmed.is_empty() {
            group["name"] = json!(trimmed);
        }
        let mut p = self.state().clone();
        let mut list = groups(&p);
        list[i] = group.clone();
        set_groups(&mut p, list);
        self.commit(p, None);
        Ok(Applied { what: "renamed", select: None, answer: json!({"group": public(&group)}) })
    }

    /// `delete_capture_group`: the group and its staged files.
    pub fn delete_capture_group(&mut self, gid: &str) -> Result<Applied, String> {
        let (i, group) = find(self.state(), gid)?;
        let mut p = self.state().clone();
        let mut list = groups(&p);
        list.remove(i);
        set_groups(&mut p, list);
        let mut removed = Vec::new();
        for s in group.get("sheets").and_then(Value::as_array).into_iter().flatten() {
            if let Some(f) = s.get("file").and_then(Value::as_str).filter(|f| !f.is_empty()) {
                removed.push(f.to_string());
                Arc::make_mut(&mut p.staged).remove(f);
            }
        }
        self.commit(p, None);
        Ok(Applied { what: "deleted", select: None, answer: json!({"removed": removed}) })
    }

    /// `reorder_capture_groups(ids)`: `ids` must name every group exactly.
    pub fn reorder_capture_groups(&mut self, ids: &[String]) -> Result<Applied, String> {
        let list = groups(self.state());
        let mut have: Vec<&str> = list.iter().filter_map(|g| g.get("id").and_then(Value::as_str)).collect();
        let mut want: Vec<&str> = ids.iter().map(String::as_str).collect();
        have.sort_unstable();
        want.sort_unstable();
        want.dedup();
        if have != want || ids.len() != list.len() {
            return Err("ids must match existing capture groups exactly".into());
        }
        let by_id: BTreeMap<&str, &Value> = list.iter().filter_map(|g| Some((g.get("id")?.as_str()?, g))).collect();
        let ordered: Vec<Value> = ids.iter().map(|i| by_id[i.as_str()].clone()).collect();
        let mut p = self.state().clone();
        set_groups(&mut p, ordered.clone());
        self.commit(p, None);
        Ok(Applied { what: "reordered", select: None, answer: json!({"groups": ordered.iter().map(public).collect::<Vec<_>>()}) })
    }

    /// `duplicate_capture_group`: a copy at the end, "<name> copy", its sheets with ids and files of
    /// their own over the same frozen bytes.
    pub fn duplicate_capture_group(&mut self, gid: &str) -> Result<Applied, String> {
        let (_, group) = find(self.state(), gid)?;
        let new_gid = self.new_id();
        let mut p = self.state().clone();
        let mut sheets_out = Vec::new();
        for s in group.get("sheets").and_then(Value::as_array).into_iter().flatten() {
            let Some(bytes) = s.get("file").and_then(Value::as_str).and_then(|f| p.staged.get(f)).cloned() else { continue };
            let sid = self.new_id();
            let file = format!("staging/{new_gid}-{sid}.svg");
            let mut s2 = s.clone();
            s2["id"] = json!(sid);
            s2["file"] = json!(file);
            Arc::make_mut(&mut p.staged).insert(file, bytes);
            sheets_out.push(s2);
        }
        let mut copy = group.clone();
        copy["id"] = json!(new_gid);
        copy["name"] = json!(format!("{} copy", group.get("name").and_then(Value::as_str).unwrap_or("capture")));
        copy["sheets"] = Value::Array(sheets_out);
        let mut list = groups(&p);
        list.push(copy.clone());
        set_groups(&mut p, list);
        self.commit(p, None);
        Ok(Applied { what: "duplicated", select: None, answer: json!({"group": public(&copy)}) })
    }

    /// `rebake_capture_group`: the group's own format again against the live document, its sheets
    /// replaced in place (same id and name). A batch (A/B) group is refused, as in the web app.
    pub fn rebake_capture_group(&mut self, gid: &str) -> Result<Applied, String> {
        let (i, group) = find(self.state(), gid)?;
        let kind = group.get("kind").and_then(Value::as_str).unwrap_or("");
        if !matches!(kind, "sheet" | "frame" | "plot") {
            return Err(format!("\"{kind}\" captures are derived from OTHER captures, not the live project — re-bake those instead"));
        }
        let mut fmt = group.get("format").cloned().unwrap_or_else(|| json!({}));
        fmt["kind"] = json!(kind);
        fmt["compensated"] = json!(false);
        let docs = render(self, &fmt)?;
        if !has_geometry(&docs) {
            return Err("nothing to re-bake (no resolved geometry at this capture's settings)".into());
        }
        let (sheet_list, files) = sheets_for(self, gid, &docs);
        let mut p = self.state().clone();
        for s in group.get("sheets").and_then(Value::as_array).into_iter().flatten() {
            if let Some(f) = s.get("file").and_then(Value::as_str) {
                Arc::make_mut(&mut p.staged).remove(f);
            }
        }
        for (f, b) in files {
            Arc::make_mut(&mut p.staged).insert(f, b);
        }
        let mut rebaked = group.clone();
        rebaked["sheets"] = Value::Array(sheet_list);
        rebaked["snapshot"] = Value::Null;
        rebaked["warnings"] = json!([]);
        rebaked["format"] = fmt;
        let mut list = groups(&p);
        list[i] = rebaked.clone();
        set_groups(&mut p, list);
        self.commit(p, None);
        Ok(Applied { what: "re-baked", select: None, answer: json!({"group": public(&rebaked)}) })
    }

    /// `insert_staged_sheet`: one baked layer per pass of the sheet, on top, named
    /// "<group> · <sheet> · <pen>", wearing the pass's pen; every layer that was there is hidden.
    /// The way a frozen sheet becomes editable layers again.
    pub fn insert_staged_sheet(&mut self, gid: &str, sid: Option<&str>) -> Result<Applied, String> {
        let (_, group) = find(self.state(), gid)?;
        let sheet = sheet_of(&group, sid)?.clone();
        let passes = staged(self.state(), gid, sheet.get("id").and_then(Value::as_str))?;
        let infos = sheet.get("passes").and_then(Value::as_array).cloned().unwrap_or_default();
        let gname = get_str(group.as_object().unwrap_or(&Map::new()), "name").unwrap_or("capture").to_string();
        let sname = sheet.get("name").and_then(Value::as_str).unwrap_or("sheet").to_string();
        let mut p = self.state().clone();
        let before = p.layers.len();
        let mut created = Vec::new();
        for (i, pass) in passes.into_iter().enumerate() {
            let pname = infos.get(i).and_then(|x| x.get("name")).and_then(Value::as_str).unwrap_or("no pen").to_string();
            let id = loop {
                let id = self.new_id();
                if p.layer_index(&id).is_none() {
                    break id;
                }
            };
            let pen = (!pass.pen_id.is_empty()).then(|| pass.pen_id.clone());
            let layer = crate::model::complete_layer(
                &json!({"id": id, "name": format!("{gname} · {sname} · {pname}"), "source": {"type": "baked"}, "pen_id": pen}),
                None,
            )?;
            p.layers.push(Arc::new(layer));
            p.geometry.insert(id.clone(), crate::model::Block::new(pass.paths));
            self.snapshot_pen(&mut p, pen.as_deref());
            created.push(id);
        }
        for i in 0..before {
            p.layer_mut(i).insert("visible".into(), json!(false));
        }
        self.commit(p, None);
        let layers: Vec<Value> = created.iter().filter_map(|id| self.state().layer(id).ok().map(|l| Value::Object(l.clone()))).collect();
        Ok(Applied { what: "inserted", select: Some(created), answer: json!({"layers": layers}) })
    }
}

/// The ids every group and sheet of `state` names, for a check.
pub fn files(state: &State) -> Vec<String> {
    groups(state)
        .iter()
        .flat_map(|g| g.get("sheets").and_then(Value::as_array).cloned().unwrap_or_default())
        .filter_map(|s| s.get("file").and_then(Value::as_str).map(String::from))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::State;

    fn corner(x: f64, y: f64) -> Value {
        json!({"x": x, "y": y, "in_handle": null, "out_handle": null, "join": "corner"})
    }

    fn doc() -> Document {
        let mut d = Document::new(State::from_python_json(&json!({"name": "tray"})).unwrap());
        for (x, y) in [(20.0, 20.0), (61.3, 40.7)] {
            let sub = json!({"anchors": [corner(x, y), corner(x + 30.1, y), corner(x + 30.1, y + 25.3)], "closed": false});
            d.add_generator_layer("pen", &json!({"subpaths": [sub]}).as_object().cloned().unwrap()).unwrap();
        }
        d
    }

    fn params(v: Value) -> Obj {
        v.as_object().cloned().unwrap()
    }

    #[test]
    fn a_tray_sheet_reads_back_within_a_nanometre() {
        let mut d = doc();
        let a = d.capture_to_staging(&params(json!({"kind": "sheet", "cols": 2, "rows": 1, "frames": 2, "marks": true}))).unwrap();
        let gid = a.answer["group"]["id"].as_str().unwrap().to_string();
        let spec = Spec::from_json(&json!({"cols": 2, "rows": 1, "frames": 2, "marks": true})).unwrap();
        let want = sheets::page(d.state(), &[], &[], &spec, 0, &|| false, &|_, _| {}).unwrap();
        let got = staged(d.state(), &gid, None).unwrap();
        assert_eq!(got.len(), want.passes.len());
        let mut worst = 0.0f64;
        for (g, w) in got.iter().zip(&want.passes) {
            assert_eq!(g.pen_id, w.pen_id);
            assert_eq!(g.paths.len(), w.paths.len());
            for (p, q) in g.paths.iter().zip(&w.paths) {
                assert_eq!(p.points.len(), q.points.len());
                for (a, b) in p.points.iter().zip(&q.points) {
                    worst = worst.max((a.0 - b.0).abs()).max((a.1 - b.1).abs());
                }
            }
        }
        assert!(worst < 1e-9, "read back {worst:e} mm off");
        eprintln!("largest read-back difference: {worst:e} mm");
    }

    #[test]
    fn every_tray_operation_is_one_undo_step() {
        let mut d = doc();
        let layers = d.state().layers.len();
        let rev = d.rev();
        let g = d.capture_to_staging(&params(json!({"kind": "plot", "name": "  "}))).unwrap().answer["group"].clone();
        let gid = g["id"].as_str().unwrap().to_string();
        assert_eq!(g["name"], json!("plot capture"));
        assert_eq!(d.state().staged.len(), 1);
        d.rename_capture_group(&gid, "kept").unwrap();
        let dup = d.duplicate_capture_group(&gid).unwrap().answer["group"]["id"].as_str().unwrap().to_string();
        assert_eq!(d.state().staged.len(), 2);
        d.reorder_capture_groups(&[dup.clone(), gid.clone()]).unwrap();
        assert!(d.reorder_capture_groups(&[gid.clone()]).is_err(), "a partial order is refused");
        d.rebake_capture_group(&gid).unwrap();
        let ins = d.insert_staged_sheet(&gid, None).unwrap();
        assert_eq!(d.state().layers.len(), layers + 1, "one pass, one baked layer");
        assert!(ins.select.is_some());
        assert!(d.state().layers[..layers].iter().all(|l| l.get("visible") == Some(&json!(false))));
        d.delete_capture_group(&dup).unwrap();
        assert_eq!(list(d.state()).len(), 1);
        assert_eq!(d.rev(), rev + 7);
        for _ in 0..7 {
            d.undo().unwrap();
        }
        assert!(list(d.state()).is_empty() && d.state().staged.is_empty());
        assert_eq!(d.state().layers.len(), layers);
        assert!(d.capture_to_staging(&params(json!({"kind": "sheet", "cols": 13}))).is_err());
        assert!(d.capture_to_staging(&params(json!({"kind": "nope"}))).is_err());
        assert!(d.rename_capture_group("missing", "x").is_err());
    }

    #[test]
    fn a_capture_of_nothing_is_refused_and_changes_nothing() {
        let mut d = Document::new(State::from_python_json(&json!({"name": "empty"})).unwrap());
        let rev = d.rev();
        assert!(d.capture_to_staging(&params(json!({"kind": "plot"}))).is_err());
        assert_eq!(d.rev(), rev);
        assert!(!d.can_undo());
    }

    #[test]
    fn zip_and_crop() {
        let z = crate::export::zip(&[("a.svg".into(), b"hello".to_vec()), ("b/c.svg".into(), vec![])]).unwrap();
        assert_eq!(&z[0..4], b"PK\x03\x04");
        assert_eq!(&z[z.len() - 22..z.len() - 18], b"PK\x05\x06");
        let crossing = vec![Path { points: vec![(-10.0, 5.0), (5.0, 5.0), (5.0, 20.0), (15.0, 5.0)], filled: true }];
        let cut = crate::export::crop(&crossing, (0.0, 0.0, 10.0, 10.0));
        assert_eq!(cut.len(), 1, "the last segment passes outside the corner");
        assert_eq!(cut[0].points, vec![(0.0, 5.0), (5.0, 5.0), (5.0, 10.0)]);
        assert!(cut.iter().all(|p| p.points.iter().all(|&(x, y)| (0.0..=10.0).contains(&x) && (0.0..=10.0).contains(&y))));
        assert_eq!(crate::export::safe_name("a/b: c#1"), "a_b_ c#1");
    }
}
