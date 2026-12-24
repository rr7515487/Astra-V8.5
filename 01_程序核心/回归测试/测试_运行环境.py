
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
import threading
from unittest.mock import patch, Mock
import 界面组件.预览性能 as perf62
import 战斗与巡逻.核心运行 as bot


class Runtime62(unittest.TestCase):
    def test_limits(self):
        o = dict(fps=30,target="home")
        self.assertEqual(perf62.cadence(o, True), 30)
        o.update(target="mini")
        self.assertEqual(perf62.cadence(o, True), 10)
        self.assertEqual(perf62.cadence(o, False), 30)
        o.update(mini_topo=True)
        self.assertEqual(perf62.cadence(o, True), 5)
        o.update(visible=False)
        self.assertEqual(perf62.cadence(o, True), 2)

    def test_p95_expiry(self):
        m=perf62.Metrics()
        with patch("界面组件.预览性能.time.monotonic",return_value=10):
            for i in range(1,101):
                m.add("frame",i)
            self.assertIn("50.5 / 95.0 / 100.0",m.report())
        with patch("界面组件.预览性能.time.monotonic",return_value=71):
            self.assertNotIn("frame",m.report())

    def test_capacity(self):
        m=perf62.Metrics()
        def work():
            for i in range(10000):
                m.add("worker",i)
                if i%200==0:
                    m.report()
        threads=[threading.Thread(target=work) for _ in range(4)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(len(m.rows["worker"]),600)

    def test_wake(self):
        p=object.__new__(bot.Perception)
        p._frame_ready=threading.Condition()
        p._athread=object()
        p._snap=None
        p._fps=1
        p._seen=1
        p.grabber=Mock()
        entered=threading.Event()
        def wait(seq):
            with p._frame_ready:
                entered.set()
                p._frame_ready.wait(2)
        p.wait_frame=wait
        p.snapshot=lambda:None
        with patch.object(bot,"STOP_EVENT",threading.Event()):
            t=threading.Thread(target=p.read)
            t.start()
            self.assertTrue(entered.wait(1))
            p.stop_async()
            t.join(.5)
            self.assertFalse(t.is_alive())
            self.assertIsNone(p.frame)
            p.grabber.close.assert_called_once()

    def test_no_clobber(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import 配置与维护.资源安全 as safe_assets
        from client_export_toolkit import export_guard
        for module in (safe_assets,export_guard):
            with TemporaryDirectory() as d:
                src,dst=Path(d)/"stage",Path(d)/"published"
                src.write_bytes(b"new")
                dst.write_bytes(b"original")
                with self.assertRaises(FileExistsError):
                    module._publish_new(src,dst)
                self.assertEqual(dst.read_bytes(),b"original")
