"""The page for Ian's reading of the synthesis: old picture beside the honest pen, tested remakes, and loved work that was dropped.
    .venv/bin/python tools/matter/synthesis_page.py   (then review.py results/synthesis-page.json .local/matter/review-synthesis)"""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
Image.MAX_IMAGE_PIXELS = None
R = Path(__file__).resolve().parents[2]; O = R / ".local/matter/out"; B = O / "synthesis"
C = {x["key"]: x for x in json.loads((R / "tools/matter/results/catalogue.json").read_text())["items"]}
F = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 46)
def fit(f, w): im = Image.open(f).convert("RGB"); return im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
def row(cells, W=3600, gap=40):
    "Labelled pictures side by side, all of one height."
    ims = [Image.open(f).convert("RGB") for _, f in cells]; a = [i.width / i.height for i in ims]; h = min(1500, round((W - gap * (len(ims) - 1)) / sum(a)))
    o = Image.new("RGB", (round(h * sum(a)) + gap * (len(ims) - 1), h + 76), "white"); d = ImageDraw.Draw(o); x = 0
    for (t, _), i, r in zip(cells, ims, a): d.text((x + 4, 10), t, fill="#100F0F", font=F); o.paste(i.resize((round(h * r), h), Image.LANCZOS), (x, 76)); x += round(h * r) + gap
    return o
def stack(rows):
    W = max(r.width for r in rows); o = Image.new("RGB", (W, sum(r.height for r in rows) + 40 * (len(rows) - 1)), "white"); y = 0
    for r in rows: o.paste(r, (0, y)); y += r.height + 40
    return o
def put(sec, name, im): p = O / sec / "all"; p.mkdir(parents=True, exist_ok=True); im.save(p / f"{name}.jpg", quality=92)
old = lambda k: R / C[k]["image"]; real = lambda k: B / f"real/{k}.jpg"; pair = lambda k: B / f"pair/{k}.jpg"; rem = lambda n: B / f"remake/{n}.jpg"

REM = [("c02", "r12__c02-roads-open-the-slits", [("lanes", "remade: colours side by side", "c02-lanes")],
        "You said “This is really amazing”. Real ink stacks the three colours and the light goes out. Remade, each colour gets its own lane in the slit. About 3 hours instead of 8. The colours come out paler and more orange. The version as it stands is dark, but I like it too: about 8 hours, and its slits may bleed shut."),
       ("seed-005", "under__seed-005", [("lanes", "remade: one, two or three whole lines", "under__seed-005-lanes"), ("pens", "remade: two or three pens per colour", "under__seed-005-pens")],
        "The line swelled, and no pen does that. Middle: what the plotter would really leave. The remakes keep the drawing and the wavy bands, but the soft fade at the edge becomes a hard edge."),
       ("f01", "between-f__f01-melting-rope", [("lanes", "remade: whole lines", "between-f__f01-melting-rope-lanes"), ("pens", "remade: more pens", "between-f__f01-melting-rope-pens")],
        "“good shit. lets keep pushing the direction is great”. The remakes grow flat patches with an outline, which weren't in the picture. Flaw, or something to use?"),
       ("seed-009", "under3__seed-009", [("lanes", "remade: whole lines", "under3__seed-009-lanes"), ("pens", "remade: more pens", "under3__seed-009-pens")],
        "The one you called a nice coherent composition. It survives best of the melting ones. The version with more pens needs 12 of them.")]
PAIR = [("r11-layers__q03-read-through-slits", "“super nice. lets explore this more”. Colour everywhere and black on top: about 27 hours, and mostly a black sheet."),
        ("r13-open__n12-two-ringers-miss", "Your opacity question. There is no opacity in the file, but the picture lied: the finest gaps between black lines close, so the soft greys turn into steps."),
        ("r13-oehlen-polke__n10-what-it-met", "Your square edges. Two thirds of the marks become round dots."),
        ("r13-photo__n04-two-strangers", "The pattern close-up you asked for. Darker, and with a soft felt tip almost a quarter more of the sheet closes up."),
        ("r13-photo__n01-all-through-the-bolt", "“super super nice stuff”. Holds with a truly fine pen. The darkest parts go solid."),
        ("between-d__d12-vertigo", "Holds with a fineliner, much darker. With a soft felt tip a third more of it goes solid."),
        ("r11-pen__q05-errands", "Holds. The hubs get far too much ink, up to 161 passes, so lines there have to stop short."),
        ("r13-marden__n03-the-river-denies-it-for-paper", "“is this even possible with the plotter?” The look survives, darker. About 6 hours, because it is made of 38,000 short strokes."),
        ("r13-machine__d03-few-roads", "“tis looks finished”. Holds as it is, with six thick pens and about 20 minutes.")]
