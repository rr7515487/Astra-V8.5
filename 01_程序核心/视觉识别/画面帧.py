"""Capture provenance for motion and preview. An older player box is not a current observation."""
import math
from numbers import Real

def direct_pose(p, frame):
    if frame is None or not isinstance(p,dict) or not p.get("found") or p.get("predicted"):
        return None
    h,w=frame.shape[:2]
    for key in ("center","feet"):
        v=p.get(key)
        if not isinstance(v,(list,tuple)) or len(v)<2:
            return None
        x,y=v[:2]
        if not (isinstance(x,Real) and isinstance(y,Real) and
                math.isfinite(x) and math.isfinite(y) and 0<=x<w and 0<=y<=h):
            return None
    return p

def same_frame(sample, frame, now, max_age):
    if not sample or len(sample)!=3 or sample[1] is not frame:
        return None
    age=now-sample[0]
    if not 0<=age<=max_age:
        return None
    return direct_pose(sample[2],frame)

def compare_anchors(yolo,tag,frame):
    a=direct_pose(yolo,frame)
    b=direct_pose(tag,frame)
    if a is None or b is None or not b.get("tag_box"):
        return a or b,False
    fx,fy=a["feet"]
    tx,ty=b["feet"]
    # Disagreement larger than body/label jitter means that neither cross-frame
    # interpolation nor a stronger score alone can decide who is the player.
    if abs(fx-tx)>44 or abs(fy-ty)>60:
        return None,True
    return a,False


def verify_cached_template(cache,frame,now,locator):
    current=same_frame(cache,frame,now,.32)
    if current is not None:return current
    if not cache or len(cache)!=3 or frame is None or not 0<now-cache[0]<=.32:
        return None
    stamp,source,p=cache
    direct=direct_pose(p,source)
    if direct is None or not direct.get("tag_box") or source.shape!=frame.shape:
        return None
    from 战斗与巡逻.巡逻精度 import Anchor
    saved=getattr(locator,"_cp_anchor",None)
    if not saved or saved[0] is not cache:
        anchor=Anchor()
        anchor.update(source,direct,stamp)
        locator._cp_anchor=(cache,anchor)
    else:
        anchor=saved[1]
    p=direct_pose(anchor.update(frame,None,now),frame)
    return p if p is not None and p.get("source")=="cv_bridge" else None
