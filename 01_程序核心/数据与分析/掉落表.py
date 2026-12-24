# -*- coding: utf-8 -*-
"""
怪物掉落表：从北斗服务端（BeiDou.jar 里的 db/migration/*drop_data*.sql）读出「哪只怪会掉哪些物品」。
只读，不改服务端。读一次存成『掉落表.json』，之后直接用。
"""
from 配置与维护 import 目录布局 as _layout
import collections
import json
import os
import re
import zipfile

CACHE = "掉落表.json"
_ROW = re.compile(r"\((\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)\)")


def find_jar(client_dir):
    """北斗客户端资料夹 → 旁边的服务端 BeiDou.jar（一键端的结构：北斗客户端\\Beidou\\server\\BeiDou.jar）。"""
    cands = []
    if client_dir:
        base = os.path.dirname(os.path.abspath(_layout.locate(client_dir)))
        cands += [_layout.locate(os.path.join(base, "Beidou", "server", "BeiDou.jar")),
                  os.path.join(client_dir, "..", "Beidou", "server", "BeiDou.jar")]
    cands += [os.path.join("北斗客户端", "Beidou", "server", "BeiDou.jar")]
    for c in cands:
        if os.path.exists(_layout.locate(c)):
            return os.path.normpath(c)
    return None


def build(jar):
    """从 jar 读掉落资料：{怪物ID: [物品ID…]}（照 migration 档名顺序；有 DELETE 的照着删）。"""
    z = zipfile.ZipFile(jar)
    files = sorted((f for f in z.namelist() if f.endswith(".sql") and "drop_data" in f.lower()
                    and "global" not in f.lower()),
                   key=lambda f: [int(x) for x in re.findall(r"V([\d.]+)__", f)[0].split(".") if x.isdigit()]
                   if re.findall(r"V([\d.]+)__", f) else [0])
    drops = collections.defaultdict(set)
    for f in files:
        s = z.read(f).decode("utf-8", "replace")
        for r in _ROW.findall(s):
            drops[int(r[0])].add(int(r[1]))
        for m in re.finditer(r"DELETE\s+FROM\s+\w+\s+WHERE\s+dropperid\s*=\s*(\d+)\s*;", s, re.I):
            drops.pop(int(m.group(1)), None)
        for m in re.finditer(r"DELETE\s+FROM\s+\w+\s+WHERE\s+itemid\s*=\s*(\d+)\s*;", s, re.I):
            for v in drops.values():
                v.discard(int(m.group(1)))
    return {str(k): sorted(v) for k, v in drops.items()}


def load(app_dir, client_dir, log=None):
    """有快取就用快取；没有就从服务端 jar 读一次存起来。读不到回传 {}。"""
    p = _layout.locate(os.path.join(app_dir, CACHE))
    jar = find_jar(client_dir)
    try:
        with open(_layout.locate(p), encoding="utf-8") as f:
            d = json.load(f)
        if d.get("jar_mtime") == (os.path.getmtime(_layout.locate(jar)) if jar else d.get("jar_mtime")):
            return {int(k): set(v) for k, v in d["drops"].items()}
    except Exception:
        pass
    if not jar:
        return {}
    try:
        drops = build(jar)
    except Exception as e:
        if log:
            log(f"⚠ 读北斗服务端的掉落表失败：{e}")
        return {}
    try:
        with open(_layout.locate(p), "w", encoding="utf-8") as f:
            json.dump({"jar": jar, "jar_mtime": os.path.getmtime(_layout.locate(jar)), "drops": drops}, f, ensure_ascii=False)
    except Exception:
        pass
    if log:
        log(f"📦 已从北斗服务端读出掉落表（{len(drops)} 只怪），存成 {CACHE}")
    return {int(k): set(v) for k, v in drops.items()}


def map_items(table, mob_ids):
    """这张图的怪会掉的物品 ID。"""
    out = set()
    for m in mob_ids:
        out |= table.get(int(m), set())
    return out


SITE_FILE = "本图掉落.json"


def site_items(app_dir, map_id):
    """『本图掉落.json』（冒险岛怀旧服小册子查来的装备＋卷轴清单）里这张图的物品 ID。没有回传 None。"""
    try:
        with open(_layout.locate(os.path.join(app_dir, SITE_FILE)), encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return None
    e = d.get(str(map_id))
    if not e:
        return None
    return {int(k) for k in (e.get("items") or {})}


OFFICIAL = "官方掉落表.json"
USE_BEIDOU = False          # 北斗服务端掉落表：12/01 起不用（一律以国服官方怀旧客户端为准）


def load_official(app_dir, log=None):
    """国服官方怀旧客户端的怪物图鉴（MonsterBook）掉落清单：{怪物 id: {物品 id…}}。
    打包时附 官方掉落表.json；没有的话从 D:\\MXD 客户端现读一次再存起来。"""
    p = _layout.locate(os.path.join(app_dir, OFFICIAL))
    try:
        with open(_layout.locate(p), encoding="utf-8") as f:
            d = json.load(f)
        return {int(k): set(v) for k, v in d.get("mobs", {}).items()}
    except Exception:
        pass
    try:
        import 战斗与巡逻.核心运行 as _bot
        import glob as _glob
        import 连接与构建.客户端资源 as mxd_client
        root = getattr(_bot, "MXD_CLIENT", "") or r"D:\MXD"
        for b in mxd_client.find_bundles(root):
            if os.path.getsize(_layout.locate(b)) > 20 * 1024 * 1024:
                continue
            for sf in mxd_client.read_bundle(b).values():
                for name, blob in mxd_client._objects(sf):
                    if name == "MonsterBook":
                        t = mxd_client.parse_wzjs(blob)
                        out = {k: sorted(int(x) for x in (v.get("reward") or {}).values())
                               for k, v in t.items() if isinstance(v, dict)}
                        with open(_layout.locate(p), "w", encoding="utf-8") as f:
                            json.dump({"source": "国服官方怀旧客户端 MonsterBook", "mobs": out}, f, ensure_ascii=False)
                        if log:
                            log(f"📦 已从官方客户端读出怪物图鉴掉落清单（{len(out)} 只怪），存成 {OFFICIAL}")
                        return {int(k): set(v) for k, v in out.items()}
    except Exception as e:
        if log:
            log(f"⚠ 读官方客户端的怪物图鉴失败：{e}")
    return {}


def items_for_map(app_dir, client_dir, md, log=None):
    """这张图会掉的值钱物品：先看『本图掉落.json』，再用国服官方怪物图鉴（MonsterBook）。回传 (物品集合, 来源)。"""
    it = site_items(app_dir, md.id)
    if it:
        return it, "本图掉落.json"
    off = load_official(app_dir, log)
    if off:
        it = set()
        for m in md.mobs:
            it |= off.get(int(m["id"]), set())
        if it:
            return it, "官方怪物图鉴"
    if USE_BEIDOU:
        tbl = load(app_dir, client_dir, log)
        if tbl:
            it = map_items(tbl, {m["id"] for m in md.mobs})
            if it:
                return it, "北斗掉落表"
    return None, ""
