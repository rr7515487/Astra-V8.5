"""平台巡逻的远程职业走位。兼容旧版技能元数据。"""
import time
from 数据与分析.技能范围 import primary


def safe_path(motion, st, bounds, delta, tracks, pad=32):
    p=st.platform
    if (not bounds or not p or not st.ok or st.on_ladder or motion.paused
            or not getattr(st,"scroll_trusted",True) or abs(delta)>400):
        return False
    x=st.x
    eff=getattr(st,"x_eff",None)
    if eff is not None and abs(eff-x)>18:
        return False
    dest=x+delta
    lo,hi=bounds
    if not (lo<=x<=hi and lo+pad<=dest<=hi-pad):
        return False
    if min(x,dest)<p.x_min+64 or max(x,dest)>p.x_max-64:
        return False
    if any(min(0,delta)<=dx<=max(0,delta) or abs(dx-delta)<55 for _,dx,_ in tracks):
        return False
    if any(abs(p.surface_y_at(x+delta*i/4)-st.y)>24 for i in range(5)):
        return False
    return not motion.graph(motion.per.md)._wall_between(x,dest,st.y-65,st.y+4)


def blink(bot,st,target,bounds,tracks,tele,reach,stop):
    m=bot.motion
    now=time.monotonic()
    if not tele or now<getattr(bot,"_blink_after",0) or stop.is_set():
        return False
    dist=tele["dist"]
    if not 40<=dist<=400 or abs(target-st.x)<dist+28:
        return False
    sign=1 if target>st.x else -1
    if any(abs(dx)<=reach or 0<dx*sign<dist+max(64,reach*.65) for _,dx,_ in tracks):
        return False
    if not safe_path(m,st,bounds,sign*dist,tracks):
        return False
    side="right" if sign>0 else "left"
    bot._blink_after=now+1.0
    bot._release_patrol_attack()
    try:
        bot.kb.release("left" if sign>0 else "right")
        bot.kb.press(side)
        if not stop.wait(.015) and not m.paused:
            bot.kb.tap(tele["key"],.06)
    finally:
        bot.kb.release(side)
    if not stop.wait(.20) and not m.paused:
        landed=m.wait_stable(.45)
        if not landed.ok or landed.pid!=st.pid or (landed.x-st.x)*sign<dist*.45:
            bot._blink_after=time.monotonic()+4
            bot.log("巡逻瞬移未确认落点，4 秒内改用平走")
        else:
            bot.log(f"巡逻瞬移 P{st.pid} x={st.x} → {landed.x}")
    return True


def close_move(bot,st,bounds,tracks,skill,stop):
    """同一只怪连续两轮贴脸才响应。被夹击时不后退。"""
    now=time.monotonic()
    near=min(tracks,key=lambda t:abs(t[1]),default=None)
    if not near or abs(near[1])>45 or abs(near[2])>40 or near[1]==0:
        bot._close_seen=None
        return False
    tid,dx,_=near
    sign=1 if dx>0 else -1
    seen=getattr(bot,"_close_seen",None)
    bot._close_seen=(st.pid,tid,sign,now)
    if (not seen or seen[:3]!=(st.pid,tid,sign) or now-seen[3]>1.6
            or now<getattr(bot,"_space_after",0) or stop.is_set()):
        return False
    recoil=skill.get("recoil") if skill.get("ranged")=="gun" else None
    if recoil and 40<=recoil["rx"]<=400 and safe_path(bot.motion,st,bounds,-sign*recoil["rx"],tracks,80):
        bot._space_after=now+3
        bot.motion.attack(recoil["key"],"right" if sign>0 else "left")
        bot.log(f"巡逻激退射击 P{st.pid} 距离 {dx:.0f}")
        stop.wait(.65)
        return True
    if safe_path(bot.motion,st,bounds,-sign*50,tracks):
        bot._space_after=now+3
        bot.motion.walk_to_x(st.x-sign*50,tol=14,stay_on=st.pid,timeout=.30,
            patrol_should_yield=lambda s: not s.ok or s.on_ladder or s.pid!=st.pid or abs(s.x-st.x)>=40)
        return True
    return False
