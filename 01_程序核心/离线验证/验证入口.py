
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from pathlib import Path
import sys,subprocess,hashlib,json
base=Path(__file__).resolve().parent.parent
def check(stage):
    subprocess.run([sys.executable,'-B','-m','unittest','回归测试.测试_控制入口','回归测试.测试_双机接管','回归测试.测试_复盘30','回归测试.测试_全图路线驻留','回归测试.测试_平台判空','回归测试.测试_版本25','回归测试.测试_版本40','回归测试.测试_版本80','回归测试.测试_平台扫图等待'],check=True)
    subprocess.run([sys.executable,'-B','离线验证/模拟验证.py',stage],check=True)
    assert json.loads(_layout.locate(Path('学习数据/设置.json')).read_text('utf8'))['mode']=='仅记录'
def apply(stage,changes):
    old={Path(k):Path(k).read_bytes() if Path(k).exists() else None for k in changes}
    backup=_layout.locate(Path('audit85'))/stage
    backup.mkdir(parents=True,exist_ok=False)
    for file,data in old.items():
        if data is not None:(backup/(file.name+'.orig')).write_bytes(data)
    try:
        for name,text in changes.items():Path(name).write_text(text,'utf8')
        check(stage)
    except BaseException:
        for p,data in old.items():
            if data is not None:p.write_bytes(data)
            elif p.exists():p.rename(backup/(p.name+'.failed'))
        raise
    (backup/'passed.json').write_text(json.dumps({n:hashlib.sha256(Path(n).read_bytes()).hexdigest() for n in changes}))
