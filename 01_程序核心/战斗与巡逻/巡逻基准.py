"""纯寻路实机压测；独立于战斗循环。"""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import time,csv
from collections import Counter

class Report:
    def __init__(self,mid,folder='日志/寻路压测'):
        d=_layout.locate(Path(folder))
        d.mkdir(parents=True,exist_ok=True)
        self.path=d/f'{mid}_{time.time_ns()}.csv'
        self.rows={}
        self.save()
    def add(self,edge,ok,seconds,why):
        row=self.rows.setdefault(str(edge),[0,0,0,Counter()])
        row[0]+=1
        row[1]+=int(ok)
        row[2]+=seconds
        if not ok:row[3][why]+=1
    def save(self):
        with self.path.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            w.writerow(['路段','次数','成功','成功率','平均秒','失败原因'])
            for edge,(n,ok,t,fail) in self.rows.items():
                w.writerow([edge,n,ok,f'{ok/n:.1%}',round(t/n,3),' / '.join(f'{k}×{v}' for k,v in fail.most_common())])

def run(b,api):
    m=b.motion
    route=list(api.FULL_PATROL_ROUTES.get(str(b.md.id),[]))
    if len(set(route))<2 or not set(route)<=set(m.graph(b.md).plat):
        b.log('压测需要至少两个有效站点，请先保存全图巡逻路线')
        return
    m.bench=Report(b.md.id)
    b.log(f'纯寻路压测 · 最长15分钟，F10结束 · {m.bench.path}')
    end=time.monotonic()+900
    m.bench_end=end
    m.no_fight=True
    try:
        st=m.read()
        index=b._full_patrol_join_index(route,st)
        while time.monotonic()<end and not api.STOP_EVENT.is_set():
            pid=route[index]
            index=(index+1)%len(route)
            st=m.read()
            b.potions(st)
            if st.pid!=pid:
                m.go_to_platform(b.md,pid)
                b.kb.release_all()
            api.STOP_EVENT.wait(.12)
    finally:
        b.kb.release_all()
        m.bench.save()
        b.log(f'压测已结束 · {m.bench.path}')
