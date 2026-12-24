"""Offline integration for single-platform confirmed-empty rest; no real game APIs."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from types import SimpleNamespace as N
from unittest.mock import Mock, patch
import unittest
import 战斗与巡逻.核心运行 as bot

def trial(*,empty=True,flag=True,new_target=None,stop_at=None,trusted=True):
    t=[10.]
    walked,cast,rest=[],[],[]
    p=N(id=2,x_min=0,x_max=400,center_x=200)
    engine=bot.Bot.__new__(bot.Bot)
    engine.kb=N(down=set())
    engine.md=N(platforms=[p],mobs=[])
    engine.per=N()
    engine._gaps=N(submit=Mock(),note=Mock())
    engine.log=engine.potions=engine.buffs=engine._release_patrol_attack=engine._patrol_pause_log=Mock()
    engine._same_platform_tracks=lambda _,xs:xs
    engine.flower_due=lambda:False
    engine.pick_attack=lambda targets:('a',None,0.2) if targets else None
    engine.skill_last={}
    engine._platform_sweep_target=lambda *_:305
    def tick(sec):
        t[0]+=sec
        assert t[0]<12,"sim stalled"
    def wait(sec):
        if abs(sec-.05)<1e-8:
            rest.append(t[0])
        tick(sec)
        return stop_at is not None and t[0]>=stop_at
    def scan(_):
        engine.motion.mob_result_captured_at=t[0]
        return [(1,20,0)] if new_target is not None and t[0]>=new_target else []
    engine.motion=N(read=lambda:N(ok=True,pid=2,platform=p,on_ladder=False,x=200,y=0,scroll_trusted=trusted),
                    mobs_rel=lambda:[],edge_is_wall=lambda _,side:False,scan_tracks=scan,
                    route_station_empty=Mock(return_value=empty),
                    attack=lambda *_:cast.append(t[0]),
                    walk_to_x=lambda *_a,**_k:(walked.append(t[0]) or True))
    clock=N(time=lambda:t[0],monotonic=lambda:t[0],sleep=tick)
    opts=dict(time=clock,STOP_EVENT=N(wait=wait),MODE='platform',PATROL_STYLE='sweep',REMOTE_HOST='',
              SWEEP_REST_CONFIRMED_EMPTY=flag,
              SKILLS=[dict(key='a',type='aoe',wait=.2,cd=0,rx=120)],
              PATROL_MAX_HITS=100,PATROL_MAX_HIT_SECS=0,AMMO_ENABLED=False,log_throttled=Mock())
    with patch.multiple(bot,**opts): engine._fight_station(2,200,dwell=0,stay_max=.9)
    return N(t=t[0],walked=walked,cast=cast,rest=rest,geometry=engine.motion.route_station_empty)

class PlatformConfirmedEmptyRest(unittest.TestCase):
    def test_fully_visible_empty_does_not_walk(self):
        r=trial()
        self.assertTrue(r.rest)
        self.assertFalse(r.walked or r.cast)
        self.assertTrue(r.geometry.called)

    def test_partial_or_uncertain_view_continues_original_sweep(self):
        self.assertTrue(trial(empty=False).walked)
        self.assertTrue(trial(trusted=False).walked)

    def test_disabled_switch_and_other_modes_keep_original_sweep(self):
        self.assertTrue(trial(flag=False).walked)
        for mode,style,remote in [('fixed','sweep',''),('grab','sweep',''),('platform','full',''),('platform','anchor',''),('platform','sweep','192.0.2.1')]:
            with patch.multiple(bot,MODE=mode,PATROL_STYLE=style,REMOTE_HOST=remote,SWEEP_REST_CONFIRMED_EMPTY=True):
                self.assertFalse(bot.sweep_can_rest())

    def test_new_same_platform_target_stops_resting_and_casts(self):
        r=trial(new_target=10.31)
        self.assertTrue(r.rest)
        self.assertFalse(r.walked)
        self.assertLessEqual(r.cast[0]-10.31,.05)

    def test_stop_stays_responsive_and_sends_no_input(self):
        r=trial(stop_at=10.24)
        self.assertFalse(r.walked or r.cast)
        self.assertLess(r.t,10.3)

    def test_geometry_rejects_clipped_masked_occupied_or_old_frame(self):
        p=N(id=2,x_min=30,x_max=280,segments=[],surface_y_at=lambda _:100)
        e=bot.Motion.__new__(bot.Motion)
        f=lambda t,w=320,excluded=(),feet=():(t,w,180,excluded,0,0,feet)
        with patch.object(bot,'time',N(monotonic=lambda:10.)):
            e._route_frames=(f(9.4),f(9.6),f(9.8))
            self.assertTrue(e.route_station_empty(p))
            for frames in (
                (f(9.4),f(9.6),f(9.8,w=290)),
                (f(9.4),f(9.6),f(9.8,excluded=((100,80,122,120),))),
                (f(9.4),f(9.6),f(9.8,feet=((180,98),))),
                (f(8.7),f(9.6),f(9.8)),
                (f(9.6),f(9.8)),
            ):
                e._route_frames=frames
                self.assertFalse(e.route_station_empty(p))
