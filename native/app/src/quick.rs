//! Stars narrow the quick lists, as the web app's `quickModules` does: when any module of a kind is starred in the
//! module library (`CONFIG_DIR/module-library/library.json`), New Layer lists the starred generators and the
//! inspector's Add effect the starred effects, with the full list one click away (New Layer's Starred / All switch,
//! and a typed search there always looks through every generator;
//! Add effect's "All effects…", which opens the Module Library on Effects, whose Add to selected adds one). With
//! nothing starred both list everything, as before.

use axibridge_document::library::Library;
use std::collections::HashSet;
use std::sync::atomic::{AtomicBool, Ordering};

/// The Add effect entry that opens the Module Library on its Effects tab.
pub const ALL_EFFECTS: &str = "__all_effects__";

static ALL_EFFECTS_WANTED: AtomicBool = AtomicBool::new(false);

/// The starred modules of a kind (`"source"` or `"effect"`).
pub fn starred(library: &Library, kind: &str) -> HashSet<String> {
    library
        .preferences
        .iter()
        .filter(|p| p["kind"].as_str() == Some(kind) && p["starred"].as_bool() == Some(true))
        .filter_map(|p| p["module"].as_str().map(str::to_owned))
        .collect()
}

/// The quick list of `all` (ids in their order): the starred ones when any is starred, else all; `current` is kept
/// first when the narrowing would hide it (`quickModules`).
pub fn narrowed<'a>(all: &'a [String], stars: &HashSet<String>, current: Option<&str>) -> Vec<&'a String> {
    let starred: Vec<&String> = all.iter().filter(|id| stars.contains(*id)).collect();
    if starred.is_empty() {
        return all.iter().collect();
    }
    let mut out = starred;
    if let Some(c) = current
        && !out.iter().any(|id| id.as_str() == c)
        && let Some(id) = all.iter().find(|id| id.as_str() == c)
    {
        out.insert(0, id);
    }
    out
}

/// Add effect picked "All effects…": the library opens on Effects at its next pass.
pub fn want_all_effects() {
    ALL_EFFECTS_WANTED.store(true, Ordering::SeqCst);
}

pub fn take_all_effects() -> bool {
    ALL_EFFECTS_WANTED.swap(false, Ordering::SeqCst)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stars_narrow_the_list_and_keep_the_current_one() {
        let all: Vec<String> = ["a", "b", "c", "d"].iter().map(|s| s.to_string()).collect();
        let none = HashSet::new();
        assert_eq!(narrowed(&all, &none, None).len(), 4);
        let stars: HashSet<String> = ["c", "a"].iter().map(|s| s.to_string()).collect();
        let ids: Vec<&str> = narrowed(&all, &stars, None).into_iter().map(String::as_str).collect();
        assert_eq!(ids, ["a", "c"]);
        let ids: Vec<&str> = narrowed(&all, &stars, Some("d")).into_iter().map(String::as_str).collect();
        assert_eq!(ids, ["d", "a", "c"]);
    }
}
