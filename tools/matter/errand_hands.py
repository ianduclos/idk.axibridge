"""Other bodies: a hand patting in the dark, someone on a rope, an arm whose elbow we see."""
from errand import *

def ray(w, p, a, far=400, st=.7):
    d = np.array([math.cos(a), math.sin(a)])
    for i in range(1, int(far/st)):
        q = p + d*i*st; x, y = int(q[0]+w.pad+.5), int(q[1]+w.pad+.5)
        if not (1 < x < w.W-2 and 1 < y < w.H-2) or w.sdf[y, x] <= .5: return q
    return q

def normal(w, p):
    x, y = int(p[0]+w.pad+.5), int(p[1]+w.pad+.5); x = min(max(x, 3), w.W-4); y = min(max(y, 3), w.H-4)
    g = np.array([w.sdf[y, x+2]-w.sdf[y, x-2], w.sdf[y+2, x]-w.sdf[y-2, x]], float)
    return g/(np.hypot(*g)+1e-6)

def hop(a, b, n, h):
    """lift off a surface and come down a bit further along"""
    t = np.linspace(0, 1, max(6, int(np.hypot(*(b-a))/1.2 + h/1.5)))[:, None]
    return a*(1-t) + b*t + n*h*4*t*(1-t)

def grope(w, r, p, want, n=9, stride=9, lift=7, patience=26):
    """Look for thing number `want` by touch. Pat round whatever is met; know after some pats that it
    is not the one; go off towards what has not been searched."""
    tr = [np.array(p, float)]; seen = []; found = False; touches = []
    ids = np.zeros_like(w.solid, int)
    for i, t in enumerate(w.things):
        rr, cc = skpoly(t[:, 1]+w.pad, t[:, 0]+w.pad, ids.shape); ids[rr, cc] = i+1
    met = {}
    for k in range(n):
        # aim where nothing has been touched yet, half-heartedly
        best = max(((min([np.hypot(*(ray(w, tr[-1], a)-s)) for s in seen[-60:]] or [99])*r.uniform(.4, 1) , a) for a in r.uniform(0, 6.28, 14)))
        a = best[1]; e = ray(w, tr[-1], a)
        m = max(2, int(np.hypot(*(e-tr[-1]))/2)); tr += list(tr[-1] + (e-tr[-1])*np.linspace(0, 1, m)[1:, None])
        side = r.choice([-1, 1]); c = e.copy(); st = stride*r.uniform(.6, 1.5); lf = lift*r.uniform(.5, 1.8)
        for j in range(patience):
            nn = normal(w, c); seen.append(c.copy()); touches.append(c.copy())
            q = c - nn*1.; x, y = int(q[0]+w.pad+.5-nn[0]), int(q[1]+w.pad+.5-nn[1]); i = ids[min(max(y,0),w.H-1), min(max(x,0),w.W-1)]
            met[i] = met.get(i, 0) + 1
            if i == want + 1 and met[i] > 6: found = True
            if i == 0 or (i != want+1 and met[i] > r.integers(5, 16)): break
            t = np.array([-nn[1], nn[0]])*side
            # reach along, then come back in until something is felt
            o = c + nn*lf + t*st
            ox, oy = int(o[0]+w.pad+.5), int(o[1]+w.pad+.5)
            if not (3 < ox < w.W-4 and 3 < oy < w.H-4): break
            d = -normal(w, o); d = d if w.sdf[oy, ox] > 0 else -nn
            e = o.copy()
            for _ in range(80):
                e = e + d*.6
                if w.sdf[int(e[1]+w.pad+.5), int(e[0]+w.pad+.5)] <= .6: break
            tr += list(hop(c, e, nn, lf)); c = e
            if found and met[i] > 6 + patience*.8: break
        if found: break
    return np.array(tr), np.array(touches), found

def cross(a, b, c): return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

class Rope:
    """a line paid out behind someone; it catches on posts"""
    def __init__(s, root, posts): s.a = [(np.array(root, float), 0)]; s.posts = posts
    def move(s, p, q):
        for _ in range(12):
            A = s.a[-1][0]
            if len(s.a) > 1 and s.a[-1][1]*cross(s.a[-2][0], A, q) < 0: s.a.pop(); continue
            hit = None
            for i in range(len(s.posts)):
                c = s.posts[i]
                if np.hypot(*(c-A)) < 1e-6: continue
                x, y, z = cross(A, p, c), cross(p, q, c), cross(q, A, c)
                if (x > 0 and y > 0 and z > 0) or (x < 0 and y < 0 and z < 0):
                    f = abs(math.atan2(cross(A, p, c), np.dot(p-A, c-A)))
                    if hit is None or f < hit[0]: hit = (f, c)
            if hit is None: break
            s.a.append((hit[1], np.sign(cross(A, hit[1], q)) or 1)); p = hit[1] + (p-hit[1])*1e-3 + (q - p)*1e-3
    def line(s, p): return np.array([a for a, _ in s.a] + [p])
    def len(s, p): return np.hypot(*np.diff(s.line(p), axis=0).T).sum()

def leash(r, root, posts, jobs, Lmax, st=1.2, turn=.22, n=6000):
    """visit the jobs in order, dragging a rope; when it goes tight, look at the rope and walk back round"""
    R = Rope(root, posts); p = np.array(root, float); h = r.uniform(0, 6.28); tr = [p.copy()]; tight = []; j = 0; undo = 0; via = None
    for i in range(n):
        if j >= len(jobs): break
        g = via if via is not None else jobs[j]
        if np.hypot(*(g-p)) < 4:
            if via is not None: via = None
            else: j += 1; tight.append(R.line(p))
            continue
        a = math.atan2(*(g-p)[::-1]); d = (a-h+math.pi)%(2*math.pi)-math.pi; h += max(-turn, min(turn, d))
        q = p + st*np.array([math.cos(h), math.sin(h)])
        old = list(R.a); R.move(p, q)
        if R.len(q) > Lmax:
            R.a = old; L = R.line(p); tight.append(L); undo += 1
            if undo > 14: j += 1; undo = 0; via = None; continue
            # go round the last thing it caught on, against the winding
            if len(R.a) > 1:
                c, sg = R.a[-1]; b = R.a[-2][0]; u = (c-b)/np.hypot(*(c-b)); nn = np.array([-u[1], u[0]])*-sg
                via = c + u*r.uniform(6, 14) + nn*r.uniform(8, 25)
            else: via = p + (root-p)*r.uniform(.2, .6)
            h += math.pi*.9; continue
        p = q; tr.append(p.copy())
    return np.array(tr), tight

def elbow(tr, base, a, b, side=1):
    """two bones from a shoulder: where the elbow is while the hand does tr"""
    d = tr - base; D = np.hypot(*d.T); D = np.clip(D, abs(a-b)+.5, a+b-.5)
    al = np.arccos(np.clip((a*a + D*D - b*b)/(2*a*D), -1, 1)); th = np.arctan2(d[:, 1], d[:, 0]) + side*al
    return base + a*np.c_[np.cos(th), np.sin(th)]
