
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import time
import unittest
from unittest.mock import Mock
import numpy as np
from 界面组件.浮窗显示 import Monitor, Reader, draw


class HudTest(unittest.TestCase):
    def test_blank(self):
        self.assertEqual(Reader.__new__(Reader).read(np.zeros((768,1366,3),np.uint8)),{})

    def test_disconnect_and_switch(self):
        m = Monitor()
        m.reader = Mock()
        m.reader.read.return_value = {'name':'示例'}
        frame = object()
        for mode in ['preview','bot']:
            now = time.monotonic()
            m.poll(frame,mode,now)
            m.task.join(1)
            self.assertEqual(m.poll(frame,mode,now)['name'],'示例')
            self.assertFalse(m.poll(frame,mode,now-3))
            self.assertFalse(m.poll(None,mode,now))

    def test_map(self):
        role,face,location,bars = [Mock() for _ in range(4)]
        bars.winfo_width.return_value = 340
        for current,warn in [('魔法密林',True),('第3军营',False),(None,False)]:
            draw({'map':current},'第3军营',role,face,location,bars)
            self.assertEqual('⚠' in location.config.call_args.kwargs['text'],warn)
            self.assertIn('未知角色',role.config.call_args.kwargs['text'])
            self.assertEqual(bars.create_text.call_args.kwargs['text'],'未知')
