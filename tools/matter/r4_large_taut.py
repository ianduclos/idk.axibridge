"""lines pulled tight round things that are already there. Each lies beside the one before it, so narrow ways fill up to black."""
from r4_large_lib import *
class Board:
    def __init__(s,obs,pitch=.42): s.o=[o.convex_hull for o in obs]; s.n={}; s.pitch=pitch
    def side(s,g,a,b,sg,off):
        q=np.array(g.buffer(off,quad_segs=24).exterior.segmentize(2.5).coords)[:-1]; d=(b-a)/np.linalg.norm(b-a); u=q@d; i,j=u.argmin(),u.argmax()
        A=np.roll(q,-i,axis=0)[:(j-i)%len(q)+1]; B=np.roll(q[::-1],-(len(q)-1-i),axis=0)[:(i-j)%len(q)+1]; nrm=np.array([-d[1],d[0]]); return A if (A@nrm).mean()*sg>(B@nrm).mean()*sg else B
    def lay(s,a,b,force=None,commit=True):
        """force: {obstacle: +1/-1} which way round; otherwise the shorter way"""
        a,b=np.asarray(a,float),np.asarray(b,float); inc={}; force=force or {}
        for go in range(14):
            pts=[a]; tag=[(None,0)]; d=(b-a)/np.linalg.norm(b-a); nr=np.array([-d[1],d[0]])
            for k in sorted(inc,key=lambda k:(np.array(s.o[k].centroid.coords[0])-a)@d):
                c=s.side(s.o[k],a,b,inc[k],1+s.pitch*s.n.get((k,inc[k]),0)); pts+=list(c); tag+=[(k,inc[k])]*len(c)
            pts.append(b); tag.append((None,0)); st=[]; 
            for p,t in zip(pts,tag):
                while len(st)>=2:
                    x=st[-1][0]-st[-2][0]; y=p-st[-1][0]; cr=x[0]*y[1]-x[1]*y[0]
                    if st[-1][1][1]*cr>=0: st.pop()             # the string lifts off here
                    else: break
                st.append((p,t))
            P=np.array([q for q,_ in st]); hit={t[0] for _,t in st if t[0] is not None}; L=LineString(P); new=None
            for k,g in enumerate(s.o):
                if k in inc and k in hit: continue
                x=L.intersection(g)
                if x.length>.5 and k not in inc:
                    m=np.array(g.centroid.coords[0]); near=np.array(L.interpolate(L.project(Point(m))).coords[0]); new=(k,force.get(k,1 if (near-m)@nr>=0 else -1)); break
            if new is None: break
            inc[new[0]]=new[1]
        if commit:
            for k in hit: s.n[(k,inc[k])]=s.n.get((k,inc[k]),0)+1
        return P
