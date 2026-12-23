"Round 19, skin: everything of round 18 that is used again, and one way to look."
from r18_skin_wax import *
from r18_skin_gauze import whole
from r18_skin_cells import cells
from scipy.ndimage import distance_transform_edt as EDT
from scipy.spatial import cKDTree
T9 = "r19-skin"
def trim(S, size, most=5, share=.15): return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, most, share)
def main(G):
    for n in sys.argv[1:]: S, size, b = G[n](); L8.check(S, size); print(show(n, S, T9, size, [(x, y, 60, 45) for x, y in b]))
