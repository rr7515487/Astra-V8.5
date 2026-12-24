"""Headless patrol regression. All motion decisions and the clock are simulated."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from types import SimpleNamespace as N
from unittest.mock import Mock, patch
import unittest
import 战斗与巡逻.核心运行 as bot

def trial(*,stop_at=None,handoff=False,style="sweep",remote="",frozen=False):
    stamp=[10.]
    moved=[]
    casts=[]
    P=N(id=2,x_min=0,x_max=310,center_x=155)
    Q=N(id=1,x_min=0,x_max=310,center_x=155)
    phase=[0]
    def tick(sec):
        stamp[0]+=sec
        assert stamp[0]<16, "fake loop failed to finish"
    def wait(sec):
        tick(sec)
        return stop_at is not None and stamp[0]>=stop_at
    def read():
        e.per.frame_captured_at=10. if frozen else stamp[0]
        if handoff:
            on_other=(phase[0]==0 and stamp[0]>=10.19) or (phase[0]==1 and stamp[0]<=13.0)
            pl=Q if on_other else P
            return N(ok=True,pid=pl.id,platform=pl,on_ladder=False,x=155,y=0)
        exited=stamp[0]>13.0
        drift=stamp[0]>=10.19 and not moved
        return N(ok=True,pid=1 if exited else 2,platform=P,on_ladder=False,
                 x=(286 if drift else 155),y=0)
    e=bot.Bot.__new__(bot.Bot)
    e.kb=N(down=set())
    e.md=N(platforms=[P,Q],mobs=[])
    e.per=N()
    def scan(_):
        e.motion.mob_result_captured_at=stamp[0]
        return [(1,20,0)]
    e.motion=N(read=read,mobs_rel=lambda:[],edge_is_wall=lambda _,side:False,scan_tracks=scan,
               attack=lambda *_:casts.append(stamp[0]),walk_to_x=lambda *_,**__:moved.append(stamp[0]),
               mob_result_captured_at=None)
    e.log=e.potions=e.buffs=e._release_patrol_attack=e._patrol_pause_log=Mock()
    e._gaps=N(submit=Mock(),note=Mock())
    e._same_platform_tracks=lambda _,xs:xs
    e.flower_due=lambda:False
    e._recover_platform=lambda _:False
    e.pick_attack=lambda _:('a',None,2.3)
    e.skill_last={}
    clock=N(time=lambda:stamp[0],monotonic=lambda:stamp[0],sleep=tick)
    opts=dict(time=clock,STOP_EVENT=N(wait=wait),MODE='platform',PATROL_STYLE=style,REMOTE_HOST=remote,
              SKILLS=[dict(key='a',type='aoe',wait=2.3,rx=120)],
              PATROL_MAX_HITS=10,PATROL_MAX_HIT_SECS=10,AMMO_ENABLED=False)
    with patch.multiple(bot,**opts):
        n=e._fight_station(2,155,dwell=0,stay_max=4.0,station_seconds=3)
        if handoff:
            phase[0]=1
            n+=e._fight_station(1,155,dwell=0,stay_max=4.0,station_seconds=3)
    return N(t=stamp[0],retreats=moved,casts=casts,count=n)

class PatrolCooldownSafety(unittest.TestCase):
    def test_frozen_after_retreat(self):
        result=trial(frozen=True)
        self.assertTrue(result.retreats)
        self.assertEqual(len(result.casts),1)
        self.assertLess(result.t,12)

    def test_edge_reacts_before_attack_ready_without_clipping_skill_wait(self):
        result=trial()
        self.assertLess(result.retreats[0]-result.casts[0],.3)
        self.assertGreaterEqual(result.casts[1]-result.casts[0],2.3)
        self.assertLess(result.casts[1]-result.casts[0],2.4)
    def test_stop_during_wait_does_not_repress_attack_or_move(self):
        result=trial(stop_at=10.13)
        self.assertLess(result.t,10.2)
        self.assertEqual(result.casts,[10.])
        self.assertEqual(result.retreats,[])

    def test_full_route_and_remote_keep_original_cast_wait(self):
        for style,remote in (("full",""),("sweep","192.0.2.8")):
            result=trial(style=style,remote=remote)
            self.assertGreaterEqual(result.retreats[0]-result.casts[0],2.3)

if __name__=='__main__':
    unittest.main()
