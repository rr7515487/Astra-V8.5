"""Local plan validation. No UI or external effects at import time."""
from 配置与维护 import 目录布局 as _layout
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import stat
import tempfile
import uuid
import zipfile

META = "方案.json"
BUILTIN_SOUNDS = frozenset(("枫叶风铃","星光轻铃","晨间木琴","柔和双音","低音提醒","原版警报"))
MAX_TOTAL = 256 * 1024 * 1024
MAX_MANIFEST = 2 * 1024 * 1024
MAX_FILES = 128
PICTURES = {".png", ".bmp", ".jpg", ".jpeg", ".webp"}
ASSETS = PICTURES | {".wav", ".onnx", ".json"}
RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    p + c for p in ("COM", "LPT") for c in "0123456789¹²³"
}


def safe_part(part):
    if (not isinstance(part, str) or not part or len(part) > 160
            or part.rstrip(" .") != part or part.split(".")[0].upper() in RESERVED
            or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in part)):
        raise ValueError("文件名或方案名不合法")
    return part


def checked_path(name):
    if not isinstance(name, str) or PureWindowsPath(name).anchor:
        raise ValueError("仅允许项目内的相对路径")
    parts = name.split("/")
    for part in parts:
        safe_part(part)
    return parts


def unpack_manifest(raw, fallback):
    if len(raw) > MAX_MANIFEST:
        raise ValueError("方案清单过大")
    info = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(info, dict):
        raise ValueError("方案必须为 JSON 对象")
    name = safe_part((info.get("PLAN_NAME") or fallback).strip())
    data = info.get("PLAN_DATA", info)
    if not isinstance(data, dict) or not data:
        raise ValueError("方案内容为空或格式错误")
    if "PROFILE" in data and data["PROFILE"]:
        safe_part(data["PROFILE"])
    for key in ("SKILLS", "BUFFS", "PLAT_SKILLS", "GR_SKILLS"):
        if key in data and (not isinstance(data[key], list) or
                            any(not isinstance(v, dict) for v in data[key])):
            raise ValueError("方案技能列表不合法")
    return name, data


def _asset_field(key):
    if key == "RECOVERY_PATH":
        return False
    return key in ("MAP_JSON", "YOLO_MODEL", "ALERT_SOUND") or key.endswith(("_PATH", "_ICON", "_TEMPLATE"))


def _assets(data, root, members):
    route = data.get("RECOVERY_PATH")
    if route not in (None, ""):
        import re
        if not isinstance(route,str) or not re.fullmatch(r"[0-9]{1,12}:[0-9]{1,9}(?:,[0-9]{1,9}){1,31}",route):
            raise ValueError("回正路线格式无效")
        ids = list(map(int,route.split(":")[1].split(",")))
        if len(ids) != len(set(ids)):
            raise ValueError("回正路线平台重复")
    for field in ("TAG_DX","TAG_DY"):
        val=data.get(field,0)
        if type(val) is not int or abs(val)>80:
            raise ValueError("脚底偏移必须为 -80 至 80 的整数")
    used = set()
    for key, value in data.items():
        if not _asset_field(key) or not value:
            continue
        if not isinstance(value, str):
            raise ValueError("资源路径类型不合法")
        if key == "ALERT_SOUND":
            if value in BUILTIN_SOUNDS:
                continue
            if Path(value).suffix.lower() != ".wav":
                raise ValueError("提示音只接受内置名称或 WAV")
        ref = value.replace("\\", "/")
        parts = checked_path(ref)
        ext = Path(ref).suffix.lower()
        if ext not in ASSETS:
            raise ValueError("资源文件类型不允许")
        if ext == ".json" and key != "MAP_JSON":
            raise ValueError("非地图参数不能引用 JSON 文件")
        if ref in members:
            if ref == META:
                raise ValueError("方案清单不能作资源")
            used.add(ref)
            data[key] = ref
            if ext == ".onnx":
                metadata = ref.rsplit("/", 1)[0] + "/model_meta.json"
                if metadata in members:
                    used.add(metadata)
        else:
            original = root.joinpath(*parts)
            path = _layout.locate(original)
            if key == "ALERT_SOUND" and not path.is_file():
                raise ValueError("本地提示音不存在")
            if not path.resolve().is_relative_to(root if original==path else _layout.category(parts[0])):
                raise ValueError("资源路径不得离开项目")
    return used


def install(source, base, normalize, confirm):
    """Validate first; only a confirmed import may create new files."""
    path, root = Path(source), Path(base).resolve(strict=True)
    fallback = path.stem.removeprefix("方案_")
    if path.suffix.lower() == ".json":
        with path.open("rb") as f:
            name, data = unpack_manifest(f.read(MAX_MANIFEST + 1), fallback)
        data = normalize(data)
        _assets(data, root, {})
        return (name, data) if confirm(name, 0) else None
    if path.suffix.lower() != ".zip":
        raise ValueError("只支持 JSON 或 ZIP 方案")
    with zipfile.ZipFile(path) as z:
        members = {}
        seen = set()
        total = 0
        if len(z.infolist()) > MAX_FILES:
            raise ValueError("方案文件过多")
        for item in z.infolist():
            ref = item.filename
            if item.orig_filename != ref:
                raise ValueError("文件名不规范")
            parts = checked_path(ref)
            if ref.casefold() in seen:
                raise ValueError("存在重名资源")
            seen.add(ref.casefold())
            kind = stat.S_IFMT(item.external_attr >> 16)
            if kind not in (0, stat.S_IFREG) or item.flag_bits & 1:
                raise ValueError("不允许链接、特殊文件或加密项")
            if ref != META:
                ok_doc = len(parts) == 2 and parts[0] == "档案" and Path(ref).suffix.lower() in ASSETS
                ok_model = len(parts) == 3 and parts[0] == "模型" and (
                    ref.lower().endswith(".onnx") or parts[-1] == "model_meta.json")
                if not (ok_doc or ok_model):
                    raise ValueError("方案资源类型或目录不允许")
            total += item.file_size
            if total > MAX_TOTAL:
                raise ValueError("方案解压尺寸超限")
            members[ref] = item
        if META not in members or members[META].file_size > MAX_MANIFEST:
            raise ValueError("缺少有效方案清单")
        name, data = unpack_manifest(z.read(META), fallback)
        data = normalize(data)
        used = _assets(data, root, members)
        if set(members) - used - {META}:
            raise ValueError("方案含有未引用的文件")
        if not confirm(name, len(used)):
            return None
        if used:
            dest = _layout.locate(root / ("导入方案_" + uuid.uuid4().hex[:16]))
            with tempfile.TemporaryDirectory(dir=root, prefix=".plan-") as scratch:
                stage = Path(scratch) / "assets"
                for ref in sorted(used):
                    target = stage.joinpath(*checked_path(ref))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(members[ref]) as src, target.open("xb") as out:
                        shutil.copyfileobj(src, out, length=1024*1024)
                for key, ref in list(data.items()):
                    if _asset_field(key) and isinstance(ref, str) and ref in used:
                        data[key] = os.path.join(dest.name, *ref.split("/"))
                if dest.exists():
                    raise FileExistsError(dest)
                stage.rename(dest)
        return name, data
