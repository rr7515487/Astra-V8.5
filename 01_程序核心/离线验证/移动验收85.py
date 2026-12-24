"""M2/M3 isolated read-only regression and local browser fixture."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import threading
import time
import json
import unittest
import http.client
from types import SimpleNamespace as NS
from 配置与维护.状态快照 import Channel, Status
from 视觉识别.经验识别 import ExpStats
from mobile85.bridge import Bridge, capture
from mobile85.gateway import Gateway


def fixture():
    now=time.monotonic()
    ch=Channel(object(),3)
    es=ExpStats()
    t=time.time()
    for i in range(601):
        amount=784717+60*i+max(0,i-300)*13
        es.feed(NS(t=t-600+i,exp=amount,pct=amount/2694200*100,ok=True))
    ui=NS(_active_run80=ch.token,_source_epoch=3,_status85=ch,mode='bot',
          _session_mono85=now-674,engine=object(),bot_obj=NS(md=NS(name='冰面 II',id=211020000)),
          _dashboard_exp85=(ch,es,0,0),exp_stats=es,latest_lock=threading.Lock(),
          latest=(object(),NS(ok=True,platform=True,pid=3)),_position_epoch85=3)
    refresh(ui,1)
    return ui


def refresh(ui,i):
    now=time.monotonic()
    ui._observed_arrival=(ui.engine,now-.052)
    ui._dashboard_status85=(ui._status85,Status(i,now,3,mode='全图巡逻',engine=True,
                                      render=True,frame=now-.052,paint_ms=3.7))


class Mobile(unittest.TestCase):
    def setUp(self):
        self.ui=fixture()

    def get(self):
        return capture(self.ui,time.monotonic())

    def test_status(self):
        r=self.get()
        self.assertEqual((r['state'],r['mapName'],r['platform']),('running','冰面 II','3'))
        self.assertEqual(r['queue'],0)

    def test_exp(self):
        x=self.get()['xp']
        self.assertEqual((x['total'],x['r5'],x['r10']),(39900,262800,239400))
        self.ui.exp_stats.reset()
        self.assertIsNone(self.get()['xp'])

    def test_epoch(self):
        self.ui._source_epoch+=1
        self.assertEqual(self.get()['state'],'stale')

    def test_run(self):
        self.ui._active_run80=object()
        self.assertNotIn('xp',self.get())

    def test_exp_owner(self):
        self.ui._dashboard_exp85=(None,self.ui.exp_stats,0,0)
        self.assertIsNone(self.get()['xp'])

    def test_busy(self):
        with self.ui.latest_lock:
            self.assertIsNone(self.get()['platform'])

    def test_idle(self):
        self.ui.mode='idle'
        self.assertEqual(set(self.get()),{'state','stamp'})

    def test_closed(self):
        self.ui._status85.close()
        self.assertEqual(self.get()['state'],'stale')

    def test_age(self):
        with Gateway(0) as g:
            g.latest=dict(self.get(),frame=time.monotonic()-.36)
            self.assertIsNone(g.snapshot()['platform'])
            g.latest['stamp']-=3
            self.assertEqual(g.snapshot(),{'state':'stale'})

    def test_http(self):
        with Gateway(0) as g:
            g.latest=self.get()
            t=threading.Thread(target=g.serve_forever,args=(.03,))
            t.start()
            try:
                for method,path,key,status in [('GET','/api/v1/status','',401),
                        ('GET','/api/v1/status','wrong',401),('GET','/api/v1/status',g.secret,200),
                        ('GET','/api/v1/status',g.secret,401),('POST','/api/v1/status',g.secret,501),('GET','/stop',g.secret,404),
                        ('GET','/../config.json',g.secret,404),('GET','/api/v1/status?key=x',g.secret,404)]:
                    c=http.client.HTTPConnection('127.0.0.1',g.server_port,timeout=2)
                    c.request(method,path,headers={'Authorization':'Bearer '+key})
                    r=c.getresponse()
                    self.assertEqual(r.status,status)
                    raw=r.read()
                    if status==200:
                        self.assertEqual(json.loads(raw)['mapId'],'211020000')
                        self.assertNotIn(g.secret.encode(),raw)
                        self.assertEqual(r.getheader('Cache-Control'),'no-store')
                        g.expires=0
                    c.close()
            finally:
                g.shutdown()
                t.join(2)

    def test_process(self):
        from unittest.mock import patch
        import subprocess
        start=subprocess.Popen
        with patch('mobile85.bridge.subprocess.Popen',side_effect=lambda *a,**k:start(*a,stdout=subprocess.PIPE,**k)):
            b=Bridge(0,True)
        try:
            port=int(b.child.stdout.readline().split(b'127.0.0.1:')[1].split(b'/')[0])
            key=b.child.stdout.readline().decode().strip()
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
            refresh(self.ui,2)
            b.tick(self.ui)
            time.sleep(.12)
            c.request('GET','/api/v1/status',headers={'Authorization':'Bearer '+key})
            self.assertEqual(json.loads(c.getresponse().read())['seq'],2)
            c.close()
        finally:
            self.assertTrue(b.close())
            b.child.stdout.close()


if __name__=='__main__':
    unittest.main(verbosity=2)
