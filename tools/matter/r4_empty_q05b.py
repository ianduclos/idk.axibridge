"""q05b: what is the cheapest unseen thing that holds a blank open? supports under the paper: a loose ring of 9 dots, a cluster of 9 dots, one line, two lone dots, an angle"""
from r4_empty_q05 import *
size=(700,480); g=1.; rng=np.random.default_rng(7); m=np.zeros((480,700),bool)
def dot(x,y): m[int(y)-1:int(y)+2,int(x)-1:int(x)+2]=True
a=np.sort(rng.random(9))*.35+np.arange(9)*2*np.pi/9
for t in a: dot(470+rng.uniform(95,130)*np.cos(t),200+rng.uniform(80,115)*np.sin(t))
for _ in range(9): dot(*(np.array([120,110])+rng.normal(size=2)*11))
im=Image.fromarray(m); d=ImageDraw.Draw(im); d.line([(60,300),(215,395)],fill=1,width=1); d.line([(330,460),(352,395),(300,372)],fill=1,width=1); m=np.asarray(im).copy()
dot(640,420); dot(270,60)
u=sag(m); q=np.percentile(u,[10,30,50,70,90]); print(q.round()); np.save(W/"q05b-u.npy",u)
print("sag inside ring",u[200,470].round(),"near cluster 40mm off",u[110,170].round(),"off line 40mm",u[310,165].round(),"off lone dot 25",u[420,615].round())
S=prints(u,g,scoops(size,rng,w=2.6,lo=50,hi=330,grain=.02),q[1]*.95,q[2]*.5); print(len(S))
save("r4-empty","q05-unseen-props",S,size=size,seed=7,px=3200,params=dict(props="ring of 9 dots, cluster of 9, line, angle, 2 lone dots; none drawn"))
