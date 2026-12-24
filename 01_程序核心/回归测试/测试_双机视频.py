
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,socket,threading,time
from unittest.mock import Mock,patch
import numpy as np
import 连接与构建.游戏机代理 as agent,连接与构建.远程连接 as remote
from 连接与构建.通信协议 import send_msg,recv_msg

class DualVideo(unittest.TestCase):
    def setUp(self):
        with patch.object(agent,'load_token',return_value='offline'),patch.object(agent.bot,'Keyboard',return_value=Mock(down=set())):
            self.a=agent.Agent(log=lambda *args:None)
        self.a.manual_direction=lambda h:False
        self.frame=np.random.default_rng(1).integers(0,255,(140,240,3),np.uint8)
        self.g=Mock(used='mock')
        self.g.grab.return_value=self.frame
        self.g.resolve.return_value=123
        self.a.grabber=lambda *args:self.g
        self.s=socket.socket()
        self.s.bind(('127.0.0.1',0))
        self.s.listen(5)
        self.port=self.s.getsockname()[1]
        def serve():
            while True:
                try:c,addr=self.s.accept()
                except OSError:return
                threading.Thread(target=self.a.serve_client,args=(c,addr),daemon=True).start()
        threading.Thread(target=serve,daemon=True).start()
        self.l=remote.RemoteLink('127.0.0.1',self.port,'offline',lambda *args:None)
        self.l.connect()
        self.grab=remote.RemoteGrabber(self.l,'test',quality=95)
    def tearDown(self):
        self.l.close()
        self.s.close()
    def test_parallel(self):
        entered=threading.Event()
        resume=threading.Event()
        def slow():
            entered.set()
            resume.wait(2)
            return self.frame
        self.g.grab.side_effect=slow
        frames=[]
        t=threading.Thread(target=lambda:frames.append(self.grab.grab()),daemon=True)
        t.start()
        try:
            self.assertTrue(entered.wait(1))
            reply=self.l.call('key',op='press',key='left')
            self.assertTrue(reply[0]['ok'])
            self.assertTrue(t.is_alive())
            self.a.kb.press.assert_called_once_with('left')
        finally:resume.set();t.join(3)
        self.assertEqual(frames[0].shape,self.frame.shape)
    def test_crop_and_stream(self):
        self.grab.pipeline=True
        self.grab.mini=(4,6,60,42)
        early=[]
        self.grab.early=lambda box,data:early.append(data)
        for i in range(4):
            self.assertEqual(self.grab.grab().shape,self.frame.shape)
        self.assertEqual(early,[self.frame[6:48,4:64].tobytes()]*4)
        self.assertTrue(self.l._pending)
        self.assertEqual(self.l._video_id,5)
    def test_readonly(self):
        v=socket.create_connection(('127.0.0.1',self.port),timeout=2)
        with v:
            send_msg(v,dict(cmd='video',session=self.l.info['video_session'],token='offline'))
            self.assertTrue(recv_msg(v)[0]['ok'])
            send_msg(v,dict(cmd='key',op='press',key='left'))
            self.assertEqual(v.recv(1),b'')
        self.a.kb.press.assert_not_called()
        self.assertTrue(self.l.call('ping')[0]['ok'])
    def test_old(self):
        self.l.info.pop('video_session')
        self.assertEqual(self.grab.grab().shape,self.frame.shape)
        self.assertIsNone(self.l._video_sock)
    def test_expired(self):
        self.grab.pipeline=True
        def slow():
            time.sleep(.26)
            return self.frame
        self.g.grab.side_effect=slow
        self.assertIsNone(self.grab.grab())
