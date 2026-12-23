from r17_rib_rub import *
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
G = Field((200, 140)); M = dict(fibres=fibres(G, .2, 3, knots=[(80, 60, 14)]), pits=pits(G, 4, n=2600), creases=creases(G, 5))
f, a = plt.subplots(2, 3, figsize=(20, 10))
for i, (k, h) in enumerate(M.items()): a[0, i].imshow(h, cmap="gray"); a[0, i].set_title(k); a[1, i].imshow(drape(h * 2, 1.5, 4, G), cmap="gray"); a[0, i].axis("off"); a[1, i].axis("off")
plt.tight_layout(); plt.savefig(L.OUT / T / "work/materials.jpg", dpi=70)
