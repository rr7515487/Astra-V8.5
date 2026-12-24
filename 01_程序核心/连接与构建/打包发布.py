"""
打包「视觉系 Astra」：产生单一 exe，并压缩成 zip
  python 连接与构建/打包发布.py
输出：release/全新批次目录/视觉系 Astra/视觉系 Astra.exe、视觉系 Astra_版本.zip
版本号来自配置与维护的版本信息模块，更新日志首行必须与其一致。
使用说明：用『使用说明_原稿.txt』加上更新日志里本版的内容，自动产生『使用说明.txt』。
过程记录：临时工作目录。读取本地资源。
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import os
import shutil
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)
NAME = "视觉系 Astra"
ASCII_NAME = "VisualBot"          # PyInstaller 用英文名打包，最后再改名（避免中文路径问题）
from pathlib import Path
import tempfile, uuid, atexit
from 连接与构建.发布策略 import archive, plain, ASSETS
from 配置与维护.版本信息 import VERSION, release_notes

subprocess.run([sys.executable,"-I","-B","离线验证/离线自检.py"],check=True)
if "--offline-check" in sys.argv:
    raise SystemExit(0)
if not (Path(HERE)/"AstraCN.exe").is_file():
    raise SystemExit("缺少独立构建的 AstraCN.exe 国服资料更新器；已停止打包。源码入口及离线门禁不受影响。")
_workspace=tempfile.TemporaryDirectory(prefix=".verified-build-",dir=HERE)
work=Path(_workspace.name)
assets=work/"assets"
assets.mkdir()
for item in ASSETS:
    shutil.copyfile(_layout.locate(item),assets/item)
LOG = open(work/"build_log.txt","x",encoding="utf8")
atexit.register(LOG.close)
isolation=["--distpath",str(work/"dist"),"--workpath",str(work/"build"),"--specpath",str(work)]


THIS_RELEASE = release_notes((_layout.locate(assets/"更新日志.txt")).read_text(encoding="utf-8-sig"))
# 仅在隔离目录生成版本信息；源文件和当前安装版本保持不动。
(work/"发行版本.py").write_text("VERSION = "+repr(VERSION)+"\n",encoding="utf8")
shutil.copyfile(Path(HERE)/"主窗口与设置/主窗口.py",work/"入口.py")
_doc=(_layout.locate(assets/"使用说明_原稿.txt")).read_text(encoding="utf-8-sig")
_doc=_doc.replace("{版本}",VERSION).replace("{本版更新}",THIS_RELEASE)
with (_layout.locate(assets/"使用说明.txt")).open("x",encoding="utf-8-sig") as f:
    f.write("局域网双机模式需在游戏机单独启动兼容代理。\n\n"+_doc)


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    LOG.write(s + "\n")
    LOG.flush()


log(f"版本：{VERSION}")
# ---- 打包前自检（python 连接与构建/打包发布.py --skip-test 可以跳过）----
if "--skip-test" not in sys.argv and os.path.exists("离线验证/扩展自检.py"):
    log("执行打包前自检…")
    t = subprocess.run([sys.executable, "离线验证/扩展自检.py"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    log(t.stdout)
    if t.returncode != 0:
        log("❌ 自检没通过，不打包。把上面的讯息发给我；确定要硬打包就执行：python 连接与构建/打包发布.py --skip-test")
        sys.exit(1)

# 内嵌默认资源，地图和模型随完整包提供。
DEFAULT_FILES = ["inventory_title.png", "使用说明.txt", "更新日志.txt",
                 "monster_names.json", "map_names.json","map_names_cn.json", "官方掉落表.json", "astra_drops.sqlite",
                 "通用梯子.png", "测谎标题1.png", "测谎标题2.png", "神圣祈祷图示.png"]
ALARM_FILES = ["测谎标题1.png", "测谎标题2.png"]
DEFAULT_DIRS = []
SEP = os.pathsep

args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed", "--uac-admin",
        *isolation, "--add-data", f"{_layout.locate(Path(HERE)/'ammo_features.npz')}{SEP}.", "--collect-data", "rapidocr_onnxruntime", "--name", ASCII_NAME, "--icon", str(_layout.locate(assets/"icon.ico")),
        "--add-data", f"{_layout.locate(assets/'icon.ico')}{SEP}.", "--add-data", f"{_layout.locate(assets/'icon.png')}{SEP}.",
        "--hidden-import", "PIL.ImageTk", "--hidden-import", '视觉识别.怪物检测', "--hidden-import", '视觉识别.怪物名称', "--hidden-import", '地图与寻路.寻路层', "--hidden-import", '地图与寻路.地图名称', "--hidden-import", '视觉识别.梯子模板', "--hidden-import", '视觉识别.怪物跟踪', "--hidden-import", '视觉识别.经验识别', "--hidden-import", '连接与构建.图像解析', "--hidden-import", '连接与构建.资源导出', "--hidden-import", '连接与构建.客户端导入']
for _m in ['配置与维护.版本信息', '视觉识别.图像读写', '界面组件.界面公共组件', '界面组件.迷你界面', '界面组件.控件库', '界面组件.路线界面', '主窗口与设置.快速开始', '主窗口与设置.页面管理', '主窗口与设置.技能设置', '主窗口与设置.路线设置', '主窗口与设置.地图设置', '主窗口与设置.角色方案', '主窗口与设置.画面预览', '主窗口与设置.启动与停止', '主窗口与设置.统计页面', '战斗与巡逻.杂物过滤', '数据与分析.录像记录', '战斗与巡逻.抢怪模式', '主窗口与设置.抢怪设置', '主窗口与设置.模式设置', '界面组件.模式帮助', '主窗口与设置.攻击设置', '界面组件.边缘显示']:
    args += ["--hidden-import", _m]
for fn in DEFAULT_FILES:
    args += ["--add-data", f"{assets/fn}{SEP}defaults"]
args += ["--hidden-import", '视觉识别.模型检测', "--hidden-import", '连接与构建.远程连接', "--hidden-import", '连接与构建.通信协议']
import importlib.util
if importlib.util.find_spec("onnxruntime") is not None:     # 有装 onnxruntime 就一起包（YOLO 用）
    # 只收 onnxruntime 执行需要的部分。不要用 --collect-all：它会把 onnxruntime 附带的工具一起分析，
    # 连带把 torch / torchvision / matplotlib 整包拉进来，exe 会从 ~150MB 暴增到 2GB 以上
    args += ["--collect-binaries", "onnxruntime", "--collect-submodules", "onnxruntime.capi"]
    # 套件名称依版本不同：onnxruntime / onnxruntime-directml（显卡加速）/ onnxruntime-gpu
    import importlib.metadata as _md
    for dist in ("onnxruntime-directml", "onnxruntime-gpu", "onnxruntime"):
        try:
            _md.distribution(dist)
        except _md.PackageNotFoundError:
            continue
        args += ["--copy-metadata", dist]
        log("YOLO 运算库：", dist + ("（显卡加速）" if dist != "onnxruntime" else "（只用 CPU）"))
        break
# 训练用的大套件（torch、ultralytics…）视觉系 Astra用不到，明确排除
for m in ("torch", "torchvision", "torchaudio", "ultralytics", "matplotlib", "pandas", "scipy", "tensorflow",
          "onnx", "onnxruntime.transformers", "onnxruntime.tools", "onnxruntime.quantization", "IPython",
          "jupyter", "notebook", "sympy", "polars", "seaborn"):
    args += ["--exclude-module", m]
args.extend(["--paths",str(work),"--paths",HERE,str(work/"入口.py")])
log("内建地图：", [fn for fn in DEFAULT_FILES if fn[:-5].isdigit()])

log("执行：", " ".join(args))
t0 = time.time()
p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                   encoding="utf-8", errors="replace")
LOG.write(p.stdout)
if p.returncode != 0:
    log("❌ 打包失败",p.stdout[-1500:])
    sys.exit(1)
log(f"PyInstaller 完成（{time.time() - t0:.0f} 秒）")

LOG.close()
LIE_NAME,LIE_ASCII="测谎提醒","LieAlarm"
largs=[sys.executable,"-m","PyInstaller","--noconfirm","--onefile","--windowed",
       *isolation,"--name",LIE_ASCII,"--icon",str(_layout.locate(assets/"icon.ico")),
       "--exclude-module","torch","--exclude-module","ultralytics","--exclude-module","matplotlib",
       "--exclude-module","onnxruntime","--paths",str(work),"--paths",HERE,_layout.locate(os.path.join(HERE,"视觉识别/测谎提醒.py"))]
subprocess.run(largs,check=True)
stage_dir=work/"publish"
main_dir=stage_dir/NAME
main_dir.mkdir(parents=True)
shutil.copyfile(work/"dist"/(ASCII_NAME+".exe"),main_dir/(NAME+".exe"))
for n in ("使用说明.txt","更新日志.txt"):
    shutil.copyfile(assets/n,main_dir/n)
agent_name="视觉系 Astra代理"
agent_args=[sys.executable,"-m","PyInstaller","--noconfirm","--onefile","--windowed","--uac-admin",*isolation,
    "--add-data",f"{_layout.locate(Path(HERE)/'ammo_features.npz')}{SEP}.","--name","VisualAgent","--icon",str(_layout.locate(assets/"icon.ico")),"--add-data",f"{_layout.locate(assets/'icon.ico')}{SEP}.","--hidden-import",'连接与构建.通信协议',
    "--hidden-import",'视觉识别.小地图识别',"--exclude-module","onnxruntime","--exclude-module","torch",
    "--exclude-module","torchvision","--exclude-module","ultralytics","--exclude-module","matplotlib"]
if Path(".wgc_deps").is_dir():
    agent_args.extend(["--paths",str(Path(HERE)/".wgc_deps")])
subprocess.run([*agent_args,"--paths",str(work),"--paths",HERE,"连接与构建/游戏机代理.py"],check=True)
agent_dir=stage_dir/agent_name
agent_dir.mkdir()
agent_exe=agent_name+".exe"
shutil.copyfile(work/"dist"/"VisualAgent.exe",agent_dir/agent_exe)
for doc in ("使用说明.txt","更新日志.txt"):shutil.copyfile(assets/doc,agent_dir/doc)
archive(stage_dir,agent_name,VERSION,[agent_exe,"使用说明.txt","更新日志.txt"])
shutil.copyfile(agent_dir/agent_exe,main_dir/agent_exe)
root=Path(HERE)
resources=[_layout.locate(root/n) for n in DEFAULT_FILES if not n.endswith(".txt")]
resources.extend(_layout.locate(root/"通用梯子.png").parent.glob("测谎*.png"))
resources.append(root/"AstraCN.exe")
resources.extend(_layout.locate(root/"国服资料库")/s for s in ("国服技能.sqlite","说明.txt"))
resources.extend([_layout.locate(root/"icon.png"),_layout.locate(root/"快速上手.txt")])
resources.append(_layout.locate(root/"教程"/"方案_第3军营示例.zip"))
resources.extend(p for p in (_layout.locate(root/"教程")).iterdir() if p.suffix in (".png",".html"))
resources.extend(p for p in (_layout.locate(root/"地图数据")).glob("*.json") if p.stem.isdigit())
for legacy in root.glob("*.json"):
    if legacy.stem.isdigit():
        current=_layout.locate(root/"地图数据")/legacy.name
        if current.exists() and current.read_bytes()!=legacy.read_bytes():
            raise ValueError(f"同名地图内容不同，请确认版本：{legacy.name}")
        if not current.exists():
            resources.append(legacy)
for folder in ("地图库","mobs","ladders"):
    resources.extend(p for p in (_layout.locate(root/folder)).rglob("*") if p.suffix.lower() in (".json",".png",".gif",".onnx"))
for n in ("icon.ico",):
    resources.append(_layout.locate(root/n))
resources.extend(p for p in (_layout.locate(root/"mobs")/"client").glob("*.zip") if p.stem.isdigit())
for src in set(resources):
    if "实机" in src.parts or ("mobs" in src.parts and src.suffix==".json" and src.name!="index.json"):continue
    dst=_layout.locate(main_dir/"地图数据")/src.name if src.parent==root and src.stem.isdigit() and src.suffix==".json" else main_dir/(Path(_layout.logical(src)) if _layout.CLASSIFIED else src.relative_to(root))
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(_layout.locate(src),dst)
files=sorted(p for p in main_dir.rglob("*") if p.is_file())
target=stage_dir/("Astra通用版_"+VERSION+".zip")
with zipfile.ZipFile(target,"x",zipfile.ZIP_DEFLATED) as z:
    for f in files:z.write(f,f.relative_to(stage_dir))
with zipfile.ZipFile(target) as z:
    if z.testzip() or len(z.namelist())!=len(files):raise ValueError("ZIP 校验失败")
    for name in z.namelist():
        entry=Path(name)
        if len(entry.parts)==2 and entry.stem.isdigit() and entry.suffix==".json":
            raise ValueError("地图未归入地图数据目录")
    for n in ("使用说明.txt","更新日志.txt"):
        if VERSION not in z.read(NAME+"/"+n).decode("utf-8-sig"):raise ValueError(n)
from 连接与构建.版本快照 import edition,make_patch
if "--personal" in sys.argv:edition(main_dir,VERSION,root)
if "--patch-from" in sys.argv:
    previous=Path(sys.argv[sys.argv.index("--patch-from")+1])
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--onefile","--windowed",*isolation,"--name","AstraUpdate","--icon",str(_layout.locate(assets/"icon.ico")),"--paths",HERE,"连接与构建/增量更新.py"],check=True)
    make_patch(previous,main_dir,work/"dist"/"AstraUpdate.exe",VERSION)
alarm=stage_dir/LIE_NAME
alarm.mkdir()
shutil.copyfile(work/"dist"/(LIE_ASCII+".exe"),alarm/(LIE_NAME+".exe"))
for n in ALARM_FILES:shutil.copyfile(assets/n,alarm/n)
shutil.copyfile(_layout.locate(assets/"更新日志.txt"),_layout.locate(alarm/"更新日志.txt"))
(_layout.locate(alarm/"使用说明.txt")).write_text(VERSION+" 仅供本地人工查看提醒。程序与资源请放在同一目录，注意保管本地记录。",encoding="utf-8-sig")
archive(stage_dir,LIE_NAME,VERSION,[LIE_NAME+".exe","使用说明.txt","更新日志.txt",*ALARM_FILES])
LOG.close()
release=Path(HERE)/"release"
release.mkdir(exist_ok=True)
plain(release)
dest=release/(time.strftime("%Y%m%d_%H%M%S")+"_"+uuid.uuid4().hex[:8])
stage_dir.rename(dest)
print("完成：",dest)
_workspace.cleanup()
