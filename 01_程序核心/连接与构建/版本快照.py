"""Produce a portable private snapshot and a separate common edition."""
from 配置与维护 import 目录布局 as _layout
import json,shutil,zipfile
from pathlib import Path
from 连接与构建.增量更新 import create

def edition(main,version,root):
    base=main.parent
    private=base/"Astra个人版"
    shutil.copytree(main,private)
    def copy(p):
        rel=Path(_layout.logical(p)) if _layout.CLASSIFIED and root==_layout.CORE else p.relative_to(root)
        if rel.is_absolute() or ".." in rel.parts: raise ValueError(p)
        dest=private/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(_layout.locate(p),dest)
    for name in ["config.json","astra_ui.json","工作台.json","工作台草稿.json","人物框校正.json","梯子校正.json","本图掉落.json","路线学习.json","跳梯学习.json","枫叶风铃.wav"]:
        p=_layout.locate(root/name)
        if p.is_file():copy(p)
    for p in root.glob("*.png"):copy(p)
    if _layout.CLASSIFIED and root==_layout.CORE:
        for p,rel in _layout.fixtures("*.png"):
            if p.parent!=root:copy(p)
    for name in ["profiles","模型","mobs/实机"]:
        for p in (_layout.locate(root/name)).rglob("*"):
            if p.is_file() and p.suffix.lower() in (".png",".onnx",".json",".yaml",".jpg"):copy(p)
    cfg=json.loads((_layout.locate(private/"config.json")).read_bytes())
    def paths(x):
        if isinstance(x,list):return [paths(v) for v in x]
        if isinstance(x,dict):return {k:paths(v) for k,v in x.items()}
        if isinstance(x,str):
            for folder in ("模型","profiles","地图数据","地图库"):
                norm=x.replace(chr(92),"/")
                if "/"+folder+"/" in norm:
                    rel=folder+"/"+norm.split("/"+folder+"/",1)[1]
                    if ".." not in rel and (private/rel).is_file():return rel
        return x
    (_layout.locate(private/"config.json")).write_text(json.dumps(paths(cfg),ensure_ascii=False,indent=2),"utf8")
    (private/"个人版请勿转发.txt").write_text("包含个人方案、角色模板、模型和双机连接信息。其他设备请使用通用版。","utf-8-sig")
    out=_layout.locate(base/f"Astra个人版_{version}.zip")
    with zipfile.ZipFile(out,"x",zipfile.ZIP_DEFLATED) as z:
        for p in private.rglob("*"):
            if p.is_file():z.write(p,p.relative_to(base))
    with zipfile.ZipFile(out) as z:
        if z.testzip():raise ValueError("个人版校验失败")

def make_patch(old,new,tool,version):
    dest=new.parent/"更新工具"
    dest.mkdir(exist_ok=True)
    shutil.copyfile(_layout.locate(tool),dest/"Astra更新助手.exe")
    create(old,new,dest/("V2.3.2到"+version+".zip"))
    (dest/"先读我.txt").write_text("仅适用原版 V2.3.2。先关闭程序。解压外层包后运行更新助手，选原安装目录，再选同目录内的补丁 ZIP。回滚时选择安装目录下更新备份中的恢复包。只替换程序与文档，保留原有设置、模型与地图。补丁仅校验完整性，请核对可信来源。","utf-8-sig")
    with zipfile.ZipFile(new.parent/("Astra补丁_V2.3.2到"+version+".zip"),"x",zipfile.ZIP_STORED) as z:
        for f in dest.iterdir():z.write(f,f.name)
