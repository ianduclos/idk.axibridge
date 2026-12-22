"""q01: a dancer's hand holds the pen while the drum turns; the sheet is unrolled afterwards."""
from r4_large_lib import *
from gesture.dance import load_bvh
from scipy.ndimage import gaussian_filter1d
W,H=1000,700; which,name,row_s,scale=sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4])
m=load_bvh(CORP/f"dance/e2-stocos/{which}_FullBody_Take1_proc.bvh"); up=m.up_axis(); ax=[a for a in range(3) if a!=up]
h=m.pos[:,m.find("rhand")]-m.pos[:,m.find("root")]; u=m.height(); sh=m.pos[:,m.find("rshoulder")]-m.pos[:,m.find("lshoulder")]
sh=gaussian_filter1d(sh[:,ax],25,axis=0); sh/=np.linalg.norm(sh,axis=1)[:,None]
x=(h[:,ax]*sh).sum(1)/u; y=-h[:,up]/u; x-=np.median(x); y-=np.median(y); print(m.T/m.fps,"s range",np.ptp(x),np.ptp(y))
a=y-gaussian_filter1d(y,50); 
ac=np.correlate(a,a,"full")[len(a)-1:]; ac/=ac[0]; print("autocorr peaks s",[(round(i/m.fps,2),round(ac[i],2)) for i in range(15,400) if ac[i]>ac[i-1] and ac[i]>ac[i+1] and ac[i]>.12][:8])
t=np.arange(m.T)/m.fps; rows=t[-1]/row_s; gap=(H-90)/rows; print("rows",rows,"gap",gap)
p=spline(np.c_[t,x*scale,y*scale],6); X=p[:,0]/row_s*W+p[:,1]; Y=45+p[:,0]/row_s*gap+p[:,2]
o=[]                                   # unroll: every turn is cut at the seam of the paper; what overhangs comes round the other side
k=np.floor(X/W).astype(int); c=np.where(np.diff(k)!=0)[0]
for a,b in zip(np.r_[0,c+1],np.r_[c+1,len(X)]): 
    if b-a>2: o.append(np.c_[X[a:b]-k[a]*W,Y[a:b]])
save(name,clip(o,box(0,0,W,H)),(W,H),params=dict(which=which,row_s=row_s,scale=scale))
