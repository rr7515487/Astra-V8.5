
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import 界面组件.迷你面板 as m

class MiniTests(unittest.TestCase):
    moon=(1,22,'Moonlight.exe','A - Moonlight')
    uu=(3,44,'GameViewer.exe','龙骑')
    def test_windows(self):
        rows=[self.moon,self.uu,(2,1,'Moonlight.exe','Moonlight'),(4,2,'GameViewer.exe','网易UU远程')]
        self.assertEqual([r for k,r in m.sessions(rows)],rows[:2])

    def test_pause(self):
        app=Mock()
        motion=app.bot_obj.motion
        motion.paused=False
        app.toggle_pause.side_effect=lambda:setattr(motion,'paused',True)
        with patch.object(m.rf,'windows',return_value=[self.moon]),patch.object(m.rf,'bring') as bring:
            def check(label):
                self.assertTrue(motion.paused)
                motion.kb.release_all.assert_called()
                return '已前置'
            bring.side_effect=check
            m.request(app,self.uu)
            app.toggle_pause.assert_not_called()
            m.request(app,self.moon)
            m.request(app,self.moon)
            app.toggle_pause.assert_called_once()
            self.assertEqual(bring.call_count,2)
