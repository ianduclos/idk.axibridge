//! The open document in Rust (native/DOCUMENT.md, stage 1): the document in memory.
//!
//! * [`model`]: the state, Python's `Project` as Python-shaped JSON with each layer and group
//!   behind an `Arc`, source geometry as immutable blocks;
//! * [`ops`]: [`Document`] and the edit operations the app performs (B3 rows 1-16), each the
//!   `Session` method it replaces, validate-then-commit;
//! * [`history`]: undo and redo with Python's rules, coalescing included;
//! * [`groups`]: `groups.py` and `group_session.py`;
//! * [`import`]: an old project folder through the engine's loader;
//! * [`resolve`]: the state through the engine's caching resolver;
//! * [`catalog`]: every module's form, generated from the Python registry;
//! * [`door`]: the Python door, the worker that generates what the Rust engine lacks;
//! * [`door_memo`]: effects the Rust engine lacks, run through the door during a resolve, and
//!   the memo that lets a saved document resolve them again without Python;
//! * [`pieces`], [`package`]: the file (stage 2): the content-addressed store and the package
//!   folder, written atomically;
//! * [`file`]: the document's file life: open, save, dirty, the lock, recovery points, the
//!   untitled store;
//! * [`versions`], [`gc`]: versions (stage 3): named snapshots, the dated list and its
//!   thinning, restore as an undoable edit; garbage collection of unreached pieces;
//! * [`plot`]: the plotting handoff (stage 5): a layer's geometry in the handover's bytes, and
//!   the request for the open document;
//! * [`host`]: the document host and resolver threads the app talks to;
//! * [`replay`]: the edit-script runner the parity harness drives (`axdoc replay`).

pub mod affine;
pub mod catalog;
pub mod door;
pub mod door_memo;
pub mod file;
pub mod gc;
pub mod gesture_route;
pub mod groups;
pub mod history;
pub mod host;
pub mod http;
pub mod import;
pub mod library;
pub mod model;
pub mod ops;
pub mod package;
pub mod pieces;
pub mod plot;
pub mod replay;
pub mod resolve;
pub mod timeline;
pub mod versions;
// Sheets, the tray and output files (native/app/RESULTS-sheets.md).
pub mod export;
pub mod sheets;
pub mod version_ops;

pub use ops::{Applied, Coalesce, Document};
/// Pens: the library, `pens_used`, and the library file (`ops::pens`).
pub use ops::pens;
/// Finishes on drawn shapes (`ops::finish_ops`).
pub use ops::finish_ops;
/// The tray (`ops::staging`).
pub use ops::staging;
