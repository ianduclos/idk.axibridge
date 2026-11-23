import re, pathlib, os
here = pathlib.Path(__file__).parent
shell = pathlib.Path(os.path.expanduser("~/.claude/skills/brainstorm-artifact/shell.html")).read_text()
content = (here / "content.js").read_text()
css = (here / "page.css").read_text()

def rep(s, a, b, n=1):
    assert s.count(a) >= 1, a[:60]
    return s.replace(a, b) if n == 0 else s.replace(a, b, n)

# text fixes in the content
for a, b in [
    ("Sixteen dials need about 870 points of height.", "Sixteen controls need about 900 points of height."),
    ("four are below the fold at this window size.", "three are below the fold at this window size."),
    (", mk(1372, 165, 4)] },\n    pitch: `${M(1)} Seed and fifteen", "] },\n    pitch: `${M(1)} Seed and fifteen"),
    ("With Fill active the strip is 890 points wide and lies", "With Fill active the strip is about 900 points wide and lies"),
    ("Repeat shows with Pen, Freehand, Shapes and Knife; Subtract only with Shapes.", "Repeat shows with the drawing tools; Subtract only with Shapes."),
    ("Press and hold, Photoshop's way. The corner dot is the only hint.", "The corner dot on the button is the only hint that there is more."),
    ("Plain drags means writing the editing gestures over the Craft pen instead of using its table, about the size of the close-ring work.", "Plain drags means writing the editing gestures over the Craft pen instead of using its table. Not sized yet."),
    ("and in the benches the value boxes run under the scrollbar.", "and in the benches the value boxes sit hard against the scrollbar."),
    ('btn("Finish", () => { draft = false;', 'btn("Finish", () => { if (!draft) return; draft = false;'),
]:
    content = rep(content, a, b)

# small windows: type follows the window's width
for a, b in [
    (".aw > div, .aw .abs { position: absolute; }", ".aw > div, .aw .abs { position: absolute; }\n.aw > div { font-size: clamp(5.5px, 2.35cqw, 12px); }"),
    ("gap: 6px; font-size: 7.5px; }", "gap: 6px; font-size: clamp(5.5px, 2.2cqw, 11px); }"),
    ("padding-left: 6px; font-size: 6.5px; color: var(--a-tx2); }", "padding-left: 6px; font-size: clamp(5px, 1.9cqw, 10px); color: var(--a-tx2); }"),
    ("padding: 2px 5px; font-size: 7px; display: flex; gap: 6px; flex: none; }", "padding: 2px 5px; font-size: 0.9em; display: flex; gap: 6px; flex: none; }"),
    (".aw-col h6 { margin: 0; font: 500 9px/1.2 var(--sans);", ".aw-col h6 { margin: 0; font: 500 1.15em/1.2 var(--sans);"),
    ("padding: 1px 5px; font-size: 6.5px; }", "padding: 1px 5px; font-size: 0.82em; }"),
    (".tries b { width: 22px;", ".tries b { width: 6cqw;"),
    ("padding: 0 6px; font-size: 6.5px; color: var(--a-tx2); }", "padding: 0 6px; font-size: 0.82em; color: var(--a-tx2); }"),
    ("gap: 2px; font-size: 6.5px; }", "gap: 2px; font-size: clamp(5px, 1.9cqw, 10px); }"),
    (".aw-modal b { font-size: 8px; }", ".aw-modal b { font-size: 1.2em; }"),
    ("padding: 0 6px; font-size: 7px; }", "padding: 0 6px; font-size: clamp(5px, 2cqw, 10px); }"),
    (".big { font: 600 15px/1 var(--sans);", ".big { font: 600 1.9em/1 var(--sans);"),
]:
    css = rep(css, a, b)
content = content.replace('style="width:28px"', 'style="width:7.5cqw"')

s = shell
s = rep(s, "<title>Page Name Here</title>", "<title>Native App UI Review</title>")
s = rep(s, "<h1>Page Name Here</h1>", "<h1>Native App UI Review</h1>")
s = re.sub(r'<p class="lede">.*?</p>', '<p class="lede">The native app\'s window, its inspector and benches, the tools and the pen, and what plotting looks like: each built as a first placement in the last two days, shown here as pictures of the real build with the choices beside them. Everything saves as you click; say "answers are in" when done. My leaning is marked with ←; it is a leaning, not a decision. Findings carry none: they are yours to confirm.</p>', s, count=1, flags=re.S)
s = rep(s, '    <button class="sbtn on" id="sound" aria-pressed="true">Sound on</button>\n', "")
s = re.sub(r'document\.getElementById\("sound"\)\.onclick = .*?\n', "", s, count=1)
s = re.sub(r"<footer>.*?</footer>", "<footer>Pictures are the merged build of 2026-11-23, taken by the scripted check on the simulator; mockups are sketches of arrangement in the app's greys, not finished screens. Answers save to this page's own store, which I read back.</footer>", s, count=1, flags=re.S)
s = rep(s, "/*<page-css>*/\n/*</page-css>*/", "/*<page-css>*/\n" + css + "/*</page-css>*/")
a, b = s.index("/*<content>*/"), s.index("/*</content>*/")
s = s[:a] + "/*<content>*/\n" + content + s[b:]
s = rep(s, "else if (it.img) body.append(shot(it.img));",
        'else if (it.img) { if (Array.isArray(it.img)) { const g = el("div", { class: "shots" }); it.img.forEach(i => g.append(shot(i))); body.append(g); } else body.append(shot(it.img)); }')
s = rep(s, "/* the store */", '''/* a picture at full size */
document.addEventListener("click", e => {
  const z = e.target.closest(".zoom"); if (z) return z.remove();
  const im = e.target.closest(".shot img"); if (!im) return;
  const o = el("div", { class: "zoom", role: "dialog", "aria-label": "Picture at full size" }); o.append(el("img", { src: im.src, alt: im.alt })); document.body.append(o);
});
document.addEventListener("keydown", e => { if (e.key === "Escape") document.querySelectorAll(".zoom").forEach(z => z.remove()); });

/* the store */''')
(here / "index.html").write_text(s)
m = re.search(r"<script>(.*)</script>", s, re.S)
(here / "check.js").write_text(m.group(1))
print(len(s))
