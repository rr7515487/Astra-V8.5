"""Separate direct detector evidence from inferred causes and human labels."""
import csv,json
from itertools import groupby
from collections import Counter

class Review:
    def __init__(self):
        self.rows=[]
    def observe(self,index,status,st,result,worker,base=None,boxes=()):
        from 视觉识别.小地图识别 import RecoveredDot
        reason=result.get("reason")
        if not st.ok:reason="黄点缺失"
        elif status=="lost" and not reason:
            reason="平台未定" if st.pid is None else "未确认候选"
        self.rows.append((index,status,st.pid,reason or "",result.get("source",""),bool(result.get("found")),bool(st.ok),result.get("reason") or "",
            (base or {}).get("source",""),(base or {}).get("reason") or "",
            isinstance(getattr(st,"dot",None),RecoveredDot),sum(b[-1] in (30,31) for b in boxes),sum(b[-1]==32 for b in boxes)))
    def save(self,folder):
        with (folder/"identity.csv").open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f)
            w.writerow(["frame","status","platform","reason","source","found","dot_ok","raw_reason","base_source","base_reason","weak_dot","standing","ladder"])
            w.writerows(self.rows)
        segments=[]
        for lost,group in groupby(self.rows,lambda row:row[1]=="lost"):
            if not lost:continue
            rows=list(group)
            counts=Counter(row[3] for row in rows)
            segments.append([rows[0][0],rows[-1][0],len(rows)/10,json.dumps(counts,ensure_ascii=False)])
        with (folder/"review_queue.csv").open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f)
            w.writerow(["首帧","末帧","秒","拒绝依据"])
            w.writerows(sorted(segments,key=lambda r:-r[2]))
        print("lost",Counter(r[3] for r in self.rows if r[1]=="lost"),"segments",len(segments))
Review.observe.with_boxes=True
