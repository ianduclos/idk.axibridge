"""q05: three views of one body on one floor and one base line, with the carried measures left standing."""
from r4_large_lib import *
from skimage.measure import find_contours
from scipy.ndimage import gaussian_filter
W,H=1200,800; r=np.random.default_rng(int(sys.argv[1])); base=590.; q=4.
x=np.arange(0,1101,q); y=np.arange(-190,191,q); z=np.arange(-60,461,q); X,Y,Z=np.meshgrid(x,y,z,indexing="ij")
def smin(a,b,k): h=np.clip(.5+.5*(b-a)/k,0,1); return b*(1-h)+a*h-k*h*(1-h)
# a long body that changes its mind: keel, a shoulder, a lump on one side, a slot cut through, a flat sawn end
mid=60+90*np.sin(X/1100*np.pi)**.7; ax=lambda X:120+70*np.sin(X/330)+X*.10
F=np.sqrt(((Y-25*np.sin(X/210))/ (.75*mid+8))**2+((Z-ax(X))/(1.15*mid+10))**2)-1; F*=90
F=np.maximum(F,np.maximum(40-X,X-1010+.35*(Z-150)))
B=np.sqrt((X-735)**2+((Y+95)*1.2)**2+((Z-275)*.75)**2)-105; F=smin(F,B,50)
C=np.maximum(np.maximum(np.abs(X-330-.5*(Z-150))-42,np.abs(Z-215)-60),-Y-400); F=np.maximum(F,-C)
F=np.maximum(F,-Z); F=gaussian_filter(F,1.0)
o=[]; add=lambda c,w: o.extend({"p":p,"w":w} for p in c if len(p)>6)
def cs(A,fx): return [rs(fx(c*q),1.) for c in find_contours(np.pad(A,1,constant_values=50),0) for c in [c-1]]
buttocks=[-118,-62,0,38,96]; waters=[22,95,170,262,318]; stations=[70,215,330,480,640,735,845,960]; x0=60.
for b in buttocks: add(cs(F[:,int((b+190)/q),:],lambda c:np.c_[x0+c[:,0],base-(c[:,1]-60)]),.4)               # side view, up from the base line
for w in waters: add(cs(F[:,:,int((w+60)/q)],lambda c:np.c_[x0+c[:,0],base+(c[:,1]-190)]),.4)                 # plan, across the base line
bx=x0+480                                                                                                    # cross-sections stand on the same line, at the middle
for s in stations: add(cs(F[int(s/q)],lambda c:np.c_[bx+(c[:,0]-190),base-(c[:,1]-60)]),.4)
carry=[]                                                                                                     # a height read on the side view is carried level to its section; a breadth is carried through the 45 degree line
for s in stations:
    col=(F[int(s/q),47]<0); k=np.flatnonzero(col)
    if len(k)==0: continue
    top=z[k.max()]; row=(F[int(s/q),:,int((95+60)/q)]<0); j=np.flatnonzero(row); 
    carry.append(np.array([[x0+s,base-top],[bx,base-top]]))
    if len(j): b=y[j.max()]; carry.append(np.array([[x0+s,base-top],[x0+s,base+b]])); carry.append(np.array([[x0+s,base+b],[bx+(b if s>480 else -b)+0,base+b],[bx+(b if s>480 else -b),base-95]]))
o+=[{"p":c,"w":.25} for c in carry]; o.append({"p":np.array([[8.,base],[W-8.,base]]),"w":.4})
save(sys.argv[2],clip(o,box(0,0,W,H)),(W,H),params=dict(buttocks=buttocks,waters=waters,stations=stations))
