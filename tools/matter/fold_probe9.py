import sys
from fold_memory import *
def start(rng,W,H,kind):
    c=rng.uniform(.2,.8,2)*[W,H]; m=min(W,H)
    if kind=='rule':
        y=rng.uniform(.1,.9)*H; return np.array([[W*.06,y],[W*.94,y+rng.normal(0,H*.05)]])
    if kind=='post':
        x=rng.uniform(.1,.9)*W; return np.array([[x,H*.05],[x+rng.normal(0,W*.05),H*.95]])
    if kind=='blob':
        n=5; th=np.sort(rng.uniform(0,2*np.pi,n)); r=m*rng.uniform(.12,.3)*rng.uniform(.6,1.4,n)
        return spline(np.stack([c[0]+r*np.cos(th),c[1]+r*np.sin(th)],1),600,closed=True)
    if kind=='frame':
        w,h=rng.uniform(.2,.6)*W,rng.uniform(.15,.5)*H; x,y=rng.uniform(.06,.94,2)*[W-w,H-h]
        return np.array([[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y+1]])
    if kind=='sweep': return spline(rng.uniform(.08,.92,(4,2))*[W,H],900)
    if kind=='zig':
        n=7; w=m*rng.uniform(.1,.25); return np.stack([c[0]+np.linspace(-w,w,n),c[1]+w*.6*(-1)**np.arange(n)*rng.uniform(.4,1,n)],1)
def sheet9(seed,name,mist=True,gens=22,fmt=None):
    rng=np.random.default_rng(seed); W,H=fmt or [(300,218),(218,300),(300,300)][seed%3]
    ks=list(rng.choice(['rule','post','blob','frame','sweep','zig'],int(rng.integers(2,5)),replace=False)); L=[]
    for i,q in enumerate(ks):
        heavy=rng.random()<.4
        L.append(dict(p=start(rng,W,H,q),off=rng.choice([-1,1])*rng.uniform(1.2,2.4),ws=(.35,.35,.35,float(rng.choice([1.4,2.])) if heavy else .35),w=.35,gens=int(rng.integers(6,gens+1))))
    S,sw=remember(rng,W,H,L,gens,mistakes=mist,dlo=5,dhi=26)
    print(ks,"changed line",sw); go(name,S,(W,H),seed=seed,params=dict(kinds=ks,mistakes=mist))
if __name__=="__main__":
    for a in sys.argv[1:]:
        s=int(a.rstrip('n')); sheet9(s,f"{s}-memory"+("-loyal" if a[-1]=='n' else ""),a[-1]!='n')
