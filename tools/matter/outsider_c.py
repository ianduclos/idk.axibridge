"""C: a recorded line as a list of turns, put through a sort and stopped midway."""
from outsider_lib import *
src = resample(r1("wild/a05-reads-itself", 0), n=3001)
ds, h0, k = turns(src)
def sv(name, st, **par): save(T, name, st, S, 5, par, pen=.3)
def line(kk, h=h0): return unturn(ds, h, kk)

sv("c01-all-turns-sorted", fit([line(np.sort(k))]))
# c02 windows sorted, the window doubling along the line: itself at the start, spirals at the end
kk = k.copy(); i = 0; L = 4
while i < len(kk):
    kk[i:i + L] = np.sort(kk[i:i + L]); i += L; L = int(L * 1.25) + 1
sv("c02-window-grows", fit([line(kk)]))
# c03 odd-even transposition sort on gestures (chunks of 20 steps keep their inside), 7 stages stacked
m = 20; ch = k[:len(k) // m * m].reshape(-1, m); key = ch.sum(1); order = np.arange(len(ch)); st = []
passes = [0, 2, 6, 14, 30, 62, 150]
done = 0
for r, pz in enumerate(passes):
    while done < pz:
        a = done % 2
        for j in range(a, len(order) - 1, 2):
            if key[order[j]] > key[order[j + 1]]: order[j], order[j + 1] = order[j + 1], order[j]
        done += 1
    p = line(ch[order].ravel()); p = fit([p], box=(0, 0, 80, 58))[0]
    st.append(p + [14 + (r % 4) * 68, 14 + (r // 4) * 100])
sv("c03-gestures-sorting-stages", st)
# c04 quicksort stopped at depth 3 on single turns: 8 blocks, each unsorted inside
def qpart(a, d):
    if d == 0 or len(a) < 2: return a
    piv = np.median(a); return np.r_[qpart(a[a < piv], d - 1), a[a == piv], qpart(a[a > piv], d - 1)]
for d in (2, 5):
    sv(f"c04-quicksort-depth{d}", fit([line(qpart(k, d))]))
# c05 sorted by size of turn, sign kept: straight first, corners last
sv("c05-by-size", fit([line(k[np.argsort(np.abs(k), kind='stable')])]))
# c06 a short passage, rows: each row a few more bubble passes on raw turns
seg = k[400:1000].copy(); st = []
for r in range(14):
    p = line(seg, 0.); p = p - p[0]; 
    st.append(p * .55 + [0, r * 15])
    for _ in range(3 + r * 3):
        for a in (0, 1):
            x, y = seg[a:-1:2], seg[a + 1::2]; n = min(len(x), len(y)); sw = x[:n] > y[:n]
            x2 = np.where(sw, y[:n], x[:n]); y2 = np.where(sw, x[:n], y[:n]); seg[a:a + 2 * n:2] = x2; seg[a + 1:a + 1 + 2 * n:2] = y2
sv("c06-rows-bubbling", fit(st))
