"""q14: the pen walks to the pot on the pleated packet; then the sheet is opened and left."""
from r4_large_q13 import *
if __name__=="__main__":
    W,H=1500,960; import r4_large_q03b as Q; Q.W,Q.H=W,H
    PLE=[((1390,0),np.pi/2-.10,230,.06),((0,150),-.08,200,.06),((1230,0),np.pi/2+.13,250,-.07),((0,290),.11,240,-.06),((1100,0),np.pi/2-.03,200,.08),((0,60),.03,90,.03),((960,0),np.pi/2+.07,170,-.04)]
    P=Pleated(); P.L=[(box(0,0,W,H),np.eye(3))]; [P.pleat(*a) for a in PLE]; b=np.array(P.bounds()); print("packet",b.round(),len(P.L)); o0=b[:2]; w,h=b[2:]-b[:2]
    D=[{**s,"p":s["p"]-o0} for s in solid(int(sys.argv[1]),"thicket",o0+np.array([w*.44,h*.46]),1.2,1.7)]; D=clip(D,box(2,2,w-2,h-2))
    T,n=walks(D,np.array([w*.90,h*.80]),w,h,DIP=float(sys.argv[3])); print("dips",n,"work",round(ln(D)/1000,1),"walk",round(ln(T)/1000))
    o=P.draw([{**s,"p":s["p"]+o0} for s in D+T]); save(sys.argv[2],clip(o,box(0,0,W,H)),(W,H),params=dict(pleats=str(PLE),dips=n))
    from ink import draw as dr; dr(D+T,(w,h),1200).save(f".local/matter/out/r4-large/work/{sys.argv[2]}-packet.jpg")
