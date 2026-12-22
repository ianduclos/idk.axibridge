"""Probe A: one line. Approaches whatever the viewer begins to suspect; once it is named, it leaves and never goes back to that word."""
import sys; from almost_lib import *
def run(seed, name, size=(300, 218), steps=40, K=20, r0=None, named=.22, w=.7, quote=.35):
    r = np.random.default_rng(seed); eye = Eye(); pap = Paper(size)
    head = np.array([r.uniform(.25, .75) * size[0], r.uniform(.25, .75) * size[1]]); ang = r.uniform(-pi, pi)
    line = [head[None]]; said = {}; tgt = None; log = []; leave = None
    for i in range(steps):
        past = np.concatenate(line); C = []
        while len(C) < K:
            q, g = continue_from(r, head, ang, size, past, quote=quote)
            if q is None: ang = r.uniform(-pi, pi); continue
            C.append((q, g))
        look = [pap.look([(q, w)], q[-1] if r0 else None, r0) for q, g in C]; R = eye.read(look)
        if leave: j = min(range(K), key=lambda j: R[j].get(leave, 0)); 
        else:
            best = {}
            for o in R:
                for l, p in o.items():
                    if l not in said: best[l] = max(best.get(l, 0), p)
            if tgt is None or tgt not in best or best[tgt] < .02: tgt = max(best, key=best.get) if best else None
            j = max(range(K), key=lambda j: R[j].get(tgt, 0))
        q, g = C[j]; p = R[j].get(leave or tgt, 0); log.append((i, g, "leave" if leave else "go", leave or tgt, round(p, 2)))
        line.append(q); pap.put(q, w); head = q[-1]; ang = heading(q)
        if leave:
            if p < .04 or len([x for x in log[-4:] if x[2] == "leave"]) == 4: leave = None
        elif p > named: said[tgt] = i; leave, tgt = tgt, None
    ink.save("almost", name, [np.concatenate(line)], size, seed, dict(proc="flee", r0=r0, steps=steps, named=named, log=log, said=list(said)), pen=w)
    print(name, list(said), eye.read([pap.look()])[0]); print(' '.join(f"{a[1]}{'-' if a[2]=='leave' else '+'}{a[3]}:{a[4]}" for a in log))
if __name__ == "__main__":
    run(1, "a01-flee-whole", steps=22); run(2, "a02-flee-window", r0=45, steps=45)
    run(3, "a03-flee-window-fine", r0=28, steps=60, w=.4); run(4, "a04-flee-whole-noquote", size=(218, 300), steps=26, quote=0, w=1.2)
