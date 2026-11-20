//! Ported modules, one file per Python module (or per small family).
//! Register a new port in [`effects`] / [`sources`] and add it to the parity
//! harness (`parity/cases.py`) in the same change.

use crate::registry::{erase_effect, erase_source, DynEffect, DynSource};

pub mod coherent_jitter;
pub mod continue_strokes;
pub mod drawing;
pub mod eyelets;
pub mod flowfield;
pub mod freehand;
pub mod frozen;
pub mod grammar;
pub mod multipass;
pub mod parasite_line;
pub mod pen;
pub mod perspective;
pub mod shapes;
pub mod smoothen;
pub mod two_hands;

pub fn effects() -> Vec<DynEffect> {
    vec![
        erase_effect::<freehand::Freehand>(),
        erase_effect::<coherent_jitter::CoherentJitter>(),
        erase_effect::<multipass::Multipass>(),
        erase_effect::<perspective::Perspective>(),
        erase_effect::<smoothen::Smoothen>(),
        erase_effect::<continue_strokes::ContinueStrokes>(),
        erase_effect::<eyelets::Eyelets>(),
        erase_effect::<parasite_line::ParasiteLine>(),
    ]
}

pub fn sources() -> Vec<DynSource> {
    vec![
        erase_source::<shapes::Polygon>(),
        erase_source::<shapes::Rectangle>(),
        erase_source::<shapes::Grid>(),
        erase_source::<shapes::Lissajous>(),
        erase_source::<flowfield::FlowField>(),
        erase_source::<pen::Pen>(),
        erase_source::<frozen::Territory>(),
        erase_source::<frozen::Mosca2>(),
        erase_source::<drawing::Drawing>(),
        erase_source::<two_hands::TwoHands>(),
        erase_source::<grammar::Grammar>(),
    ]
}
