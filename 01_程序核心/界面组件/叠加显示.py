# Display-only snapshots. Never predict or write to the gameplay tracker.
import time
import cv2

AGE = .24


def snapshot(stamp, frame, tracker, ox=0, oy=0):
    boxes = []
    for t in tracker.tracks:
        if t.misses:
            continue
        x, y = t.measured_center
        boxes.append(((round(x-ox-t.w/2), round(y-oy-t.h/2), int(t.w), int(t.h)), t.tid))
    return stamp, frame, tuple(boxes)


def offset(src, dst, box, radius):
    if src is None or src.shape != dst.shape:
        return None
    if src is dst:
        return 0, 0
    x, y, w, h = map(int, box)
    H, W = dst.shape[:2]
    x, y = x + max(0, w-48)//2, y + max(0, h-40)//2
    w, h = min(w,48), min(h,40)
    if min(w,h)<6 or x<0 or y<0 or x+w>W or y+h>H:
        return None
    left, top = max(0,x-radius), max(0,y-radius)
    patch = cv2.cvtColor(src[y:y+h,x:x+w], cv2.COLOR_BGR2GRAY)
    if patch.std()<8:
        return None
    area = cv2.cvtColor(dst[top:y+h+radius,left:x+w+radius], cv2.COLOR_BGR2GRAY)
    scores = cv2.matchTemplate(area, patch, cv2.TM_CCOEFF_NORMED)
    _, peak, _, (u,v) = cv2.minMaxLoc(scores)
    if peak < .72:
        return None
    scores[max(0,v-4):v+5,max(0,u-4):u+5] = -1
    if cv2.minMaxLoc(scores)[1] > peak-.045:
        return None
    return left+u-x, top+v-y


def player(src, dst, p):
    if not p.get('found') or src is dst:
        return p
    shift = offset(src, dst, p.get('tag_box') or p['bbox'], 64)
    if shift is None:
        return {'found':False,'score':0}
    dx, dy = shift
    out = p.copy()
    for key in ('bbox','feet','center','tag_box'):
        if p.get(key):
            x,y,*rest = p[key]
            out[key] = (x+dx,y+dy,*rest)
    return out


def mobs(sample, frame):
    if not sample or sample[0] is None or not 0 <= time.monotonic()-sample[0] <= AGE:
        return
    _, src, boxes = sample
    for box, tid in (boxes if src is frame else boxes[:24]):
        delta = offset(src, frame, box, 40)
        if delta is not None:
            x,y,w,h = box
            yield (x+delta[0],y+delta[1],w,h), tid
