"""无状态观测一致性与帧率选择。"""


def same_observation85(per,st,captured):
    """Require a shared frame, map and capture session. Untagged legacy sources still work."""
    epoch=getattr(per,"source_epoch85",None)
    map_id=getattr(getattr(per,"md",None),"id",None)
    return (getattr(st,"position_time85",captured)==captured
            and getattr(st,"source_epoch85",epoch)==epoch and getattr(st,"map_id85",map_id)==map_id)


def perception_rate(policy, mode, state=None, urgent=False, slow=False):
    if slow:
        return 4
    if str(policy) in ("15","30","45","60"):
        return int(policy)
    if urgent or getattr(state,"on_ladder",False):
        return 60
    if mode=="platform" and getattr(state,"ok",False):
        pl=getattr(state,"platform",None)
        x=getattr(state,"x",None)
        if pl is None or (x is not None and min(x-pl.x_min,pl.x_max-x)<=65):
            return 60
    return 45 if mode=="platform" else 30
