"""R3 offline failure injection. No real devices or network."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import numpy as np
import onnxruntime as ort
from 视觉识别.模型检测 import YoloDetector
from 连接与构建 import 远程连接 as remote
from 配置与维护 import 运行状态 as life
from 主窗口与设置.统计页面 import LogWriter85, StatsMixin
from 主窗口与设置.启动与停止 import _current85


class R3(unittest.TestCase):
    def setUp(self):
        self.release = threading.Event()
        self.frame = np.zeros((1, 3, 8, 8), np.float32)
        self.cpu = NS(get_inputs=lambda:[NS(name='x')],
                      get_providers=lambda:['CPUExecutionProvider'],
                      run=lambda *_:[42])
        self.build = patch.object(ort, 'InferenceSession', return_value=self.cpu)
        self.factory = self.build.start()
        self.det = det = YoloDetector.__new__(YoloDetector)
        det._infer_lock = threading.Lock()
        det._sess = NS(run=lambda *_:[1])
        det._in, det.on_gpu = 'x', True
        det._mk = ('offline', None, None)
        det.INFER_TIMEOUT = .15

    def tearDown(self):
        self.release.set()
        for attr in ('_gpu_worker85','_cpu_worker85'):
            worker = getattr(self.det, attr, None)
            if worker:
                worker.retire()
        self.build.stop()
        for t in life.outstanding85():
            t.join(1)
            self.assertFalse(t.is_alive(), t.name)

    def infer(self):
        return self.det._run_guarded(self.frame)

    def test_lock(self):
        with self.det._infer_lock:
            start = time.monotonic()
            self.assertRaises(TimeoutError, self.infer)
            self.assertLess(time.monotonic()-start, .6)
        self.assertEqual(self.infer(), 1)
        self.factory.assert_not_called()

    def test_remaining(self):
        with patch.object(self.det, '_run_serial', return_value=1) as run:
            self.det._infer_lock.acquire()
            timer = threading.Timer(.05, self.det._infer_lock.release)
            timer.start()
            self.infer()
            timer.join()
            self.assertLess(run.call_args.args[-1]-time.perf_counter(), .12)

    def test_gpu_late(self):
        self.det._sess.run = lambda *_:[self.release.wait(2)]
        self.assertRaises(RuntimeError, self.infer)
        self.assertTrue(life.outstanding85())
        self.release.set()
        self.assertEqual(self.infer(), 42)
        self.assertFalse(self.det.on_gpu)
        self.assertEqual(self.factory.call_args.kwargs['providers'], ['CPUExecutionProvider'])

    def test_cpu_late(self):
        self.det.on_gpu = False
        self.det._sess.run = lambda *_:[self.release.wait(2)]
        self.assertRaises(RuntimeError, self.infer)
        self.assertRaises(RuntimeError, self.infer)
        self.factory.assert_not_called()
        self.release.set()
        self.det._late_cpu85.join(1)
        self.assertEqual(self.infer(), 42)

    def test_build_busy(self):
        self.det._hung = True
        self.factory.side_effect = lambda *a,**k:self.release.wait(2) and self.cpu
        for _ in range(2):
            self.assertRaises(RuntimeError, self.infer)
        self.factory.assert_called_once()
        self.release.set()
        self.assertEqual(self.infer(), 42)
        self.factory.assert_called_once()

    def test_invalid_provider(self):
        self.det._hung = True
        old = self.det._sess
        self.cpu.get_providers = lambda:['DmlExecutionProvider']
        self.assertRaises(RuntimeError, self.infer)
        self.assertIs(old,self.det._sess)
        self.assertTrue(self.det._hung)

    def test_failed_build(self):
        self.det._hung = True
        self.factory.side_effect = OSError()
        self.assertRaises(RuntimeError, self.infer)
        self.factory.side_effect = None
        self.assertEqual(self.infer(), 42)

    def test_consecutive(self):
        self.det._sess.run = Mock(side_effect=ValueError())
        for _ in range(3):
            self.assertRaises(ValueError, self.infer)
        self.assertEqual(self.infer(),42)

    def test_cancel(self):
        link = remote.RemoteLink('127.0.0.1', 18888, 'offline123456', lambda *_:None)
        self.addCleanup(link.close)
        entered = threading.Event()
        sock = Mock()
        sock.connect.side_effect = lambda *_:(entered.set(),self.release.wait(2))
        sock.shutdown.side_effect = lambda *_:self.release.set()
        errors = []
        def dial():
            try:
                link._dial(None,1)
            except Exception as exc:
                errors.append(exc)
        with patch.object(remote.socket,'socket',return_value=sock):
            thread = life.launch85(threading.Thread(target=dial))
            self.assertTrue(entered.wait(1))
            link.close()
            thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertTrue(errors)
        self.assertFalse(link._connecting)
        self.assertIsNone(link.sock)
        link._heartbeat.join(1)
        self.assertFalse(link._heartbeat.is_alive())

    def test_old_link(self):
        current = Mock()
        with patch.object(remote,'_link',current):
            remote.disconnect(expected=Mock())
            self.assertIs(remote._link,current)
            current.close.assert_not_called()

    def test_epoch(self):
        ui = NS(_source_epoch=2)
        self.assertFalse(_current85(ui,1))
        self.assertTrue(_current85(ui,2))
        ui._closing = True
        self.assertFalse(_current85(ui,2))

    def test_sweep(self):
        owner = NS(_storage85=NS(due=0,sweep=Mock(side_effect=OSError())))
        writer = LogWriter85(owner)
        writer._write = Mock()
        writer.submit([1])
        writer.submit([2])
        writer.stop()
        writer.thread.join(1)
        self.assertFalse(writer.thread.is_alive())
        self.assertEqual(writer.done,2)
        self.assertGreaterEqual(writer.errors,3)

    def test_drain(self):
        writer = LogWriter85(NS())
        writer._write = Mock(side_effect=lambda b:self.release.wait(2))
        writer.submit([1])
        ui = NS(_writer85=writer,root=Mock(),log_q=Mock(rejected=0),
                _dispatch85=Mock(),_log_status85=lambda:'pending')
        self.assertFalse(StatsMixin._finish_logs85(ui))
        self.release.set()
        writer.thread.join(1)
        self.assertTrue(StatsMixin._finish_logs85(ui))
        self.assertTrue(ui._logs_complete85)

    def test_log_failure(self):
        ui = NS(root=Mock(),log_q=Mock(rejected=1),_dispatch85=Mock(),_log_status85=lambda:'failed')
        with patch('tkinter.messagebox.showwarning') as warn:
            for _ in range(2):
                self.assertTrue(StatsMixin._finish_logs85(ui))
            warn.assert_called_once()
        self.assertFalse(ui._logs_complete85)

    def test_close_error(self):
        ui = NS(log=Mock(side_effect=OSError()))
        life.close_step85(ui,'first',Mock(side_effect=ValueError()))
        last = Mock()
        life.close_step85(ui,'last',last)
        last.assert_called_once()
        self.assertEqual(ui._close_errors85,[('first','ValueError')])

    def test_clock(self):
        with patch.object(life.time,'time',return_value=-10), patch.object(life.time,'monotonic',return_value=8):
            self.assertEqual(life.duration85(NS(_session_mono85=3,session_start=123)),5)
            self.assertEqual(life.duration85(NS(session_start=123)),0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
