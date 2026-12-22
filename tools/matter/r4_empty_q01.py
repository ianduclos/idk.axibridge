from r4_empty_lib import *
import csv
rows=[]
for k in CROP:
    m=scan(k); Image.fromarray((~m*255).astype("uint8")).save(W/f"mask-{k.replace('/','-')}.png"); rows.append((k.split("/")[0],k,summary(m)))
rng=random.Random(4)
for t in sorted((R/".local/matter/out").iterdir()):
    if t.name=="r4-empty" or t.name.startswith("r4-"): continue
    fs=sorted(glob.glob(str(t/"all/*.json")))
    for f in rng.sample(fs,min(3,len(fs))):
        try: m=ours(f)
        except Exception as e: print(f,e); continue
        if m.any(): rows.append(("ours",t.name+"/"+Path(f).stem,summary(m)))
keys=list(rows[0][2]); 
with open(W/"q01.csv","w") as fh:
    c=csv.writer(fh); c.writerow(["g","name"]+keys); [c.writerow([g,n]+[r.get(k,"") for k in keys]) for g,n,r in rows]
print("%-9s"%"median",*["%7s"%k for k in keys])
for g in("matisse","hokusai","ingres","ours"):
    A=np.array([[r.get(k,np.nan) for k in keys] for h,n,r in rows if h==g],float)
    for nm,q in(("",50),(" q10",10),(" q90",90)): print("%-12s"%(g+nm),*["%7.2f"%v for v in np.nanpercentile(A,q,axis=0)])
