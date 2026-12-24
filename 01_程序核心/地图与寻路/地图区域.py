# -*- coding: utf-8 -*-
"""
地图按区域分组（按区域汇入用）。
区域照地图 ID 分：大部分看前 3 码，金银岛 101 段再拆成魔法密林 / 勇士部落周边。
名称是 v83 常见的叫法；表里没有的区域，用客户端的街名（最多的那个）当名称。
"""
from 配置与维护 import 目录布局 as _layout
import collections
import os

# (起, 迄, 区域代号, 名称)；先比对这张表，没对到才用前 3 码
RANGES = [
    (101000000, 101029999, "101a", "魔法密林"),
    (101030000, 101049999, "101b", "勇士部落周边"),
]
NAMES = {
    "100": "射手村", "101": "魔法密林 / 勇士部落", "102": "勇士部落", "103": "废弃都市", "104": "明珠港",
    "105": "林中之城 / 地下城", "110": "黄金海滩",
    "120": "诺特勒斯号", "200": "天空之城", "211": "冰封雪域 / 废矿区", "220": "玩具城", "221": "地球防御本部",
    "222": "童话村", "230": "水下世界", "240": "神木村", "250": "武陵", "251": "百草堂", "260": "阿里安特",
    "261": "玛加提亚", "270": "时间神殿", "280": "扎昆", "540": "新加坡", "541": "新加坡", "600": "新叶城",
    "680": "婚礼村", "800": "日本", "801": "昭和村",
}


def region_of(mid):
    """地图 ID → 区域代号。"""
    s = str(mid).zfill(9)
    try:
        n = int(s)
    except ValueError:
        return None
    for a, b, key, _ in RANGES:
        if a <= n <= b:
            return key
    return s[:3]


def region_name(key, streets=None):
    for _, _, k, name in RANGES:
        if k == key:
            return name
    if key in NAMES:
        return NAMES[key]
    if streets:
        top = [k for k, _ in collections.Counter(streets).most_common(2) if k and k != "None"]
        if top:
            return "、".join(top)
    return "?"


def region_label(key, name, n, n_mob=None):
    shown = key[:3] + "xxxxxx" if len(key) == 3 else {"101a": "101000000~101029999",
                                                       "101b": "101030000~101049999"}.get(key, key)
    extra = f"，有怪 {n_mob} 张" if n_mob is not None else ""
    return f"{name}　{shown}（{n} 张{extra}）"


# ---------------- 北斗客户端 ----------------
def client_map_ids(client_dir):
    """客户端里所有地图档的 ID（看 Data/Map/Map/Map0~9 资料夹的档名，很快）。"""
    out = []
    for base in (os.path.join(client_dir, "Data", "Map", "Map"), os.path.join(client_dir, "Map", "Map")):
        if not os.path.isdir(_layout.locate(base)):
            continue
        for sub in sorted(os.listdir(_layout.locate(base))):
            d = _layout.locate(os.path.join(base, sub))
            if sub.startswith("Map") and os.path.isdir(_layout.locate(d)):
                out += [fn[:-4] for fn in os.listdir(_layout.locate(d)) if fn.endswith(".img") and fn[:-4].isdigit()]
        if out:
            break
    return sorted(set(out), key=int)


def client_regions(client_dir):
    """[(区域代号, 名称, 张数)]"""
    try:
        from 连接与构建.资源导出 import map_names
        names = map_names(client_dir)
    except Exception:
        names = {}
    groups = collections.defaultdict(list)
    for mid in client_map_ids(client_dir):
        groups[region_of(mid)].append(mid)
    out = []
    for key, ids in sorted(groups.items()):
        streets = [(names.get(int(m)) or ("", ""))[0] for m in ids]
        out.append((key, region_name(key, streets), len(ids)))
    return out


def client_region_ids(client_dir, key):
    return [m for m in client_map_ids(client_dir) if region_of(m) == key]
