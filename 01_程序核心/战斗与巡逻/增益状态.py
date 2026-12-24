"""Display observed 神圣祈祷 separately from scheduled ordinary buff refresh."""
import math,time

def summary(bot,buffs,flower_duration,*,wall=None,mono=None):
    if bot is None:return '增益：—'
    wall=time.time() if wall is None else wall
    mono=time.monotonic() if mono is None else mono
    rows=[]
    stamp=getattr(bot,'_flower_observed_at',None)
    if getattr(bot,'flower',None) is not None:
        if stamp is None or not 0<=mono-stamp<=2:
            rows.append('祈祷：暂无新画面确认')
        elif not getattr(bot,'flower_seen',False):
            rows.append('祈祷：本帧未见图标')
        elif getattr(getattr(bot,'_clock60',None),'show_min',False):
            rows.append('祈祷：≥1分钟')
        elif getattr(bot,'flower_got',None) is None:
            rows.append('祈祷：图标已见，少于 60 秒')
        else:
            left=flower_duration-(wall-bot.flower_got)
            synced=getattr(getattr(bot,'_clock60',None),'synced',None)
            if synced is not None and 0<=wall-synced<.85 and left>0:
                rows.append(f'祈祷：数字校时，余 {bot._clock60.value} 秒')
            else:rows.append(f'祈祷：图标已见，估计余 {int(left)} 秒' if left>0 else '祈祷：图标已见，余时待确认')
    scheduled=[]
    history=getattr(bot,'buff_last',{})
    for b in buffs or []:
        if not isinstance(b,dict):continue
        k=b.get('key')
        try:every=float(b.get('every') or 0)
        except (ValueError,TypeError):continue
        if not k or not math.isfinite(every) or every<=0:continue
        last=history.get(str(k))
        wait=max(0,math.ceil(last+every-wall)) if last is not None and 0<=wall-last else None
        scheduled.append((wait,str(b.get('name') or k)))
    if scheduled:
        wait,name=min(scheduled,key=lambda v:v[0] if v[0] is not None else -1)
        rows.append(f'{name}：'+(f'{wait} 秒后重按（非效果余时）' if wait else '待刷新（未核实效果）'))
    return '\n'.join(rows) if rows else '增益：未配置'
