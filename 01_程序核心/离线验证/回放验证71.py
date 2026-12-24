"""兼容旧命令，回放实现集中在 replay80。"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from 离线验证.回放验证80 import frames,cache,main
from 离线验证.回放验证80 import compare as _compare

def compare(path,start,end):
    return _compare(path,start,end,71)

if __name__=="__main__":main(71)
