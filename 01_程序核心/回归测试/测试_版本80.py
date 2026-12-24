
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as N
from unittest.mock import patch,Mock
import 地图与寻路.平台分析 as platform63,视觉识别.神圣祈祷识别 as holy_symbol,战斗与巡逻.核心运行 as bot,战斗与巡逻.智能巡逻 as smart_patrol,配置与维护.启动体检 as astra_checks

class V80(unittest.TestCase):
    def sky(self):
        return platform63.preview(bot.MapData("地图库/200010300.json"))

    def test_stops(self):
        md=self.sky()
        self.assertEqual(platform63.stops(md,[1,5,7,1],[30,1,20,6]),([1,7,1],[30,20,6]))
        self.assertTrue(astra_checks.startup_platform_problem(md,"platform","full",1,route=[5,12]))
        self.assertFalse(astra_checks.startup_platform_problem(md,"platform","full",1,route=[1,5,7]))
        self.assertEqual(set(smart_patrol.Planner(md,[1,5,6,12],0).mem),{1,6})
    def test_config_order(self):
        seen=[]
        def abort(*a):
            seen.append(bot.PATROL_STYLE)
            raise RuntimeError("offline")
        with patch.multiple(bot,MODE="platform",PATROL_STYLE="anchor",PLAT_STYLE="full",MapData=abort,SKILLS=[]):
            with self.assertRaisesRegex(RuntimeError,"offline"):bot.Bot(True)
        self.assertEqual(seen,["full"])
    def test_zone(self):
        z=holy_symbol.Zone(300,0,300,200)
        p=N(id=1,x_min=0,x_max=600,surface_y_at=lambda x:0)
        st=N(pid=1,ok=True,on_ladder=False,x=70,y=0,platform=p)
        g=N(path=lambda *a,**k:[],ph={"walk":100})
        eta=lambda:holy_symbol.return_seconds(g,st,N(platforms=[p]),z,{},32)
        self.assertAlmostEqual(eta(),2.3)
        st.x=300
        self.assertEqual(eta(),0)


    def test_idle(self):
        from 战斗与巡逻.稳定性 import Watch
        w=Watch()
        results=[w.tick(1,t,t%8!=7,None) for t in range(30)]
        self.assertTrue(results[10])
        self.assertFalse(results[15] or results[16])
        self.assertTrue(results[17])
        self.assertFalse(w.tick(None,30,False,None))
        self.assertFalse(w.tick(1,31,True,None))

    def test_aux(self):
        plan=smart_patrol.Planner(self.sky(),[1,5,6,7,12],0)
        plan.left64=None
        plan.back64=lambda i,j:1
        plan.mem[6].update(18,[100,110,120,140],100)
        plan.mem[1].update(20,[],100)
        probe=lambda:plan.watch.probe(plan,1,20,lambda i:1)
        self.assertIsNone(probe())
        plan.confirmed_empty={1}
        self.assertEqual(probe(),6)
        plan.left64=8
        self.assertIsNone(probe())
        plan.left64=None
        plan.watch.visits[6]=19
        self.assertIsNone(probe())
        plan.watch.visits.clear()
        plan.back64=lambda i,j:None
        self.assertIsNone(probe())

    def test_scan(self):
        import 战斗与巡逻.站位补扫 as station80
        b=N()
        for i in range(3):note=station80.scout(b).note(1,100,i,False,False)
        self.assertEqual(note,"行走无进展")
        self.assertFalse(station80.scout(b).ready(1,100,3))
        self.assertTrue(station80.scout(b).ready(1,-100,3))
        station80.scout(b).clear(1)
        self.assertTrue(station80.scout(b).ready(1,100,3))


    def test_identity_guard(self):
        import 视觉识别.目标身份 as identity71,numpy as np
        r=Mock()
        r.check.return_value={"found":True}
        x=identity71.Identity()
        x.resolve=Mock(return_value={"found":False})
        run=lambda age:x.verified(np.zeros((100,120,3)),None,None,None,None,10,{},False,r,age)
        self.assertFalse(run(.4)["found"])
        self.assertTrue(run(.1)["found"])
        x.resolve.return_value={"found":False,"reason":"候选冲突"}
        self.assertFalse(run(.1)["found"])
        r.check.assert_called_once()

    def test_denominators(self):
        from 战斗与巡逻.稳定性 import sample_role
        s=N(b=N(),quality={})
        m=N(_direct_player_frame=(1,None,dict(found=True)))
        for now in [1.,1.1,1.5,1.7]:
            sample_role(s,m,now,"观察",.1)
        self.assertEqual([s.quality[k] for k in ("人物采样次数","人物新鲜次数","人物确认","最长无直接确认秒")],[4,2,1,.2])

    def test_save_deferred(self):
        import 主窗口与设置.主窗口 as app,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"cfg.json"
            ui=N(mode="bot",_reload_templates=Mock(),hold60={},collect_config=lambda:dict(PLAT_STYLE="full"),apply_config=Mock())
            with patch.object(app,"CONFIG_PATH",str(path)),patch("界面组件.界面框架60.baseline"):
                app.App.save_config(ui,quiet=True)
                ui.apply_config.assert_not_called()
                self.assertTrue(ui._deferred80)
                self.assertEqual(app.astra_store.read(path)["PLAT_STYLE"],"full")
                ui.mode="idle"
                app.App.save_config(ui,quiet=True)
                ui.apply_config.assert_called_once()


    def test_name_noise(self):
        from 地图与寻路.移动分析 import MapCheck
        for name,warning in [("测试岛II雾",False),("测试岛Ⅲ",True),("测试岛Ⅰ",True),
                             ("测试岛",False),("另一个岛Ⅱ",True),("测试岛II谷",True)]:
            with patch("地图与寻路.地图名称._load",return_value={"1":"测试岛Ⅱ谷"}):
                c=MapCheck()
                for t in range(1,5):
                    result=c.update(("preview","1"),"测试岛Ⅱ",name,t,t)
                self.assertEqual(bool(result),warning,name)
    def test_report(self):
        import 数据与分析.运行报告 as astra_report
        d=dict(counts={},times={},platforms={},events=[],launches={},seconds=12,id="test",key=["id"],done=True,
               quality={"人物采样次数":4,"人物新鲜次数":2,"人物帧":1,"人物确认":1})
        report=str(astra_report.report(d))
        self.assertIn("覆盖 50.0%",report)
        self.assertIn("确认率 100.0%",report)

    def test_scout_cooldown(self):
        import 战斗与巡逻.站位补扫 as station80
        b=Mock(_scout80=station80.Scout())
        b.motion.read.return_value=N(ok=True,pid=1,on_ladder=False,x=30)
        b.motion.walk_to_x.return_value=False
        b.motion.route_station_empty.return_value=False
        timer=Mock()
        timer.monotonic.return_value=10.
        for i in range(7):
            out=station80.review_ends(b,N(x=30),None,1,(0,100),set(),station80.scout(b),True,True,True,lambda _:False,timer,Mock())
        self.assertTrue(out)
        self.assertEqual(b.motion.walk_to_x.call_count,6)
