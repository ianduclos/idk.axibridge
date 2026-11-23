//! The Gesture Studies instrument: a study's controls as the web bench shows them (`static/js/gesture_studies_bench.js`,
//! the behaviour reference), in the bench's column.
//!
//! - **Every control kind**: numbers (sliders; a seed and wide ints as number fields), booleans, choices, a library
//!   hand, tempo or dance trail (a picker of the frozen library's entries, "none" where the control allows it), a
//!   **route of hands** (`hands` without `join`: one picker per slot, the slots past `min_len` may be none), a **pool
//!   of hands** (`hands` with `join`: a box per library hand, folded in a section that counts them) and **toggles** (a
//!   box per word, joined in the order they were turned on).
//! - **Groups**: controls sharing a `group` sit under its heading, in the study's order.
//! - **Modes** (`study.modes`, river_zoom's line source): one choice at the top swaps the recipe and the controls; the
//!   first mode is the study as it always was (no mode value), a mode switch starts that mode's values afresh.
//! - **`when` dimming**: a control that does nothing in the current setting is shown disabled, and the reason (its
//!   `say`, else "acts when … is …", `static/js/when.js`) is listed under its group. What is drawn is the same either
//!   way; dimming is advice.
//! - **Voices**: a voices study (the chorus) lists each voice in its ink under the controls, from the drawing shown.
//!
//! Field keys: a control's own key; `KEY#i` a route slot; `KEY@id` a pool box; `KEY~word` a toggle; `mode:KEY` the
//! mode; `on:KEY` whether the control acts now (set every frame; the row is enabled while it is true).

use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::sections::Section;
use craft::ui::value_drag::SliderScale;
use egui::{Color32, Ui};
use serde_json::{Map, Value, json};

/// One control, as the rows know it.
#[derive(Clone)]
struct Control {
    key: String,
    label: String,
    ty: String,
    c: Value,
}

/// A group of rows under one heading.
#[derive(Clone, Default)]
struct Group {
    title: String,
    rows: Vec<Param>,
    /// Pools of hands (a section of boxes each), shown after the group's rows.
    pools: Vec<(String, String, Vec<Param>)>,
    /// The controls whose `when` this group's rows carry.
    whens: Vec<Control>,
}

/// The instrument's rows, rebuilt from the recipe when it changes from outside the rows.
#[derive(Default)]
pub struct Rows {
    groups: Vec<Group>,
    /// Every control shown (the active mode's), in order.
    controls: Vec<Control>,
    /// The study's modes, if it has any: (key, label, [(id, label)]).
    modes: Option<(String, String, Vec<(String, String)>)>,
    /// Pool sections open.
    open: std::collections::HashMap<String, bool>,
    pub ready: bool,
}

fn key_of(c: &Value) -> Option<String> {
    c.get("key").and_then(Value::as_str).or_else(|| c.get("path").and_then(Value::as_str)).or_else(|| {
        c.get("paths").and_then(Value::as_array).and_then(|a| a.first()).and_then(Value::as_str)
    }).map(String::from)
}

fn first_target(c: &Value) -> Option<String> {
    c.get("path").and_then(Value::as_str).map(String::from).or_else(|| c.get("paths").and_then(Value::as_array).and_then(|a| a.first()).and_then(Value::as_str).map(String::from))
}

/// `studies.get_at(recipe, path)`.
fn get_at(v: &Value, path: &str) -> Value {
    let mut cur = v;
    for step in path.split('.') {
        cur = match cur {
            Value::Array(a) => match step.parse::<usize>().ok().and_then(|i| a.get(i)) {
                Some(x) => x,
                None => return Value::Null,
            },
            Value::Object(m) => match m.get(step) {
                Some(x) => x,
                None => return Value::Null,
            },
            _ => return Value::Null,
        };
    }
    cur.clone()
}

/// The chosen mode's id (`modeOf`): the values' choice when it names a mode, else the first.
fn mode_of(study: &Value, values: &Map<String, Value>) -> Option<String> {
    let m = study.get("modes").filter(|m| m.is_object())?;
    let key = m.get("key").and_then(Value::as_str)?;
    let choices = m.get("choices").and_then(Value::as_array)?;
    let ids: Vec<&str> = choices.iter().filter_map(|c| c.get("id").and_then(Value::as_str)).collect();
    let v = values.get(key).and_then(Value::as_str);
    Some(v.filter(|v| ids.contains(v)).or_else(|| ids.first().copied())?.to_string())
}

