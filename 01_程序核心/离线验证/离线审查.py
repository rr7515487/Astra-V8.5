"""离线抽样，仅记录模型检测覆盖情况，不能代替真值评测。"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import sys
import cv2
from 视觉识别.模型检测 import YoloDetector

def audit(path, model):
    v=cv2.VideoCapture(path)
    if not v.isOpened():
        raise ValueError(path)
    fps=v.get(5)
    print(v.get(3),v.get(4),fps,flush=True)
    det=YoloDetector(model,device="cpu",threads=2)
    for sec in sorted(set(range(0,int(v.get(7)/fps),8)) | set(range(123,151))):
        v.set(1,round(sec*fps))
        ok,img=v.read()
        if ok:
            hits=det.detect_all(img)
            det.detect_all=lambda _:hits
            try:
                det.detect(img)
            finally:
                del det.detect_all
            print(sec,sum(det.names.get(h[-1],"").startswith("主角色") for h in hits),
                  sum("黑色飞狮" in det.names.get(h[-1],"") for h in hits),int(det.player_ambiguous70),flush=True)
    v.release()

if __name__=="__main__":
    audit(*sys.argv[1:])
