import sys
from fold_probe9 import *
def sheet10(seed,name,fmt=None,mist=True):
    rng=np.random.default_rng(seed); W,H=fmt or [(300,218),(218,300),(300,300),(380,180)][seed%4]
    ks=list(rng.choice(['rule','post','blob','frame','sweep','zig','rule'],int(rng.integers(2,5)),replace=False)); L=[]
    for q in ks:
        hv=rng.random(); n=int(rng.integers(3,7)); w=[.35]*n
        if hv<.5: w[-1]=float(rng.choice([1.2,2.2]))
        L.append(dict(p=start(rng,W,H,q),off=rng.choice([-1,1])*rng.choice([1.3,1.6,2.2,4.]),ws=w,w=.35,smooth=float(rng.choice([0,1,3])),gens=int(rng.integers(5,17))))
    S,sw=remember(rng,W,H,L,16,nf=(1,3),mistakes=mist,maxsw=2,turn=-.1,grow=1.3,dlo=5,dhi=28,R=60,loyal=5)
    print(seed,[str(k) for k in ks],"changed line",sw); go(name,S,(W,H),seed=seed,params=dict(kinds=ks,mistakes=mist))
if __name__=="__main__":
    for a in sys.argv[1:]:
        s=int(a.rstrip('n')); sheet10(s,f"{s}-restrained"+("-loyal" if a[-1]=='n' else ""),mist=a[-1]!='n')
