
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import threading,sys,time,gc,json,tracemalloc,statistics
from pathlib import Path
from types import SimpleNamespace as NS
import 战斗与巡逻.控制入口 as c
from 连接与构建.远程连接 import RemoteKeyboard
from 战斗与巡逻.无双矛 import Stats
import 战斗与巡逻.站位补扫 as station80,战斗与巡逻.战斗逻辑 as combat64
def run(seconds):
    kb=RemoteKeyboard(NS(),dry_run=True)
    trace=c.Results()
    owner=NS(_results85=trace)
    motion=NS()
    state=NS(pid=1)
    stats=Stats()
    @c.measured
    def cycle(self,i):
        motion.mob_result_captured_at=i/10
        frame=c.observe(motion,state,True,[(1,0,0)],i/10)
        assert frame.status[-1]
        stats.decide(i,i/10,210,(-458,998),270,{1},True,True,False)
        assert kb.press('left') and kb.force_up('left')
    for i in range(1000):cycle(owner,i)
    start=time.monotonic()
    tracemalloc.start()
    samples=[]
    while time.monotonic()-start<seconds:
        t=time.monotonic()
        for i in range(5000):cycle(owner,i)
        gc.collect()
        samples.append([time.monotonic()-start,tracemalloc.get_traced_memory()[0],threading.active_count(),(time.monotonic()-t)*200])
    result=dict(seconds=samples[-1][0],iterations=5000*len(samples),median_us=statistics.median(row[3] for row in samples),threads=max(row[2] for row in samples),peak_bytes=tracemalloc.get_traced_memory()[1],held=len(kb.down),history=len(trace.recent))
    print(result)
    _layout.locate(Path('audit85/stress.json')).write_text(json.dumps([result,samples]))
    assert not kb.down and len(trace.recent)==len(stats.history)==128
    assert samples[-1][2]==samples[0][2] and samples[-1][1]-samples[0][1]<1000000
if __name__=='__main__':run(int(sys.argv[1]))
