"""q08: every mend gets the same length of thread, laid to and fro side by side. A short gap swells to black, a long one stays thin. Who was there first is not crossed."""
from r4_large_q06 import *
def lens(m,THREAD,pitch=.42,r=None,seam=1.0):
    """one continuous thread to and fro along the mend, packed at the middle, gathered at the two cut ends"""
    m=rs(m,1.); L=ln([m]); n=max(1,int(round(THREAD/L))); t=np.gradient(m,axis=0); t/=np.linalg.norm(t,axis=1)[:,None]; nr=np.c_[-t[:,1],t[:,0]]; s=np.linspace(0,1,len(m)); e=np.minimum(1,np.sin(np.pi*s)**.55+.06)
    off=(np.arange(n)-(n-1)/2)*pitch; q=[m+nr*(o_*e)[:,None] for o_ in off]; path=np.vstack([x if i%2==0 else x[::-1] for i,x in enumerate(q)]); 
    w=n*pitch/2; poly=Polygon(np.vstack([m+nr*(e*w)[:,None],(m-nr*(e*w)[:,None])[::-1]])).buffer(0); return path,poly,n
def mended(A,P,THREAD,reach,cap=None):
    E=cut_ends(A,P); M=mend(E,reach); out=[]; pol=[]; ns=[]
    for m in M:                                     # in the order the mender found them, the easiest first
        p,g,n=lens(m,THREAD); done=unary_union(pol).buffer(1.) if pol else Polygon(); ns.append((round(ln([m])),n))
        out+=clip([{"p":p,"w":.42}],done,out=True) if pol else [{"p":p,"w":.42}]; pol.append(g)
    print("cut ends",len(E),"mends",len(M),ns); return out,unary_union(pol)
if __name__=="__main__":
    W,H=1000,700
    PLB=[((905,0),np.pi/2-.12,150,.06),((0,95),-.05,120,.05),((850,0),np.pi/2+.16,60,-.04),((0,170),.12,190,-.06),((765,0),np.pi/2-.04,210,.05),((0,230),-.09,45,.03),((640,0),np.pi/2+.07,90,0)]
    P=Pleated(); [P.pleat(*a) for a in PLB]; b=P.bounds(); print("packet",[round(x) for x in b]); c=np.array([(b[0]+b[2])/2,(b[1]+b[3])/2])
    A=P.draw(solid(int(sys.argv[1]),"thicket",c,1.25,1.25)); M,pol=mended(A,P,float(sys.argv[3]),520)
    save(sys.argv[2],clip(clip(A,pol.buffer(.6),out=True)+M,box(0,0,W,H)),(W,H),params=dict(thread=float(sys.argv[3]),pleats=str(PLB)))
