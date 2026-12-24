"""Invariants shared by UI callbacks. No key or disk I/O here."""
import math
from numbers import Real
import time

KEYS = (('HOTKEY_HOME','F9','取点'),('HOTKEY_PAUSE','F11','暂停'),
        ('HOTKEY_STOP','F10','停止'),('HOTKEY_REC','F7','录屏'),('HOTKEY_GRAB','F8','抢怪'))

def bindings(values, choices):
    result = {}
    for i,(key,default,label) in enumerate(KEYS,1):
        name = values.get(key) or default
        if name not in choices:
            raise ValueError(f'{label}热键不可用，请重新选择')
        if name in result.values():
            raise ValueError(f'{label}热键 {name} 与其他操作重复')
        if name in ('F1','F6'):
            raise ValueError(f'{name} 已用于教程或监控面板，请更换{label}热键')
        result[i] = name
    return result

def register(user, desired, previous, choices):
    """Only invoked on the owner thread. Roll back an incomplete rebind."""
    def attempt(mapping):
        result={}
        for i in sorted(mapping,key=lambda k:k!=3):
            if user.RegisterHotKey(None,i,0x4000,choices[mapping[i]]):
                result[i]=mapping[i]
        return result
    for i in previous:
        user.UnregisterHotKey(None,i)
    actual=attempt(desired)
    if previous and actual!=desired and 3 in previous:
        for i in actual:
            user.UnregisterHotKey(None,i)
        actual=attempt(previous)
    return actual

def position(a, rope=False):
    with a.latest_lock:
        frame,st=a.latest[:2] if a.latest else (None,None)
        stamp=getattr(a,'last_arrival',0)
        epoch=getattr(a,'_position_epoch85',None)
    md=getattr(a,'md',None)
    if md is None or frame is None or getattr(frame,'size',1)==0 or not getattr(st,'ok',False):
        return None,'请恢复预览并确认角色位置'
    now=time.monotonic()
    if not 0<=now-stamp<=1 or not 0<=now-getattr(st,'position_time85',stamp)<=1:
        return None,'位置已过期，请等画面更新'
    if epoch!=getattr(a,'_source_epoch',0) or str(getattr(st,'map_id85',None))!=str(md.id):
        return None,'地图或画面来源已切换，请等待新位置'
    if not getattr(st,'scroll_trusted',True):
        return None,'定位暂不可靠，请等画面稳定'
    if not all(isinstance(v,Real) and math.isfinite(v) for v in (st.x,st.y)):
        return None,'位置坐标无效'
    if st.on_ladder:
        if not rope or not st.ladder or not any(l.id==st.ladder.id for l in md.ladders):
            return None,'请在平台上站稳或确认绳梯位置'
    elif st.platform is None or not any(p.id==st.pid for p in md.platforms):
        return None,'请在当前地图的平台上站稳'
    return st,None
