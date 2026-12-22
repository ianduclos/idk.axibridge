"""First: what the cortex does with nothing, with a drawing, and with a drawing that has a hole."""
from r13_eye_cortex import *
def look(n):
    if n == 0:
        for k, kw in enumerate((dict(), dict(beta=.8, iso=.6), dict(reach=5, iso=0.), dict(reach=16, hat=1.4, wide=.6, iso=.1))):
            c = Cortex(210, 150, **kw); a = c.run(gain=1.4, steps=260, seed=2); q, E = lines(a, 2.); quick(f"a0-{k}", [dict(p=p, w=.5, c=INK) for p in q], (420, 300), 900); print(k, len(q), flush=True)
    if n == 1:
        for k, nm in enumerate(("r11-elsewhere/q05-time-follows-a-hand", "r11-shape/q14-loose-in-the-socket", "r11-pen/q06-may-not-cross")):
            t, f = nm.split("/"); im = Image.open(OUT / t / "all" / f"{f}.jpg").convert("L"); im.thumbnail((240, 240)); g = 1 - np.array(im) / 252.; I = oriented(g, sig=1.2); c = Cortex(im.width, im.height, reach=6); a = c.run(I * 1.2, gain=1.35, steps=200, seed=2); q, E = lines(a, 2.); quick(f"a1-{k}", [dict(p=p, w=.5, c=INK) for p in q], (im.width * 2, im.height * 2), 900); print(k, len(q), flush=True)
look(int(sys.argv[1]))
