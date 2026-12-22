import sys
from fold_probe9 import *
def start2(rng,W,H,q):
    if q!='stair': return start(rng,W,H,q)
    m=min(W,H); n=int(rng.integers(3,7)); a=rng.uniform(.05,.13,n)*m; b=rng.uniform(.03,.12,n)*m*rng.choice([-1,1])
    p=[rng.uniform(.1,.6,2)*[W,H]]
    if b[0]<0: p[0][1]+=.35*H
    for x,y in zip(a,b): p+= [p[-1]+[x,0],p[-1]+[x,y]]
    return np.array(p)
def page(seed,name,W,H,rows,step,cols,anchor,dhi=12,left=22,c2=IK,nf=(1,2)):
    """a page whose every row is copied from what shows of the row above"""
    rng=np.random.default_rng(seed)
    L=[dict(p=np.array([[left,22],[W-left,22]],float),shift=(0,step),smooth=0,ws=(.4,),w=.4,gens=rows)]
    for x,sh,n,hv in cols: L.append(dict(p=np.array([[x,14],[x,H-16]],float),shift=(sh,0),smooth=0,ws=(.4,.4,.4,hv),w=.4,gens=n,c=c2))
    S,_=remember(rng,W,H,L,rows,nf=nf,anchor=anchor,mistakes=False,grow=1.3,dlo=3,dhi=dhi); go(name,S,(W,H),seed=seed)
def run(seed,name):
    rng=np.random.default_rng(seed); W,H=[(300,218),(218,300),(300,300),(400,190)][seed%4]
    ks=[str(k) for k in rng.choice(['rule','post','blob','frame','sweep','stair'],int(rng.integers(2,5)),replace=False)]; L=[]
    two=rng.random()<.35; ink=str(rng.choice([BL,RD]))
    for j,q in enumerate(ks):
        n=int(rng.integers(3,7)); w=[.35]*n
        if rng.random()<.5: w[-1]=float(rng.choice([1.2,2.2]))
        L.append(dict(p=start2(rng,W,H,q),off=rng.choice([-1,1])*rng.choice([1.3,1.6,2.2,3.5]),ws=w,w=4. if q=='sweep' and rng.random()<.4 else .35,
          smooth=float(rng.choice([0,1,3])),gens=int(rng.integers(5,17)),c=ink if two and j==0 else IK))
    S,sw=remember(rng,W,H,L,16,nf=(1,3),maxsw=2,turn=-.1,grow=1.3,dlo=5,dhi=28,R=60,loyal=5)
    print(ks,sw); go(name,S,(W,H),seed=seed,params=dict(kinds=ks))
P={"58-page-wide":lambda k:page(58,k,400,190,21,7,[(70,2.2,9,2.4),(300,-3,14,.4)],(40,20),16),
 "59-page":lambda k:page(59,k,218,300,30,8,[(150,-2.2,13,2.4)],(180,24),14),
 "60-page-dense":lambda k:page(60,k,300,300,52,4.6,[(60,2.4,8,3.2),(215,2.4,20,.4)],(150,20),16)}
if __name__=="__main__":
    for a in sys.argv[1:]:
        if a in P: P[a](a)
        else: run(int(a),f"{a}-run")
