"""Astra Mobile offline contracts. All trust operations use a disposable database."""
import sys, time, tempfile, unittest, threading, subprocess, json, sqlite3
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
import cv2
import numpy as np
CORE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(CORE))
from mobile85 import gateway as gw
from mobile85.bridge import Bridge,experience
from 离线验证.移动验收85 import fixture,refresh
from 离线验证 import 移动验收M32 as previous


def replay():
    img=np.zeros((768,1366,3),dtype=np.uint8)
    for y in range(768):
        img[y,:]=(115+y//7,54+y//9,14+y//12)
    cv2.putText(img,'ASTRA   /   OFFLINE',(100,305),cv2.FONT_HERSHEY_SIMPLEX,2.2,(255,245,190),4)
    ui=fixture()
    mode=['run']
    def command():
        for line in sys.stdin:
            mode[0]=line.strip()
        mode[0]='quit'
    threading.Thread(target=command,daemon=True).start()
    start=subprocess.Popen
    def launch(port):
        with patch('mobile85.bridge.subprocess.Popen',side_effect=lambda *a,**k:start(*a,stdout=subprocess.PIPE,**k)):
            b=Bridge(port,True)
        port=int(b.child.stdout.readline().split(b'127.0.0.1:')[1].split(b'/')[0])
        print(json.dumps(dict(port=port,key=b.child.stdout.readline().decode().strip())),flush=True)
        return b,port
    b,port=launch(0)
    end=time.monotonic()+130
    try:
        i=0
        while time.monotonic()<end and mode[0]!='quit':
            task=mode[0]
            if task=='restart':
                b.close()
                b,port=launch(port)
                mode[0]='run'
                ui=fixture()
                i=0
            i+=1
            warn=task=='warn'
            ui.exp_stats.last.t=time.time()-(12 if warn else 0)
            from collections import deque
            delta=ui.exp_stats.last.t-ui.exp_stats.hist[-1][0]
            ui.exp_stats.hist=deque([(x+delta,y,z) for x,y,z in ui.exp_stats.hist],maxlen=4000)
            refresh(ui,i)
            ui.mode='preview' if task=='preview' else 'bot'
            ui.md=ui.bot_obj.md
            ui.last_arrival=ui._observed_arrival[1]
            frame=img.copy()
            cv2.putText(frame,'FRAME '+str(i),(100,480),cv2.FONT_HERSHEY_SIMPLEX,1.6,(255,255,255),3)
            ui.latest=(frame,ui.latest[1])
            label='东部岩山V' if warn else ui.md.name
            ui.md.id=101030404 if warn else 211020000
            data=dict(map='东部岩山IV' if warn else label,checked60=warn,_stamp60=time.monotonic(),
                      HP=(.92,'444/482  92.1%'),MP=(.16,'182/1177  15.5%'),EXP=(.2217,'14116  22.17%'))
            ui._mobile_hud32=((ui.mode,False,ui._source_epoch,str(ui.md.id)),ui._status85,label,data)
            if task!='freeze':b.tick(ui)
            time.sleep(.12)
    finally:
        b.close()


class Mobile37(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'trust.db'
        patcher=patch.object(gw,'store_path',return_value=self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.host='test.example.ts.net:8443'

    def pair(self):
        return gw.trusted(self.host,gw.issue(self.host),'pair')

    def test_devices(self):
        x,y=self.pair(),self.pair()
        self.assertEqual(len(gw.devices()),2)
        gw.revoke(gw.trusted(self.host,x,'identify'))
        self.assertFalse(gw.trusted(self.host,x))
        self.assertTrue(gw.trusted(self.host,y))
        gw.revoke()
        self.assertFalse(gw.trusted(self.host,y))

    def test_legacy(self):
        x=self.pair()
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute("UPDATE trust SET kind='device'")
        y=self.pair()
        self.assertTrue(gw.trusted(self.host,x))
        gw.trusted(self.host,y,'logout')
        self.assertTrue(gw.trusted(self.host,x))
        self.assertFalse(gw.trusted(self.host,y))

    def test_restart(self):
        x=self.pair()
        with gw.Gateway(0) as g:
            before=g.boot
        with gw.Gateway(0) as g:
            self.assertNotEqual(before,g.boot)
            self.assertTrue(gw.trusted(self.host,x))
            self.assertEqual(g.snapshot(),{'state':'stale'})
        with patch('time.time',return_value=time.time()+gw.MONTH+1):
            self.assertFalse(gw.trusted(self.host,x))

    def test_paired_http(self):
        import http.client
        x,y=self.pair(),self.pair()
        def status(server,token):
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
            conn.request('GET','/api/v1/status',headers={'Host':self.host,'Cookie':gw.COOKIE+'='+token})
            r=conn.getresponse()
            body=r.read()
            conn.close()
            return r.status,json.loads(body) if body else {}
        for i in range(2):
            with gw.Gateway(0) as g:
                t=threading.Thread(target=g.serve_forever,daemon=True)
                t.start()
                try:
                    code,row=status(g,y)
                    self.assertEqual(code,200)
                    if not i:
                        prior=row
                        gw.revoke(status(g,x)[1]['client'])
                    else:
                        self.assertEqual(row['client'],prior['client'])
                        self.assertNotEqual(row['boot'],prior['boot'])
                    self.assertEqual(status(g,x)[0],401)
                finally:
                    g.shutdown()
                    t.join()

    def test_quality(self):
        with gw.Gateway(0) as g:
            now=time.monotonic()
            g.latest=dict(stamp=now,frame=now,images=dict(hd='A',eco='B'))
            self.assertNotIn('images',g.snapshot())
            self.assertNotIn('jpeg',g.snapshot('standard'))
            for k,v in [('eco','B'),('hd','A')]:
                self.assertEqual(g.snapshot(k)['jpeg'],v)
            g.latest['frame']-=1.6
            self.assertNotIn('jpeg',g.snapshot('hd'))

    def test_age(self):
        with gw.Gateway(0) as g,patch('time.monotonic',return_value=1000.):
            g.position=dict(frame=999.66,hudStamp=999.,platform='3',observed='A')
            self.assertEqual(g.locate()['platform'],'3')
            for k,v in [('frame',999.65),('checking',True),('mismatch',True),('observed',None),('frame',1001.),('hudStamp',998.)]:
                with patch.dict(g.position,{k:v}):
                    self.assertIsNone(g.locate().get('platform'))

    def test_xp(self):
        es=fixture().exp_stats
        with patch('time.time',return_value=es.last.t+6):
            self.assertTrue(experience(es)['delayed'])

    def test_map_frame(self):
        M32=previous.M32
        from mobile85.bridge import capture,frame_ref,thumbnail
        from mobile85.gateway import Gateway
        from 地图与寻路.移动分析 import MapCheck
        import time,cv2,numpy as np,base64
        m=M32();m.setUp()
        ui=m.ui
        guard=MapCheck()
        for i,title in enumerate(['东部岩山IV']*3+['冰面 II']):
            ts=ui._dashboard_status85[1].stamp-.25+i*.05
            m.data.update(map=title,_stamp60=ts,checked60=bool(guard.update(ui._mobile_hud32[0],ui.md.name,title,ts,ts)))
            row=m.row()
            assert row['checking']==(i<2) and row['mismatch']==(i==2)
            assert row['platform']==('3' if i==3 else None)
        ui.last_arrival=time.monotonic()
        ui._observed_arrival=(ui.engine,ui.last_arrival)
        row=m.row()
        assert row['frame']==ui.last_arrival and frame_ref(ui,row) is ui.latest[0]
        ui._position_epoch85+=1
        assert frame_ref(ui,row) is None
        ui._position_epoch85-=1
        ui.latest_lock.acquire()
        assert frame_ref(ui,row) is None
        ui.latest_lock.release()
        image=thumbnail(np.zeros((1080,1920,3),'uint8'))
        assert cv2.imdecode(np.frombuffer(base64.b64decode(image),'uint8'),1).shape==(405,720,3)
        with Gateway(0) as g:
            g.latest=dict(row,jpeg=image,stamp=time.monotonic(),frame=time.monotonic())
            assert 'jpeg' not in g.snapshot() and g.snapshot(True)['jpeg']==image
            g.latest['frame']-=.36
            assert g.snapshot(True)['platform'] is None
            g.latest['frame']-=1.2
            assert 'jpeg' not in g.snapshot(True)
            g.latest['stamp']-=3
            assert g.snapshot(True)=={'state':'stale'}
        from unittest.mock import patch
        with patch('time.time',return_value=time.time()):
            assert m.row()['xp']['average']==ui.exp_stats.rate_hour()
    def test_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            output=sys.argv[1] if len(sys.argv)>1 else tmp
            subprocess.run(['node',str(Path(__file__).with_suffix('.cjs')),sys.executable,output],cwd=CORE,check=True,timeout=140,stdout=subprocess.DEVNULL)


if __name__=='__main__':
    if '--fixture' in sys.argv:replay()
    else:unittest.main(argv=[sys.argv[0]],verbosity=2)
