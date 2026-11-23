//! A fallback face for the few symbols the interface font lacks. Keyframe names are Python's (`NAME ▸ A`, U+25B8) and
//! a manual tween's is `A ⇄ B` (U+21C4); neither glyph is in the app's fonts, so the Layers panel and the Inspector's
//! title drew a missing-glyph box. The macOS system faces cover them: Apple Symbols is added once, at the lowest
//! priority of every family, so it only ever draws a character no other face has. The names themselves stay exactly
//! as stored (agents, the web app and the parity scripts read them).

use egui::{Context, FontData, FontFamily, FontInsert, FontPriority, InsertFontFamily};

const FACE: &str = "axibridge-symbols-fallback";

/// System faces with the symbols, the first that exists wins.
const CANDIDATES: &[&str] = &["/System/Library/Fonts/Apple Symbols.ttf", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"];

/// Adds the fallback face to every family (once; a no-op when it is there or no candidate exists).
pub fn install(ctx: &Context) {
    if ctx.fonts(|f| f.definitions().font_data.contains_key(FACE)) {
        return;
    }
    let Some(bytes) = CANDIDATES.iter().find_map(|p| std::fs::read(p).ok()) else { return };
    let mut families: Vec<FontFamily> = ctx.fonts(|f| f.definitions().families.keys().cloned().collect());
    for family in [FontFamily::Proportional, FontFamily::Monospace] {
        if !families.contains(&family) {
            families.push(family);
        }
    }
    let families = families.into_iter().map(|family| InsertFontFamily { family, priority: FontPriority::Lowest }).collect();
    ctx.add_font(FontInsert { name: FACE.into(), data: FontData::from_owned(bytes), families });
}
