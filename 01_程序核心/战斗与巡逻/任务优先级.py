"""Shared task priorities and interruption cleanup for all patrol modes."""
from contextlib import contextmanager, nullcontext

def phase(owner,name,reason=""):
    tracker=vars(owner).get("_phase85")
    if tracker is not None:
        tracker.enter(vars(owner).get("_mode85","startup"),name,reason,vars(owner).get("_last_frame85"))

@contextmanager
def activity(owner,name):
    journal=getattr(owner,'journal',None)
    doing=getattr(journal,'doing',None)
    phase(owner,name)
    try:
        with doing(name) if doing else nullcontext():
            yield
    finally:
        phase(owner,"重新感知",name+"结束")

def essentials(owner,st,ammo):
    """Run at most one supply trip. Its caller must discard the old snapshot."""
    if not st.ok:return False
    owner.potions(st)
    return bool(ammo and owner._ammo_due(st))

def flower_task(owner, *, release=None):
    if not owner.flower_due():return False
    if release:release()
    with activity(owner,"接花准备"):
        owner.go_flower()
    return True

def home_tasks(owner,now,loot_enabled):
    """Called from stable home only. A combo keeps its own animation lock."""
    if now < getattr(owner,"_combo_lock_until",0):return False
    if flower_task(owner,release=owner._release_wall_walk):return True
    if owner.buffs() is True:return True
    if loot_enabled and now>=owner.next_loot:
        owner._release_wall_walk()
        owner.loot_tour()
        return True
    return False

def resumed(owner):
    """A pre-interruption target must not reserve cooldown on a later frame."""
    owner._pending_skill85=None
    owner._combo_align=None
    owner._combo_lock_until=0.0
    owner._roar_combo=(0,0.0,None)
    phase(owner,"复核","中断后重新定位")
