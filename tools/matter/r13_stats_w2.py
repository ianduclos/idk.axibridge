from r13_stats_lib import *
W,H=300,218
# known case: parallel rows 6 mm apart -> does it draw rows 6 mm apart on a sheet it has never seen?
R=[np.c_[np.linspace(20,280,100),np.full(100,y)] for y in np.arange(20,200,6.)]
R=[q[::-1] if i%2 else q for i,q in enumerate(R)]
s=Seen(R,W,H,place=0.); t0=time.time(); o=s.go(5000,at=(20,20)); print(len(s.F),time.time()-t0,"s"); look("k-rows",pen(o),(W,H))
ys=sorted(q[:,1].mean() for q in o if len(q)>50); print("row gaps",np.round(np.diff(ys),2)[:12])
# held-out: how well is the next turn guessed with and without eyes
h=sum([hand("ingres",i,5.,(20,20,260,178)) for i in (1,2)],[]); 
for e,b in ((1,1),(0,1),(1,0)):
    s=Seen(h,W,H,eyes=e,body=b,place=0); n=int(len(s.F)*.7); k=cKDTree(s.F[:n]*s.w**.5); _,i=k.query(s.F[n:]*s.w**.5); ok=s.act[n:,0]==0
    print("eyes",e,"body",b,"median turn error",np.median(np.abs(s.act[n:,1]-s.act[i,1])[ok]).round(4),"shuffled",np.median(np.abs(s.act[n:,1]-np.random.permutation(s.act[n:,1]))[ok]).round(4))
ls={"rows":"mechanism"}
