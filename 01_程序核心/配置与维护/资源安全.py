"""Single-map and plan persistence. No GUI or project startup on import."""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import hashlib
import json
import os
import shutil
import stat
import tempfile
import threading
import uuid
import zipfile

def _publish_new(stage, destination):
    """Windows rename fails if the destination exists. POSIX rename overwrites."""
    if os.name == "nt":
        os.rename(stage, destination)
    else:
        os.link(stage, destination)



_commit_lock = threading.Lock()


def plain(p):
    if p.is_symlink() or (p.exists() and getattr(p.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("不允许链接")
    return p


def current(p):
    plain(p)
    return hashlib.sha256(p.read_bytes()).digest() if p.exists() else None


def commit_map(root, mid, data, validate, confirm):
    root, mid = Path(root).resolve(), str(mid)
    if not mid.isascii() or not mid.isdigit():
        raise ValueError("地图 ID 不合法")
    target = root / (mid+".json")
    old = current(target)
    if isinstance(data, bytes):
        data = json.loads(data.decode("utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("footholds"), dict) or not data.get("miniMap"):
        raise ValueError("地图缺少有效小地图或平台结构")
    for field in ("id","mapId"):
        if data.get(field) is not None and int(data[field]) != int(mid):
            raise ValueError("地图编号不符")
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    with tempfile.TemporaryDirectory(dir=root,prefix=".check-map-") as tmp:
        stage = Path(tmp)/target.name
        with stage.open("xb") as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        parsed=validate(str(stage))
        if parsed is not None and hasattr(parsed,"platforms"):
            if not parsed.platforms or min(parsed.world_w,parsed.world_h,parsed.canvas_w,parsed.canvas_h)<=0:
                raise ValueError("地图缺少可用平台或有效尺寸")
            if data["miniMap"].get("canvas") and parsed.canvas is None:
                raise ValueError("小地图图像损坏")
        if old is not None:
            try:
                same = json.loads(target.read_text(encoding="utf-8-sig")) == data
            except (UnicodeError, ValueError):
                same = False
            if same:
                return "same"
            if not confirm(mid):
                return "cancel"
        with _commit_lock:
            if current(target)!=old:
                raise RuntimeError("地图刚刚被更改，请重新核对")
            if old is None:
                # Publish the fully written file only if the name is still unoccupied.
                _publish_new(stage,target)
            else:
                folder = plain(root/"地图导入备份")
                folder.mkdir(exist_ok=True)
                saved = folder/(mid+"_"+uuid.uuid4().hex+".json")
                with target.open("rb") as src, saved.open("xb") as dst:
                    shutil.copyfileobj(src,dst)
                    dst.flush();os.fsync(dst.fileno())
                if current(saved)!=old or current(target)!=old:
                    raise RuntimeError("旧地图备份或比对失败")
                os.replace(stage,target)
    return "written"


def export_plan_zip(root, name, info, files, confirm):
    from 配置与维护.方案保护 import safe_part, META, MAX_TOTAL, MAX_FILES, MAX_MANIFEST, _assets
    root=Path(root).resolve()
    path=_layout.locate(root/("方案_"+safe_part(name)+".zip"))
    old=current(path)
    if old is not None and not confirm(path.name):
        return None
    data=dict(info)
    assets={}
    known={}
    for field,file in files.items():
        src=plain(_layout.locate(Path(file))).resolve(strict=True)
        if not src.is_file():
            raise ValueError("引用的资源不是普通文件")
        if src not in known:
            ident="asset%03d" % (len(known)+1)
            if src.suffix.lower()==".onnx":
                ref="模型/"+ident+"/best.onnx"
                meta=plain(src.parent/"model_meta.json")
                if meta.is_file():
                    assets["模型/"+ident+"/model_meta.json"]=meta
            else:
                ref="档案/"+ident+src.suffix.lower()
            known[src]=ref
            assets[ref]=src
        data[field]=known[src]
    used=_assets(data,root,assets)
    if used!=set(assets):
        raise ValueError("导出引用不完整")
    manifest=json.dumps({"PLAN_NAME":name,"PLAN_DATA":data},ensure_ascii=False,allow_nan=False).encode()
    if (len(manifest)>MAX_MANIFEST or len(assets)+1>MAX_FILES or
            len(manifest)+sum(p.stat().st_size for p in assets.values())>MAX_TOTAL):
        raise ValueError("方案资源超限")
    with tempfile.TemporaryDirectory(dir=root,prefix=".plan-export-") as folder:
        stage=Path(folder)/"export.zip"
        with zipfile.ZipFile(stage,"x",zipfile.ZIP_DEFLATED) as z:
            z.writestr(META,manifest)
            for ref,src in assets.items():
                z.write(src,ref)
        with zipfile.ZipFile(stage) as z:
            if z.testzip() or set(z.namelist())!=set(assets)|{META} or sum(i.file_size for i in z.infolist())>MAX_TOTAL:
                raise ValueError("导出包校验失败")
        with _commit_lock:
            if current(path)!=old:
                raise RuntimeError("目标文件已更改，请重新导出")
            if old is None:
                _publish_new(stage,path)
            else:
                os.replace(stage,path)
    return path,len(assets)
