"""
怪物 ID → 名称（monster_names.json：{"6230602": {"chinese": "骷髅士官", "english": "Officer Skeleton"}, ...}）
没有中文名的用英文名，都没有就显示 ID。
"""
from 配置与维护 import 目录布局 as _layout
import json
import os

_NAMES = None
NAMES_FILE = "monster_names.json"


def _load():
    global _NAMES
    if _NAMES is None:
        _NAMES = {}
        if os.path.exists(_layout.locate(NAMES_FILE)):
            try:
                with open(_layout.locate(NAMES_FILE), encoding="utf-8") as f:
                    _NAMES = json.load(f)
            except Exception:
                _NAMES = {}
    return _NAMES


def mob_name(mob_id) -> str:
    """'6230602' → '骷髅士官'。档名带副档名或路径也可以。"""
    key = os.path.splitext(os.path.basename(str(mob_id)))[0]
    info = _load().get(key) or {}
    return info.get("chinese") or info.get("english") or key


def mob_label(mob_id) -> str:
    """'6230602' → '骷髅士官 (6230602)'。"""
    key = os.path.splitext(os.path.basename(str(mob_id)))[0]
    name = mob_name(key)
    return name if name == key else f"{name} ({key})"
