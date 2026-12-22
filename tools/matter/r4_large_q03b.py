"""q03b: the big sheet is pleated and darted down to the size of a hand's reach, one ordinary drawing is made on it, and the sheet is opened."""
from r4_large_lib import *
from shapely.affinity import affine_transform
W,H=1000,700
def half(p,ang):
    d=np.array([np.cos(ang),np.sin(ang)]); n=np.array([-d[1],d[0]]); B=4000; p=np.asarray(p,float); return Polygon([p-d*B,p+d*B,p+d*B+n*B,p-d*B+n*B])
class Pleated:
    def __init__(s): s.L=[(box(0,0,W,H),np.eye(3))]
    def pleat(s,p,ang,w,open_=0.):
        """hide a strip w wide at the line; the far side (left of the direction) slides in over it. open_: the strip is a wedge, so the far side also turns"""
        p=np.asarray(p,float); n=np.array([-np.sin(ang),np.cos(ang)]); near=half(p,ang); far=half(p+n*w,ang+open_)
        R=rot(-open_); t=p-R@(p+n*w); new=[]
        for g,A in s.L:                                                   # A: table -> paper
            a=g.difference(near); b=g.intersection(far)
            if a.area>1: new.append((a,A))
            if b.area>1:
                M=np.eye(3); M[:2,:2]=R; M[:2,2]=t; new.append((affine_transform(b,[*R[0],*R[1],*t]),A@np.linalg.inv(M)))
        # where a dart makes the far side ride over the near one, the far side is on top
        top=unary_union([g for g,_ in new[-0:] ]) if False else None; s.L=new
    def bounds(s): return unary_union([g for g,_ in s.L]).bounds
    def draw(s,o):
        out=[]; over=Polygon()
        for g,A in s.L[::-1]:
            v=g.difference(over); over=over.union(g)
            if v.area>1: out+=[{**x,"p":x["p"]@A[:2,:2].T+A[:2,2]} for x in clip(o,v,minlen=.6)]
        return out
def packet(pl):
    P=Pleated()
    for a in pl: P.pleat(*a)
    return P
PL=[((880,0),np.pi/2+.10,130,-.05),((0,70),.07,150,.06),((800,0),np.pi/2-.13,190,.07),((0,150),-.10,120,-.05),((925,0),np.pi/2+.05,120,.0),((740,0),np.pi/2-.05,170,-.09),((0,40),.02,110,.04),((0,205),.13,70,-.03)]
PL1=[((150,0),np.pi/2+.10,150,.05),((0,150),.06,170,-.07),((-150,0),np.pi/2+.03,140,-.10),((0,300),-.12,150,.06),((-280,0),np.pi/2-.12,190,.08),((0,80),.16,90,0.)]   # the first image; its sideways pleats missed the paper
if __name__=="__main__":
    P=Pleated()
    for a in PL:
        P.pleat(*a); print(a[0],[round(x) for x in P.bounds()],len(P.L))
    import solids_gen as G
    o,sz=G.generate(int(sys.argv[1]),make=sys.argv[2],rough=0,near=float(sys.argv[4])); b=P.bounds(); print(G.generate.last,sz,round(ln(o)/1000,1)); k=float(sys.argv[5])
    U=unary_union([g for g,_ in P.L]); c=np.array([(b[0]+b[2])/2,(b[1]+b[3])/2]); o=[{**s,"p":(s["p"]-np.array(sz)/2)*k+c,"w":.4} for s in o]
    save(sys.argv[3]+"-as-drawn",clip(o,U),(b[2]-b[0],b[3]-b[1]),px=1600) if False else None
    from ink import draw as dr
    dr([{**s,"p":s["p"]-[b[0],b[1]]} for s in clip(o,U)]+[{"p":q-[b[0],b[1]],"w":.2,"c":"#c33"} for g,_ in P.L for q in lines(g.boundary)],(b[2]-b[0],b[3]-b[1]),1400).save(f".local/matter/out/r4-large/work/{sys.argv[3]}-packet.jpg")
    save(sys.argv[3],P.draw(o),(W,H),params=dict(pleats=str(PL),drawing=G.generate.last))
