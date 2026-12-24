
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import 数据与分析.收益统计 as y


class YieldTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.key=['123','角色甲','方案A','龙骑','名牌A','双机','133','123','10','platform','full','physics','level30']
        self.live=dict(id='one',key=self.key,times={'攻击':300,'移动':100,'观察':200,'暂停或中断':80},
                       platforms={'1':{'驻留':410,'经验':60000,'攻击':300}})

    def save(self,d,name='rec'):
        f=self.root/(name+'.json')
        f.write_text(json.dumps(d),'utf8')
        return f

    def test_live_wins_and_pause_removed(self):
        f=self.save(dict(self.live,times={'攻击':500}))
        r=y.summarize([f],self.key,self.live)['123']
        self.assertEqual((600,60000,100,1),(r['sec'],r['xp'],r['travel'],r['incomplete']))

    def test_only_same_character_build_and_mode(self):
        for idx in (1,3,4,5,6,9,10,11,12):
            k=self.key.copy()
            k[idx]='other'
            self.assertFalse(y.summarize([],k,self.live))
        k=self.key.copy()
        k[2]='另一张图的方案'
        k[0]='234'
        self.assertIn('123',y.summarize([],k,self.live))

    def test_invalid_short_dry(self):
        for t in ({'攻击':59},{'攻击':500,'只看不按':20},{'攻击':-4},{'攻击':float('nan')}):
            self.assertFalse(y.summarize([],self.key,dict(self.live,times=t)))
        self.assertFalse(y.summarize([self.save(None),self.root/'no'],self.key))

    def test_map_sort(self):
        data=self.root/'地图数据'
        data.mkdir()
        for mid,mob in [('123',10),('124',10),('125',11)]:
            d=dict(id=mid,name='示例',mobs=[dict(id=mob)],miniMap=dict(width=500,height=400),footholds={'1':{}})
            (data/(mid+'.json')).write_text(json.dumps(d),'utf8')
        maps=y.catalogue(self.root,'123',None,y.summarize([],self.key,self.live),120)
        self.assertEqual(y.order(maps),['123','124','125'])
        self.assertEqual(maps['123']['rate'],360000)
        self.assertIsNone(maps['124']['rate'])

    def test_route_avoids_unreachable(self):
        plats={i:NS(id=i,x_min=0,x_max=300,segments=[{'id':i}],center_x=150) for i in range(1,5)}
        md=NS(mobs=[dict(x=100,footholdId=i) for i in plats],platforms=plats.values())
        def path(start,end,x):
            if start[1]==2 and end==1:return None
            if end==4:return [NS(cost=.1,to=('P',3))]
            return [NS(cost=1,to=('P',end))]
        graph=NS(plat=plats,path=path)
        self.assertEqual(y.recommend(md,graph,None,120,{3})[0],[1])
        self.assertEqual(y.recommend(md,graph,None,120,set(plats))[0],[])
