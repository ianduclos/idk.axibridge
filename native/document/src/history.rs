//! Undo and redo with Python's rules (`session.py:334-457`, DOCUMENT.md B4): whole states
//! that share structure, two stacks rather than a cursor, a real edit clears redo, a
//! checkpoint with the same coalesce key as the last one adds nothing, undo and redo reset the
//! key, and trimming by count (50) and by the geometry the stacks pin (oldest undo first, then
//! the furthest redo, never the last undo step).

use std::collections::{HashSet, VecDeque};
use std::sync::Arc;

use crate::model::State;

/// `UNDO_DEPTH`.
pub const UNDO_DEPTH: usize = 50;

/// How the geometry budget is measured. Python counts points (500,000); the document keeps
/// Python's figure in bytes (about 64 MB: DOCUMENT.md B4). The parity harness uses `Points`
/// to replay Python's trimming exactly.
#[derive(Clone, Copy, Debug)]
pub enum Budget {
    Points(usize),
    Bytes(usize),
}

impl Default for Budget {
    fn default() -> Self {
        Budget::Bytes(64 * 1024 * 1024)
    }
}

/// An undo-run key: consecutive checkpoints with the same key fold into one step.
pub type CoalesceKey = Vec<String>;

#[derive(Default)]
pub struct History {
    undo: VecDeque<State>,
    redo: VecDeque<State>,
    coalesce: Option<CoalesceKey>,
    pub budget: Budget,
}

impl History {
    pub fn new(budget: Budget) -> History {
        History { budget, ..Default::default() }
    }

    pub fn can_undo(&self) -> bool {
        !self.undo.is_empty()
    }

    pub fn can_redo(&self) -> bool {
        !self.redo.is_empty()
    }

    pub fn undo_len(&self) -> usize {
        self.undo.len()
    }

    pub fn redo_len(&self) -> usize {
        self.redo.len()
    }

    /// `_checkpoint(coalesce)` with `current` the state about to be replaced. Returns false
    /// when it folded into the running coalesced step (nothing pushed).
    pub fn checkpoint(&mut self, current: &State, coalesce: Option<CoalesceKey>) -> bool {
        self.redo.clear();
        if coalesce.is_some() && coalesce == self.coalesce && !self.undo.is_empty() {
            return false;
        }
        self.coalesce = coalesce;
        self.undo.push_back(current.clone());
        if self.undo.len() > UNDO_DEPTH {
            self.undo.pop_front();
        }
        self.trim();
        true
    }

    /// `undo()`: the state to adopt, with `current` kept for redo.
    pub fn undo(&mut self, current: &State) -> Option<State> {
        self.coalesce = None;
        let back = self.undo.pop_back()?;
        self.redo.push_back(current.clone());
        if self.redo.len() > UNDO_DEPTH {
            self.redo.pop_front();
        }
        Some(back)
    }

    pub fn redo(&mut self, current: &State) -> Option<State> {
        self.coalesce = None;
        let forward = self.redo.pop_back()?;
        self.undo.push_back(current.clone());
        if self.undo.len() > UNDO_DEPTH {
            self.undo.pop_front();
        }
        Some(forward)
    }

    /// Both stacks, oldest first.
    pub fn stacks(&self) -> (Vec<&State>, Vec<&State>) {
        (self.undo.iter().collect(), self.redo.iter().collect())
    }

    /// Stacks read back from a file, oldest first. No coalesced run is open after it (a run
    /// never continues across a reopen), and nothing is trimmed: they were trimmed when kept.
    pub fn restore(&mut self, undo: Vec<State>, redo: Vec<State>) {
        self.undo = undo.into();
        self.redo = redo.into();
        self.coalesce = None;
    }

    /// Undo states older than every one held (an old folder's stored history, parsed after
    /// the document opened), oldest first; then trimmed by count and budget as a checkpoint
    /// trims, so the oldest go first.
    pub fn prepend(&mut self, older: Vec<State>) {
        for st in older.into_iter().rev() {
            self.undo.push_front(st);
        }
        while self.undo.len() > UNDO_DEPTH {
            self.undo.pop_front();
        }
        self.trim();
    }

    pub fn clear(&mut self) {
        self.undo.clear();
        self.redo.clear();
        self.coalesce = None;
    }

    /// `_history_points()`: geometry pinned by both stacks, each block counted once.
    fn pinned(&self) -> usize {
        let mut seen: HashSet<*const crate::model::Block> = HashSet::new();
        let mut total = 0;
        for state in self.undo.iter().chain(self.redo.iter()) {
            for geo in state.geometry.values() {
                if seen.insert(Arc::as_ptr(geo)) {
                    total += match self.budget {
                        Budget::Points(_) => geo.points,
                        Budget::Bytes(_) => geo.bytes(),
                    };
                }
            }
        }
        total
    }

    /// `_trim_history()`.
    fn trim(&mut self) {
        let limit = match self.budget {
            Budget::Points(n) | Budget::Bytes(n) => n,
        };
        while self.pinned() > limit {
            if self.undo.len() > 1 {
                self.undo.pop_front();
            } else if !self.redo.is_empty() {
                self.redo.pop_front();
            } else {
                return;
            }
        }
    }
}
