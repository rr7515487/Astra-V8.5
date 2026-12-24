"""Install into a new versioned environment; on any error the active one is unchanged."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from pathlib import Path
import os, subprocess, sys, uuid


def provision(root,dml=False,run=subprocess.run):
    if sys.version_info<(3,10):
        raise RuntimeError("请使用 Python 3.10 或更新版本")
    parent=Path(root).resolve()/".astra-env"
    parent.mkdir(exist_ok=True)
    if parent.resolve()!=parent or parent.is_symlink():
        raise RuntimeError("环境目录不可为链接")
    name="py-"+uuid.uuid4().hex
    folder=parent/name
    folder.mkdir()
    run([sys.executable,"-I","-m","venv",str(folder)],check=True)
    py=str(folder/"Scripts"/"python.exe")
    runtime="onnxruntime-directml" if dml else "onnxruntime"
    run([py,"-I","-m","pip","install","opencv-python","numpy","mss","pillow","pyinstaller",runtime],check=True)
    run([py,"-I","-m","pip","install","--no-deps","windows-capture==2.0.1"],check=True)
    run([py,"-I","-m","pip","check"],check=True)
    check="import cv2,numpy,mss,PIL,PyInstaller,onnxruntime,windows_capture"
    if dml:check+=";assert 'DmlExecutionProvider' in onnxruntime.get_available_providers()"
    run([py,"-I","-c",check],check=True)
    tmp=parent/(name+".txt")
    with tmp.open("x",encoding="ascii") as f:
        f.write(name+"\n");f.flush();os.fsync(f.fileno())
    os.replace(tmp,parent/"active.txt")


if __name__=="__main__":
    provision(Path(__file__).parent.parent,"--directml" in sys.argv)
    print("独立环境检查通过，已切换；旧环境未删除。")