DROP = [("xray__d02", "“this is bomb we need to develop this more”"), ("xray__c01", "“this is some good shit, push it more”"), ("edge__a-solids-3", "“this is amazing. lets work more with these sort of concrete shapes”"),
        ("edge__a-solids-6b", "“these type of things, then some crazy layered fills would go so hard”. Never done."), ("solids__o-p11-24", "You wanted a 2D algorithm that responds to it, drawn on top. Never done."),
        ("fill__e04_poured", "“very very nice lets push this even more”"), ("fill__fill_silt_gen-s208", "“amazing”"), ("surface2__o-run-1011", "You wanted lines broken and rejoined with unrelated regimes, “some of that machinic stuff”. Never done."),
        ("rope__final-g-wound-1", "“nice direction. we need a bit more volcabulary, regime change”"), ("tool__p1-wheel_boxes", "“repetition and subtle change is very powerful”"),
        ("almost__h83-spikes", "“more of this please, but go further, push it”"), ("fold__34-copy-of-frame", "“this one goes beyond the kitchy thing. i like it a lot”")]
T = []
for sec, nav, title, lead, L in (("syn-remakes", "Remakes", "First remakes", "Four sheets you loved that no pen could draw. Each shows the picture you judged, what a real pen would leave, and the tests. These are proofs, not finished sheets.", REM),
                                 ("syn-pens", "Real pens", "What a real pen does", "Left: the picture you judged. Right: the honest preview at A2. Whole sheets above, a close-up below.", PAIR),
                                 ("syn-dropped", "Dropped", "Loved, then dropped", "From rounds 1 to 3. You said yes, and no later round took them up. All of them hold with real pens and are shown that way here, at A2.", DROP)):
    P = []
    for x in L:
        if L is REM:
            n, k, more, say = x; put(sec, n, stack([row([("the picture you judged", old(k)), ("as it stands, real pens", real(k))] + [(t, rem(f)) for _, t, f in more]), row([("close: judged | real pens", pair(k))] + [("close: " + t, rem(f + "-close")) for _, t, f in more])]))
        else:
            k, say = x; n = k.replace("__", "-"); put(sec, n, stack([row([("the picture you judged", old(k)), ("real pens", real(k))]), fit(pair(k), 3600)]) if L is PAIR else Image.open(real(k)).convert("RGB"))
        P.append(dict(f=n, say=say, wide=True))
    T.append(dict(id=sec, nav=nav, title=title, lead=lead, gens=[], picks=P))
read = ["<b>A Fable agent read all 1,129 of your notes</b> and measured 265 sheets as real pens would draw them at A2. I checked its quotes and corrected some facts. Ink spread and drying are still assumptions: nothing has been tested on paper.",
        "<b>Seven kinds of sheet, in the order the agent would follow.</b> 1. Pens that disagree over a hidden drawing. 2. One line that changes as it goes, and pens sharing roads. 3. Bare things in contour: solids, x-rays, cloth. 4. Surfaces of one repeated mark. 5. Colour through black slits. 6. Melting fields. 7. Tone from crowded or broken lines. The order is its guess, so move things around.",
        "<b>What holds:</b> 2, 3 and most of 4 and 1. <b>What was a trick of my renderer:</b> all 11 melting sheets and both slit sheets.",
        "<b>Never answered, from your notes:</b> A. The bare things filled with layered fills. B. Something drawn on top that responds to what is under it. C. A surface whose lines break and rejoin in other regimes. D. Another regime growing into the empty spaces. E. Thickness and tone that vary more, with real pens. F. More colour mixing on the shared roads. G. The cover-up with a wholly unrelated thing on top.",
        "<b>Mistakes not to repeat:</b> trusting my own picture when you doubted it three times; following one success and forgetting the rest; drawing small and plotting big."]
D = dict(title="Matter: what we have, with real pens", cards=True, deep=True, side=1800, total=sum(len(t["picks"]) for t in T), hero="syn-remakes/c02", read=read, threads=T, open="What it found", sub="Thirteen rounds seen through ordinary pens at A2: four remake tests, nine comparisons, and twelve loved sheets that got left behind.")
(R / "tools/matter/results/synthesis-page.json").write_text(json.dumps(D, ensure_ascii=False, indent=1)); print(D["total"])
