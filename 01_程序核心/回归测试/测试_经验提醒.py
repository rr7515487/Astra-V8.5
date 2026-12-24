
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import 配置与维护.启动体检 as astra_checks, 主窗口与设置.统计页面 as app_stats, 战斗与巡逻.核心运行 as bot
from 视觉识别.经验识别 import ExpStats


class ExpAlert(unittest.TestCase):
    def test_pause_and_rearm(self):
        m = NS(log=Mock())
        for t in range(121):
            self.assertIsNone(astra_checks.progress(m, 10, t))
        astra_checks.progress(m, None, 121)
        for t in range(421,481):
            self.assertIsNone(astra_checks.progress(m, 10, t))
        self.assertIn("180 秒",astra_checks.progress(m,10,481))
        for t in range(482,690):
            self.assertIsNone(astra_checks.progress(m,10,t))
        astra_checks.progress(m,11,690)
        self.assertEqual(m._progress[1],0)
        for t in range(691,810):
            self.assertIsNone(astra_checks.progress(m,11,t,120))
        self.assertTrue(astra_checks.progress(m,11,810,120))
        astra_checks.progress(m,11,811,0)
        self.assertIsNone(m._progress)

    def test_ui(self):
        a=Mock(mode="bot",_dry=False,exp_stats=ExpStats(),_exp_log_t=10000)
        m=NS(log=Mock(),paused=False)
        a.bot_obj=NS(motion=m,md=NS(id=101030112))
        with patch.object(bot,"EXP_STALL_SEC",3),patch.object(bot,"alert_beep") as beep, \
             patch.object(bot,"record_event") as record,patch.object(bot,"STOP_EVENT") as stop, \
             patch.object(app_stats.astra_history,"sample"),patch("time.monotonic") as clock:
            stop.is_set.return_value=False
            for t in range(10,25):
                a.last_arrival=clock.return_value=t
                a._exp_next=0
                m.lie_active=12<=t<=14
                m.paused=16<=t<=18
                a._exp_result=NS(t=t,ok=t!=20,exp=42,pct=10)
                app_stats.StatsMixin._update_exp(a)
                if t<23:beep.assert_not_called()
            beep.assert_called_once_with(2)
            record.assert_called_once()
            self.assertIn("零增长",m._pending_alarm)
