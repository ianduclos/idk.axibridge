"""q08 again, long: now and then somebody brings new yarn. Same rules, a taller loom, many more sittings."""
import re; from r4_kimono_lib import *
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"r4_kimono_q08.py")).read().split("if __name__")[0]
src=src.replace("if not unpick(c): break","""if r.random()<SUPPLY: c["yarn"]=dict(left=ball*r.uniform(.5,1.4),kinks=[],white=c["white"],t=c["t"],s=0.); stat["new balls"]=stat.get("new balls",0)+1
                elif not unpick(c): break""")
SUPPLY=.30; exec(src)
if __name__=="__main__":
    crew=[dict(at=.12,reach=230,t=2.3,white=0),dict(at=.4,reach=330,t=3.6,white=0),dict(at=.66,reach=300,t=3.,white=1),dict(at=.9,reach=170,t=2.,white=0)]
    S,stat,hp=loom(31,W=1080,H=1000,sittings=150,crew=crew,ball=26000)
    save("q08-new-yarn-now-and-then",[s+[60,60] for s in S],(1200,1120),seed=31,px=3200,params=stat)
