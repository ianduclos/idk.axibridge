from r17_limb_body import *
W,H=594,420; Y,G,Rr,D_="#DBA052","#9DAA92","#A8402F","#33304F"; cl=lambda x: np.clip(x,0,1); pg=Page(W,H)
h1=hand("dance_thrusting",13,1.6,(-60,-50,720,520))[0]; h2=curve([(-20,330),(160,300),(330,350),(620,250)])[0]
s1=Slip(silk(h1,3),85.,lambda u: 5+42*(.5+.5*np.sin(u*17+1.))**2); s2=Slip(h2,60.,lambda u: 8+50*u**2)
back=lambda q: s1.back(s2.back(q)); st=lambda q: np.maximum(s1.strain(q),.9*s2.strain(q))
a,b,c,e,mid,fine=Noise(85,21),Noise(60,22),Noise(75,23),Noise(30,24),Noise(18,25),Noise(4,26)
def way(q):
    k1,k2=s1.strain(q),s2.strain(q); f=6*(a(back(q))-.5)+2*(mid(q)-.5); z=1e-6; w0=np.maximum(z,1-k1-k2)**2; v=w0*np.exp(2j*f)+1.6*k1*np.exp(2j*s1.dir(q))+1.6*k2*np.exp(2j*s2.dir(q)); return np.angle(v)/2
green=lambda q: cl((a(back(q))-.52)*6); red=lambda q: cl((b(back(q))-.35)*2.6); dark=lambda q: cl((c(back(q))-.42)*2.7+.25*st(q))
near=lambda q: 1-st(q)
S=[]
S+=patches(pg,1.25,lambda q:(1-green(q))*(.55+.45*near(q)),way,lambda q:np.full(len(q),17.),2.,Y,1,gap=1.,turn=.2,size=16)
S+=patches(pg,1.25,lambda q:green(q)*(.55+.45*near(q)),way,lambda q:np.full(len(q),17.),2.,G,2,gap=1.,turn=.2,size=16)
tx=lambda q: .35+1.1*fine(q)*(.5+e(q))
S+=patches(pg,1.5,lambda q:cl(red(q)*tx(q))*near(q),lambda q:way(q)+.45,lambda q:6+9*e(q),.7,Rr,3,gap=1.45,size=11)
S+=patches(pg,1.9,lambda q:cl(dark(q)*tx(q))*near(q),lambda q:way(q)-.4,lambda q:5+7*(1-e(q)),.5,D_,4,gap=1.6,count=(5,11),size=9)
S+=hairs(pg,1.3,lambda q:cl(1.5*st(q)-.2)*(.25+.75*red(q)),way,lambda q:15+60*st(q),.7,Rr,5,tuft=3)
S+=hairs(pg,1.5,lambda q:cl(1.5*st(q)-.2)*(.2+.8*dark(q)),way,lambda q:15+60*st(q),.5,D_,6,tuft=4)
S=L.crop(S,(9,9,W-18,H-18)); print(len(S))
if __name__=="__main__": print(show("15",S,T,size=(W,H),boxes=[(250,150,60,45),(120,120,60,45),(400,260,60,45)]))
