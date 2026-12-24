"""Offline check of independently approved distribution resources. No trust on first use."""
from 配置与维护 import 目录布局 as _layout
import hashlib, json, os, stat, re, zipfile
from pathlib import Path

ASSETS = frozenset(("inventory_title.png", "使用说明_原稿.txt", "更新日志.txt",
                    "monster_names.json","map_names.json","map_names_cn.json","官方掉落表.json","astra_drops.sqlite",
                    "通用梯子.png","测谎标题1.png","测谎标题2.png","神圣祈祷图示.png","icon.ico","icon.png"))


def plain(p):
    if p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("发行资源不可使用链接")
    if p.is_file() and p.stat().st_nlink!=1:
        raise ValueError("发行资源不可使用硬链接")
    return p


def stage(root,dest,pin):
    if not re.fullmatch("[0-9a-fA-F]{64}",pin or ""):
        raise ValueError("缺少经过独立审核的清单摘要 ASTRA_RELEASE_MANIFEST_SHA256，见 安全迁移.md")
    source=plain(Path(root)/"clean_release")
    data=plain(source/"SHA256.json").read_bytes()
    if hashlib.sha256(data).hexdigest()!=pin.lower():
        raise ValueError("清单与审批摘要不一致")
    approved=json.loads(data.decode("utf-8-sig"))
    if not isinstance(approved,dict) or set(approved)!=ASSETS:
        raise ValueError("发行资源清单与白名单不一致")
    dest=Path(dest)
    dest.mkdir()
    for name in sorted(ASSETS):
        asset=plain(source/name)
        if not asset.is_file():raise ValueError(name)
        h=hashlib.sha256()
        with asset.open("rb") as f,(dest/name).open("xb") as out:
            for chunk in iter(lambda:f.read(1048576),b""):
                h.update(chunk);out.write(chunk)
        if approved[name]!=h.hexdigest():
            raise ValueError("发行资源未经审批或已改变："+name)
    return dest


def archive(root,name,version,files):
    root=Path(root)
    files=tuple(files)
    if len(files)!=len(set(files)) or any(Path(x).name!=x for x in files):
        raise ValueError("发布目标不合法")
    folder=_layout.locate(root/name)
    if {x.name for x in folder.iterdir()}!=set(files):raise ValueError("存在非发布文件")
    target=root/(name+"_"+version+".zip")
    with zipfile.ZipFile(target,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for n in files:z.write(plain(folder/n),name+"/"+n)
    with zipfile.ZipFile(target) as z:
        if z.testzip() or z.namelist()!=[name+"/"+n for n in files]:
            raise ValueError("压缩包校验失败")
    return target