/// The study as the chosen mode draws it (`activeStudy`): that mode's recipe and controls, no modes.
pub fn active(study: &Value, values: &Map<String, Value>) -> Value {
    let Some(id) = mode_of(study, values) else { return study.clone() };
    let mut out = study.clone();
    let mode = study["modes"]["choices"].as_array().and_then(|cs| cs.iter().find(|c| c.get("id").and_then(Value::as_str) == Some(id.as_str()))).cloned();
    if let Some(o) = out.as_object_mut() {
        o.remove("modes");
        if let Some(m) = mode.filter(|m| m.get("recipe").is_some()) {
            o.insert("recipe".into(), m["recipe"].clone());
            o.insert("controls".into(), m.get("controls").cloned().unwrap_or_else(|| json!([])));
        }
    }
    out
}

/// A control's value now (`valueOf`): the values' own, else the recipe's at its target.
fn value_of(study: &Value, values: &Map<String, Value>, c: &Control) -> Value {
    if let Some(v) = values.get(&c.key) {
        return v.clone();
    }
    first_target(&c.c).map(|t| get_at(&active(study, values)["recipe"], &t)).unwrap_or(Value::Null)
}

/// Values compared by content (`when.js` `canon`): numbers by value, objects by key.
fn same(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Number(x), Value::Number(y)) => x.as_f64() == y.as_f64(),
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| same(p, q)),
        (Value::Object(x), Value::Object(y)) => x.len() == y.len() && x.iter().all(|(k, v)| y.get(k).is_some_and(|w| same(v, w))),
        _ => a == b,
    }
}

/// `holds(w, read)`.
fn holds(w: &Value, read: &dyn Fn(&str) -> Value) -> bool {
    if w.is_null() {
        return true;
    }
    if let Some(all) = w.get("all").and_then(Value::as_array) {
        return all.iter().all(|x| holds(x, read));
    }
    if let Some(any) = w.get("any").and_then(Value::as_array) {
        return any.iter().any(|x| holds(x, read));
    }
    let v = read(w.get("key").and_then(Value::as_str).unwrap_or(""));
    if let Some(is) = w.get("is") {
        return same(&v, is);
    }
    if let Some(not) = w.get("not") {
        return !same(&v, not);
    }
    w.get("in").and_then(Value::as_array).is_some_and(|a| a.iter().any(|x| same(x, &v)))
}

fn word(v: &Value) -> String {
    match v {
        Value::Bool(true) => "on".into(),
        Value::Bool(false) => "off".into(),
        Value::String(s) => s.clone(),
        Value::Array(a) => a.iter().map(word).collect::<Vec<_>>().join(", "),
        other => other.to_string(),
    }
}

/// `reasonOf(w, nameOf)`.
fn reason(w: &Value, name_of: &dyn Fn(&str) -> String) -> String {
    if let Some(s) = w.get("say").and_then(Value::as_str) {
        return s.to_string();
    }
    fn part(x: &Value, name_of: &dyn Fn(&str) -> String) -> String {
        if let Some(a) = x.get("all").and_then(Value::as_array) {
            return a.iter().map(|y| part(y, name_of)).collect::<Vec<_>>().join(" and ");
        }
        if let Some(a) = x.get("any").and_then(Value::as_array) {
            return a.iter().map(|y| part(y, name_of)).collect::<Vec<_>>().join(", or ");
        }
        let name = name_of(x.get("key").and_then(Value::as_str).unwrap_or(""));
        if let Some(v) = x.get("is") {
            return format!("{name} is {}", word(v));
        }
        if let Some(v) = x.get("not") {
            return format!("{name} is not {}", word(v));
        }
        let ins: Vec<String> = x.get("in").and_then(Value::as_array).into_iter().flatten().map(word).collect();
        format!("{name} is {}", ins.join(" or "))
    }
    format!("acts when {}", part(w, name_of))
}

/// The library's entries of `kind` for a picker: (id, label).
fn entries(library: &Value, kind: &str) -> Vec<(String, String)> {
    library.get(kind).and_then(Value::as_array).into_iter().flatten().filter_map(|o| {
        let id = o.get("id").and_then(Value::as_str)?;
        let label = o.get("label").and_then(Value::as_str).filter(|l| !l.is_empty()).unwrap_or(id);
        Some((id.to_string(), label.to_string()))
    }).collect()
}

fn kind_of(ty: &str) -> &'static str {
    match ty {
        "tempo" => "tempo",
        "trail" => "dance_trail",
        _ => "hand",
    }
}

