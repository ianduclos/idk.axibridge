//! Presets offered in the bench (the web's preset row in its editable working benches: Gesture Studies, Hand Drift,
//! the Magnetic field): a Load preset select of the module's named presets from the module library, which sets the
//! current try's controls to the preset over the module's defaults (`library::resolve`, image inputs kept), as a
//! dial move would (the try is edited in place and redrawn). The generic bench (every generator without an
//! instrument of its own, the Magnetic field included) and Gesture Studies offer them; Territory keeps a frozen
//! recipe and its strokes and Synthesis a score, neither of which a preset's params describe, so they offer none.
//! Saving a preset stays in Layer › Module Library (Save as preset… from a kept layer). A child module of `bench.rs`.

use super::*;
use axibridge_document::library::{self as lib, Library, SOURCE};
use craft::ui::contract::Entry;
use craft::ui::pickers::Select;

/// The keys of the gesture bench's recipe a preset may not set (the web's `getParams` drops them).
const GESTURE_TRANSIENT: [&str; 7] = ["library", "pins", "sampled", "voice", "show", "measure_device", "measure_role"];

impl Bench {
    /// The generator whose presets this bench offers.
    fn preset_module(&self) -> Option<&str> {
        match self.kind {
            Kind::Generic => Some(self.module.as_str()).filter(|m| !m.is_empty()),
            Kind::Gesture => Some("gesture_studies"),
            Kind::Territory | Kind::Synthesis | Kind::Finishes => None,
        }
    }

    /// The current try as the module's params.
    fn preset_params(&self) -> Map<String, Value> {
        let p = if self.kind == Kind::Gesture { gesture_params(&self.recipe) } else { self.recipe.clone() };
        let mut p = p.as_object().cloned().unwrap_or_default();
        if self.kind == Kind::Gesture {
            for k in GESTURE_TRANSIENT {
                p.remove(k);
            }
        }
        p
    }

    /// The resolved preset as the current try's recipe: edited in place and redrawn, the controls rebuilt.
    fn apply_preset(&mut self, params: Map<String, Value>) {
        let r = if self.kind == Kind::Gesture {
            let mut r = self.recipe.as_object().cloned().unwrap_or_default();
            r.insert("values".into(), json!({}));
            for (k, v) in params {
                if !GESTURE_TRANSIENT.contains(&k.as_str()) {
                    r.insert(k, v);
                }
            }
            Value::Object(r)
        } else {
            Value::Object(params)
        };
        self.edited(r);
        self.rebuild();
    }
}

/// The Load preset row, when the module has presets. True when one was applied.
pub fn row(ui: &mut Ui, bench: &mut Bench, library: &Library) -> bool {
    let Some(m) = bench.preset_module().map(str::to_owned) else { return false };
    let presets = lib::presets_for(library, SOURCE, &m);
    if presets.is_empty() {
        return false;
    }
    let mut entries: Vec<Entry<String>> = vec![Entry::new(String::new(), "Defaults")];
    entries.extend(presets.iter().map(|p| Entry::new(p["id"].as_str().unwrap_or("").to_owned(), p["name"].as_str().unwrap_or("").to_owned())));
    let mut applied = false;
    ui.horizontal(|ui| {
        ui.label("Preset");
        let picked = Select::new("Bench preset", Bind::given(String::from("\u{0}")), &entries).placeholder("Load preset…").id_salt("bench-preset").show(ui);
        if let Some(id) = picked.value() {
            let record = presets.iter().find(|p| p["id"].as_str() == Some(id.as_str())).map(|p| (*p).clone());
            match lib::resolve(SOURCE, &m, record.as_ref(), &bench.preset_params()) {
                Ok(params) => {
                    let name = record.as_ref().and_then(|p| p["name"].as_str()).unwrap_or("Defaults").to_owned();
                    bench.apply_preset(params);
                    bench.note = format!("preset {name} loaded");
                    applied = true;
                }
                Err(e) => bench.note = format!("preset not loaded: {e}"),
            }
        }
    });
    ui.add_space(4.0);
    applied
}
