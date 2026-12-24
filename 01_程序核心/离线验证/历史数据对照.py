"""Read-only source data. Times relative to the historical 01:27:52.4 clip."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import csv,collections,json,statistics
from pathlib import Path

def rate(seconds,start,end):
    if seconds<=0 or end<start:raise ValueError("不可比较的时间或经验区间")
    return round((end-start)*.36/seconds,2)

def report():
    import 离线验证.模拟验证 as verify85
    folder=_layout.locate(Path("audit85"))
    matched=verify85.check(True)
    assert matched==json.loads((folder/"matched.json").read_text("utf8"))
    # Read original keyboard timestamps only. No live connection or input.
    import re
    log=Path.home()/"Desktop/视觉系/Astra_V6.5/日志/按键明细_20261218_012725.txt"
    attacks=[]
    for line in log.read_text("utf-8-sig").splitlines():
        if "· 发送" not in line or "按下 x " not in line:continue
        stamp=re.search(r"\d\d:\d\d:\d\d[.]\d+",line)
        if not stamp:continue
        h,m,s=map(float,stamp[0].split(":"))
        t=h*3600+m*60+s-5272.4
        if 0<=t<391.8:attacks.append(t)
    assert len(attacks)==126
    with (folder/"identity.csv").open(encoding="utf-8-sig") as f:
        rows=list(csv.DictReader(f))
    gaps=[]
    for a,b in zip(attacks,attacks[1:]):
        if b-a<3:continue
        labels=collections.Counter(r["status"] for r in rows if a<=int(r["frame"])/10<b)
        gaps.append((round(a,2),round(b,2),round(b-a,2),labels["confirmed"],labels["held"],labels["lost"]))
    with (folder/"长间隔对照.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["起秒","止秒","无新增X按下秒数","确认帧","保持帧","丢失帧"])
        w.writerows(sorted(gaps,key=lambda r:-r[2]))
    print(len(gaps),rate(223,19326681,19368385),rate(391.8,19383409,19413337))
if __name__=="__main__":report()
