//! Keyboard navigation of the Module Library's list: ↑ and ↓ move the selection one module, Home and End to the list's
//! ends, and the list scrolls to it. The keys are read whatever has the focus (the search field keeps typing), except
//! while a popup (a filter or sort select) is open and takes them.

use egui::{Key, Ui};

/// Moves `selected` among `ids` (the list as shown) for the keys pressed this pass; true when it moved.
pub fn step(ui: &Ui, ids: &[&str], selected: &mut Option<String>) -> bool {
    if ids.is_empty() || ui.ctx().any_popup_open() {
        return false;
    }
    let (up, down, home, end) = ui.input(|i| (i.key_pressed(Key::ArrowUp), i.key_pressed(Key::ArrowDown), i.key_pressed(Key::Home), i.key_pressed(Key::End)));
    if !(up || down || home || end) {
        return false;
    }
    let at = selected.as_deref().and_then(|id| ids.iter().position(|r| *r == id)).unwrap_or(0);
    let next = moved(at, ids.len(), up, down, home, end);
    let changed = selected.as_deref() != Some(ids[next]);
    *selected = Some(ids[next].to_owned());
    changed
}

fn moved(at: usize, len: usize, up: bool, down: bool, home: bool, end: bool) -> usize {
    if home {
        0
    } else if end {
        len - 1
    } else if up {
        at.saturating_sub(1)
    } else if down {
        (at + 1).min(len - 1)
    } else {
        at
    }
}

#[cfg(test)]
mod tests {
    use super::moved;

    #[test]
    fn the_keys_stay_inside_the_list() {
        assert_eq!(moved(0, 3, true, false, false, false), 0);
        assert_eq!(moved(0, 3, false, true, false, false), 1);
        assert_eq!(moved(2, 3, false, true, false, false), 2);
        assert_eq!(moved(1, 3, false, false, true, false), 0);
        assert_eq!(moved(1, 3, false, false, false, true), 2);
    }
}
