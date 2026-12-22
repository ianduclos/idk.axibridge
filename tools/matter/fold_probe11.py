import sys
from fold_probe9 import *
def p54(k):
    rng=np.random.default_rng(54); W,H=218,300
    L=[dict(p=start(rng,W,H,'sweep'),off=1.5,ws=(.4,)*4+(1.8,),w=.4,c=BL,gens=14),
       dict(p=start(rng,W,H,'frame'),off=-1.6,ws=(.4,),w=.4,c=IK,gens=12),
       dict(p=start(rng,W,H,'rule'),off=2.2,ws=(.4,.4,1.2),w=.4,c=RD,gens=9)]
    S,sw=remember(rng,W,H,L,14,nf=(1,3),maxsw=2,turn=-.1,grow=1.3,dlo=5,dhi=28,R=70,loyal=0); print(sw); go(k,S,(W,H),seed=54)
def p55(k):
    rng=np.random.default_rng(55); W,H=218,300
    L=[dict(p=np.array([[22,22],[196,22]],float),shift=(0,8.),smooth=0,ws=(.4,),w=.4,gens=30),
       dict(p=np.array([[58,16],[58,284]],float),shift=(2.2,0),smooth=0,ws=(.4,.4,.4,2.4),w=.4,gens=12)]
    S,sw=remember(rng,W,H,L,30,nf=(1,2),anchor=(30,20),mistakes=False,grow=1.3,dlo=3,dhi=12); go(k,S,(W,H),seed=55)
def p56(k):
    rng=np.random.default_rng(56); W,H=300,300
    L=[dict(p=spline([[20,270],[60,40],[170,110],[280,30]],900),off=2.4,ws=(.35,),w=5.,gens=9),
       dict(p=np.array([[205,196],[232,196],[232,214],[205,214],[205,197]],float),off=-1.,ws=(.3,),w=.3,gens=16),
       dict(p=np.array([[10,240],[290,232]],float),off=-1.4,ws=(.3,),w=.3,gens=12)]
    S,sw=remember(rng,W,H,L,16,nf=(1,3),maxsw=2,turn=-.1,grow=1.8,dlo=6,dhi=34,R=90,loyal=-4); print(sw); go(k,S,(W,H),seed=56)
def p57(k):
    rng=np.random.default_rng(57); W,H=420,170; L=[]
    for q,c,g,o in (('rule',IK,16,1.3),('sweep',RD,9,2.),('blob',IK,7,-2.),('zig',BL,12,1.2),('post',IK,6,3.)):
        L.append(dict(p=start(rng,W,H,q),off=o,ws=(.35,)*4+(1.6,) if c==IK else (.45,),w=.4,c=c,gens=g))
    S,sw=remember(rng,W,H,L,16,nf=(1,4),maxsw=2,turn=-.1,grow=1.2,dlo=5,dhi=28,R=60,loyal=2); print(sw); go(k,S,(W,H),seed=57)
F={"54-three-inks":p54,"55-rows-from-memory-2":p55,"56-scale":p56,"57-panorama":p57}
if __name__=="__main__":
    for k in sys.argv[1:]: F[k](k)
