"""Verify that simulated damage is contingent on accepted production input."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from types import SimpleNamespace as NS
import threading,json
from pathlib import Path
from 连接与构建.远程连接 import RemoteKeyboard
import 战斗与巡逻.控制入口 as control85,离线验证.模拟验证 as verify85

def run():
    expected=json.loads(_layout.locate(Path("audit85/matched.json")).read_text("utf8"))
    metrics={}
    for policy in ("normal","stop","stale"):
        count=[0,0]
        stop=threading.Event()
        if policy=="stop":stop.set()
        kb=RemoteKeyboard(NS(),dry_run=True,stop_event=stop)
        owner=NS(kb=kb)
        def accept(world,t):
            count[0]+=1
            observation=control85.observe(NS(mob_result_captured_at=t-(.5 if policy=="stale" else 0)),NS(pid=world.p),True,(),t)
            accepted=observation.status[-1] and control85.execute(owner,"x",stop,hold=True)
            if accepted:
                count[1]+=1
                control85.end_hold(kb,"x",stop,RuntimeError)
            assert not kb.down
            return accepted
        data=verify85.check(True,accept)
        kills=sum(row[0] for name,rows in data.items() if name.startswith(("True","False")) for row in rows)
        if policy=="normal":assert data==expected and count[0]==count[1]>0
        else:assert count[0]>0 and count[1]==kills==0
        metrics[policy]=[count,kills]
        print(policy,count,kills,flush=True)
    _layout.locate(Path("audit85/bench/loop.json")).write_text(json.dumps(metrics))
if __name__=="__main__":run()
