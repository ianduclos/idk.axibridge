"""q12: a mended sheet is cut across four times, the pieces slip, and every line is joined to its own other half, thread by thread."""
from r4_large_q09 import *
if __name__=="__main__":
    w,h=700,900; import r4_large_q03b as Q; Q.W,Q.H=w,h; import r4_large_q06 as Q6; Q6.W,Q6.H=w,h
    PLD=[((640,0),np.pi/2-.14,110,.06),((0,120),.09,150,-.05),((560,0),np.pi/2+.10,120,.04),((0,230),-.12,170,.07),((470,0),np.pi/2-.05,60,-.05),((0,330),.06,140,-.04)]
    P=Pleated(); P.L=[(box(0,0,w,h),np.eye(3))]; [P.pleat(*a) for a in PLD]; b=P.bounds(); print("packet",[round(x) for x in b])
    A=P.draw(solid(int(sys.argv[1]),"thicket",np.array([(b[0]+b[2])/2,(b[1]+b[3])/2]),1.2,1.5)); M,pol=mended(A,P,6500,420); o=clip(A,pol.buffer(.6),out=True)+M
    W,H=960,1360; cuts=[(210,.16),(395,-.22),(560,.10),(740,-.06)]                          # height at x=0, slope
    mv=[(70,40,0),(175,95,.04),(60,215,-.07),(235,330,.05),(150,420,-.10)]                 # where each strip went: right, down, turned
    side=lambda p:sum((p[:,1]>c+s*p[:,0]).astype(int) for c,s in cuts)
    cen=[np.array([w/2,y]) for y in(100,300,480,650,820)]; f=lambda p,k:(p-cen[k])@rot(mv[k][2]).T+cen[k]+np.array(mv[k][:2]); out=[]; J=0; Lj=0
    for s in o:
        p=rs(s["p"],1.); k=side(p); c=np.flatnonzero(np.diff(k)); q=[]
        for a,e in zip(np.r_[0,c+1],np.r_[c+1,len(p)]): q.append(f(p[a:e],k[a]))
        J+=len(c); Lj+=sum(np.linalg.norm(q[i+1][0]-q[i][-1]) for i in range(len(q)-1)); out.append({**s,"p":np.vstack(q)})      # one unbroken pen line through the break
    print("joins",J,"m",round(Lj/1000)); save(sys.argv[2],clip(out,box(0,0,W,H)),(W,H),params=dict(cuts=cuts,moves=mv,joins=J))
