# -*- coding: utf-8 -*-
"""
从北斗客户端的 Data 资料夹直接汇出地图资料（不用上网，资料跟伺服器用的客户端完全一致）。
产生的 <地图ID>.json 跟 maplestory.io 的格式相容，视觉系原本的功能都能直接用。
另外附中文地图名、中文怪物名。
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import base64
import json
import os

import cv2

from 连接与构建.图像解析 import load_img, canvas_bgra

_str_cache = {}


def _i(v, d=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


def find_map_img(client_dir, map_id):
    mid = str(map_id).zfill(9)
    for base in (os.path.join(client_dir, "Data", "Map", "Map"), os.path.join(client_dir, "Map", "Map")):
        p = _layout.locate(os.path.join(base, f"Map{mid[0]}", f"{mid}.img"))
        if os.path.exists(_layout.locate(p)):
            return p
    return None


def _strings(client_dir, name):
    key = (client_dir, name)
    if key not in _str_cache:
        p = os.path.join(client_dir, "Data", "String", f"{name}.img")
        _str_cache[key] = load_img(p) if os.path.exists(_layout.locate(p)) else {}
    return _str_cache[key]


def map_names(client_dir):
    """{地图ID: (街名, 地图名)}"""
    out = {}
    for region in (_strings(client_dir, "Map") or {}).values():
        if isinstance(region, dict):
            for mid, d in region.items():
                if isinstance(d, dict) and mid.isdigit():
                    out[int(mid)] = (d.get("streetName", ""), d.get("mapName", ""))
    return out


def mob_names(client_dir):
    return {int(k): v.get("name", "") for k, v in (_strings(client_dir, "Mob") or {}).items()
            if k.isdigit() and isinstance(v, dict)}


def export_map(client_dir, map_id):
    path = find_map_img(client_dir, map_id)
    if not path:
        raise FileNotFoundError(f"客户端里找不到地图 {map_id}")
    m = load_img(path)
    info = m.get("info") or {}
    if "link" in info:                                   # 连结到别张图的地图
        return export_map(client_dir, info["link"])

    fhs = {}
    for layer, groups in (m.get("foothold") or {}).items():
        for gid, segs in (groups or {}).items():
            for fid, f in (segs or {}).items():
                if isinstance(f, dict):
                    fhs[str(fid)] = {"id": _i(fid), "next": _i(f.get("next")), "prev": _i(f.get("prev")),
                                     "piece": _i(f.get("piece")), "x1": _i(f.get("x1")), "x2": _i(f.get("x2")),
                                     "y1": _i(f.get("y1")), "y2": _i(f.get("y2")),
                                     "layerId": _i(layer), "groupId": _i(gid)}
    lr = m.get("ladderRope") or {}
    ladders = [{"x": _i(l.get("x")), "y1": _i(l.get("y1")), "y2": _i(l.get("y2")), "isLadder": bool(_i(l.get("l")))}
               for k, l in sorted(lr.items(), key=lambda kv: _i(kv[0])) if isinstance(l, dict)]
    portals = []
    for k, p in sorted((m.get("portal") or {}).items(), key=lambda kv: _i(kv[0])):
        if isinstance(p, dict):
            portals.append({"portalName": p.get("pn", ""), "toName": p.get("tn", ""), "type": _i(p.get("pt")),
                            "toMap": _i(p.get("tm")), "x": _i(p.get("x")), "y": _i(p.get("y")), "index": _i(k)})
    mnames = mob_names(client_dir)
    mobs, npcs = [], []
    for k, l in sorted((m.get("life") or {}).items(), key=lambda kv: _i(kv[0])):
        if not isinstance(l, dict):
            continue
        e = {"x": _i(l.get("x")), "y": _i(l.get("cy", l.get("y"))), "walkAreaX1": _i(l.get("rx0")),
             "walkAreaX2": _i(l.get("rx1")), "id": _i(l.get("id")), "footholdId": _i(l.get("fh")),
             "hidden": bool(_i(l.get("hide"))), "index": _i(k)}
        if l.get("type") == "m":
            e["name"] = mnames.get(e["id"], "")
            mobs.append(e)
        elif l.get("type") == "n":
            npcs.append(e)
    mm = m.get("miniMap") or {}
    mini = None
    if mm and mm.get("canvas") is not None:
        img = canvas_bgra(mm["canvas"])
        ok, png = cv2.imencode(".png", img)
        mini = {"centerX": _i(mm.get("centerX")), "centerY": _i(mm.get("centerY")),
                "width": _i(mm.get("width")), "height": _i(mm.get("height")),
                "magnification": _i(mm.get("mag")), "canvas": base64.b64encode(png.tobytes()).decode()}
    street, name = map_names(client_dir).get(int(map_id), ("", ""))
    if "VRLeft" in info:
        L, T, R, B = _i(info["VRLeft"]), _i(info["VRTop"]), _i(info["VRRight"]), _i(info["VRBottom"])
    else:                                                  # 没有 VR 就用平台范围
        xs = [v for f in fhs.values() for v in (f["x1"], f["x2"])] or [0]
        ys = [v for f in fhs.values() for v in (f["y1"], f["y2"])] or [0]
        L, R, T, B = min(xs), max(xs), min(ys) - 250, max(ys) + 100
    return {"id": int(map_id), "name": name, "streetName": street, "source": "client",
            "backgroundMusic": info.get("bgm", ""), "returnMap": _i(info.get("returnMap")),
            "isTown": bool(_i(info.get("town"))), "isSwim": bool(_i(info.get("swim"))),
            "mapMark": info.get("mapMark", ""), "mobRate": info.get("mobRate", 1.0),
            "portals": portals, "npcs": npcs, "mobs": mobs, "miniMap": mini, "footholds": fhs,
            "ladderRopes": ladders,
            "vrBounds": {"x": L, "y": T, "width": R - L, "height": B - T,
                         "left": L, "top": T, "right": R, "bottom": B}}


def export_to_file(client_dir, map_id, out_dir=".", *, confirm=None):
    from 地图与寻路.地图数据 import MapData
    from 配置与维护.资源安全 import commit_map
    d = export_map(client_dir, map_id)
    if d["miniMap"] is None:
        raise ValueError(f"地图 {map_id} 没有小地图（视觉系靠小地图定位，这张不能用）")
    p = _layout.locate(os.path.join(out_dir, f"{map_id}.json"))
    if commit_map(out_dir,map_id,d,MapData,confirm or (lambda _mid:False))=="cancel":
        raise FileExistsError("未授权替换，保留原图："+str(map_id))
    return p, d


if __name__ == "__main__":
    import sys
    p, d = export_to_file(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else ".",
                          confirm=lambda mid: sys.stdin.isatty() and input(f"备份后替换 {mid}.json？输入 YES 确认：").strip()=="YES")
    print(p, d["streetName"], d["name"], len(d["footholds"]), "fh", len(d["ladderRopes"]), "ladders",
          len(d["mobs"]), "mobs", sorted({(m["id"], m["name"]) for m in d["mobs"]}))
