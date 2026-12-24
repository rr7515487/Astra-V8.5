
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
import threading
from unittest.mock import Mock, patch
from queue import Queue
import numpy as np
from PIL import Image
from 主窗口与设置.画面预览 import ViewMixin
import 界面组件.预览性能 as perf62
from 离线验证.预览性能基准 import baseline


class PreviewTests(unittest.TestCase):
    def test_pixels_and_ownership(self):
        a=np.random.default_rng(7).integers(0,256,(101,153,3),dtype=np.uint8)
        for size in [(153,101),(480,316),(47,31)]:
            frame=a.copy()
            im=perf62.preview_image(frame,size)
            frame.fill(0)
            rgb=np.asarray(im)
            np.testing.assert_array_equal(rgb[:,:,:3],baseline(a,size))
            self.assertTrue((rgb[:,:,3]==255).all())

    def test_caption_edge_and_background(self):
        v=ViewMixin()
        for n in (4,120):
            for intensity in (0,240):
                a=np.full((n,n,3),intensity,dtype=np.uint8)
                v._cn(a,"角色（右）名牌",(-10,-10),(0,255,255))
                self.assertEqual(a[0,0,0],int(intensity*.45))

    def test_one_worker(self):
        q=Queue(maxsize=1)
        stop=threading.Event()
        worker=threading.Thread(target=perf62.run_preview_worker,args=(q,stop.is_set),daemon=True)
        worker.start()
        ids=set()
        def job():
            ids.add(threading.get_ident())
        for _ in range(200):
            q.put(job,timeout=1)
        q.put(stop.set,timeout=1)
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(ids,{worker.ident})

    def test_same_snapshot(self):
        v=ViewMixin()
        v.latest_lock=threading.Lock()
        v.latest=(np.zeros((10,10,3),np.uint8),None)
        old=np.full((10,10,3),200,np.uint8)
        opt=dict(target='home',size=(10,10),crop=False,snapshot62=(old,None))
        self.assertEqual(v._compose(opt)['img'].getpixel((0,0)),(200,200,200,255))

    def test_no_hidden_paint(self):
        v=ViewMixin()
        v._view_opt=dict(target='home',visible=False,fps=30)
        v._render_out=dict(target='home',img=Image.new('RGBA',(5,5)),texts={},scale=1)
        v._painted=None
        v.canvas=v.pip=v.root=Mock()
        with patch('主窗口与设置.画面预览.ImageTk.PhotoImage') as photo,patch('主窗口与设置.画面预览.log_exception') as error:
            v._paint()
            v._view_opt.update(visible=True,target="pip")
            v._paint()
            photo.assert_not_called()
            v._view_opt.update(target="home")
            v._source_epoch=1
            v._paint()
            photo.assert_not_called()
            v._render_out["epoch62"]=1
            v._paint()
            photo.assert_called_once()
            error.assert_not_called()
