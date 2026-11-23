//! The module browser of New Layer: a dialog with a search field over the engine's generators, grouped as the web
//! app's generator select groups them (Benches, Procedural, Image-driven; superseded generators left out). Add, a
//! double click or Enter makes a layer of the chosen one with its defaults.

use crate::Scene;
use crate::server::{Module, Modules};
use craft::behavior::{DisplayOrder, ItemSource, Selection};
use craft::ui::contract::{Bind, CollectionEvent, Props as _, SelectMode, Show as _, ShowCollection as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::list::{List, ListRow};
use craft::ui::runtime::overlay::CloseReason;
use craft::ui::sections::{DialogRole, FooterButton};
use craft::ui::text::TextField;
use egui::Ui;
use serde_json::Value;
use std::borrow::Cow;

/// The browser while it is open.
pub struct Browser {
    open: bool,
    query: String,
    selection: Selection<String>,
    /// Only the starred generators (`quick.rs`): on by default when any generator is starred, as the web's quick list.
    starred_only: bool,
}

impl Browser {
    pub fn new() -> Self {
        Browser { open: true, query: String::new(), selection: Selection::default(), starred_only: true }
    }
}

/// A row of the list: a group's heading, or a generator by id.
enum Row {
    Heading(&'static str),
    Module { id: String, label: String },
}

struct Rows(Vec<Row>);

impl Rows {
    fn label(&self, at: usize) -> &str {
        match &self.0[at] {
            Row::Heading(label) => label,
            Row::Module { label, .. } => label,
        }
    }
}

impl DisplayOrder<String> for Rows {
    fn len(&self) -> usize {
        self.0.len()
    }

    fn key(&self, at: usize) -> String {
        match &self.0[at] {
            Row::Heading(label) => format!("#{label}"),
            Row::Module { id, .. } => id.clone(),
        }
    }

    fn is_section(&self, at: usize) -> bool {
        matches!(self.0[at], Row::Heading(_))
    }

    fn text(&self, at: usize) -> Option<Cow<'_, str>> {
        Some(Cow::Borrowed(self.label(at)))
    }
}

impl ItemSource<String> for Rows {}

/// A generator's row: in document mode one the Rust engine lacks is made through the Python door, and says so
/// while the door is not up (`python` is the door's state, `None` in engine mode).
fn label_of(module: &Module, python: Option<&axibridge_document::door::Status>) -> String {
    use axibridge_document::door::Status;
    match python {
        Some(status) if !axibridge_document::catalog::source_ported(&module.id) => match status {
            Status::Up => format!("{} (Python)", module.label),
            Status::Starting | Status::Off => format!("{} (Python, starting)", module.label),
            Status::Down(_) => format!("{} (waits for Python)", module.label),
        },
        _ => module.label.clone(),
    }
}

/// The browser's first entries: an empty layer of a drawn kind, selected, with its tool taken, so the next press on
/// the paper draws into it. Key, label, and the module with its empty params.
const DRAW_ENTRIES: [(&str, &str, &str); 3] = [("draw:pen", "Pen", "pen"), ("draw:freehand", "Freehand", "drawing"), ("draw:shape", "Shape", "shape")];

/// Whether a generator's params name an image asset: the web's "Image-driven" group.
fn uses_image(module: &Module) -> bool {
    let Some(properties) = module.schema.get("properties").and_then(Value::as_object) else { return false };
    properties.values().any(|spec| {
        let direct = spec.get("format").and_then(Value::as_str) == Some("asset");
        let any = spec.get("anyOf").and_then(Value::as_array).is_some_and(|options| options.iter().any(|o| o.get("format").and_then(Value::as_str) == Some("asset")));
        direct || any
    })
}

/// The listed generators matching `query` (by label or id, else by description; case folded), under their group
/// headings.
fn rows(modules: &Modules, query: &str, python: Option<&axibridge_document::door::Status>, only: Option<&std::collections::HashSet<String>>) -> Rows {
    let query = query.trim().to_lowercase();
    let named = |module: &Module| [&module.label, &module.id].iter().any(|text| text.to_lowercase().contains(&query));
    let described = |module: &Module| module.description.to_lowercase().contains(&query);
    let all: Vec<&Module> = modules
        .source_order
        .iter()
        .filter(|id| only.is_none_or(|stars| stars.contains(*id)))
        .filter_map(|id| modules.sources.get(id))
        .filter(|module| module.listed)
        .collect();
    // A match by name hides the matches found only in a description.
    let by_name = all.iter().any(|module| named(module));
    let listed: Vec<&Module> = all.into_iter().filter(|module| query.is_empty() || named(module) || (!by_name && described(module))).collect();
    // Benches: the generators that are benches (the web's bench category, and every instrument of this app's own);
    // a choice there always opens its bench. Any other generator opens in the generic bench by Open in Bench.
    let bench = |module: &Module| crate::bench::listed_as_bench(&module.id);
    let groups: [(&'static str, Box<dyn Fn(&Module) -> bool>); 3] = [
        ("Benches", Box::new(bench)),
        ("Procedural", Box::new(move |module: &Module| !bench(module) && !uses_image(module))),
        ("Image-driven", Box::new(move |module: &Module| !bench(module) && uses_image(module))),
    ];
    let mut out = Vec::new();
    // First, above the generators: an empty layer to draw into, with the tool that draws it.
    let drawn: Vec<(&str, &str)> = DRAW_ENTRIES.iter().map(|(key, label, _)| (*key, *label)).filter(|(_, label)| query.is_empty() || label.to_lowercase().contains(&query)).collect();
    if !drawn.is_empty() {
        out.push(Row::Heading("Draw"));
        out.extend(drawn.into_iter().map(|(key, label)| Row::Module { id: key.to_owned(), label: label.to_owned() }));
    }
    for (heading, belongs) in groups {
        let members: Vec<&&Module> = listed.iter().filter(|module| belongs(module)).collect();
        if members.is_empty() {
            continue;
        }
        out.push(Row::Heading(heading));
        out.extend(members.into_iter().map(|module| Row::Module { id: module.id.clone(), label: label_of(module, python) }));
    }
    Rows(out)
}

impl Scene {
    pub fn open_browser(&mut self) {
        // Document mode: the generators only Python has need the door; it starts behind the dialog.
        if matches!(self.worker, crate::backend::Backend::Document(_)) {
            axibridge_document::door::start();
        }
        self.browser = Some(Browser::new());
    }
}

/// Shows the browser while it is open; a generator chosen makes its layer.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    let Some(browser) = scene.browser.as_mut() else { return };
    // The dialog and the search field take Enter before the body could see it: it is read here, first.
    let enter = ui.input(|input| input.key_pressed(egui::Key::Enter));
    let python = matches!(scene.worker, crate::backend::Backend::Document(_)).then(axibridge_document::door::status);
    if matches!(python, Some(axibridge_document::door::Status::Starting)) {
        ui.ctx().request_repaint_after(std::time::Duration::from_millis(250));
    }
    // Stars narrow the list while Starred is on and anything is starred (`quick.rs`), as the file says now.
    scene.modlib.watch();
    let stars = crate::quick::starred(&scene.modlib.lib, "source");
    let any_starred = scene.modules.source_order.iter().any(|id| stars.contains(id));
    // A typed search looks through every generator: stars narrow what is browsed, never what is asked for by name.
    let only = (browser.starred_only && any_starred && browser.query.trim().is_empty()).then_some(&stars);
    let rows = rows(&scene.modules, &browser.query, python.as_ref(), only);
    // The lead is always a generator that is shown: Enter adds the first match of what was typed.
    let keys: Vec<String> = (0..rows.len()).filter(|at| !rows.is_section(*at)).map(|at| rows.key(at)).collect();
    if browser.selection.lead.as_ref().is_none_or(|lead| !keys.contains(lead)) {
        browser.selection = keys.first().cloned().map(Selection::single).unwrap_or_default();
    }
    let mut chosen = None;
    let Browser { open, query, selection, starred_only } = browser;
    let shown = Dialog::new("New Layer")
        .opened(Bind::bound(open))
        .buttons([FooterButton::new("Add", DialogRole::Accept), FooterButton::new("Open in Bench", DialogRole::Other), FooterButton::new("Cancel", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            let _ = TextField::search("Search generators", Bind::bound(&mut *query)).show(ui);
            if any_starred {
                ui.horizontal(|ui| {
                    for (label, on) in [("Starred", true), ("All", false)] {
                        let tip = if on { "Only the generators starred in the Module Library" } else { "Every generator" };
                        if craft::ui::buttons::ToggleButton::new(label, Bind::given(*starred_only == on)).id_salt(("new-layer-stars", label)).tooltip(tip).show(ui).value().is_some() {
                            *starred_only = on;
                        }
                    }
                });
            }
            // The list takes the height it needs and the dialog's body scrolls (a box of fixed height around the
            // list did not hold it).
            {
                let out = List::<String>::new("Generators")
                    .select(SelectMode::Single)
                    .selection(Bind::bound(&mut *selection))
                    .empty(if only.is_some() { "No starred generator matches: All lists every one" } else { "No generator matches" })
                    .show_items(ui, &rows, &mut |key, icx| {
                        let at = rows.index_of(key).unwrap_or(0);
                        let row = ListRow::new(rows.label(at).to_owned()).state(icx.row.clone());
                        if rows.is_section(at) { row.section_heading() } else { row }
                    });
                for event in out.events {
                    if let CollectionEvent::Activate(key) = event
                        && !key.starts_with('#')
                    {
                        chosen = Some(key);
                    }
                }
            }
        });
    // An OK: the Add button (Cancel's index is 1), or Enter wherever the focus is in the dialog, which adds the
    // generator the list leads with.
    let accepted = (enter && *open) || shown.picked == Some(0) || (shown.picked.is_none() && matches!(shown.closed, Some(CloseReason::Enter | CloseReason::Activated)));
    // Open in Bench: the generator the list leads with, in its bench (its own, else the generic one).
    let benched = shown.picked == Some(1);
    if accepted || benched {
        chosen = chosen.or_else(|| selection.lead.clone().filter(|lead| !lead.starts_with('#')));
    }
    if let Some(module) = chosen {
        scene.browser = None;
        if let Some((_, label, _)) = DRAW_ENTRIES.iter().find(|(key, _, _)| *key == module) {
            scene.new_drawn_layer(label);
            return;
        }
        if let Some(axibridge_document::door::Status::Down(why)) = python.filter(|_| !axibridge_document::catalog::source_ported(&module)) {
            scene.status = format!("{module} waits for Python: {why}");
            return;
        }
        // A generator with a native bench always opens a new one (whatever is selected): the bench keeps a layer
        // when asked.
        if benched || crate::bench::listed_as_bench(&module) {
            scene.open_module_bench(&module);
            return;
        }
        scene.add_generator(&module);
    } else if !scene.browser.as_ref().is_some_and(|browser| browser.open) {
        scene.browser = None;
    }
}

impl Scene {
    /// New Layer > Pen, Freehand or Shape: an empty layer of that kind (one undo step), selected, and its tool taken
    /// (Pen, Draw, Rectangle), so the next press on the paper draws into it. A layer never drawn into stays empty;
    /// Delete removes it.
    pub fn new_drawn_layer(&mut self, label: &str) {
        let (module, params, tool) = match label {
            "Pen" => ("pen", serde_json::json!({"subpaths": []}), crate::pen::Tool::Pen),
            "Freehand" => ("drawing", serde_json::json!({"strokes": []}), crate::pen::Tool::Draw),
            _ => ("shape", serde_json::json!({"ops": []}), crate::pen::Tool::Shape(crate::pen::ShapeKind::Rect)),
        };
        self.call("POST", "/api/layers/generate", serde_json::json!({"module": module, "params": params}), "empty layer", crate::server::Pick::Layer);
        self.set_tool(tool);
        self.status = format!("a new empty {label} layer: draw on the paper into it (Delete removes it)");
    }
}
