from r4_empty_q01d import *; from collections import Counter
def cap(m):
    ro=[q for q in rooms(dist(m),minr=9)]; c=Counter(q["to"] for q in ro if q["to"]); n=len(ro)-1
    return (max(c.values())/n,sum(1 for v in c.values() if v>=4),n,sum(1 for q in ro if q["m"]==0)/len(ro)) if n>5 and c else None
J=[(g,k) for g,k,_ in json.load(open(W/"q01b.json"))]; J=[j for j in J if j[0]!="ours"]+[j for j in J if j[0]=="ours"][::4]
R_={}
for g,k in J:
    v=cap(scan(k) if g!="ours" else ours(k)); 
    if v: R_.setdefault(g,[]).append(v+(k,))
for g,v in R_.items(): print(g,len(v),"share owned by capital, n capitals(4+), rooms, sealed (medians)",np.round(np.median([a[:4] for a in v],0),2))
f=str(R/".local/matter/out/solids2/all/f-b03-1.json"); m=ours(f); print(cap(m)); k=.36
save("r4-empty","q01-doors-of-our-own",plan(m,30,30,k),size=(m.shape[1]*k+60,m.shape[0]*k+60),params=dict(source="solids2/f-b03-1"))
