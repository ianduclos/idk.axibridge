"""q01b: eight sessions in a row on one drum, slow turn; the hand is as large as a hand. Rows are far closer than the reach."""
from r4_large_lib import *
from gesture.dance import load_bvh
from scipy.ndimage import gaussian_filter1d
W,H=1000,700; row_s=12.7; scale=110
seq=["Levitation","Continuity","Particles","Accumulation","Staccato","Thrusting","OutOfBalance","Fluidity"]
o=[]; P=[]; t0=0
for w in seq:
    m=load_bvh(CORP/f"dance/e2-stocos/{w}_FullBody_Take1_proc.bvh",stride=2); up=m.up_axis(); ax=[a for a in range(3) if a!=up]
    h=m.pos[:,m.find("rhand")]-m.pos[:,m.find("root")]; u=m.height(); sh=m.pos[:,m.find("rshoulder")]-m.pos[:,m.find("lshoulder")]
    sh=gaussian_filter1d(sh[:,ax],12,axis=0); sh/=np.linalg.norm(sh,axis=1)[:,None]; q=np.c_[(h[:,ax]*sh).sum(1),-h[:,up]]/u
    v=np.linalg.norm(np.diff(q,axis=0),axis=1).mean()*m.fps; print(w,round(m.T/m.fps),"s hand speed",round(v,2)); P.append((t0+np.arange(m.T)/m.fps,q)); t0+=m.T/m.fps+2
med=np.median(np.vstack([q for _,q in P]),axis=0); rows=t0/row_s; gap=(H-110)/rows; print("rows",rows,"gap",gap)
for t,q in P:
    p=spline(np.c_[t,(q-med)*scale],4); X=p[:,0]/row_s*W+p[:,1]; Y=50+p[:,0]/row_s*gap+p[:,2]; k=np.floor(X/W).astype(int); c=np.where(np.diff(k)!=0)[0]
    for a,b in zip(np.r_[0,c+1],np.r_[c+1,len(X)]):
        if b-a>2: o.append(np.c_[X[a:b]-k[a]*W,Y[a:b]])
save("q01-drum-eight-sessions",clip(o,box(0,0,W,H)),(W,H),params=dict(seq=seq,row_s=row_s,scale=scale))
