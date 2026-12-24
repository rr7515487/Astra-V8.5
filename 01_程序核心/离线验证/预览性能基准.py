"""Offline preview microbenchmark. No game connection or input."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from time import perf_counter
from hashlib import sha256
import numpy as np
import cv2
from PIL import Image
import 主窗口与设置.画面预览 as app_view
import 界面组件.预览性能 as perf62

def measure(fn):
    times=[]
    for i in range(110):
        t=perf_counter()
        result=fn()
        if i>=10: times.append((perf_counter()-t)*1000)
    print(fn.__name__, np.percentile(times,[50,95]).round(3),sha256(np.asarray(result).tobytes()).hexdigest()[:16])

def baseline(frame,size):
    interp=cv2.INTER_AREA if size[0]<frame.shape[1] else cv2.INTER_LINEAR
    return cv2.cvtColor(cv2.resize(frame,size,interpolation=interp),cv2.COLOR_BGR2RGB)

def run():
    v=app_view.ViewMixin()
    frame=np.random.default_rng(62).integers(0,256,(720,1280,3),dtype=np.uint8)
    canvas=frame.copy()
    def captions():
        for i,label in enumerate(("角色（右）名牌","怪物判断范围","追击范围","攻击范围（右）龙咆哮 3/1 可放","#1 无双枪 1/1","#2 枪连击 2/1")):
            v._cn(canvas,label,(125*i,70*i),(0,255,255))
        return canvas
    measure(captions)
    for size in [(1280,720),(1750,984),(420,236)]:
        print(size)
        def original():return Image.fromarray(baseline(frame,size))
        def optimized():return perf62.preview_image(frame,size)
        assert np.array_equal(np.asarray(original()),np.asarray(optimized())[:,:,:3])
        measure(original)
        measure(optimized)
if __name__=='__main__':run()
