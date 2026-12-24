"""Special spawn lookup and debounced sighting notification."""
import time

SPECIAL={'200010300':{'8220000':'艾利杰'}}


def observe(motion,mid,hits,frame,beep):
    names=SPECIAL.get(str(mid))
    if not names:return
    now=time.monotonic()
    previous=getattr(motion,'_boss_seen60',None)
    if previous and previous[1] is frame:return
    for hit in hits:
        name=names.get(str(hit.mob_id))
        if not name or hit.score<.72:continue
        x,y=hit.x+hit.w/2,hit.y+hit.h/2
        motion._boss_seen60=(now,frame,x,y)
        if (previous and 0<now-previous[0]<.75 and abs(previous[2]-x)<145
                and abs(previous[3]-y)<90 and now-getattr(motion,'_boss_alert60',-100)>30):
            motion._boss_alert60=now
            motion.log(f'★ BOSS 出现 · {name} ({hit.mob_id}) · 画面位置 {int(x)}, {int(y)}')
            beep(2)
        return
    motion._boss_seen60=None
