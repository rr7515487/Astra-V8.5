"""
地图中文名：map_names.json（{"101030112": "第3军营", ...}）
下载地图包时，会顺便到冒险岛小册子网站查中文名，查不到可以在介面上自己改名。
"""
from 配置与维护 import 目录布局 as _layout
import json
import os
import re
import urllib.request
from functools import lru_cache
from pathlib import Path
import sys

NAMES_FILE = "map_names.json"
_cache = None


def _load():
    global _cache
    if _cache is None:
        try:
            with open(_layout.locate(NAMES_FILE), encoding="utf-8") as f:
                _cache = {str(k): v for k, v in json.load(f).items()}
        except Exception:
            _cache = {}
    return _cache


def map_name(map_id, fallback=""):
    return _load().get(str(map_id), fallback)


@lru_cache(maxsize=1)
def _official_names():
    root=Path(sys.executable if getattr(sys,"frozen",False) else Path(__file__).parent).resolve().parent
    paths=[_layout.locate(root/"map_names_cn.json")]
    if getattr(sys,"_MEIPASS",None):
        paths.append(_layout.locate(Path(sys._MEIPASS)/"defaults"/"map_names_cn.json"))
    for path in paths:
        try:
            table=json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(table,dict):return table
        except (OSError,ValueError):pass
    return {}

def _map_key(map_id):
    s=str(map_id).strip()
    return (s.lstrip("0") or "0") if s.isdecimal() else s

# 仅作显示兜底，优先使用用户别名、地图内中文名与国服名称表。
# 参考怀旧版地图资料。未核实的两项按客户端地图标记和背景音乐标注。
_SUPPLEMENT = {
    "211041900": ("通道", "神秘岛"),
    "211042000": ("艰苦洞穴Ⅰ", "神秘岛"),
    "211042100": ("艰苦洞穴Ⅱ", "神秘岛"),
    "211042101": ("连环洞穴", "神秘岛"),
    "211042200": ("艰苦洞穴Ⅲ", "神秘岛"),
    "280020000": ("火山心藏Ⅰ", "神秘岛"),
    "876015000": ("魔法密林（暂名）", "金银岛"),
    "993000400": ("废矿区（暂名）", "神秘岛"),
}

def _names_for_display(map_id, local_name="", local_street=""):
    s=str(map_id).strip()
    key=_map_key(s)
    alias=map_name(s) or map_name(key) or map_name(key.zfill(9))
    if alias:return alias,local_street
    if isinstance(local_name,str) and re.search(r"[\u3400-\u9fff]",local_name):
        return local_name,local_street
    official=_official_names().get(key,())
    if (isinstance(official,list) and len(official)==2 and all(isinstance(x,str) for x in official)
            and official[1]):
        street,name=official
        return name,street
    return _SUPPLEMENT.get(key, (local_name,local_street))

def display_map_name(map_id, fallback=""):
    return _names_for_display(map_id,fallback)[0]

def map_list_label(map_id, local_name="", local_street=""):
    name,street=_names_for_display(map_id,local_name,local_street)
    return f"{name}　({map_id})"+(f"　{street}" if street and street!=name else "") if name else (f"{map_id}　{street}" if street else str(map_id))

def set_map_name(map_id, name):
    d = _load()
    name = (name or "").strip()
    if name:
        d[str(map_id)] = name
    else:
        d.pop(str(map_id), None)
    from pathlib import Path
    from 配置与维护.配置存储 import atomic
    atomic(_layout.locate(Path(NAMES_FILE)),json.dumps(d,ensure_ascii=False,indent=2).encode())


def lookup_online(map_id, timeout=15):
    """到 mxdc.dvg.cn 查地图中文名（网页标题：『第1军营 - 地图详情 - …』）。查不到回传空字串。"""
    try:
        req = urllib.request.Request(f"https://mxdc.dvg.cn/map_info.php?id={map_id}",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            html = r.read().decode("utf-8", "replace")
        m = re.search(r"<title>\s*(.*?)\s*-\s*地图详情", html, re.S)
        return m.group(1).strip() if m else ""
    except Exception:
        return ""
