from r17_limb_body import *
W,H=420,594; BO,RO,PE="#D9BF94","#96505A","#2F5260"; cl=lambda x: np.clip(x,0,1); r=np.random.default_rng(12)
A1,A2,A3,A4=Noise(90,61),Noise(45,62),Noise(70,63),Noise(14,64)
at=A([330.,455.])                                                                 # where it is crushed
def size(q): d=np.hypot(*((q-at)*[1.,.8]).T); return np.clip(3.6+34*cl((d-18)/330)**1.25*(.65+.7*A2(q)),3.4,40)
way=lambda q: np.arctan2(*((q-at)@A([[.75,.66],[-.66,.75]])).T[::-1])+2.4*(A1(q)-.5)
# places: thrown one by one, big ones first, none closer than its size allows
Q=r.uniform([-30,-30],[W+30,H+30],(60000,2)); R=size(Q); o=np.argsort(-R+r.normal(0,1.5,len(R))); Q,R=Q[o],R[o]; cell={}; keep=[]
G_=8.
for i in range(len(Q)):
    x,y=Q[i]; k=int((R[i]*1.5)//G_)+1; cx,cy=int(x//G_),int(y//G_); ok=True
    for a in range(cx-k,cx+k+1):
        for b in range(cy-k,cy+k+1):
            for j in cell.get((a,b),()):
                if (Q[j,0]-x)**2+(Q[j,1]-y)**2<((.40+.20*min(1,max(R[i],R[j])/16))*(R[i]+R[j]))**2: ok=False; break
            if not ok: break
        if not ok: break
    if ok: cell.setdefault((cx,cy),[]).append(i); keep.append(i)
Q,R=Q[keep],R[keep]; print("locks",len(Q),R.min(),R.max())
S=[]; TH=way(Q); C1=A3(Q); C2=A2(Q[:,::-1])
def lock(c,R,th,g,w,c_,n,part,key):
    "A bundle of n hairs along a line that curls tighter as it goes; no two alike, some hairs stray. part: (from, to) along it."
    k=np.random.default_rng(key); L_=R*k.uniform(2.6,5.); m=max(8,int(L_/(.4+.02*R))); s=np.linspace(0,1,m); wob=np.cumsum(gaussian_filter1d(k.normal(size=m),max(1,m/9)))*9/m*k.uniform(.3,1.6)
    turn=g*k.uniform(.9,5.4)*(.25*s+.75*s**k.uniform(1.5,3.2))+wob; a=th+k.normal(0,.35)+turn; d=np.c_[np.cos(a),np.sin(a)]*L_/m; p=np.cumsum(d,0); p-=p[int(m*.5)]; nn=np.c_[-np.sin(a),np.cos(a)]
    wd=R*k.uniform(.42,.78)*((1-s)**k.uniform(.4,1.1)*.9+.08)*(1-.7*np.exp(-s*6)); q=np.random.default_rng([key,int(w*10),n]); out=[]
    for v in q.normal(0,.5,n):
        s0=part[0]+abs(q.normal(0,.13)); s1=part[1]-abs(q.normal(0,.2)); i=(s>=s0)&(s<=s1); stray=q.normal(0,.06)*R*s**2*(4 if q.random()<.08 else 1)
        if i.sum()>3: out.append(line((c+p+nn*(v*wd+stray+.12*wd*np.sin(s*q.uniform(3,9)+v*5))[:,None])[i],w,c_,.03))
    return out
pg=Page(W,H); small=lambda q: cl((15-size(q))/11); ang=lambda q: way(q)+1.2*(A4(q)-.5)*2+.9
under=lambda q: .30+.70*A4(q)
S+=hairs(pg,1.0,lambda q:.85*under(q),ang,lambda q:4+.8*size(q),1.,BO,71,tuft=3,wander=.2)
S+=hairs(pg,.85,lambda q:cl(A3(q)*1.3*under(q)+.5*small(q)),lambda q:ang(q)+.5,lambda q:4+.6*size(q),.5,RO,72,tuft=3,wander=.2)
S+=hairs(pg,1.1,lambda q:cl(.9*A2(q[:,::-1])*under(q)+1.0*small(q)-.1),lambda q:ang(q)-.4,lambda q:4+.5*size(q),.5,PE,73,tuft=3,wander=.2)
for i in range(len(Q)):
    c,Ri=Q[i],R[i]; k=np.random.default_rng(i+9000); g=1 if A4(c[None])[0]+.5*(A1(c[None])[0]-.5)>.36 else -1; pr=cl((14-Ri)/10); big_=Ri>7
    n=max(3,int(Ri*1.0)); S+=lock(c,Ri,TH[i],g,1. if big_ else .7,BO,n,(0,1.),i)
    a=cl(.2+1.15*(C1[i]-.22)+.35*pr); S+=lock(c,Ri,TH[i],g,.7 if big_ else .5,RO,max(2,int(n*1.1*a)),(0 if C1[i]>.4 else .25,.55+.45*a),i)
    b=cl(.12+.95*(C2[i]-.35)+.8*pr); S+=lock(c,Ri,TH[i],g,.5,PE,max(1,int(n*1.45*b)),(0.,.35+.65*b),i)
S=L.crop(S,(9,9,W-18,H-18)); print(len(S))
if __name__=="__main__": print(show("17b",S,T,size=(W,H),boxes=[(300,430,60,45),(120,300,60,45),(200,100,60,45)]))
