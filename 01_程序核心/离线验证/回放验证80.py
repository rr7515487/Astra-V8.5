"""两版共用相同的录像帧、CPU 推理缓存和小地图数据。"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from pathlib import Path
import cv2, json, sys, time
import numpy as np
from types import SimpleNamespace as NS

def frames(path):
    v=cv2.VideoCapture(str(path))
    assert v.isOpened() and v.get(5)==10
    i=0
    while True:
        ok,f=v.read()
        if not ok:break
        yield i, cv2.resize(f,(1280,720))
        i+=1
    v.release()

def cache(path):
    import 战斗与巡逻.核心运行 as bot
    from 视觉识别.模型检测 import YoloDetector
    model=YoloDetector(bot.YOLO_MODEL,device='cpu',threads=1)
    with open(_layout.locate('frames71.jsonl'),'w') as out:
        for i,f in frames(path):
            rows=[d for d in model.detect_all(f) if d[-1] in (30,31,32)]
            out.write(json.dumps([i,rows],default=float)+'\n')
            if i%100==0:out.flush()

def compare(path, start, end, edition=80, observer=None, *, use_canvas=False):
    import 战斗与巡逻.核心运行 as bot, 配置与维护.异常恢复 as recover66, 视觉识别.目标身份 as identity71, 视觉识别.小地图识别 as mini
    from 视觉识别.模型检测 import YoloDetector
    from unittest.mock import patch
    from contextlib import ExitStack
    from 战斗与巡逻.巡逻证据 import role
    from collections import Counter
    cv2.setNumThreads(1)
    det=YoloDetector(bot.YOLO_MODEL,device="cpu",threads=1)
    md=bot.MapData("地图库/200010300.json")
    if edition not in (71,72,80):raise ValueError("无效回放版本")
    if edition!=71:
        bot.PLAYER_BY_YOLO=True
        bot.NAMETAG_PATH="龙骑_名牌.png"
    output=f"compare{start}final.csv" if edition==71 else f"compare{start}v{edition}.csv"
    loc=bot.make_locator()
    bot.FACING_FUSE=False
    bot.learn_box_corr=lambda *a:None
    loc._cp_busy=True
    worker=identity71.Identity()
    perception=bot.Perception.__new__(bot.Perception)
    perception.md=md
    rec=[recover66.Recovery(),recover66.Recovery()]
    lasts=[None,None]
    prev=None
    clock=0
    counts=[Counter(),Counter()]
    with open(_layout.locate("frames71.jsonl")) as data,open(_layout.locate(output),"w",encoding="utf8") as out:
        print("i,x,y,pid,old,new,oldX,oldY,newX,newY,reason,hint,ms",file=out)
        for i,f in frames(path):
            if i>=end:break
            row=data.readline()
            limit=time.monotonic()+35
            while not row and time.monotonic()<limit:
                time.sleep(.5)
                row=data.readline()
            if not row:raise ValueError(f"缺少第{i}帧检测结果")
            j,boxes=json.loads(row)
            assert i==j
            if i<start:continue
            t=i/10
            det.detect_all=lambda _:boxes
            det.detect(f)
            # 固定录像的顶部日志遮住小地图边框，使用同一内框及黄点算法。
            mm=mini.process(f,(7,60,106,130),bg=md.canvas if use_canvas else None,previous=prev)
            prev=mm['dot']
            x,y=md.norm_to_world(*mm['norm']) if prev else (None,None)
            if prev:y+=bot.DOT_ABOVE_FEET
            st=bot.State()
            st.dot=prev
            st.ok,st.x,st.y,st.scroll_trusted=bool(prev),x,y,True
            if prev:
                with patch.object(bot.time,"monotonic",return_value=t):
                    perception._classify_support(st)
            # 两版共享模板检测和缓存。模拟后台下一帧可读，禁用朝向学习。
            with patch.object(bot.time,"time",return_value=1000+t):
                det.last_t=1000+t
                base=bot.choose_player(det,loc,f)
            if t>=clock:
                loc._cp_cache=(1000+t,f,loc.detect(f))
                clock=t+(3 if det.last_player else .12)
            tick=time.perf_counter()
            if edition==80:
                new=worker.verified(f,det,loc,st,md,t,base,True,rec[1],0.)
            elif edition==72:
                new=worker.resolve(f,det,loc,st,md,t,base,True)
            else:
                new=worker.update(f,det,loc,st,md,t,base)
            ms=round((time.perf_counter()-tick)*1000,3)
            results=[]
            for k,r in enumerate((base,new)):
                if k==1 and edition==80:
                    pass  # verified 已执行复核，禁止重复消费同一帧
                elif not r.get("found") and not r.get("reason"):
                    r=rec[k].check(f,st,md,loc,t) or r
                else:rec[k].prev=None
                status,lasts[k]=role(lasts[k],st,t,r.get("found"),True)
                counts[k][status]+=1
                if observer is not None and k==1:
                    if getattr(observer,"with_boxes",False):
                        observer(i,status,st,r,worker,base,boxes)
                    else:
                        observer(i,status,st,r,worker)
                results.append((status,r.get('feet') if status=='confirmed' else None,r.get("source","-")))
            a,b=results
            if i%100==0:out.flush()
            print(i,x,y,st.pid,a[0],b[0],*(a[1] or ("","")),*(b[1] or ("","")),b[2],int(bool(worker.hint)),ms,sep=",",file=out)
    print(counts)


def main(edition=80):
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("cache","compare"))
    parser.add_argument("video")
    parser.add_argument("start",type=int,nargs="?",default=0)
    parser.add_argument("end",type=int,nargs="?",default=3918)
    args=parser.parse_args()
    cv2.setNumThreads(1)
    if args.mode=="cache":cache(args.video)
    else:compare(args.video,args.start,args.end,edition)
if __name__=="__main__":main()

