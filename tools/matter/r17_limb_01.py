from r17_limb_lib import *
from scipy.interpolate import Akima1DInterpolator as Ak
"""One stroke, never lifted. It crosses between two contours: packed while the limb is heavy, missing its lower edge by more or less each time,
then further and further apart, bowing as it speeds up. What is left of it comes back and lies down along the black."""
w=1.5; R=np.random.default_rng(4)
C=A([(24,238,20,250),(74,150,34,300),(150,72,72,322),(222,36,140,318),(256,84,196,322),(270,172,244,322),(300,263,290,309),(338,272,342,316),(382,214,366,334),(424,118,402,350),(468,46,450,364),(520,26,500,352),(552,60,540,300)],float)
m=(C[:,:2]+C[:,2:])/2; t=np.r_[0,np.cumsum(np.hypot(*np.diff(m,axis=0).T))]; f=Ak(t,C); tt=np.linspace(0,t[-1],8000); F=f(tt)
step=np.maximum(np.hypot(*np.diff(F[:,:2],axis=0).T),np.hypot(*np.diff(F[:,2:],axis=0).T)); i6=t[6]
adv=np.interp(tt[1:],[0,i6-26,i6,t[7],t[8],t[9],t[10],t[12]],[1.42,1.42,1.8,3.2,6.5,13,24,40])
ph=np.r_[0,np.cumsum(step/adv)]; N=int(ph[-1]); N-= (N%2==1); G=A([np.interp(np.arange(N+1),ph,F[:,k]) for k in range(4)]).T; tk=np.interp(np.arange(N+1),ph,tt)
# how far past (or short of) the lower edge: tufts and single hairs, longest under the shoulder
D=np.interp(tk,[0,t[1],t[2],t[3],t[4],t[5],i6-10],[4,30,95,120,84,30,0])
tuft=gaussian_filter1d(R.normal(size=N+1),5); tuft=(tuft-tuft.min())/np.ptp(tuft); miss=D*(.55*R.random(N+1)**2.2+.45*tuft**1.6-.30)
q=[]
for i in range(N+1):
    a,b=G[i,:2],G[i,2:]
    j=i if i%2 else max(i-1,0)
    v=b-a; b=b+v/np.hypot(*v)*miss[j]; v=b-a
    b_=.16*np.clip((tk[i]-i6)/(t[-1]-i6),0,1)**1.3+.05*np.interp(tk[i],[0,t[2],i6],[0,1,0]); e=np.linspace(0,1,60)
    s=a+v*e[:,None]+A([v[1],-v[0]])*(b_*4*e*(1-e))[:,None]; q.append(s if i%2==0 else s[::-1])
z=silk(np.vstack(q),.6,.2); e=z[-1]; print("rows",N,"end",e)
TAIL=[(497,371),(474,391),(449,362),(436,300),(424,222),(384,170),(340,214),(312,250),(290,221),(276.5,165),(264.5,90),(251,48),(226,30.5),(200,38),(150,67.5),(110,103),(70,148),(40,190),(20,196),(14,180),(20,60)]
tail=curve([e]+TAIL)[0]
S=[line(np.vstack([z,tail[1:]]),w,K,.02)]; a=S[0]["p"]; print(a.min(0),a.max(0))
if __name__=="__main__": S=L.crop(S,(9,9,576,402)); print(len(S)); print(show("01g",S,T,boxes=[(250,230,120,90),(80,300,120,90)]))
import sys as _s
if "save" in _s.argv: L.save("a01-one-stroke-runs-out-of-weight",S,"One pen stroke, never lifted: packed into a black limb that is cut hard above and frays below, then faster and wider until it is a single line, which comes back to lie along the black.",T)
