"""Offline verification, decodes original video against cached detections."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import io,json,sys
from pathlib import Path
from unittest.mock import patch
import 离线验证.回放验证80 as replay80
def compare(path):
    from 配置与维护.诊断分析 import Review
    review=Review()
    output=io.StringIO()
    class Sink:
        def __enter__(self):return output
        def __exit__(self,*args):pass
    def local(name,*args,**kwargs):
        if 'w' in args:return Sink()
        return open(_layout.locate(name),*args,**kwargs)
    with patch.object(replay80,'open',local,create=True):
        replay80.compare(path,0,3918,observer=review.observe)
    def rows(s):return [line.rsplit(',',1)[0] for line in s.splitlines()[1:]]
    old=rows(_layout.locate(Path('audit80/compare0v80.csv')).read_text('utf8'))
    new=rows(output.getvalue())
    assert len(old)==len(new)==3918
    diffs=[i for i,(a,b) in enumerate(zip(old,new)) if a!=b]

    print('frames',len(new),'differences',len(diffs))
    import csv
    a=list(csv.DictReader(_layout.locate(Path('audit80/compare0v80.csv')).read_text('utf8').splitlines()))
    b=list(csv.DictReader(output.getvalue().splitlines()))
    # Only reviewed changes on the pinned clip can introduce a platform or identity.
    validate_review(b)
    for i in diffs:
        # old/oldX/oldY describe the auxiliary detector, not the delivered identity.
        if all(a[i][k]==b[i][k] for k in ('i','x','y','pid','new','newX','newY','reason','hint')):
            continue
        if a[i]['x']=='None' and b[i]['x']!='None' and a[i]['new']=='lost':
            continue
        if a[i]['new']=='confirmed' or b[i]['new']=='lost' or a[i]['pid']!=b[i]['pid']:
            raise ValueError(('regression',i))
    from collections import Counter
    changes=Counter((x["new"],y["new"]) for x,y in zip(a,b))
    print(changes)
    # This test clip is pinned. Any future regression in either measure must be reviewed.
    if sum(x["new"]=="lost" for x in b)>98 or sum(x["new"]=="confirmed" for x in b)<3694:
        raise ValueError("identity regression on 3918-frame recording")
    validate85(b)
    _layout.locate(Path('audit85/positions.csv')).write_text(output.getvalue(),'utf8')
    review.save(_layout.locate(Path('audit85')))

def validate_review(rows):
    import csv
    folder=_layout.locate(Path("audit85/review165"))
    with (folder/"positions.csv").open(encoding="utf8") as f:
        prior=list(csv.DictReader(f))
    with (folder/"accepted.csv").open(encoding="utf8") as f:
        accepted={int(r["i"]):r for r in csv.DictReader(f)}
    if len(rows)!=len(prior) or len(rows)!=3918:
        raise ValueError("unexpected replay length")
    for i,(old,current) in enumerate(zip(prior,rows)):
        expected=accepted.get(i,old)
        keys=("i","pid","new","newX","newY")
        if any(expected[k]!=current[k] for k in keys):
            raise ValueError(("unreviewed identity change",i))
        if i in accepted and current["new"]=="confirmed" and current["reason"]!=expected["reason"]:
            raise ValueError(("identity source changed",i))


def validate85(rows):
    import csv,json
    root=_layout.locate(Path("audit85/bench"))
    base=list(csv.DictReader((root/"base.csv").read_text("utf8").splitlines()))
    if len(rows)!=3918 or len(base)!=len(rows):raise ValueError("录像长度不符")
    check=[]
    with open(_layout.locate("frames71.jsonl")) as f:
        for i,(x,y) in enumerate(zip(base,rows)):
            j,boxes=json.loads(next(f))
            if j!=i or int(y["i"])!=i:raise ValueError("帧序号不一致")
            if x["new"]=="confirmed":
                if any(x[k]!=y[k] for k in ("new","newX","newY","pid")):raise ValueError(("原坐标退化",i))
            elif y["new"]=="confirmed":
                u,v=int(y["newX"]),int(y["newY"])
                near=any(abs(a+w/2-u)<25 and abs(b+h-v)<25 for a,b,w,h,_,c in boxes if c in (30,31))
                check.append([i,i/10,x["new"],u,v,near,""])
            elif x["new"]=="held" and y["new"]=="lost":raise ValueError(("保持退化",i))
    with (root/"added.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["帧","秒","先前状态","脚底X","脚底Y","附近站立框","人工身份标签留空"])
        writer.writerows(sorted(check,key=lambda q:q[5]))

if __name__=='__main__':compare(sys.argv[1])
