//! `axdoc`: the document crate's command line.
//!
//!   axdoc replay SCRIPT FOLDER [--pens PENS_JSON] [--resolve] [--pin] [--budget-points N]
//!       Imports the old project FOLDER (read only), replays the edit script SCRIPT (a JSON
//!       list of operations, `replay::apply`'s vocabulary), and prints one JSON line per step,
//!       step 0 being the import: `{step, op, ok, error, rev, can_undo, can_redo, project,
//!       geometry: {id: sha}, resolved: {id: sha} | {"unsupported": [...]} | null}`.
//!       `--pin` uses the parity harness's id and seed sequences; `--budget-points` measures the
//!       undo budget in points as Python does. Driven by `parity/docops.py`.
//!   axdoc resolve FOLDER [--fast] [--pens PENS_JSON]
//!       Imports and resolves once through the document: per layer, points and sha.

use std::path::Path;

use axibridge_document::history::Budget;
use axibridge_document::import::{import_folder, read_pen_library};
use axibridge_document::replay::{apply, paths_sha};
use axibridge_document::resolve::resolve;
use axibridge_document::Document;
use axibridge_engine::compose::{ResolveOptions, Resolver};
use serde_json::{json, Map, Value};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let flag = |name: &str| args.iter().any(|a| a == name);
    let value = |name: &str| args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).cloned();
    let pens = value("--pens").map(|p| read_pens(Path::new(&p))).unwrap_or_default();
    let result = match args.get(1).map(String::as_str) {
        Some("replay") if args.len() >= 4 => replay(&args[2], &args[3], pens, flag("--resolve"), flag("--pin"), value("--budget-points")),
        Some("resolve") if args.len() >= 3 => resolve_once(&args[2], pens, flag("--fast")),
        _ => Err("usage: axdoc replay SCRIPT FOLDER [--pens F] [--resolve] [--pin] [--budget-points N] | axdoc resolve FOLDER [--fast]".into()),
    };
    if let Err(e) = result {
        eprintln!("axdoc: {e}");
        std::process::exit(2);
    }
}

/// A pens file: `{"pens": [...]}` (the library's own file) or a plain list of pen dumps.
fn read_pens(path: &Path) -> Vec<Value> {
    read_pen_library(path)
}

/// The parity harness's pinned sequences: ids `f0000000`, `f0000001`, ...; seed rolls
/// `a + (n * 7919 + 13) % (b - a + 1)`.
fn pin(doc: &mut Document) {
    let mut n = 0u64;
    let mut k = 0i64;
    doc.pin(
        Box::new(move || {
            let id = format!("f{n:07x}");
            n += 1;
            id
        }),
        Box::new(move |a, b| {
            let v = a + (k * 7919 + 13) % (b - a + 1);
            k += 1;
            v
        }),
    );
}

fn step_json(doc: &Document, step: usize, op: &str, error: Option<String>, resolver: Option<&mut Resolver>) -> Result<Value, String> {
    let st = doc.state();
    let mut geometry = Map::new();
    for l in &st.layers {
        let id = axibridge_document::model::id_of(l);
        if let Some(g) = st.geometry.get(id) {
            geometry.insert(id.to_string(), json!(paths_sha(&g.paths)));
        }
    }
    let resolved = match resolver {
        None => Value::Null,
        Some(r) => match resolve(st, &doc.pens, &doc.unreadable, r, None)? {
            Ok(drawing) => {
                let mut m = Map::new();
                for (id, paths) in &drawing.layers {
                    m.insert(id.clone(), json!(paths_sha(paths)));
                }
                Value::Object(m)
            }
            Err(what) => json!({ "unsupported": what }),
        },
    };
    Ok(json!({
        "step": step, "op": op, "ok": error.is_none(), "error": error, "rev": doc.rev(),
        "can_undo": doc.can_undo(), "can_redo": doc.can_redo(),
        "project": st.to_python_json(), "geometry": geometry, "resolved": resolved,
    }))
}

fn replay(script: &str, folder: &str, pens: Vec<Value>, with_resolve: bool, pinned: bool, budget: Option<String>) -> Result<(), String> {
    let text = std::fs::read_to_string(script).map_err(|e| format!("{script}: {e}"))?;
    let ops: Vec<Value> = serde_json::from_str(&text).map_err(|e| format!("{script}: {e}"))?;
    let mut doc = import_folder(Path::new(folder), pens)?;
    if pinned {
        pin(&mut doc);
    }
    if let Some(n) = budget {
        doc.set_budget(Budget::Points(n.parse().map_err(|_| "--budget-points: a number")?));
    }
    let mut resolver = if with_resolve { Some(Resolver::new(ResolveOptions::default())?) } else { None };
    println!("{}", step_json(&doc, 0, "import", None, resolver.as_mut())?);
    for (i, op) in ops.iter().enumerate() {
        let name = op.get("op").and_then(Value::as_str).unwrap_or("?").to_string();
        let error = apply(&mut doc, op).err();
        let want = op.get("resolve").and_then(Value::as_bool).unwrap_or(true);
        println!("{}", step_json(&doc, i + 1, &name, error, if want { resolver.as_mut() } else { None })?);
    }
    Ok(())
}

fn resolve_once(folder: &str, pens: Vec<Value>, fast: bool) -> Result<(), String> {
    let t0 = std::time::Instant::now();
    let doc = import_folder(Path::new(folder), pens)?;
    let loaded = t0.elapsed().as_secs_f64();
    let mut r = Resolver::new(if fast { ResolveOptions::fast() } else { ResolveOptions::default() })?;
    let t1 = std::time::Instant::now();
    let out = resolve(doc.state(), &doc.pens, &doc.unreadable, &mut r, None)?;
    let resolved = t1.elapsed().as_secs_f64();
    match out {
        Ok(d) => {
            let layers: Vec<Value> = d.layers.iter().map(|(id, p)| json!({"id": id, "points": p.iter().map(|x| x.points.len()).sum::<usize>(), "sha": paths_sha(p)})).collect();
            println!("{}", json!({"load_s": loaded, "resolve_s": resolved, "layers": layers}));
        }
        Err(what) => println!("{}", json!({"load_s": loaded, "unsupported": what})),
    }
    Ok(())
}
