"""M3.2 data contracts, offline only."""
from pathlib import Path
import sys
import unittest
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from 离线验证.移动验收85 import fixture, refresh
from mobile85.bridge import capture
from mobile85.gateway import Gateway
from 地图与寻路.移动分析 import MapCheck


class M32(unittest.TestCase):
    def setUp(self):
        u=self.ui=fixture()
        u.md=u.bot_obj.md
        self.data=dict(map='冰面 II',HP=(.5,'50/100  50.0%'),MP=(.2,'20/100  20.0%'),
                       EXP=(.1,'100  10.00%'),_stamp60=time.monotonic(),name='private')
        self.tag()

    def tag(self):
        u=self.ui
        u._mobile_hud32=((u.mode,True,u._source_epoch,str(u.md.id)),u._status85,u.md.name,self.data)

    def row(self):
        return capture(self.ui,time.monotonic())

    def test_preview(self):
        self.ui.mode='preview'
        self.ui.last_arrival=time.monotonic()
        self.tag()
        r=self.row()
        self.assertEqual((r['observed'],r['platform'],r['currentExp']),('冰面 II','3','100  10.00%'))
        self.assertNotIn('xp',r)
        self.assertNotIn('private',str(r))

    def test_mismatch(self):
        guard=MapCheck()
        t=time.monotonic()
        for i in range(3):
            warning=guard.update(self.ui._mobile_hud32[0],'冰面 II','山谷',t-.3+i*.1,t)
        self.assertTrue(warning)
        self.data.update(map='山谷',checked60=True)
        r=self.row()
        self.assertEqual((r['observed'],r['configured'],r['mismatch'],r['platform']),('山谷','冰面 II',True,None))

    def test_unknown(self):
        self.data.pop('map')
        self.assertIsNone(self.row()['observed'])

    def test_old_source(self):
        self.ui.md.id=100
        self.assertIsNone(self.row()['hp'])

    def test_old_session(self):
        self.ui._mobile_hud32=(self.ui._mobile_hud32[0],object(),'label',self.data)
        self.assertIsNone(self.row()['observed'])

    def test_vitals(self):
        self.assertEqual(self.row()['hp'],[50,100,False])
        self.data.update(HP=(1,'150/100'),MP=(0,'0/0'))
        self.assertIsNone(self.row()['hp'])
        self.assertIsNone(self.row()['mp'])

    def test_cached(self):
        self.data.update(_cached85=['HP'],_readHP=time.monotonic()-1)
        self.assertTrue(self.row()['hp'][2])
        self.data['_readHP']-=2
        self.assertIsNone(self.row()['hp'])

    def test_age(self):
        self.data['_stamp60']-=3
        self.assertIsNone(self.row()['observed'])
        self.assertIsNone(self.row()['hp'])

    def test_location(self):
        s=self.ui.latest[1]
        s.on_ladder=True
        self.assertEqual(self.row()['location'],'梯子')
        s.on_ladder=False
        s.platform=None
        self.assertEqual(self.row()['location'],'空中')
        s.ok=False
        self.assertEqual(self.row()['location'],'定位中')

    def test_gateway(self):
        with Gateway(0) as g:
            g.latest=self.row()
            for k in ['hudStamp','hpStamp','frame']:
                g.latest[k]-=3
            r=g.snapshot()
            self.assertEqual((r['observed'],r['hp'],r['platform'],r['location']),(None,None,None,'等待新帧'))
            self.assertIn('mpTTL',r)

    def test_idle(self):
        self.ui.mode='idle'
        self.assertEqual(set(self.row()),{'state','stamp'})

    def test_switch(self):
        self.data.update(map='山谷',checked60=True)
        self.assertTrue(self.row()['mismatch'])
        self.data.update(map='冰面 II',checked60=False)
        refresh(self.ui,2)
        self.assertEqual(self.row()['platform'],'3')


if __name__=='__main__':
    unittest.main(verbosity=2)
