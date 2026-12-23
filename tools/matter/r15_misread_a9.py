"""a, question 9: a reader that is certain too early: it starts at one corner, never revises, and what goes behind goes on behind for as long as it can. Also q8 with the scribble itself."""
from r15_misread_a8 import *
def early(G, start, prefer="-oi+"):
    "from one corner outward, nearest first; every corner takes the first word that fits what is already decided; if none fits it takes the least bad. Never revised."
    s = int(np.argmin(np.hypot(*(G.V - start).T))); done = {}; know = {}; front = [s]; bad = 0; rest = set(G.arms); order = []
    while rest:
        if not front: front = [min(rest, key=lambda i: np.hypot(*(G.V[i] - start)))]
        i = max(front, key=lambda i: (sum((k, i) in know for k in G.arms[i]), -np.hypot(*(G.V[i] - start)))); front.remove(i); rest.discard(i)
        w = min(G.dic[i], key=lambda q: (sum(know.get((k, i), a) != a for a, k in zip(q[0], G.arms[i])), q[1], sum(prefer.index(a) for a in q[0])))[0]
        bad += any(know.get((k, i), a) != a for a, k in zip(w, G.arms[i])); done[i] = w; order.append(i)
        for a, k in zip(w, G.arms[i]):
            j = sum(G.E[k]) - i; know.setdefault((k, j), FL[a])
            if j in rest and j not in front: front.append(j)
    r = Reading(G, done); r.order = order; r.bad = bad; return r
if __name__ == "__main__":
    G, r = scribble(); z = r.depth(step=14, bend=.9); P = zigzag(5, 26, (30, 28, 564, 392))
    S = pen([P], 3., "#F2A590") + cuts(G, z, (.3, 1), 1.0, 2.2, .4, K, paper=False); look("a8d", S)
    G = Graph(boxes([((180, 130), (150, 26, 40), rot(.5, .6, .35)), ((390, 250), (165, 30, 30), rot(-.6, .75, -.5)), ((250, 280), (130, 38, 26), rot(.4, -.7, -.15)), ((420, 130), (95, 44, 34), rot(.7, .5, .9)), ((300, 190), (60, 48, 50), rot(.6, .65, .2))]))
    r = early(G, (385, 240)); print("bad", r.bad, "split", len(r.split)); r.debug("a9-r"); z = r.depth(); U = r.under(170); S = []
    C = [("#F2A590", 5., 6.4), ("#8FB4D9", 3., 5.2), ("#E3B93C", 2., 5.2), (K, .7, 5.2)]; o = [int(i) for i in np.argsort([-q.area for q in G.R])]
    for n, q in enumerate(o):
        c, w, p = C[n % 4]; S += pen([x for _, x in ruled(U[q].intersection(shapely.box(14, 14, 580, 406)), bent(z, q, (.2, 1), .9), p, w)], w, c)
    look("a9", S)