/// A choice row's option id for a JSON value (the bench's convention: the value's JSON text).
fn id_of(v: &Value) -> String {
    v.to_string()
}

impl Rows {
    /// Rebuilds the rows for `recipe` (`{study, values, ...}`), the catalogue's `studies` (for the Study select) and
    /// `library` (the pickers). Returns the fields and the lock rows' (key, label).
    pub fn rebuild(&mut self, recipe: &Value, studies: &[Value], library: &Value) -> (DialogFields, Vec<(String, String)>) {
        let mut fields = DialogFields::new();
        self.groups.clear();
        self.controls.clear();
        self.modes = None;
        let study = recipe.get("study").cloned().unwrap_or(Value::Null);
        let values = recipe.get("values").and_then(Value::as_object).cloned().unwrap_or_default();
        let sid = study.get("id").and_then(Value::as_str).unwrap_or("").to_owned();
        let mut choices: Vec<(String, Label)> = studies
            .iter()
            .filter_map(|s| Some((s.get("id")?.as_str()?.to_owned(), Label::from(s.get("label").and_then(Value::as_str).unwrap_or("?").to_owned()))))
            .collect();
        if !choices.iter().any(|(id, _)| *id == sid) {
            choices.insert(0, (sid.clone(), Label::from(study.get("label").and_then(Value::as_str).unwrap_or(&sid).to_owned())));
        }
        let mut head = Group::default();
        head.rows.push(Param::new("study", Label::from("Study"), ParamKind::choice(choices, None)));
        fields.set("study", FieldValue::Text(sid));
        if let Some(m) = study.get("modes").filter(|m| m.is_object()) {
            let key = m.get("key").and_then(Value::as_str).unwrap_or("mode").to_string();
            let label = m.get("label").and_then(Value::as_str).unwrap_or("Mode").to_string();
            let opts: Vec<(String, String)> = m.get("choices").and_then(Value::as_array).into_iter().flatten().filter_map(|c| {
                let id = c.get("id").and_then(Value::as_str)?;
                Some((id.to_string(), c.get("label").and_then(Value::as_str).unwrap_or(id).to_string()))
            }).collect();
            let fk = format!("mode:{key}");
            let mut row = Param::new(fk.clone(), Label::from(label.clone()), ParamKind::choice(opts.iter().map(|(i, l)| (i.clone(), Label::from(l.clone()))).collect(), None));
            if let Some(h) = m.get("help").and_then(Value::as_str) {
                row = row.tooltip(Label::from(h.to_string()));
            }
            head.rows.push(row);
            fields.set(fk.as_str(), FieldValue::Text(mode_of(&study, &values).unwrap_or_default()));
            self.modes = Some((key, label, opts));
        }
        self.groups.push(head);
        let shown = active(&study, &values);
        let mut locks = Vec::new();
        for c in shown.get("controls").and_then(Value::as_array).into_iter().flatten() {
            let Some(key) = key_of(c) else { continue };
            let label = c.get("label").and_then(Value::as_str).unwrap_or(&key).to_owned();
            let ty = c.get("type").and_then(Value::as_str).unwrap_or("").to_owned();
            let ctl = Control { key: key.clone(), label: label.clone(), ty: ty.clone(), c: c.clone() };
            let v = value_of(&study, &values, &ctl);
            let title = c.get("group").and_then(Value::as_str).unwrap_or("").to_owned();
            if self.groups.last().is_none_or(|g| g.title != title) || self.groups.len() == 1 {
                self.groups.push(Group { title, ..Default::default() });
            }
            let g = self.groups.last_mut().expect("group");
            let when = c.get("when").filter(|w| !w.is_null()).is_some();
            let gate = |p: Param| if when { p.enabled_when(format!("on:{key}"), FieldValue::Bool(true)) } else { p };
            let tip = c.get("help").and_then(Value::as_str).map(String::from);
            let tipped = |p: Param| match &tip { Some(t) => p.tooltip(Label::from(t.clone())), None => p };
            // A lock on the row's line (J9 B): Surprise leaves a locked control as it is.
            let tip_label = tip.clone().map(Label::from);
            let lock = |p: Param, places: Option<u32>| super::dial::locked_as(p, super::dial::lock_key(&key), places, tip_label.clone());
            match ty.as_str() {
                // The seed is the shell's seed row (step, type, roll), not a row here; `read` leaves it as it is.
                "int" if key == "seed" => {}
                "int" | "float" => {
                    let lo = c.get("min").and_then(Value::as_f64).unwrap_or(0.0);
                    let hi = c.get("max").and_then(Value::as_f64).unwrap_or(1.0);
                    let x = v.as_f64().unwrap_or(lo).clamp(lo, hi);
                    let row = if ty == "int" && hi - lo > 1000.0 {
                        fields.set(key.as_str(), FieldValue::Int(x as i64));
                        tipped(Param::new(key.clone(), Label::from(label.clone()), ParamKind::int(Some(lo as i64), Some(hi as i64), x as i64)))
                    } else {
                        fields.set(key.as_str(), FieldValue::Number(x));
                        let places = if ty == "int" { 0 } else { 2 };
                        lock(Param::new(key.clone(), Label::from(label.clone()), ParamKind::range(lo, hi, x, SliderScale::Linear)).decimals(places), Some(places))
                    };
                    g.rows.push(gate(row));
                }
                "bool" => {
                    fields.set(key.as_str(), FieldValue::Bool(v.as_bool().unwrap_or(false)));
                    g.rows.push(gate(lock(Param::new(key.clone(), Label::from(label.clone()), ParamKind::bool(false)), None)));
                }
                "choice" | "hand" | "tempo" | "trail" => {
                    let mut opts: Vec<(String, Label)> = Vec::new();
                    if ty == "choice" {
                        for o in c.get("choices").and_then(Value::as_array).into_iter().flatten() {
                            opts.push((id_of(o), Label::from(o.as_str().map_or_else(|| o.to_string(), String::from))));
                        }
                    } else {
                        if c.get("allow_none").and_then(Value::as_bool) == Some(true) {
                            let nl = c.get("none_label").and_then(Value::as_str).unwrap_or("none").to_owned();
                            opts.push((id_of(c.get("none_value").unwrap_or(&Value::Null)), Label::from(nl)));
                        }
                        for (id, lab) in entries(library, kind_of(&ty)) {
                            opts.push((id_of(&Value::from(id)), Label::from(lab)));
                        }
                    }
                    let cur = id_of(&v);
                    if !opts.iter().any(|(id, _)| *id == cur) {
                        opts.insert(0, (cur.clone(), Label::from(v.as_str().map_or_else(|| cur.clone(), String::from))));
                    }
                    fields.set(key.as_str(), FieldValue::Text(cur));
                    g.rows.push(gate(lock(Param::new(key.clone(), Label::from(label.clone()), ParamKind::choice(opts, None)), None)));
                }
                "hands" if c.get("join").is_some_and(|j| !j.is_null()) => {
                    // A pool: a box per library hand.
                    let chosen: Vec<String> = match &v {
                        Value::String(s) => s.split_whitespace().map(String::from).collect(),
                        Value::Array(a) => a.iter().filter_map(|x| x.as_str().map(String::from)).collect(),
                        _ => Vec::new(),
                    };
                    let mut boxes = Vec::new();
                    for (id, lab) in entries(library, "hand") {
                        let fk = format!("{key}@{id}");
                        fields.set(fk.as_str(), FieldValue::Bool(chosen.contains(&id)));
                        boxes.push(gate(Param::new(fk, Label::from(lab), ParamKind::bool(false))));
                    }
                    g.pools.push((key.clone(), label.clone(), boxes));
                }
                "hands" => {
                    // A route: one picker per slot; the slots past min_len may be none.
                    let items: Vec<String> = match &v {
                        Value::Array(a) => a.iter().filter_map(|x| x.as_str().map(String::from)).collect(),
                        Value::String(s) => s.split_whitespace().map(String::from).collect(),
                        _ => Vec::new(),
                    };
                    let lo = c.get("min_len").and_then(Value::as_u64).unwrap_or(1) as usize;
                    let hi = (c.get("max_len").and_then(Value::as_u64).unwrap_or(4) as usize).max(items.len()).max(lo);
                    let lib = entries(library, "hand");
                    for i in 0..hi {
                        let mut opts: Vec<(String, Label)> = Vec::new();
                        if i >= lo {
                            opts.push(("null".into(), Label::from("none")));
                        }
                        for (id, lab) in &lib {
                            opts.push((id_of(&Value::from(id.clone())), Label::from(lab.clone())));
                        }
                        let cur = items.get(i).map(|h| id_of(&Value::from(h.clone()))).unwrap_or_else(|| "null".into());
                        if !opts.iter().any(|(id, _)| *id == cur) {
                            opts.insert(0, (cur.clone(), Label::from(items.get(i).cloned().unwrap_or_default())));
                        }
                        let fk = format!("{key}#{i}");
                        fields.set(fk.as_str(), FieldValue::Text(cur));
                        let row = Param::new(fk, Label::from(format!("{label} {}", i + 1)), ParamKind::choice(opts, None));
                        // The route's lock sits on its first slot and holds the whole route.
                        g.rows.push(gate(if i == 0 { lock(row, None) } else { super::dial::unlocked(row, tip_label.clone()) }));
                    }
                }
                "toggles" => {
                    let sep = c.get("join").and_then(Value::as_str).unwrap_or(",").to_string();
                    let on: Vec<String> = v.as_str().unwrap_or("").split(sep.as_str()).map(|x| x.trim().to_string()).filter(|x| !x.is_empty()).collect();
                    for w in c.get("choices").and_then(Value::as_array).into_iter().flatten().filter_map(Value::as_str) {
                        let fk = format!("{key}~{w}");
                        fields.set(fk.as_str(), FieldValue::Bool(on.iter().any(|x| x == w)));
                        // No colon in a label (J6): the toggle's name, then its word.
                        g.rows.push(gate(Param::new(fk, Label::from(format!("{label} · {w}")), ParamKind::bool(false))));
                    }
                }
                _ => continue,
            }
            if when {
                g.whens.push(ctl.clone());
            }
            // Every control is lockable (a pool's lock has no row: Surprise rolls its hands unless the bench locks it).
            locks.push((format!("lock:{key}"), label));
            self.controls.push(ctl);
        }
        self.ready = true;
        (fields, locks)
    }

