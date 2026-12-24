
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import sys
import unittest
from unittest.mock import Mock, patch
import wave
import numpy as np
import 界面组件.语音提醒 as va
import 战斗与巡逻.核心运行 as bot

class Speech62(unittest.TestCase):
    def setUp(self):
        self.sound=Mock(SND_FILENAME=1,SND_ASYNC=2,SND_NODEFAULT=4)
        self.fallback=Mock()
        for p in (patch.dict(sys.modules,winsound=self.sound),patch.dict(va._last,clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def test_bundled_clips(self):
        for event in va.OPTIONS:
            with wave.open(str(va.FOLDER/(event+'.wav')),'rb') as f:
                self.assertEqual(f.getsampwidth(),2)
                self.assertTrue(0.5<f.getnframes()/f.getframerate()<6)
                samples=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2')
                self.assertGreater(float(samples.std()),100)

    def test_priority(self):
        with patch.object(va.time,'monotonic',return_value=500) as now:
            for name in ('boss','boss','lie','flower','lost','lie'):
                va.play(name,self.fallback)
            self.assertEqual(self.sound.PlaySound.call_count,2)
            self.assertTrue(self.sound.PlaySound.call_args.args[0].endswith('lie.wav'))
            now.return_value=511
            va.play('lie',self.fallback)
            self.assertEqual(self.sound.PlaySound.call_count,3)

    def test_failure(self):
        self.sound.PlaySound.side_effect=RuntimeError()
        va.play('lie',self.fallback)
        self.fallback.assert_called_once_with(2)

    def test_user_options(self):
        with patch.multiple(bot,VOICE62_LIE=False,VOICE62_BOSS=True,VOICE62_FLOWER=False,alert_beep=self.fallback):
            bot.announce62('lie',4)
            bot.boss_alert62(2)
            bot.announce62('flower')
        self.fallback.assert_called_once_with(4)
        self.sound.PlaySound.assert_called_once()
        self.assertTrue(self.sound.PlaySound.call_args.args[0].endswith('boss.wav'))
