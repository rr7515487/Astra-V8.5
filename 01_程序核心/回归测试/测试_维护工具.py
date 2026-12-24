"""Read-only regression for V2.3.1 maintenance."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from pathlib import Path
from 数据与分析.职业目录 import JOBS
from 数据与分析.职业预设 import ATTACKS, make_preset, merge_preset
from 地图与寻路.地图名称 import display_map_name, map_list_label

class MaintenanceTests(unittest.TestCase):
    def test_map_names_keep_the_exact_ids(self):
        examples={"000030000":"蘑菇村东入口","000040000":"蜗牛打猎场Ⅰ",
                  "000040001":"蜗牛打猎场Ⅱ","000040002":"蜗牛打猎场Ⅲ",
                  "000050000":"岔道（通往南港和彩虹村）","001000000":"彩虹村西郊平原"}
        for mid,name in examples.items():
            self.assertEqual(display_map_name(mid),name)
            self.assertTrue(map_list_label(mid).startswith(f"{name}　({mid})"))
        self.assertEqual(map_list_label("123456789"),"123456789")
        self.assertTrue(map_list_label("000040000","我的本地地图").startswith("我的本地地图"))
        self.assertEqual(display_map_name("101030112"),"第3军营")

    def test_active_presets_cover_every_job_without_guessing_keys(self):
        self.assertEqual(set(ATTACKS),{j.key for j in JOBS})
        for job in ATTACKS:
            rows=make_preset(job)
            self.assertGreater(len(rows),0)
            self.assertEqual(len({s["cn_id"] for s in rows}),len(rows))
            self.assertTrue(all(not s["key"] and s["rx"]>0 and s["cn_lv"]>0 for s in rows))

    def test_merge_preserves_handmade_settings(self):
        manual={"name":"双弹射击(估)","key":"x","rx":317,"wait":0}
        renamed={"name":"我改过名字的投弹","cn_id":5201002,"key":"v"}
        before=[manual,renamed]
        after,added=merge_preset(before,make_preset("cn.pirate.gun.2"))
        self.assertEqual((after,added),(before,0))
        self.assertIs(after[0],manual)
        preset=make_preset("cn.warrior.blade.3")
        self.assertEqual(merge_preset(preset,preset),(preset,0))


    def test_mode_station_errors_before_start(self):
        from types import SimpleNamespace
        from 配置与维护.启动体检 import startup_platform_problem as check
        md=SimpleNamespace(platforms=[SimpleNamespace(id=i) for i in range(1,9)])
        self.assertIn("P9",check(md,"grab","anchor",5,9))
        self.assertEqual(check(md,"grab","anchor",5,""),"")
        self.assertIn("P9",check(md,"fixed","anchor",9))
        self.assertEqual(check(md,"platform","anchor",5,patrol=4),"")
        self.assertTrue(check(md,"platform","anchor",5,patrol=None))
        self.assertIn("P9",check(md,"platform","full",5,route=[1,9]))
        self.assertEqual(check(md,"platform","full",5,route=[]),"")


    def test_face_warns_only_from_recent_post_cast_frame_before_turn(self):
        from types import SimpleNamespace as N
        from unittest.mock import patch
        import 战斗与巡逻.核心运行 as bot, time
        m=bot.Motion.__new__(bot.Motion)
        m.kb=N(history=[])
        m._cast_t=time.time()
        m._cast_clock=time.monotonic()-.25
        m._cast=(m._cast_t,"left","d")
        with patch.multiple(bot,MOB_BACKEND="yolo",PLAYER_BY_YOLO=True),patch.object(bot,'log_throttled') as log:
            m._cast_facing_sample=(m._cast_clock-.05,"right")
            self.assertFalse(m._facing_wrong_after_cast())
            m._cast_facing_sample=(m._cast_clock+.21,"right")
            m.kb.history=[(m._cast_t+.05,"点","right")]
            self.assertFalse(m._facing_wrong_after_cast())
            m.kb.history=[]
            m._cast=(m._cast_t,"left","d")
            self.assertTrue(m._facing_wrong_after_cast())
            self.assertEqual(log.call_count,1)


    def test_startup_main_uses_one_interface_by_default(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        import 主窗口与设置.主窗口 as app,sys
        for args,optional in ((["主窗口与设置/主窗口.py"],False),(["主窗口与设置/主窗口.py","--workbench"],False),
                              (["主窗口与设置/主窗口.py","--workbench","--classic"],False)):
            root=Mock()
            desktop=SimpleNamespace(attach=Mock())
            with patch.object(sys,"argv",args),patch.object(sys,"platform","offline_test"), \
                    patch.object(app.tk,"Tk",return_value=root),patch.object(app,"App"), \
                    patch.object(app.threading,"Thread"),patch.object(app.bot,"_CONFIG_ERROR",None), \
                    patch.dict(sys.modules,{"astra_desktop":desktop}):
                app.main()
            self.assertNotIn("_qt_owner",vars(root))
            self.assertEqual(root.withdraw.called,optional)
            self.assertEqual(desktop.attach.called,optional)
            root.mainloop.assert_called_once()

    def test_auto_route_audit_matches_deduped_runtime(self):
        import 配置与维护.启动体检 as astra_checks
        from 地图与寻路.地图数据 import MapData
        md=MapData("地图数据/101030112.json")
        auto=astra_checks.audit(md,[])
        self.assertFalse(any("重复站点" in line for line in auto),auto)
        self.assertTrue(any("重复站点" in line for line in astra_checks.audit(md,[1,1,6])))


    def test_wall_reacquire_is_bounded_and_never_moves_off_ledge(self):
        from types import SimpleNamespace as N
        from 战斗与巡逻.巡逻证据 import WallReacquire,wall_reacquire_band
        p=N(id=4,x_min=-329,x_max=-20)
        s=N(ok=True,on_ladder=False,pid=4,x=-327,y=-406,scroll_trusted=True)
        self.assertEqual(wall_reacquire_band(p,'right'),(-249,(-264,-234)))
        self.assertEqual(wall_reacquire_band(p,'left'),(-100,(-115,-85)))
        r=WallReacquire()
        check=lambda t,wall=("left",),lost=True,capture=None: r.direction(s,p,wall,t if capture is None else capture,t,lost)
        self.assertIsNone(check(1.0))
        self.assertIsNone(check(1.4))
        self.assertEqual(check(1.65),"right")
        self.assertIsNone(check(2.0,capture=1.0))
        self.assertIsNone(check(2.4))
        self.assertEqual(check(3.1),"right")
        self.assertIsNone(check(4))
        self.assertIsNone(check(4.75))
        self.assertIsNone(check(5,lost=False))
        self.assertIsNone(check(5.4,wall=("right",)))
        self.assertIsNone(check(6.1,wall=("right",)))
        s.x=-22
        s.scroll_trusted=False
        self.assertIsNone(check(7,wall=("right",)))
        s.scroll_trusted=True
        self.assertIsNone(check(7.2,wall=("right",)))
        self.assertEqual(check(7.9,wall=("right",)),"left")

    def test_patrol_wait_and_connection_labels_are_not_misleading(self):
        from 战斗与巡逻.巡逻证据 import Gaps
        from unittest.mock import patch
        from 战斗与巡逻.核心运行 import input_delay_label
        out=[]
        g=Gaps()
        with patch('战斗与巡逻.巡逻证据.time.monotonic',side_effect=[1,3.39,12.33]):
            g.submit('a',False,out.append,2.3)
            g.submit('a',False,out.append,2.3)
            g.note('人物定位丢失')
            g.submit('a',False,out.append,2.3)
        self.assertEqual(len(out),1)
        self.assertIn('6.64',out[0])
        self.assertIn('人物定位丢失',out[0])
        self.assertIn('本机',input_delay_label(''))
        self.assertIn('双机',input_delay_label('192.0.2.1'))


    def test_big_skill_uses_health_safety_when_enabled(self):
        from types import SimpleNamespace as N
        from unittest.mock import patch
        import 战斗与巡逻.核心运行 as bot
        skills=[{"key":"a","wait":2.3},{"key":"d","wait":.8}]
        with patch.multiple(bot,SKILLS=skills,USE_HP_CHECK=True,ATTACK_HP_MIN=.70):
            self.assertFalse(bot.big_attack_health_ok(N(hp=.65,bars_valid=True),"a"))
            self.assertFalse(bot.big_attack_health_ok(N(hp=1,bars_valid=False),"a"))
            self.assertFalse(bot.big_attack_health_ok(None,"a"))
            self.assertTrue(bot.big_attack_health_ok(N(hp=.9,bars_valid=True),"a"))
            self.assertTrue(bot.big_attack_health_ok(N(hp=.65,bars_valid=True),"d"))
        with patch.multiple(bot,SKILLS=skills,USE_HP_CHECK=False):
            self.assertTrue(bot.big_attack_health_ok(None,"a"))

    def test_startup_bats(self):
        root=Path(__file__).resolve().parent.parent
        self.assertNotIn("--workbench",(root/"5_開啟介面.bat").read_text(encoding="utf8"))
        self.assertFalse((root/"5_開啟工作台.bat").exists())

if __name__=="__main__":
    unittest.main(verbosity=2)
