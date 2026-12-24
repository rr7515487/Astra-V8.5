"""Offline scoring. Existing runtime still validates every cast."""
from functools import lru_cache
import math,sqlite3
from contextlib import closing

@lru_cache(maxsize=512)
def capacity(sid,level):
    if sid and level:
        from 数据与分析.国服数据 import connect
        try:
            with closing(connect()) as db:
                row=db.execute("SELECT mobs FROM levels WHERE id=? AND lv=?",(sid,level)).fetchone()
            if row and row[0] and row[0]>0:
                return row[0]
        except sqlite3.Error:
            pass
    return 15

def order(skills,mobs,box,vertical,held,avoid):
    def score(pair):
        i,s=pair
        if not s.get('key') or s.get('type') not in ('single','aoe'):
            return -1
        rx,back,up,down,face=box(s)
        xs=[m[0] for m in mobs if vertical(m[1],up,down)]
        counts=[sum(-back<=sign*x<=rx for x in xs) for sign in (-1,1)] if face else [sum(abs(x)<=rx for x in xs)]
        hits=max(counts)
        if hits<int(s.get('min') or 1):return -1
        limit=1 if s.get('type')=='single' else capacity(s.get('cn_id'),s.get('cn_lv'))
        value=min(limit,hits)/max(.45,float(s.get('wait') or .7))
        if held and held[0]==s['key']:value*=1.12
        if s['key']==avoid:value*=.4
        return value
    return sorted(enumerate(skills),key=score,reverse=True)

def lead(tracks):
    return {t.tid:max(-20,min(20,t.vx*.09)) for t in tracks
            if not t.misses and math.isfinite(t.vx) and t.fresh()}

def route_bias(learner,edge):
    if not learner or learner.mode!='自动学习' or not learner.enabled('路线失败'):
        return 0.
    samples=learner.rows.get('路线失败/'+str(edge),{}).get('x',[])
    if len(samples)<4:return 0.
    recent=samples[-12:]
    risk=sum(recent)/len(recent)
    # Bounded penalty for a new failure streak. Remove it as soon as the route succeeds.
    streak=.8 if len(recent)>=6 and all(recent[-3:]) else 0.
    return min(4.,max(0.,risk*5+streak))
