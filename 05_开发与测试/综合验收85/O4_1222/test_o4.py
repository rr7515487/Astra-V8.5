from pair import *
import unittest,importlib.util
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('oldpreview',d/'before/主窗口与设置/画面预览.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
def compose(v,f,st=None):
 return v._compose(dict(v._view_opt,snapshot62=(f,st),rgb85=True))
def paint(v,f):
 v._render_out=compose(v,f);v._paint()
 return v._photo
class Test(unittest.TestCase):
 def setUp(self):self.v=make()
 def tearDown(self):self.v.canvas.destroy()
 def test_pixels(self):
  v=self.v;u=make(old.ViewMixin)
  for size in [(420,236),(960,540),(961,541),(1920,1080),(30,40)]:
   v._view_opt['size']=u._view_opt['size']=size
   for st in [None,state,NS(box=None,dot=None,ok=False,grab='offline')]:
    f=frames[1].copy();f.flags.writeable=False
    x,y=compose(u,f,st),compose(v,f,st)
    self.assertEqual(x['texts'],y['texts'])
    self.assertEqual(x['img'].tobytes(),y['img'].convert('RGBA').tobytes())
    np.testing.assert_array_equal(f,frames[1])
  u.canvas.destroy()
 def test_ownership(self):
  for shape in [(540,960,3),(1080,1920,3)]:
   f=np.full(shape,33,np.uint8);self.v._view_opt['size']=shape[1::-1]
   out=compose(self.v,f);f.fill(255)
   self.assertEqual(out['img'].getpixel((0,0))[:3],(33,33,33))
 def test_crop(self):
  v=self.v;v._view_opt['crop']=True;v.crop_frame=np.full((50,60,3),7,np.uint8)
  self.assertEqual(compose(v,frames[0])['img'].getpixel((0,0)),(7,7,7))
 def test_reuse(self):
  v=self.v;a=paint(v,frames[0]);b=paint(v,frames[1]);self.assertIs(a,b)
  self.assertEqual(ImageTk.getimage(b).tobytes(),v._render_out['img'].convert('RGBA').tobytes())
  v._paint();self.assertEqual(v._paint_n,2)
 def test_size(self):
  v=self.v;a=paint(v,frames[0]);v._view_opt['size']=(420,236)
  self.assertIsNot(a,paint(v,frames[1]))
 def test_epoch(self):
  v=self.v;a=paint(v,frames[0]);v._source_epoch=1;paint(v,frames[1]);self.assertEqual(v._paint_n,1)
  v._render_out['epoch62']=1;v._paint();self.assertIsNot(a,v._photo)
 def test_hidden(self):
  v=self.v;v._view_opt['visible']=False;v._render_out=compose(v,frames[1]);v._paint();self.assertIsNone(v._painted)
 def test_canvas(self):
  v=self.v;a=paint(v,frames[0]);v.canvas.destroy();v.canvas=tk.Canvas(root)
  self.assertIsNot(a,paint(v,frames[1]))
  v.canvas.delete('img');paint(v,frames[2]);self.assertTrue(v.canvas.find_withtag('img'))
 def test_fallback(self):
  v=self.v;a=paint(v,frames[0])
  with patch.object(a,'paste',side_effect=RuntimeError()):self.assertIsNot(a,paint(v,frames[1]))
 def test_targets(self):
  v=self.v;v.mini=NS(cv_view=tk.Canvas(root));v.pip=tk.Canvas(root)
  for name in ('home','mini','pip'):
   v._view_opt['target']=name;v._render_out=compose(v,frames[0]);v._paint()
  self.assertEqual(len({str(v._photo),str(v._mini_photo),str(v._pip_photo)}),3)
  v.mini.cv_view.destroy();v.pip.destroy()
if __name__=='__main__':unittest.main(verbosity=2)

