"""q06: mowing. Not cloth. Four mowers in a meadow; a stroke leaves a line only where it cut standing grass. 1 m = 22 mm.
The advance per stroke shrinks as the blade dulls and springs back when it is whetted. Stones are gone round. They are called off before the end."""
from r4_kimono_lib import *
from scipy.ndimage import gaussian_filter
import matplotlib.path as mp
def meadow(r,W,H,stones):
    g=blob(r,(W/2,H/2),H*.46,6,.2,sq=1.); g=af.scale(g,1.42,1.0,origin=(W/2,H/2)).intersection(box(25,25,W-25,H-25)); 
    for x,y,R in stones: g=g.difference(blob(r,(x,y),R,3,.25))
    yy,xx=np.mgrid[0:H,0:W]; M=np.zeros((H,W),bool)
    for q in (list(g.geoms) if g.geom_type!="Polygon" else [g]):
        m=mp.Path(np.array(q.exterior.coords)).contains_points(np.c_[xx.ravel(),yy.ravel()]).reshape(H,W)
        for i in q.interiors: m&=~mp.Path(np.array(i.coords)).contains_points(np.c_[xx.ravel(),yy.ravel()]).reshape(H,W)
        M|=m
    return g,M
def mow(r,W,H,stones,crew,strokes,thick=None):
    g,G=meadow(r,W,H,stones); S=[]; st=lambda P:G[np.clip(P[...,1].astype(int),0,H-1),np.clip(P[...,0].astype(int),0,W-1)]
    ed=g.exterior if g.geom_type=="Polygon" else max(g.geoms,key=lambda q:q.area).exterior
    if ed.is_ccw: ed=LineString(list(ed.coords)[::-1])          # y down: walk so that the meadow is on the right hand
    probe=np.array(ed.interpolate(5).coords[0])-np.array(ed.interpolate(0).coords[0]); right=np.array([-probe[1],probe[0]]); p0=np.array(ed.interpolate(0).coords[0])
    if not g.contains(Point(p0+right/np.hypot(*right)*12)): ed=LineString(list(ed.coords)[::-1])
    for i,m in enumerate(crew):
        s=m["start"]*ed.length; a,b=np.array(ed.interpolate(s).coords[0]),np.array(ed.interpolate((s+6)%ed.length).coords[0]); d=(b-a)/np.hypot(*(b-a)); m.update(p=a+np.array([-d[1],d[0]])*m["w"]*.5,th=np.arctan2(d[1],d[0]),sharp=1.,lost=0,n=0)
    for k in range(strokes):
        for m in crew:
            if not m["from"]<=k<m["to"]: continue
            if m["lost"]>14:                                    # nothing left here: walk to the nearest standing grass
                y,x=np.nonzero(G)
                if len(x)<60: continue
                j=np.argmin(np.hypot(x-m["p"][0],y-m["p"][1])+r.uniform(0,12,len(x))); q=np.array([x[j],y[j]],float); v=q-m["p"]; m["p"]=q-v/np.hypot(*v)*m["w"]*.2; m["th"]=np.arctan2(v[1],v[0])-np.pi/2+r.normal()*.2; m["lost"]=0; m["n"]=0
            d=np.array([np.cos(m["th"]),np.sin(m["th"])]); n=np.array([-d[1],d[0]]); w=m["w"]*(.82+.18*m["sharp"])
            a=np.linspace(1.25,-1.35,64)                        # right hand to left hand
            R=w*.5/np.sin(1.3); A=m["p"]+R*np.cos(a)[:,None]*d+w*.5/np.sin(1.3)*np.sin(a)[:,None]*n-R*.6*d
            A+=d*(r.normal()*.12+np.sin(a*2+m["n"])*.05)[:,None]*(1.6-m["sharp"]) if False else 0
            c=st(A); cut=c.sum()/64
            e=np.flatnonzero(np.diff(np.r_[0,c.astype(int),0]))
            for u,v in zip(e[::2],e[1::2]):
                if v-u>4: S.append((A[u:v],i,k))
            # everything between this arc and the last is down
            bite=m["bite"]*(.34+.66*m["sharp"]); L=np.linspace(-bite*1.1-1,.3,int(bite*1.5)+4)
            P=(A[None]+d[None,None]*L[:,None,None]).reshape(-1,2); ix=np.clip(P[:,0].astype(int),0,W-1);iy=np.clip(P[:,1].astype(int),0,H-1); G[iy,ix]=False
            m["sharp"]*=1-m["dull"]*cut; m["n"]+=1; m["lost"]=m["lost"]+1 if cut<.12 else 0
            if m["sharp"]<m["whet"]: m["sharp"]=1.
            left=m["p"]-n*w*.52+d*4; far=m["p"]-n*w*.72+d*4; ahead=m["p"]+n*w*.35+d*7
            turn=(-.05 if st(far) else 0)+(-.045 if st(left) else .035)+(.0 if st(ahead) else .05)
            if cut>.0: m["th"]+=turn
            m["p"]=m["p"]+d*bite
    return S,G
if __name__=="__main__":
    r=np.random.default_rng(9); W,H=900,640; stones=[(330,250,20),(610,410,34),(560,190,9),(250,440,12)]
    crew=[dict(start=.02,w=42,bite=3.6,dull=.012,whet=.35,**{"from":0,"to":1500}),dict(start=.0,w=36,bite=3.0,dull=.022,whet=.25,**{"from":14,"to":900}),dict(start=.5,w=46,bite=4.2,dull=.008,whet=.5,**{"from":40,"to":1150}),dict(start=.48,w=30,bite=2.4,dull=.03,whet=.12,**{"from":70,"to":1500})]
    S,G=mow(r,W,H,stones,crew,1500); print("standing",G.sum()/1e3)
    save("q06-meadow-called-off",[s for s,_,_ in S],(W,H),seed=9,px=3200,params=dict(crew=4,scale="1m=22mm"))
