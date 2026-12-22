from r13_stats_lib import *
W,H=600,400
def quad(name, ls, box=(280,180)):
    S=[]
    for i,q in enumerate(ls):
        S+= pen(fit([q],(10+(i%2)*300,10+(i//2)*200,*box)),INK,.4)
    look(name,S,(W,H),1800)
for h in ("ingres","matisse","fly_open","dance_thrusting"):
    p=hand(h,3,6.,(0,0,900,600)); p=max(p,key=len); at,hd,t=turns(p,1.); print(h,len(t),np.abs(t).mean(),t.std())
    s=letters(t,8)
    quad("w-shuf-"+h,[p,walk(t[euler_shuffle(s,2,1)]),walk(t[euler_shuffle(s,4,1)]),walk(t[euler_shuffle(s,6,1)])])
    quad("w-sort-"+h,[walk(untidy_sort(t,40)),walk(untidy_sort(t,160)),walk(untidy_sort(t,600)),walk(np.sort(t))])
