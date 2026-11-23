//! Where the open project lives: in the Python engine, reached over HTTP (engine mode, the
//! `server::Worker`), or in this process as a Rust document (document mode, the
//! `local::Worker`). Both take the same changes and previews and give the same outcomes.

use crate::local;
use crate::server::{self, Change, Outcome, Preview};

pub enum Backend {
    Engine(server::Worker),
    Document(Box<local::Worker>),
}

impl Backend {
    pub fn change(&mut self, change: Change) {
        match self {
            Backend::Engine(w) => w.change(change),
            Backend::Document(w) => w.change(change),
        }
    }

    pub fn preview(&mut self, preview: Preview) {
        match self {
            Backend::Engine(w) => w.preview(preview),
            Backend::Document(w) => w.preview(preview),
        }
    }

    /// The outcomes since the last call, in order; `Then` is given out as its outcome and
    /// a status word.
    pub fn poll(&mut self) -> Vec<Outcome> {
        let polled = match self {
            Backend::Engine(w) => w.poll(),
            Backend::Document(w) => w.poll(),
        };
        let mut out = Vec::with_capacity(polled.len());
        for outcome in polled {
            match outcome {
                Outcome::Then(inner, note) => {
                    out.push(*inner);
                    out.push(Outcome::Status(note));
                }
                other => out.push(other),
            }
        }
        out
    }

    /// Changes sent and not yet answered.
    pub fn pending(&self) -> usize {
        match self {
            Backend::Engine(w) => w.pending,
            Backend::Document(w) => w.pending(),
        }
    }

    /// The handle an agent uses to read and edit the open document.
    /// Document mode: the revision of the state the window shows.
    pub fn shown_rev(&self) -> Option<u64> {
        match self {
            Backend::Document(w) => w.shown_rev(),
            Backend::Engine(_) => None,
        }
    }

    pub fn remote(&self) -> Option<axibridge_document::host::Remote> {
        match self {
            Backend::Document(w) => Some(w.remote()),
            Backend::Engine(_) => None,
        }
    }
}
