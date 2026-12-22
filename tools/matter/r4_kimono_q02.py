"""q02: shapes dyed on ONE weft thread for a loom of constant width, then woven on a loom whose width wavers."""
from r4_kimono_lib import *
def dye(shapes,W,p):
    """marked intervals along the thread, in metres of thread"""
    I=[]
    for y,l in scan(shapes,p):
        k=int(round(y/p)); a,b=sorted((l[0,0],l[1,0])); I.append((k*W+a,k*W+b) if k%2==0 else (k*W+W-b,k*W+W-a))
    return sorted(I)
def weave(I,width,mid,p,rows):
    """the same thread laid boustrophedon between selvedges mid +- width/2"""
    S=[];e=np.r_[0,np.cumsum([width(k*p) for k in range(rows)])]
    for a,b in I:
        k=np.searchsorted(e,a,"right")-1
        q=[]
        while a<b and k<rows:
            w=e[k+1]-e[k]; c=min(b,e[k+1]); L=mid(k*p)-w/2; x=lambda s:(L+s-e[k] if k%2==0 else L+w-(s-e[k])); q+=[(x(a),k*p),(x(c),k*p)]; a=c;k+=1
        if len(q)>1:S.append(np.array(q))
    return S
if __name__=="__main__":
    r=np.random.default_rng(11); W,H,p=420.,760.,1.25
    A=blob(r,(150,170),85,5,.3).union(box(150,120,330,165)); A=A.difference(blob(r,(150,170),30,3,.2)); B=blob(r,(265,420),95,4,.35,sq=.7).difference(box(180,400,275,425)); C=blob(r,(130,610),70,6,.3)
    I=dye(unary_union([A,B,C]),W,p); m=np.array([90,60])
    w1=lambda y:W-.55*np.sin(np.pi*y/H)**2-.0*y
    save("q02-one-thread-loom-half-a-millimetre-narrow",[s+m for s in weave(I,w1,lambda y:W/2,p,int(H/p))],(600,880),seed=11,px=3200,params=dict(width=W,narrowest=W-.55,pitch=p))