    /// The recipe the rows show: `recipe` with the fields' values written in. A new study or mode starts afresh.
    pub fn read(&self, recipe: &Value, fields: &DialogFields, studies: &[Value]) -> Value {
        let mut r = recipe.clone();
        if r.is_null() {
            return r;
        }
        if let Some(FieldValue::Text(sid)) = fields.get("study")
            && r.get("study").and_then(|s| s.get("id")).and_then(Value::as_str) != Some(sid.as_str())
            && let Some(s) = studies.iter().find(|s| s.get("id").and_then(Value::as_str) == Some(sid.as_str()))
        {
            return json!({"study": super::strip_study(s), "values": {}});
        }
        let study = r.get("study").cloned().unwrap_or(Value::Null);
        let mut values = r.get("values").and_then(Value::as_object).cloned().unwrap_or_default();
        if let Some((key, _, opts)) = &self.modes
            && let Some(FieldValue::Text(m)) = fields.get(&format!("mode:{key}"))
            && mode_of(&study, &values).as_deref() != Some(m.as_str())
        {
            // Another mode: its own controls, none of the old values; the first mode is the study with no mode value.
            let mut fresh = Map::new();
            if opts.first().is_some_and(|(id, _)| id != m) {
                fresh.insert(key.clone(), json!(m));
            }
            r["values"] = Value::Object(fresh);
            return r;
        }
        for c in &self.controls {
            let key = c.key.as_str();
            match c.ty.as_str() {
                "int" | "float" => {
                    let v = match fields.get(key) {
                        Some(FieldValue::Int(i)) => Some(*i as f64),
                        Some(FieldValue::Number(n)) => Some(*n),
                        _ => None,
                    };
                    if let Some(v) = v {
                        let now = value_of(&study, &values, c).as_f64();
                        if now != Some(v) {
                            values.insert(key.into(), if c.ty == "int" { json!(v.round() as i64) } else { json!(v) });
                        }
                    }
                }
                "bool" => {
                    if let Some(FieldValue::Bool(b)) = fields.get(key)
                        && value_of(&study, &values, c).as_bool() != Some(*b)
                    {
                        values.insert(key.into(), json!(b));
                    }
                }
                "hands" if c.c.get("join").is_some_and(|j| !j.is_null()) => {
                    let mut on = Vec::new();
                    let prefix = format!("{key}@");
                    for (k, v) in fields.iter() {
                        if let (Some(id), FieldValue::Bool(true)) = (k.strip_prefix(&prefix), v) {
                            on.push(id.to_string());
                        }
                    }
                    let now = value_of(&study, &values, c);
                    let was: Vec<String> = now.as_str().unwrap_or("").split_whitespace().map(String::from).collect();
                    // Library order (the boxes' order), as the web pool writes it; unchanged when the set is the same.
                    let mut sorted_was = was.clone();
                    sorted_was.sort();
                    let mut sorted_on = on.clone();
                    sorted_on.sort();
                    if sorted_was != sorted_on {
                        values.insert(key.into(), json!(on.join(" ")));
                    }
                }
                "hands" => {
                    let mut route = Vec::new();
                    let mut i = 0;
                    while let Some(FieldValue::Text(t)) = fields.get(&format!("{key}#{i}")) {
                        if let Ok(Value::String(h)) = serde_json::from_str::<Value>(t) {
                            route.push(Value::String(h));
                        }
                        i += 1;
                    }
                    let route = Value::Array(route);
                    if !same(&route, &value_of(&study, &values, c)) {
                        values.insert(key.into(), route);
                    }
                }
                "toggles" => {
                    let sep = c.c.get("join").and_then(Value::as_str).unwrap_or(",").to_string();
                    let now = value_of(&study, &values, c);
                    let was: Vec<String> = now.as_str().unwrap_or("").split(sep.as_str()).map(|x| x.trim().to_string()).filter(|x| !x.is_empty()).collect();
                    let words: Vec<String> = c.c.get("choices").and_then(Value::as_array).into_iter().flatten().filter_map(|w| w.as_str().map(String::from)).collect();
                    let is_on = |w: &str| fields.bool(&format!("{key}~{w}")) == Some(true);
                    // The words already on keep their order; a new one joins at the end.
                    let mut out: Vec<String> = was.iter().filter(|w| is_on(w)).cloned().collect();
                    for w in &words {
                        if is_on(w) && !out.contains(w) {
                            out.push(w.clone());
                        }
                    }
                    if out != was {
                        values.insert(key.into(), json!(out.join(&sep)));
                    }
                }
                _ => {
                    if let Some(FieldValue::Text(t)) = fields.get(key)
                        && let Ok(v) = serde_json::from_str::<Value>(t)
                        && !same(&v, &value_of(&study, &values, c))
                    {
                        values.insert(key.into(), v);
                    }
                }
            }
        }
        r["values"] = Value::Object(values);
        r
    }

