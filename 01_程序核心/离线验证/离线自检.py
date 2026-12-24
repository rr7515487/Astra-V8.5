"""No keyboard, no live agent, no installs, private user data or distribution build."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from pathlib import Path
import subprocess,sys

ROOT=Path(__file__).resolve().parent.parent


def main():
    files=[]
    for folder in (ROOT,_layout.locate(ROOT/"client_export_toolkit"),_layout.locate(ROOT/"selftest"),*(ROOT/d for d in ['主窗口与设置', '回归测试', '地图与寻路', '战斗与巡逻', '数据与分析', '界面组件', '离线验证', '视觉识别', '连接与构建', '配置与维护'])):
        if folder.resolve()!=folder:raise ValueError("unexpected linked source directory")
        for f in folder.glob("*.py"):
            if f.resolve()!=f:raise ValueError("unexpected linked source")
            compile(f.read_bytes(),f.name,"exec")
            files.append(f)
    print("Python syntax PASS:",len(files),flush=True)
    for script,args in (
        ("selftest/test_maintenance_safety.py",[]),
        ("selftest/test_release_integrity.py",[]),
        ("selftest/test_home_observer.py",[]),
        ("selftest/test_cn_jobs.py",[]),
        ("selftest/test_evidence.py",[]),
    ):
        subprocess.run([sys.executable,"-I","-B",str(_layout.locate(ROOT/script)),*args],cwd=ROOT,check=True,timeout=90)
    print("Offline gate PASS")


if __name__=="__main__":
    main()
