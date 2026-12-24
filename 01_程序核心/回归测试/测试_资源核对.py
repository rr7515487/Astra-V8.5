
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,json
from pathlib import Path
from contextlib import closing
import 数据与分析.国服数据 as cn_data,地图与寻路.寻路层 as nav,战斗与巡逻.核心运行 as bot,配置与维护.资源核对 as resource61
from 视觉识别.本地怪物 import LocalMobs,read_frames
import numpy as np


class Update61(unittest.TestCase):
    def test_levels(self):
        d=json.loads(Path('资源核对61/delta.json').read_bytes())
        with closing(cn_data.connect()) as db:
            for sid,lv,old,new in d['skills']:
                row=db.execute('select lt_x,lt_y,rb_x,rb_y,duration from levels where id=? and lv=?',(sid,lv)).fetchone()
                self.assertEqual(list(row),new)
        self.assertEqual(cn_data.flower(22),(300,200,96))

    def test_geometry(self):
        for folder in ('地图库','地图数据'):
            md=bot.MapData(folder+'/211041100.json')
            self.assertEqual([p.x_min for p in md.platforms],[-1210,3010,-1120,-50,1760,410,680,-850,1850,1165,-175])
            g=nav.NavGraph(md,bot.physics(md),bot.EXIT_ABOVE)
            for p in (4,11):
                self.assertIn(('L',8),[e.to for e in g.edges['P',p]])
                self.assertIn(('P',p),[e.to for e in g.edges['L',8]])

    def test_report(self):
        d=json.loads(Path('资源核对61/verified.json').read_bytes())
        self.assertIn('技能等级差异 0',resource61.report(d))
        self.assertFalse(d['errors'] or d['geometry'] or d['ropes'])
        self.assertEqual(len(d['candidates']),15)

    def test_native(self):
        base=Path('mobs')
        index=json.loads((base/'client/index.json').read_bytes())
        for mid in ('7130000','8220000'):
            det=LocalMobs([mid])
            for img in read_frames(base,mid,index[mid]):
                frame=np.full((360,540,3),105,np.uint8)
                h,w=img.shape[:2]
                frame[60:60+h,90:90+w]=np.where(img[:,:,3:]>127,img[:,:,:3],105)
                self.assertTrue(any(hit.mob_id==mid for hit in det.detect(frame)),(mid,w,h))
