"""Read the courses out of written deeds (numbers only; no text is kept). Parsed: .local/matter/out/r4-free/work/deeds.json"""
import re, json, sys
import numpy as np
N = dict(one=1,two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10,eleven=11,twelve=12,thirteen=13,fourteen=14,
 fifteen=15,sixteen=16,seventeen=17,eighteen=18,nineteen=19,twenty=20,thirty=30,forty=40,fourty=40,fifty=50,sixty=60,
 seventy=70,eighty=80,ninety=90)
def num(s):
    s = s.lower().replace("1/2", "half").replace("3/4", "half").replace("1/4", "").replace("-", " ").replace("&", " ").replace(",", " "); tot = 0; ok = False
    for w in s.split():
        if re.fullmatch(r"\d+(\.\d+)?", w): tot += float(w); ok = True
        elif w in N: tot += N[w]; ok = True
        elif w == "hundred": tot = max(tot, 1) * 100; ok = True
        elif w == "half": tot += .5
        elif w in ("and", "a", "an", "degrees", "one half"): pass
        else: return None
    return tot if ok else None
W = r"(?:\d/\d|\d+(?:\.\d+)?|" + "|".join(list(N) + ["hundred", "and", "&", "a", "half"]) + r")"
NUM = rf"((?:{W}[\s,\-]+)+?)"
CALL = re.compile(rf"\b(north|south|no|so|n|s)\.?\s+(?:{NUM}(?:degrees?|deg\.?)?\s*(?:{NUM}min\w*\.?\s*)?\s*(east|west|e|w)\b\.?)?[\s,;:]*(?:course\s+)?{NUM}(poles?|po\b|chains?|perches)", re.I)
CARD = re.compile(rf"\b(?:due\s+|thence\s+)(east|west)[\s,]+{NUM}(poles?|po\b|chains?|perches)", re.I)
def parse(t):
    out = []
    for m in CALL.finditer(t):
        ns, d, mi, ew, l, u = m.groups(); d = num(d) if d else 0; l = num(l)
        if d is None or l is None or d > 90: continue
        if u.lower().startswith("ch"): l *= 4
        a = np.radians(d + (num(mi) or 0)/60 if mi else d)
        out.append((m.start(), l*np.sin(a)*(-1 if (ew or "e").lower()[0] == "w" else 1), l*np.cos(a)*(1 if ns.lower()[0] == "s" else -1)))
    for m in CARD.finditer(t):
        l = num(m[2]); 
        if l: out.append((m.start(), (l if m[1].lower() == "east" else -l)*(4 if m[3].lower().startswith("ch") else 1), 0.))
    return [o[1:] for o in sorted(out)]
if __name__ == "__main__":
    t = re.sub(r"\[sic\]|\(or \d+\)", " ", open(sys.argv[1]).read()).replace("eighty too", "eighty two").replace("ninety too", "ninety two")
    D = []
    for d in re.split(r"(?i)this indenture", t):
        c = parse(re.sub(r"\s+", " ", d)); 
        ac = re.search(rf"(?i)containing[^.]{{0,40}}?{NUM}acres", re.sub(r"\s+", " ", d))
        if len(c) >= 3: D.append({"calls": c, "acres": num(ac[1]) if ac else None, "thence": len(re.findall("(?i)thence", d)), "creek": len(re.findall("(?i)creek|branch|river|meander", d))})
    json.dump(D, open(sys.argv[2], "w"))
    print(len(D))
    fl = []
    for i, d in enumerate(D):
        c = np.array(d["calls"]); L = np.hypot(*c.T).sum(); g = np.hypot(*c.sum(0)); p = np.vstack([[0, 0], np.cumsum(c, 0)])
        A = abs(np.sum(p[:-1, 0]*p[1:, 1]-p[1:, 0]*p[:-1, 1]))/2/160
        print(i, len(c), "thence", d["thence"], "walk", round(L), "gap", round(g), f"{g/L:.0%}", "acres drawn", round(A), "said", d["acres"], "water", d["creek"])
        # one wrong word: does turning a single East/West or North/South round bring it home?
        for j in range(len(c)):
            for ax, wd in ((0, "E/W"), (1, "N/S")):
                e = c.copy(); e[j, ax] *= -1; h = np.hypot(*e.sum(0))
                if h < .06*L and g > .12*L: fl.append((i, j, wd, round(g), round(h)))
    print("one word:", fl)
