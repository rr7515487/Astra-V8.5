"""Bounded estimates, derived exclusively from the current learning profile."""
import statistics

def confidence(row):
    xs=row.get('x',[])
    if len(xs)<6:
        return '样本少'
    center=statistics.median(xs)
    mad=statistics.median(abs(x-center) for x in xs)
    if mad>max(.01,abs(center)*.25):
        return '波动大'
    return '较稳定' if len(xs)>=12 else '待观察'

def jump_cap(learn,key):
    if getattr(learn,'mode',None)!='自动学习' or not learn.enabled('跳距'):
        return None
    row=learn.rows.get('跳距/'+key,{})
    if confidence(row)!='较稳定':
        return None
    return statistics.median(row['x'][-12:])

def category(reason):
    if reason in ('画面过期','定位未确认','落点未知'):return '定位或画面'
    if reason in ('操作中断','受伤，可能被击退'):return '中断或受击'
    if reason in ('无可用路径','地图不连通'):return '地图或路线待检查'
    return '动作或落点'

def compare(d):
    t=d['times']
    active=sum(v for k,v in t.items() if k not in ('暂停或中断','只看不按'))
    xp=sum(p['经验'] for p in d['platforms'].values())
    count=d.get('counts',{})
    ok=count.get('到达',0)
    total=ok+count.get('未到达',0)
    rate=f'{xp*3600/active:.0f}' if active>=60 else '不足1分'
    idle=sum(t.get(k,0) for k in ('移动','寻路','观察'))
    ratio=f'{idle/active:.1%}' if active else '—'
    success=f'{ok/total:.1%}' if total else '—'
    return f"{d['id'][:15]}   {d.get('learning','旧记录')}   {active:.0f}   {rate}   {ratio}   {success}"
