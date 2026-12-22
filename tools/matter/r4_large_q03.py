"""q03: the sheet is larger than the table. It is folded until it fits, drawn on, partly opened, drawn on again, opened. Only the front of the paper counts."""
from r4_large_lib import *
from shapely.affinity import affine_transform
W,H=1000,700
class Packet:
    """layers from bottom to top: polygon on the table, matrix table->paper, front side up?"""
    def __init__(s): s.L=[(box(0,0,W,H),np.eye(3),True)]; s.hist=[]
    def fold(s,p,ang,under=False):
        """everything left of the line through p at ang is folded over (or under)"""
        d=np.array([np.cos(ang),np.sin(ang)]); n=np.array([-d[1],d[0]]); p=np.asarray(p,float); B=3000
        half=Polygon([p-d*B,p+d*B,p+d*B+n*B,p-d*B+n*B]); M=np.eye(3); M[:2,:2]=np.eye(2)-2*np.outer(n,n); M[:2,2]=2*n*(p@n)
        s.hist.append([x for x in s.L]); stay,go=[],[]
        for g,A,f in s.L:
            a=g.difference(half); b=g.intersection(half)
            if a.area>1: stay.append((a,A,f))
            if b.area>1: go.append((affine_transform(b,[M[0,0],M[0,1],M[1,0],M[1,1],M[0,2],M[1,2]]),A@M,not f))
        go=go[::-1]; s.L=go+stay if under else stay+go
    def turn(s):
        c=s.L_bounds(); m=(c[0]+c[2])/2; M=np.array([[-1,0,2*m],[0,1,0],[0,0,1.]]); s.L=[(affine_transform(g,[-1,0,0,1,2*m,0]),A@M,not f) for g,A,f in s.L[::-1]]
    def L_bounds(s): return unary_union([g for g,_,_ in s.L]).bounds
    def draw(s,o):
        """what lands on the front of the paper, in paper coordinates; the rest is lost on the back or on the table"""
        out=[]; over=Polygon(); lost=0
        for g,A,f in s.L[::-1]:
            v=g.difference(over); over=over.union(g)
            if v.area<1: continue
            c=clip(o,v)
            if not f: lost+=ln(c); continue
            out+=[{**x,"p":x["p"]@A[:2,:2].T+A[:2,2]} for x in c]
        return out,lost
    def shows(s):
        """how much of the front is lying open now"""
        a=0; over=Polygon()
        for g,A,f in s.L[::-1]:
            v=g.difference(over); over=over.union(g); a+=v.area*f
        return a
if __name__=="__main__":
    from gesture.dance import load_bvh
    def hand(which,t0,t1,box_,part="rhand"):
        m=load_bvh(CORP/f"dance/e2-stocos/{which}_FullBody_Take1_proc.bvh",slice(int(t0*50),int(t1*50))); up=m.up_axis(); ax=[a for a in range(3) if a!=up]
        q=m.pos[:,m.find(part)]; q=np.c_[q[:,ax[0]],-q[:,up]]; q=spline(q[::2],6); lo,hi=q.min(0),q.max(0); b=np.array(box_,float); k=min((b[2:]-b[:2])/(hi-lo)); return (q-(lo+hi)/2)*k+(b[:2]+b[2:])/2
    P=Packet(); o=[]; log=[]
    P.fold((560,0),1.45); P.fold((0,330),.12,under=True); P.fold((790,0),1.72,under=True); P.fold((610,200),-.7)      # four folds, front out where it happens to be
    b=P.L_bounds(); print("packet",[round(x) for x in b],"layers",len(P.L),"front showing",round(P.shows()/W/H,2)); work=[]
    def put(s,tag):
        g,l=P.draw(s); o.extend(g); log.append((tag,round(ln(g)/1000,1),round(l/1000,1),round(P.shows()/W/H,2))); 
    inb=lambda b,m=8:(b[0]+m,b[1]+m,b[2]-m,b[3]-m)
    put([hand("Thrusting",10,52,inb(b))],"hand, folded four times"); P.turn(); b=P.L_bounds(); put([hand("Particles",20,60,inb(b))],"other side"); P.turn()
    P.L=P.hist.pop(); P.L=P.hist.pop(); b=P.L_bounds()                                                               # two folds opened again
    ang=.33; n=np.array([-np.sin(ang),np.cos(ang)]); d=np.array([np.cos(ang),np.sin(ang)]); c=np.array([(b[0]+b[2])/2,(b[1]+b[3])/2])
    put([np.array([c+n*y-d*(150-.4*abs(y)),c+n*y+d*(190-.2*y)]) for y in np.arange(-120,121,3.1)],"ruled, two folds open"); P.turn(); b=P.L_bounds(); c=np.array([(b[0]+b[2])/2,(b[1]+b[3])/2])
    put([np.array([c+[x,-90-.3*x],c+[x*1.1,130]]) for x in np.arange(-150,150,7.3)],"ruled on the other side")
    print(log); save("q03-folded-to-fit",o,(W,H),params=dict(log=log))
