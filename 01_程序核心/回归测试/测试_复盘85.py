

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,threading
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import 战斗与巡逻.核心运行 as bot,地图与寻路.移动边界 as flow85,战斗与巡逻.智能巡逻 as smart_patrol

class Regression(unittest.TestCase):
    def test_heading(self):
        s=[(10,3,40,'right')]
        check=lambda t,p:flow85.confirmed_turn85(s,t,p,'right',19.5,20,0,.1)
        self.assertTrue(check(10.1,3))
        self.assertFalse(check(10.3,3))
        self.assertFalse(check(10.1,4))
        s.append((10.1,3,42,'left'))
        self.assertFalse(check(10.1,3))


    def test_reason(self):
        sk=dict(key='a',min=2)
        reason=lambda n,r:flow85.block85([sk],r,[1]*n,lambda a,b,c:c)
        self.assertIn('范围',reason(0,[]))
        self.assertIn('不足',reason(1,[]))
        self.assertIn('冷却',reason(2,[]))
        self.assertIn('状态',reason(2,[sk]))

    def test_risk(self):
        import 地图与寻路.寻路层 as nav
        g=NS(plat={i:NS(surface_y_at=lambda x,h=h:h,x_min=0,x_max=126) for i,h in [(1,100),(2,40)]},ph=dict(height=100))
        e=NS(kind='jump_across',frm=('P',1),to=('P',2),x=0,extra={'landing_margin':40})
        self.assertGreater(nav.NavGraph.transfer_risk85(g,e),0)
        e.frm,e.to=e.to,e.frm
        self.assertEqual(nav.NavGraph.transfer_risk85(g,e),0)

    def test_rope(self):
        import 地图与寻路.绳梯物理 as rp
        p=NS(x_min=157,x_max=293,surface_y_at=lambda x:1965)
        r=NS(x=185,y2=1920,y1=1600)
        ph=dict(height=117,v0=682.65)
        self.assertTrue(rp.low_start85(ph,p,r,233))
        r.x=157
        self.assertFalse(rp.low_start85(ph,p,r,233))
        for v in (-120,40,300):self.assertFalse(rp.launch_speed85(v,166))
        self.assertTrue(rp.launch_speed85(140,166))

    def test_exploration(self):
        mem={p:smart_patrol.Memory(0) for p in (10,20,30)}
        for m in mem.values():m.count=1;m.seen=1
        plan=NS(mem=mem,order85=list(mem),left64=None,visible=set(),aux63=set(),cost_trace={},reject66={},enter85=0,fail85={},confirmed_empty={10})
        self.assertEqual(smart_patrol.loop_next(plan,10,190,lambda p:8 if p==20 else 3,30),30)
        mem[20].seen=189
        self.assertEqual(smart_patrol.loop_next(plan,10,190,lambda p:8,30),20)

    def test_recovery(self):
        valid=lambda seq,t:flow85.after_gap85((seq,None,None,None,t),2,10,10.4)
        self.assertFalse(valid(2,10.3))
        self.assertFalse(valid(3,9.9))
        self.assertFalse(valid(3,10.1))
        self.assertTrue(valid(4,10.3))

    def test_refresh(self):
        import 视觉识别.战斗状态条 as bar
        j=Mock()
        view=(None,0,0,[(8,105,130,42,52,'enemy',1.)])
        m=bar.Memory()
        with patch.object(bar,"digits85",side_effect=[(105,80),(105,71),(105,62)]),patch.object(bar,"bar",return_value=None):
            for t,mark in [(10,9.8),(10.2,10.1),(10.3,10.1)]:
                m.observe(view,4,t,{(4,8):mark},NS(journal=j))
        j.event.assert_called_once_with("疑似伤害飘字",target=8,platform=4)
        j.evidence85.assert_not_called()

    def test_stop(self):
        raw=Mock(down={'a'})
        raw.release.side_effect=raw.down.discard
        guard=NS(_kb=raw,_input_lock=threading.RLock(),_suspended={'pause'})
        finish=lambda:bot.PortalGuardKb.finish_inputs85(guard)
        self.assertTrue(finish())
        raw.release.assert_called_once_with('a')
        raw.release_all.assert_not_called()
        raw.down.add("left")
        raw.release.side_effect=None
        self.assertFalse(finish())
        guard._suspended.clear()
        raw.release_all.return_value=False
        self.assertFalse(finish())
