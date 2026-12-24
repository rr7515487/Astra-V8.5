
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import io, wave, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import 配置与维护.配置存储 as store
from 界面组件.声音提示 import tone, NOTES

class AstraTest(unittest.TestCase):
    def test_history(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"config.json"
            for n in range(15):
                store.save(p,{"n":n})
            self.assertEqual(len(store.history(p)),14)  # V3 默认保留全部配置备份
            self.assertEqual(store.read(store.history(p)[0]),{"n":13})
            store.save(p,store.read(store.history(p)[0]))
            self.assertEqual(store.read(p),{"n":13})

    def test_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"config.json"
            store.save(p,{"a":1})
            with patch("os.replace",side_effect=PermissionError),self.assertRaises(PermissionError):
                store.atomic(p,b"bad")
            self.assertEqual(store.read(p),{"a":1})

    def test_future(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"config.json"
            store.save(p,{"CFG_VER":99})
            with self.assertRaises(ValueError):
                store.read(p)

    def test_sound(self):
        self.assertEqual(len(set(map(tone,NOTES))),len(NOTES))
        for key in NOTES:
            with wave.open(io.BytesIO(tone(key))) as w:
                self.assertEqual(w.getnframes(),44100)

    def test_icon(self):
        with Image.open(Path(__file__).resolve().parents[1].joinpath("icon.ico")) as i:
            self.assertEqual(i.ico.sizes(),{(n,n) for n in (16,20,24,32,40,48,64,96,128,256)})
            for size in i.ico.sizes():
                self.assertEqual(i.ico.getimage(size).size,size)

    def test_start_stays_on_home(self):
        from unittest.mock import Mock
        from 主窗口与设置.启动与停止 import RunMixin
        from threading import Event
        ui = Mock()
        ui.vars = {"MINI_ON_START":(Mock(),), "RUN_MODE":(Mock(),)}
        ui.vars["RUN_MODE"][0].get.return_value = "本机"
        ui.v_dry.get.return_value = False
        ui.vars["MINI_ON_START"][0].get.return_value = True
        ui.v_minimize.get.return_value = True
        with patch("主窗口与设置.启动与停止.bot.REMOTE_HOST",""),patch("主窗口与设置.启动与停止.threading.Thread"),patch("主窗口与设置.启动与停止.bot.STOP_EVENT",Event()):
            RunMixin._launch_bot(ui)
        ui.show_home.assert_called_once()
        ui.root.after.assert_not_called()
        ui.root.iconify.assert_not_called()
        ui.show_mini.assert_not_called()

    def test_remote(self):
        from 连接与构建.远程连接 import RemoteKeyboard
        from unittest.mock import Mock
        link = Mock()
        kb = RemoteKeyboard(link)
        link.call.side_effect = OSError()
        kb.press("left")
        self.assertFalse(kb.down)
        link.call.side_effect = None
        kb.press("left")
        link.call.side_effect = OSError()
        kb.release("left")
        self.assertIn("left",kb.down)
        link.call.side_effect = None
        kb.release_all()
        self.assertFalse(kb.down)

    def test_patrol_scope(self):
        import 战斗与巡逻.核心运行 as bot
        from 地图与寻路.地图数据 import MapData
        from types import SimpleNamespace as N
        def floor(pid,x,y):
            return N(id=pid,x_min=x,x_max=x+100,surface_y_at=lambda at:y)
        md=object.__new__(MapData)
        md.platforms=[floor(4,110,100),floor(5,0,100),floor(6,0,45),floor(3,0,160)]
        st=N(pid=5,x=50,y=100,on_ladder=False,ok=True)
        m=object.__new__(bot.Motion)
        m.per=N(md=md,last_state=st)
        m._mob_result=(time.monotonic(),[(i,x,y,time.time(),0) for i,(x,y) in enumerate(
            [(55,100),(50,45),(50,160),(150,100),(105,100),(99,100)])])
        with patch.multiple(bot,MODE="platform",PATROL_STYLE="sweep",PLAT_ONLY_MOBS=True,PLAT_PLATFORM=5):
            self.assertEqual(m._async_mobs()[0],[(5,0),(49,0)])
            st.pid=3
            self.assertEqual(m._async_mobs(),([],[]))
            st.pid=5
            for mode,style,enabled in [("platform","full",True),("fixed","anchor",True),
                                        ("grab","sweep",True),("platform","anchor",False)]:
                with patch.multiple(bot,MODE=mode,PATROL_STYLE=style,PLAT_ONLY_MOBS=enabled):
                    self.assertEqual(len(m._async_mobs()[0]),6)

    def test_stale(self):
        import 战斗与巡逻.核心运行 as bot
        p = object.__new__(bot.Perception)
        p._athread = True
        p._alock = threading.Lock()
        p._snap = (1,None,None,None,time.monotonic()-1)
        self.assertIsNone(p.snapshot())
        p._snap = (2,None,None,None,time.monotonic())
        self.assertEqual(p.snapshot()[0],2)
