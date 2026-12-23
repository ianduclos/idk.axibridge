from r17_limb_lib import *
PENS=[3.,2.,1.5,1.,.7,.4,.2]; pitch=3.08
p,l,r=spine([(276,-30,.5),(262,40,.5),(232,104,.7),(196,160,3),(186,214,12),(214,262,25),(262,306,24),(276,356,9),(240,404,1.6),(190,452,.6),(168,510,.6),(176,620,.6)])
G=Spine(p,l,r); yy=p[:,1]
D=np.interp(yy,[0,60,130,200,250,300,350,400,460,520,600],[40,120,190,120,46,34,70,180,250,150,60])
left=G(A([[20.,300.]]))[0][0]; r_=noise((400,7),.1,2); base=noise(400,2.5,6)
cuts=A([.07,.17,.29,.43,.6,.8,1.0])
def ladder():
    out=[]
    for j,y in enumerate(np.arange(9.5+1.5,584-1.5,pitch)):
        x=np.arange(9.,411,.25); q=np.c_[x,np.full(len(x),y)]; v,e,i=G(q); t=np.where(v!=left,e/D[i],9)
        th=cuts*(.72+.56*base[j])+.05*(r_[j]-.5)*np.arange(1,8)/2; th=np.maximum.accumulate(th)
        k=np.searchsorted(th,t); k[e<0]=9
        for n,w in enumerate(PENS):
            ok=(k==n)
            # touch the lip with the round end, don't cross it
            for a,b in runs(ok&(e>w/2),2):
                x1=min(x[b-1]+(PENS[n+1]/2 if n<6 else 0),410.9-w/2)
                if x1-x[a]>.5: out.append(dict(p=A([[max(x[a],9+w/2),y],[x1,y]]),w=w,c=K))
    return out
R_=ladder()
def blk(q,j,x): v,e,i=G(q); return (v==left)&(e>.75)
S=R_+field(np.radians(74),1.46,blk,1.5,K,box=(9.8,9.8,400,574))
if __name__=="__main__": print(show("03",S,T,size=(420,594),boxes=[(180,190,120,90),(190,90,120,90)]))
