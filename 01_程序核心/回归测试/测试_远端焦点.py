
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
import 连接与构建.远端焦点 as rf
from types import SimpleNamespace as NS
from unittest.mock import patch
class TestFocus(unittest.TestCase):
    def test_select(self):
        a=(1,3,"Moonlight.exe","A - Moonlight")
        b=(2,4,"Moonlight.exe","Moonlight")
        c=(3,5,"uuRemote.exe","UU 远程 - A")
        self.assertEqual(rf.choose(rf.AUTO,[a,b,c]),a)
        self.assertEqual(rf.choose(rf.label(c),[a,b,c]),c)
        self.assertIsNone(rf.choose(rf.AUTO,[b,c]))
        self.assertIsNone(rf.choose(rf.AUTO,[a,a]))
        self.assertIsNone(rf.choose(rf.OFF,[a]))
    def test_guard(self):
        m=NS(lie_active=True)
        self.assertTrue(rf.eligible("测谎",True,m))
        self.assertFalse(rf.eligible("出图",True,m))
        self.assertFalse(rf.eligible("测谎",False,m))
        m.lie_active=False
        self.assertFalse(rf.eligible("测谎",True,m))
    def test_minimized(self):
        import win32gui,win32process
        a=(1,3,"Moonlight.exe","A - Moonlight")
        with patch.object(rf,"windows",return_value=[a]),patch.object(win32process,"GetWindowThreadProcessId",return_value=(0,3)),patch.object(win32gui,"GetWindowText",return_value=a[3]),patch.object(win32gui,"GetForegroundWindow",side_effect=[2,1]),patch.object(win32gui,"IsIconic",return_value=True),patch.object(win32gui,"ShowWindow") as show,patch.object(win32gui,"SetForegroundWindow") as front:
            self.assertIn("已前置",rf.bring(rf.AUTO))
            show.assert_called_once()
            front.assert_called_once_with(1)

    def test_uu(self):
        main=(1,1,"GameViewer.exe","网易UU远程")
        stats=(2,1,"GameViewer.exe","GameViewer")
        live=(3,1,"GameViewer.exe","龙骑")
        other=(4,1,"GameViewer.exe","另一台")
        rows=[main,stats,(5,2,"chrome.exe","龙骑")]
        self.assertIsNone(rf.choose(rf.UU,rows))
        self.assertEqual(rf.choose(rf.UU,rows+[live]),live)
        self.assertIsNone(rf.choose(rf.UU,[live,other]))
        self.assertEqual(rf.choose(rf.label(live),[live,other]),live)

    def test_once(self):
        m=NS(lie_count=1)
        self.assertTrue(rf.first_alert(m))
        self.assertFalse(rf.first_alert(m))
        m.lie_count+=1
        self.assertTrue(rf.first_alert(m))
        self.assertTrue(rf.first_alert(NS(lie_count=1)))
