"""只读会话诊断。缓存仅保存弱引用，绝不回填不同帧。"""
import time,weakref,threading
from collections import Counter,OrderedDict
from pathlib import Path

def settings(api,mid):
    from 数据与分析.技能范围 import role,box
    mode=getattr(api,'MODE','unknown')
    style=getattr(api,'PATROL_STYLE',None)
    skills=[]
    for s in getattr(api,'SKILLS',()) or ():
        if not isinstance(s,dict):continue
        item={k:s[k] for k in ('name','cn_id','cn_lv','rx','ry','up','down','back','face','type','min','enabled','wait','cd','ranged') if k in s and type(s[k]) in (int,str,bool,float)}
        try:
            item.update(role=role(s),base_box=box(s,0,0),effective_box=box(s,getattr(api,'SKILL_MOB_MARGIN',0),getattr(api,'SKILL_BACK',0)))
        except Exception:item['invalid']=True
        skills.append(item)
    from 配置与维护.专项规则 import candidates
    return dict(map=str(mid),scope_candidates=candidates(mid),mode='full' if mode=='platform' and style=='full' else mode,
                style=style,job=str(getattr(api,'JOB','')),skills=skills,
                source=getattr(api,'MOB_SOURCE','auto'),player_yolo=bool(getattr(api,'PLAYER_BY_YOLO',False)),
                model=Path(str(getattr(api,'YOLO_MODEL',''))).parent.name,
                remote=bool(getattr(api,'REMOTE_HOST',False)),
                grab={k:getattr(api,k,None) for k in ('GRAB_JOB','GRAB_RX','GRAB_UP','GRAB_DOWN','GRAB_MIN','GRAB_CD','GRAB_LEAD')} if mode=='grab' else None)

class Trace:
    def __init__(self,api,mid):
        self.lock=threading.Lock()
        self.frames=OrderedDict()
        self.count=Counter()
        self.seq=0
        self.config=settings(api,mid)
        import json
        json.dumps(self.config,allow_nan=False)
        self.last={}
        self.coverage={}
    def add(self,frame,mid,mode,det,ms,n,meta,error=False,exclusions=(),hits=()):
        info=vars(det) if hasattr(det,'__dict__') else {}
        tpl=info.get('_tpl')
        model=info.get('_yolo',det)
        cv_only=getattr(model,'backend','')=='OpenCV'
        same=not cv_only and getattr(model,'last_player_frame',None) is frame
        allow=getattr(model,'mob_allow',None)
        yolo=not cv_only and mode!='cv' and (allow is None or bool(allow))
        cv=bool(meta[0])
        src=('mixed' if cv else 'yolo') if yolo else ('cv' if cv else 'none')
        fault=error or bool(meta[4]) or bool(getattr(model,'_fails',0))
        status='error' if fault else 'unavailable' if src=='none' else 'hits' if n else 'empty_unverified'
        row=dict(map=str(mid),requested=mode,source=src,status=status,hits=n,
                 total_ms=round(ms,3),cv_ms=round(meta[3],3),cv_extra=meta[1],
                 provider=str(getattr(model,'backend','unknown')),model_frame=same,
                 player_candidate=bool(same and getattr(model,'last_player',None) is not None),
                 drops=len(getattr(model,'last_drops',()) or ()) if same else None,
                 model_ms=None if error else info.get('_model_ms85',None if cv_only else round(ms,3)),wait_ms=None if error else info.get('_wait_ms85'),
                 thread=threading.current_thread().name)
        with self.lock:
            self.seq+=1
            row['seq']=self.seq
            self.last=row
            if isinstance(exclusions,(tuple,list)) and isinstance(hits,(tuple,list)):
                row['excluded']=[tuple(map(int,b)) for b in exclusions[:12]]
                row['centers']=[tuple(map(int,h.center)) for h in hits[:32] if hasattr(h,'center')]
                row['partial_evidence']=len(exclusions)>12 or len(row['centers'])!=n
            if info.get('_coverage85') is not None:
                self.coverage[str(mid)]=info['_coverage85']
            self.count[src+'/'+status]+=1
            self.count['total_us']+=round(ms*1000)
            self.count['cv_us']+=round(meta[3]*1000)
            self.count['model_us']+=round((row['model_ms'] or 0)*1000)
            self.count['wait_us']+=round((row['wait_ms'] or 0)*1000)
            self.frames[id(frame)]=(weakref.ref(frame),row)
            self.frames.move_to_end(id(frame))
            if len(self.frames)>32:self.frames.popitem(last=False)
    def pose(self,frame,pose,stamp):
        with self.lock:
            item=self.frames.get(id(frame))
            if not item or item[0]() is not frame:return
            row=item[1]
            ok=bool(pose and pose.get("found"))
            source=str(pose.get("source") or "template_or_unknown") if ok else "unconfirmed"
            row['pose']=source
            # 仅标记同帧人物身边、脚底高度接近的候选，真实近战怪同样可能入选。
            box=pose.get('bbox') if ok else None
            if box is not None and len(box)==4:
                x,y,w,h=map(int,box)
                if w>0 and h>0:
                    row['player_box']=(x,y,w,h)
                    row['pet_review']=[i for i,(cx,cy) in enumerate(row.get('centers',()))
                                       if abs(cx-x-w//2)<=max(2*w,2*h) and y+h//3<=cy<=y+h+h//4][:8]
            if stamp is not None:row['age_ms']=round((time.monotonic()-stamp)*1000,2)
            self.count['pose/'+source]+=1
    def lookup(self,frame):
        with self.lock:
            item=self.frames.get(id(frame))
            if item and item[0]() is frame:return dict(item[1])
    def snapshot(self):
        with self.lock:
            return dict(config=self.config,coverage=dict(self.coverage),scans=self.seq,counts=dict(self.count),last=dict(self.last))

def note(journal,*args):
    try:
        trace=getattr(journal,'trace85',None)
        if trace is not None:trace.add(*args)
    except Exception:
        pass

def pose_note(journal,frame,pose,stamp):
    try:
        trace=getattr(journal,'trace85',None)
        if trace is not None:trace.pose(frame,pose,stamp)
    except Exception:pass

class Timeline:
    def __init__(self):
        self.rows=[]
        self.pending=[]
        self.sessions={}
    def flush(self,final=False):
        keep=[]
        for ref,trace,row,until in self.pending:
            f=ref()
            if f is None:continue
            found=trace.lookup(f)
            if found:row['scan']=found
            if found and 'pose' in found:continue
            if not final and time.monotonic()<until:keep.append((ref,trace,row,until))
        self.pending=keep
    def append(self,frame,state,journal,sampled=None):
        self.flush()
        row={'sample_ns':int((sampled if sampled is not None else time.monotonic())*1e9),'session':getattr(journal,'sid',None),'platform':str(getattr(state,'pid',''))}
        self.rows.append(row)
        trace=getattr(journal,'trace85',None)
        if trace is not None:
            found=trace.lookup(frame)
            with trace.lock:
                self.sessions[str(row['session'])]=dict(config=trace.config,coverage=dict(trace.coverage))
            if found:row['scan']=found
            if not found or 'pose' not in found:self.pending.append((weakref.ref(frame),trace,row,time.monotonic()+.8))
