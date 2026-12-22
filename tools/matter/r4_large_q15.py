"""q15: four offcuts of earlier sheets; along facing cut edges the first end is joined to the first, the second to the second, until one side runs out."""
import json
from r4_large_q11 import *
def offcut(name,poly,edge,to,ang):
    """poly: corners in the old sheet; edge i runs from corner i to i+1. Returns strokes and the cut ends of each named edge, in the new sheet"""
    S=json.load(open(CORP.parents[1]/f"matter/out/r4-large/all/{name}.json"))["strokes"]; poly=np.array(poly,float); c=poly.mean(0); R=rot(ang).T; f=lambda p:(np.asarray(p)-c)@R+np.array(to)
    o=clip([{"p":np.array(s["p"]),"w":s["w"]} for s in S],Polygon(poly)); E={}
    for i in edge:
        a,b=poly[i],poly[(i+1)%len(poly)]; d=(b-a)/np.linalg.norm(b-a); n=np.array([-d[1],d[0]]); L=[]
        for s in o:
            p=s["p"]
            for x,y in((p[0],p[min(3,len(p)-1)]),(p[-1],p[-min(4,len(p))])):
                if abs((x-a)@n)<.05 and -1<(x-a)@d<np.linalg.norm(b-a)+1: t=x-y; t/=np.linalg.norm(t)+1e-9; L.append(((x-a)@d,f(x),t@R))
        E[i]=[(x,t) for _,x,t in sorted(L,key=lambda q:q[0])]
    return [{**s,"p":f(s["p"])} for s in o],E
def sew(E1,E2,k,flip):
    E2=E2[::-1] if flip else E2; n=min(len(E1),len(E2)); print("ends",len(E1),len(E2)); return [{"p":hermite(a,t,b,-u,k),"w":.42} for (a,t),(b,u) in zip(E1[:n],E2[:n])]
if __name__=="__main__":
    W,H=1700,1150
    A,Ea=offcut("q08-equal-thread",[(90,20),(462,20),(440,345),(90,330)],[1,2],(310,215),-.05)
    B,Eb=offcut("q12-thread-by-thread",[(60,420),(720,372),(705,700),(60,745)],[0,2],(1130,470),.12)
    C,Ec=offcut("q14-walked-while-folded",[(900,500),(1180,500),(1180,960),(900,960)],[0,3],(1490,925),0.)
    D,Ed=offcut("q09-bottle",[(520,190),(860,170),(850,470),(500,470)],[0,1],(270,960),-.10)
    J=sew(Ea[1],Eb[0],.75,False)+sew(Eb[2],Ec[0],.7,True)+sew(Ea[2],Ed[0],.6,True)
    save(sys.argv[1],clip(A+B+C+D+J,box(0,0,W,H)),(W,H),params=dict(sources=["q08","q12","q14","q09"]))
