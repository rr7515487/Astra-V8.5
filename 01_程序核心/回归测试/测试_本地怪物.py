
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
import cv2
import numpy as np
import 战斗与巡逻.核心运行 as bot
from 视觉识别.本地怪物 import LocalMobs,read_frames
from pathlib import Path
import json


class MobFallbackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank=json.loads(Path("mobs/client/index.json").read_bytes())
        cls.frames=list(read_frames(Path("mobs"),"100100",cls.bank["100100"]))
        cls.map=SimpleNamespace(mobs=[{"id":100100}])

    def scene(self,img):
        bg=np.full((300,480,3),90,dtype=np.uint8)
        a=img[:,:,3:]/255
        bg[120:120+len(img),150:150+img.shape[1]]=img[:,:,:3]*a+90*(1-a)
        return cv2.imdecode(cv2.imencode(".jpg",bg,[1,95])[1],1)

    def test_multi_pose(self):
        det=LocalMobs(["100100"])
        for img in [self.frames[0],self.frames[1][:,::-1],self.frames[-1]]:
            f=self.scene(img)
            hits=det.detect(f)
            self.assertEqual([(h.mob_id,h.x,h.y) for h in hits],[("100100",150,120)])
            self.assertEqual(det.detect(f,[(130,100,240,190)]),[])

    def test_hybrid(self):
        detector=SimpleNamespace(mob_id_class={"10":0},detect=Mock(return_value=[]),last_player=123)
        d=bot._with_mob_templates(detector,self.map,lambda _:None)
        try:
            self.assertEqual(detector.mob_allow,set())
            self.assertEqual(d.last_player,123)
            f=self.scene(self.frames[0])
            hit=d.detect(f)
            self.assertEqual(len(hit),1)
            self.assertFalse(d.detect(np.zeros_like(f)))
            detector.detect.return_value=hit.copy()
            self.assertEqual(len(d.detect(f)),1)
        finally:
            d._worker.shutdown()

    def test_known_bypass(self):
        detector=SimpleNamespace(mob_id_class={"100100":0})
        self.assertIs(bot._with_mob_templates(detector,self.map),detector)

    def test_local_only(self):
        with patch.object(bot,"YOLO_MODEL",""):
            d=bot.make_mob_detector(self.map,lambda _:None)
            self.assertEqual(len(d.detect(self.scene(self.frames[1]))),1)
            self.assertIsNotNone(bot.make_mob_detector(SimpleNamespace(mobs=[{"id":9300386}]),lambda _:None))
            self.assertIsNone(bot.make_mob_detector(SimpleNamespace(mobs=[{"id":999999999}]),lambda _:None))

class MonsterSourceTests(unittest.TestCase):
    def test_barracks(self):
        md=SimpleNamespace(mobs=json.loads(Path('地图数据/101030112.json').read_bytes())['mobs'])
        known={'5150001':0,'6230602':1}
        y=SimpleNamespace(mob_id_class=known,last_player=123,last_drops=[456],detect=Mock(return_value=[]))
        with patch.object(bot,'MOB_SOURCE','cv'):
            d=bot._with_mob_templates(y,md,lambda _:None)
            try:
                self.assertEqual(d._tpl.loaded,set(known))
                self.assertEqual(y.mob_allow,set())
                d.detect(np.zeros((300,480,3),np.uint8))
                y.detect.assert_called_once()
                self.assertEqual((d.last_player,d.last_drops),(123,[456]))
            finally:
                d._worker.shutdown()

    def test_yolo_only(self):
        md=SimpleNamespace(mobs=[{'id':100100}])
        y=SimpleNamespace(mob_id_class={})
        with patch.object(bot,'MOB_SOURCE','yolo'):
            self.assertIs(bot._with_mob_templates(y,md,lambda _:None),y)
            self.assertIsNone(bot._with_mob_templates(None,md,lambda _:None))
        self.assertEqual(bot.mob_sources({'a','b'},{'a'},'auto'),({'a'},{'b'}))