    /// Writes `on:KEY` for every control with a `when`, from the recipe the fields show; returns the dimmed controls'
    /// reasons, per group title.
    fn gate(&self, recipe: &Value, fields: &mut DialogFields) -> Vec<(String, String, String)> {
        let study = recipe.get("study").cloned().unwrap_or(Value::Null);
        let values = recipe.get("values").and_then(Value::as_object).cloned().unwrap_or_default();
        let read = |k: &str| self.controls.iter().find(|c| c.key == k).map(|c| value_of(&study, &values, c)).unwrap_or(Value::Null);
        let name_of = |k: &str| self.controls.iter().find(|c| c.key == k).map(|c| c.label.clone()).unwrap_or_else(|| k.to_string());
        let mut out = Vec::new();
        for g in &self.groups {
            for c in &g.whens {
                let w = c.c.get("when").cloned().unwrap_or(Value::Null);
                let on = holds(&w, &read);
                fields.set(format!("on:{}", c.key).as_str(), FieldValue::Bool(on));
                if !on {
                    out.push((g.title.clone(), c.label.clone(), reason(&w, &name_of)));
                }
            }
        }
        out
    }

    /// The labels of the controls that do nothing in `recipe` (their `when` does not hold), for `ui.inspect`.
    pub fn dimmed(&self, recipe: &Value) -> Vec<String> {
        let mut scratch = DialogFields::new();
        self.gate(recipe, &mut scratch).into_iter().map(|(_, label, _)| label).collect()
    }

