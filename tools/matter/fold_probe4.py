import sys
from fold_hand import *
def fit(g,pk,m=.0):
    a,b=pk.box(); g=np.asarray(g,float); lo,hi=g.min(0),g.max(0); s=((b-a)*(1-2*m)/(hi-lo)).min()
    return (g-(lo+hi)/2)*s+(a+b)/2
def p17(k):
    rng=np.random.default_rng(17); W,H=300,218; S=[]
    fig=spline(rng.random((9,2))*[300,218],900)
    for i,(w,npl,nf) in enumerate([(.3,1,0),(2.6,3,1),(.6,5,1),(.3,4,2),(1.2,3,2)]):
        pk=mixed(rng,W,H,npl,nf)
        S+=[dict(p=p,w=w) for p,f,_,_ in pk.ink(fit(fig,pk)) if f]
    go(k,S,(W,H),seed=17)
def single(seed,W,H,n,w=.6,same=True,**kw):
    rng=np.random.default_rng(seed); pen=np.array([W*rng.uniform(.2,.8),H*rng.uniform(.2,.8)]); L=[pen[None]]; J=[]
    u=None
    for i in range(n):
        pk=mixed(rng,W,H,has=pen,want=.3,**kw)
        if pk is None: print("no packet"); continue
        x=at(pk,pen)
        if x is None: continue
        a,b=pk.box(); K=np.vstack([x,a+(b-a)*rng.uniform(.05,.95,(int(rng.integers(2,5)),2))])
        g=stay(pk,spline(K,600))
        if len(g)<9: continue
        for p,f,_,_ in pk.ink(g):
            if f and len(p)>8: L.append(p)
        pen=L[-1][-1]
    return L
def p18(k):
    L=single(18,300,218,9,npl=3,nf=1); go(k,[dict(p=np.vstack(L),w=.55)],(300,218),seed=18)
def p19(k):
    L=single(19,218,300,14,npl=4,nf=2); S=[dict(p=p,w=1.5) for p in L]+[dict(p=np.array([a[-1],b[0]]),w=.2) for a,b in zip(L,L[1:])]
    go(k,S,(218,300),seed=19)
def p20(k):
    rng=np.random.default_rng(20); W,H=300,218; S=[]
    pk=mixed(rng,W,H,6,0,10,24); a,b=pk.box()
    for off in (-30,-27,-14,-11,-9,0,16,18,33): 
        g=spline(a+(b-a)*np.array([[-.1,.2],[.3,.9],[.55,.3],[.8,.25],[1.1,.8]]),700); S+=nolift(pk,rake(g,[off])[0],.4,.4)
    pk=mixed(rng,W,H,3,1,10,30)
    S+=[dict(p=p,w=3) for p,f,_,_ in pk.ink(sweep(pk,rng,5,0)) if f]
    go(k,S,(W,H),seed=20)
F={"17-same-gesture-five-folds":p17,"18-one-line":p18,"19-one-line-weights":p19,"20-rake-joined-bold":p20}
if __name__=="__main__":
    for k in sys.argv[1:]: F[k](k)
