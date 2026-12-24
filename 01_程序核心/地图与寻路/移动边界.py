"""Pure bounds and short-lived observations shared by Astra movement modes."""
def finish_contact(owner,st,pid,deadline,now):
    """Only extend an adaptive visit, never a configured dwell or an input."""
    contact=getattr(owner,'_contact85',None)
    if not contact or not 0<=now-deadline<1.25:return False
    if not (st.ok and st.pid==pid and not st.on_ladder and getattr(st,'scroll_trusted',True)):return False
    return (0<=now-contact[3]<=.22 and
            bridge(owner,st,pid,contact[5],True,now))

def bridge(owner,st,pid,tid,trusted,now):
    contact=getattr(owner,'_contact85',None)
    if not trusted or not contact or not st.ok or st.pid!=pid or st.on_ladder:
        return False
    platform,key,side,stamp,x,target,resume=contact
    return (platform==pid and tid==target and 0<=now-stamp<=.31
            and x is not None and st.x is not None and abs(st.x-x)<=12
            and getattr(owner.motion,'resumed_t',0)==resume
            and getattr(owner,'_patrol_hold',None)==(key,side) and key in owner.kb.down
            and not {'left','right','up','down'}.intersection(owner.kb.down))


def pulse(base,distance,room,speed,tolerance):
    # Keep a full coast/latency allowance to the edge, and the original final tap.
    if speed<=0 or distance<=max(24,tolerance+10) or room<=32:
        return base
    return max(base,min(.13,(distance-max(10,tolerance))/speed,(room-18)/speed-.12))


def same_heading(samples,now,pid,side,command,pressed,wall,cast,eat):
    if not samples or command!=side or not pressed or not 0<=wall-pressed<=.42:
        return False
    t,p,_,face=samples[-1]
    return (p==pid and face==side and 0<=now-t<=min(.22,wall-pressed)
            and pressed>cast+eat)


def needs_exit(st,target,per,climbing):
    gap=st.y-st.platform.surface_y_at(st.x)
    if climbing:
        return True
    if gap<=10:
        return False
    md=getattr(per,'md',None)
    unit=getattr(md,'world_h',0)/max(1,getattr(md,'canvas_h',1))
    if (st.pid==target and st.ok and not st.on_ladder and getattr(st,'scroll_trusted',True)
            and gap<=max(10,min(18,unit))):
        return False
    return True

def passed_rope85(edge,nxt,node,verified,st,stamp,now):
    return bool(verified is True and edge.kind in ('grab','jump_to_ladder')
        and edge.to[0]=='L' and nxt and nxt.kind=='climb_exit' and nxt.frm==edge.to
        and nxt.to==node and node and node[0]=='P' and st.ok and not st.on_ladder
        and getattr(st,'scroll_trusted',True) and stamp is not None and 0<=now-stamp<.35)

class Progress:
    """Stop retries between actions only. A new node gets a fresh budget."""
    def __init__(self):
        self.visited=set()
        self.since=None
        self.limit=12.

    def allow(self,cost):
        self.limit=max(self.limit,min(40.,2*float(cost or 0)+4))

    def expired(self,node,now,failures):
        if node not in self.visited:
            self.visited.add(node)
            self.since=now
            self.limit=12.
        return failures>=2 and now-self.since>=self.limit


def displaced(start,end,direction,unit):
    if start is None or end is None or direction not in ("left","right"):
        return False
    return (end-start)*(1 if direction=="right" else -1)<-max(24,unit*1.5)


def confirmed_turn85(samples,now,pid,side,pressed,wall,cast,eat):
    """Same direction already observed after the last input, before waiting again."""
    if not samples or not pressed or not 0<=wall-pressed<=1.0 or pressed<=cast+eat:
        return False
    t,p,_,face=samples[-1]
    return p==pid and face==side and 0<=now-t<=min(.18,wall-pressed)


def block85(skills,ready,tracks,targets):
    """Only describe conditions visible in this decision, never infer a miss."""
    reasons=set()
    for sk in skills:
        if not sk.get("key") or sk.get("type")=="teleport":continue
        hits=max(len(targets(sk,side,tracks)) for side in ("left","right"))
        if not hits:reasons.add("目标超出技能范围")
        elif hits<max(1,int(sk.get("min") or 1)):reasons.add("范围内目标不足")
        elif sk not in ready:reasons.add("可覆盖技能冷却中")
        else:return "已满足覆盖，选招或状态限制"
    return "、".join(sorted(reasons)) or "未配置攻击键"


def after_gap85(snap,seen,cutoff,now):
    return bool(snap is not None and snap[0]!=seen and snap[4]>=cutoff and 0<=now-snap[4]<=.25)


def arrival85(after,goal,verified):
    """Reject transient ladder crossings and positions with no confirmed support."""
    if not after.ok:return None
    if getattr(after,"on_ladder",False):
        ladder=getattr(after,"ladder",None)
        if ladder is None:return None
        node=("L",ladder.id)
        return None if node==goal and verified is False else node
    if after.platform is not None and getattr(after,"scroll_trusted",True):
        return ("P",after.pid)
    return None

def recordable85(after,node,elapsed,dry,changed):
    return bool(node and after.ok and not dry and not changed and 0<=elapsed<20
                and getattr(after,"scroll_trusted",True))

