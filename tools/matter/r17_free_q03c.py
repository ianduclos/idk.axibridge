from r17_free_q03b import *
from PIL import Image
def calm(B, S, rng, a, b, wild=.05):
    "Thresholds that drift slowly from line to line, with a little unrest; order of S is the order across the cloth."
    n = len(S); u = gaussian_filter1d(rng.normal(size=n), 9); u = (u - u.min()) / np.ptp(u); u = np.clip(.65 * u + .35 * rng.random(n) ** 1.5, 0, 1); th = a + (b - a) * u
    fe = LinearTriInterpolator(Triangulation(*B.R.T, B.T), np.log10(strain(B) + 1e-4)); out = []
    for q, t in zip(S, th):
        p = res(q["p"], 1.)
        if len(p) < 8: continue
        on = gaussian_filter1d(np.ma.filled(fe(*p.T), -4), 6) > t; i = np.where(on)[0]
        for r in np.split(np.arange(len(p)), np.where(np.diff(on.astype(int)))[0] + 1):
            if on[r[0]] and len(r) > 25: out.append({**q, "p": p[r]})
    return out
if __name__ == "__main__":
    ims = []
    for j, (path, wide) in enumerate([([(10, 90), (60, 170), (130, 190)], 26), ([(-20, 80), (30, 150), (150, 130), (190, 60)], 22), ([(0, 100), (90, 150), (230, 150)], 40), ([(-60, 90), (-40, 190), (90, 230)], 18)]):
        rng = np.random.default_rng(9); B = solve(path, wide, h=5.); S = inside(rows((-150, 40, 900, 560), .9, .4, "#17150F", .07), g.buffer(-.3)); S = B.carry(calm(B, S, rng, -.9, 0.))
        S = place(S, 0, 1., A([300, 230]), A([297, 210])); S = crop(S, (14, 14, 566, 392)); f = L.look(f"q03c{j}", S, T); im = Image.open(f); im.thumbnail((1100, 1100)); ims.append(im)
    Z = Image.new("RGB", (2210, 1570), "#888"); [Z.paste(im, (i % 2 * 1110, i // 2 * 790)) for i, im in enumerate(ims)]; Z.save(SC + "c.jpg")