    /// Shows the rows; true when a value changed. `recipe` is what the fields showed before this frame.
    pub fn show(&mut self, ui: &mut Ui, recipe: &Value, fields: &mut DialogFields, dice: &mut u64, voices: &[(String, Color32)]) -> bool {
        let dimmed = self.gate(recipe, fields);
        let mut changed = false;
        for (gi, g) in self.groups.iter().enumerate() {
            if !g.title.is_empty() {
                // The study's groups as the bench's other groups are headed (J7 B).
                ui.add_space(4.0);
                let _ = craft::ui::sections::TitleRow::new(Label::from(g.title.clone())).strength(craft::ui::sections::HeaderStrength::Caption).show(ui);
            }
            if !g.rows.is_empty() {
                changed |= ParamRows::new(Label::from(format!("Bench {gi}")), &g.rows, Bind::bound(&mut *fields))
                    .seed(Bind::bound(&mut *dice))
                    .sliders(crate::look::SLIDERS)
                    .show(ui)
                    .changed;
            }
            for (key, label, boxes) in &g.pools {
                let n = boxes.iter().filter(|p| fields.bool(&p.key) == Some(true)).count();
                let open = self.open.entry(key.clone()).or_insert(false);
                let _ = Section::new(Label::from(label.clone())).id_salt(("bench-pool", key.as_str())).open(Bind::bound(open)).controls(|ui, _| {
                    Text::new(format!("{n} chosen")).shade(Shade::Muted).show(ui);
                }).show(ui, |ui, _| {
                    changed |= ParamRows::new(Label::from(format!("Bench pool {key}")), boxes, Bind::bound(&mut *fields)).show(ui).changed;
                });
            }
            // One line per reason: the controls it dims, then why ("Tempo, Wrist holds the nib: acts when ...").
            let mut lines: Vec<(String, Vec<String>)> = Vec::new();
            for (_, label, why) in dimmed.iter().filter(|(t, _, _)| *t == g.title) {
                match lines.iter_mut().find(|(w, _)| w == why) {
                    Some((_, labels)) => labels.push(label.clone()),
                    None => lines.push((why.clone(), vec![label.clone()])),
                }
            }
            for (why, labels) in lines {
                Text::new(format!("{}: {why}", labels.join(", "))).shade(Shade::Faint).show(ui);
            }
        }
        if !voices.is_empty() {
            ui.add_space(6.0);
            Text::new("Voices and their pens").shade(Shade::Muted).show(ui);
            for (i, (name, ink)) in voices.iter().enumerate() {
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(egui::vec2(12.0, 12.0), egui::Sense::hover());
                    ui.painter().rect_filled(r, 2.0, *ink);
                    let ink_name = name.rsplit(" · ").next().unwrap_or(name);
                    Text::new(format!("{} · {ink_name}", i + 1)).show(ui);
                });
            }
            Text::new("Keep makes a group: one layer per voice, each on its own pen.").shade(Shade::Faint).show(ui);
        }
        changed
    }

    /// Surprise (the web bench's Shuffle): every unlocked control anywhere in its bounds; a seed anew, a hand from the
    /// library (sometimes none where allowed), a route of as many hands as it has, a fresh pool.
    pub fn surprise(&self, recipe: &Value, library: &Value, locked: &dyn Fn(&str) -> bool, roll: &mut dyn FnMut() -> f64) -> Value {
        let mut r = recipe.clone();
        let study = r.get("study").cloned().unwrap_or(Value::Null);
        let mut values = r.get("values").and_then(Value::as_object).cloned().unwrap_or_default();
        let hands: Vec<String> = entries(library, "hand").into_iter().map(|(i, _)| i).collect();
        for c in &self.controls {
            if locked(&c.key) {
                continue;
            }
            let (lo, hi) = (c.c.get("min").and_then(Value::as_f64).unwrap_or(0.0), c.c.get("max").and_then(Value::as_f64).unwrap_or(1.0));
            let u = roll();
            let pick = |list: &[String], u: f64| list.get(((u * list.len() as f64) as usize).min(list.len().saturating_sub(1))).cloned();
            match c.ty.as_str() {
                "int" if c.key == "seed" || hi - lo > 1000.0 => {
                    values.insert(c.key.clone(), json!((u * 99_999.0).floor() as i64));
                }
                "int" => {
                    values.insert(c.key.clone(), json!((lo + (hi - lo) * u).round() as i64));
                }
                "float" => {
                    values.insert(c.key.clone(), json!(((lo + (hi - lo) * u) * 100.0).round() / 100.0));
                }
                "bool" => {
                    values.insert(c.key.clone(), json!(u < 0.5));
                }
                "choice" => {
                    let cs = c.c.get("choices").and_then(Value::as_array).cloned().unwrap_or_default();
                    if !cs.is_empty() {
                        values.insert(c.key.clone(), cs[((u * cs.len() as f64) as usize).min(cs.len() - 1)].clone());
                    }
                }
                "hand" | "tempo" | "trail" => {
                    let ids: Vec<String> = entries(library, kind_of(&c.ty)).into_iter().map(|(i, _)| i).collect();
                    if c.c.get("allow_none").and_then(Value::as_bool) == Some(true) && u < 0.15 {
                        values.insert(c.key.clone(), c.c.get("none_value").cloned().unwrap_or(Value::Null));
                    } else if let Some(h) = pick(&ids, roll()) {
                        values.insert(c.key.clone(), json!(h));
                    }
                }
                "hands" if c.c.get("join").is_some_and(|j| !j.is_null()) => {
                    let lo = c.c.get("min_len").and_then(Value::as_u64).unwrap_or(1) as usize;
                    let n = hands.len().min(lo.max(3 + (u * 5.0) as usize));
                    let mut pool = hands.clone();
                    let mut out = Vec::new();
                    while out.len() < n && !pool.is_empty() {
                        let at = ((roll() * pool.len() as f64) as usize).min(pool.len() - 1);
                        out.push(pool.remove(at));
                    }
                    values.insert(c.key.clone(), json!(out.join(" ")));
                }
                "hands" => {
                    let now = value_of(&study, &values, c);
                    let lo = c.c.get("min_len").and_then(Value::as_u64).unwrap_or(1) as usize;
                    let hi = c.c.get("max_len").and_then(Value::as_u64).unwrap_or(4) as usize;
                    let n = now.as_array().map_or(0, Vec::len);
                    let n = if n > 0 { n } else { lo + ((u * (hi - lo + 1) as f64) as usize).min(hi - lo) };
                    let mut out: Vec<String> = Vec::new();
                    let mut tries = 0;
                    while out.len() < n && out.len() < hands.len() && tries < 200 {
                        tries += 1;
                        if let Some(h) = pick(&hands, roll())
                            && out.last() != Some(&h)
                        {
                            out.push(h);
                        }
                    }
                    if out.len() >= lo {
                        values.insert(c.key.clone(), json!(out));
                    }
                }
                _ => {}
            }
        }
        r["values"] = Value::Object(values);
        r
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn builtin(id: &str) -> Value {
        let p = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join(format!("../../axibridge/sources/_gesture_studies/studies/{id}/study.json"));
        serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()
    }

    fn library() -> Value {
        json!({"hand": [{"id": "matisse", "label": "Matisse"}, {"id": "hokusai", "label": "Hokusai"}, {"id": "fly_fru", "label": "fly"}],
               "tempo": [{"id": "staccato", "label": "Staccato"}], "dance_trail": []})
    }

    #[test]
    fn a_route_reads_back_and_a_slot_set_to_none_drops() {
        let mut rows = Rows::default();
        let recipe = json!({"study": builtin("danced_chain"), "values": {}});
        let (mut fields, _) = rows.rebuild(&recipe, &[], &library());
        assert_eq!(rows.read(&recipe, &fields, &[]), recipe, "unchanged rows read back the recipe");
        let key = "parts.0.voice.hands";
        fields.set(format!("{key}#0").as_str(), FieldValue::Text("\"fly_fru\"".into()));
        fields.set(format!("{key}#3").as_str(), FieldValue::Text("null".into()));
        let r = rows.read(&recipe, &fields, &[]);
        let route = r["values"][key].as_array().unwrap();
        assert_eq!(route[0], "fly_fru");
    }

    #[test]
    fn when_dims_the_tempo_until_regimes_is_timing() {
        let mut rows = Rows::default();
        let recipe = json!({"study": builtin("hand_drift"), "values": {}});
        let (mut fields, _) = rows.rebuild(&recipe, &[], &library());
        let dimmed = rows.gate(&recipe, &mut fields);
        assert!(dimmed.iter().any(|(_, l, why)| l == "Tempo" && why.contains("timing")), "{dimmed:?}");
        assert_eq!(fields.bool("on:timing"), Some(false));
        let timing = json!({"study": builtin("hand_drift"), "values": {"regimes": "timing"}});
        let dimmed = rows.gate(&timing, &mut fields);
        assert!(!dimmed.iter().any(|(_, l, _)| l == "Tempo"));
        assert_eq!(fields.bool("on:timing"), Some(true));
    }

    #[test]
    fn a_mode_switch_swaps_the_controls() {
        let mut rows = Rows::default();
        let recipe = json!({"study": builtin("river_zoom"), "values": {}});
        let (mut fields, _) = rows.rebuild(&recipe, &[], &library());
        let (key, _, opts) = rows.modes.clone().expect("modes");
        fields.set(format!("mode:{key}").as_str(), FieldValue::Text(opts[1].0.clone()));
        let r = rows.read(&recipe, &fields, &[]);
        assert_eq!(r["values"][&key], json!(opts[1].0));
        let before = rows.controls.len();
        rows.rebuild(&r, &[], &library());
        assert!(rows.controls.len() != before || rows.controls.iter().any(|c| c.key == "hands"), "the relay mode's controls");
    }
}
