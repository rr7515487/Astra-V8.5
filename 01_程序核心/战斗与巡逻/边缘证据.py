"""只读边缘观察。一个窗口只归因一个目标，不推断逐发命中。"""
from math import isfinite
from 数据与分析.技能范围 import role

def _end85(feedback,journal,why):
    row=getattr(feedback,'edge85',None)
    feedback.edge85=None
    if row:
        journal.event('血条中断',sample85=row['sample'],band=row['band'],reason=why,
                      opened=row['hp'] is not None,frames=row['n'])


def observe(feedback,owner,skills,key,pid,side,seen,locked,stamp,trusted,now,danger,cast,box,vertical):
    journal=getattr(owner,'journal',None)
    if journal is None:return
    try:
        if not trusted or stamp is None or not 0<=now-stamp<.35:
            row=getattr(feedback,'edge85',None)
            # 短暂失信只保留窗口，绝不读取这帧的血量。
            if not row or not 0<=now-row['last']<=.20:
                _end85(feedback,journal,'帧不可用')
            return
        choices=[s for s in skills if s.get('key')==key and s.get('enabled',True)]
        if len(choices)!=1 or (str(choices[0].get('cn_id'))!='2001005' and
                (choices[0].get('type')!='single' or int(choices[0].get('min') or 1)!=1)):
            _end85(feedback,journal,'技能切换')
            return
        sk=choices[0]
        epoch=getattr(getattr(journal,'review85',None),'epoch',0)
        last=getattr(feedback,'edge_stamp85',None)
        if last is not None and stamp<last:return
        if stamp==last and (not cast or getattr(feedback,'edge_cast85',None)==stamp):return
        if cast:feedback.edge_cast85=stamp
        feedback.edge_stamp85=stamp
        candidates=owner._patrol_hold_targets(sk,side,seen)
        pool=candidates or seen
        if not pool:
            _end85(feedback,journal,'无目标')
            if cast:journal.event('边缘缺证',reason='无目标')
            return
        tid,dx,dy=min(pool,key=lambda t:(t[0]!=locked,abs(t[1])))
        dx,dy=float(dx),float(dy)
        rx,back,up,down,face=box(sk)
        if not all(map(isfinite,(dx,dy,rx))) or rx<=0:raise ValueError()
        bucket='范围外' if abs(dx)>rx else '边缘' if abs(dx)>.9*rx else '内圈'
        unique=len(candidates)==1
        token=(id(journal),epoch,pid,tid,key,side,rx,getattr(getattr(owner,'motion',None),'resumed_t',None))
        row=getattr(feedback,'edge85',None)
        memory=getattr(danger,'memory',None)
        reader=getattr(memory,'observed_hp85',None)
        hp=reader((pid,tid),stamp) if callable(reader) and unique else None
        if hp is not None and (not isfinite(hp) or not 0<=hp<=1):hp=None
        if row:
            why=('上下文切换' if row['token']!=token else '候选不唯一' if not unique else
                 '观察断档' if stamp-row['last']>.600001 else
                 '首条超时' if row['hp'] is None and stamp-row['start']>.60 else
                 '血量回升' if hp is not None and row['hp'] is not None and hp>row['hp']+.04 else None)
            if why:
                _end85(feedback,journal,why)
                row=None
        if row and hp is not None and row['hp'] is None:
            journal.event('延迟血条',sample85=row['sample'],band=row['band'],target=int(tid),station=pid,
                          delay=round(stamp-row['start'],3),distance=round(abs(dx),2),hp=hp)
            row.update(hp=hp,start=stamp,n=0)
        if row:
            row['mixed'] |= bucket != row['band']
            if cast and stamp > row['last_cast']:
                row['last_cast']=stamp
                row['cycles']+=1
        if row and hp is not None and stamp>row['last']:
            row['last']=stamp
            row['n']+=1
            age=stamp-row['start']
            verdict='命中线索' if hp<row['hp']-.025 else ('疑似空挥' if age>=2.4 and row['n']>=6 else None)
            if verdict:
                # A mixed window cannot establish a hit at the original distance.
                stable = not row['mixed']
                repeated = row['cycles'] >= 2 and stamp-row['last_cast'] <= .8
                review = ('跨区待核' if not stable else '血量下降' if verdict=='命中线索' else
                          '持续无下降' if repeated else '持续性不足')
                journal.event('边缘反馈',sample85=row['sample'],band=row['band'],verdict=verdict,
                              review85=review,cycles85=row['cycles'],end_band85=bucket,
                              skill85=str(sk.get('cn_id') or key),
                              target=int(tid),station=pid,frames=row['n'],duration=round(age,3),
                              hp_drop=round(row['hp']-hp,4),distance=round(abs(dx),2),source_dx=row['dx'])
                feedback.edge85=None
        if not cast:return
        sample=f'{pid}/{tid}/{stamp:.9f}'
        journal.event('边缘出手',sample85=sample,station=pid,target=int(tid),dx=round(dx,2),dy=round(dy,2),
                      side=side,band=bucket,skill85=str(sk.get('cn_id') or key),rx=rx,raw_rx=sk.get('rx'),role85=role(sk),
                      in_box=bool(candidates),vertical=bool(vertical(dy,up,down)),targets=len(candidates),
                      age_ms=round((now-stamp)*1000,2),hp=hp,tracked=bool(hp is not None and not row),
                      review_reason='框外' if not candidates else '多候选' if not unique else
                      '窗口延续' if row else '等待首条' if hp is None else '直接开窗')
        if unique and not row:
            feedback.edge85=dict(token=token,last_cast=stamp,last=stamp,start=stamp,n=int(hp is not None),hp=hp,
                                 sample=sample,band=bucket,dx=round(dx,2),mixed=False,cycles=1)
    except Exception:
        feedback.edge85=None
        q=getattr(journal,'quality',None)
        if isinstance(q,dict):q['复盘写入异常']=True
