from r17_free_q03c import *
def two(paths, h=5., la=14, steps=16):
    B = Soft(g, h); hold = (B.R[:, 1] > 625) | (B.R[:, 0] < -150) | (B.R[:, 0] > 750); fs = []
    for x0, path, wide in paths: at = A([x0, np.interp(x0, x, y)]); fs.append(push(B, at, np.vstack([at, silk(A([at, *(at + A(path))]), 25)]), wide, hold))
    def f(X, k): r = [q(X, k) for q in fs]; return sum(e for e, _ in r), sum(d for _, d in r)
    return B.solve(f, steps=steps, it=260, la=la)
V = [[(170, [(0, 110), (70, 190), (180, 200)], 22), (400, [(10, 80), (-40, 130), (-120, 110)], 30)],
     [(140, [(20, 90), (90, 150), (200, 120)], 30), (330, [(0, 120), (60, 230), (190, 260)], 16)],
     [(200, [(-20, 140), (-90, 240)], 22), (330, [(10, 110), (90, 190), (180, 160)], 40)],
     [(170, [(0, 60), (90, 90), (230, 60)], 30), (300, [(0, 150), (-60, 230), (-190, 230)], 22)]]
if __name__ == "__main__":
    ims = []
    for j, v in enumerate(V):
        rng = np.random.default_rng(9); B = two(v); S = inside(rows((-150, 40, 900, 560), .9, .4, "#17150F", .07), g.buffer(-.3)); S = B.carry(calm(B, S, rng, -.9, -.2), 2.5)
        S = crop(place(S, 0, 1., A([300, 230]), A([297, 210])), (14, 14, 566, 392)); f = L.look(f"q04{j}", S, T); im = Image.open(f); im.thumbnail((1100, 1100)); ims.append(im)
    Z = Image.new("RGB", (2210, 1570), "#888"); [Z.paste(im, (i % 2 * 1110, i // 2 * 790)) for i, im in enumerate(ims)]; Z.save(SC + "c.jpg")
