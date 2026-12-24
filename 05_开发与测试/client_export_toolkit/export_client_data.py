"""客户端数据导出器。

能力：
- 可导出：地图目录、世界边界、WZJS foothold/portal/ladder 坐标、miniMap 元数据、
  TextAsset 数据表；有 Suite MCP 时可选导出单图详情/全景。
- 当前 Unity 客户端 miniMap.canvas 节点为 0，canvas 宽高按
  round(width/mag)、round(height/mag) 推导，不伪造小地图 PNG。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_CLIENT = Path(os.environ.get("MAPLE_CLIENT_ROOT", r"D:\mxdonline\mxdclassic"))
DEFAULT_MCP = Path(os.environ.get(
    "WZ_YOLO_MCP",
    r"D:\WZ_YOLO_Suite_v1_7_2_win64\3_YOLO_Detector_Lite\bin\YOLO_Auto_MCP.exe"))
OUT_DIR = ROOT / "data" / "client"


def bundle_dir(client: Path) -> Path:
    return client / "Maplestory_Classic_Data" / "StreamingAssets" / "aa" / "w"


def load_map_catalog(client: Path) -> dict:
    """从客户端 TextAsset(Map) 读取 1750 张地图的名称/街道/描述。"""
    import UnityPy

    root = bundle_dir(client)
    for p in sorted(root.glob("*.bundle")):
        try:
            env = UnityPy.load(str(p))
        except Exception:
            continue
        for obj in env.objects:
            if obj.type.name != "TextAsset":
                continue
            try:
                d = obj.read()
                if getattr(d, "m_Name", "") != "Map":
                    continue
                text = d.m_Script
                if not isinstance(text, str):
                    text = text.decode("utf-8", "replace")
                return json.loads(text)
            except Exception:
                continue
    return {}


def mcp_call(mcp: Path, tool: str, args: dict, timeout: int = 300) -> dict:
    cmd = [str(mcp), "call", tool, "--args-json", json.dumps(args, ensure_ascii=False)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "mcp call failed")[:800])
    return json.loads(r.stdout)


def load_wzjs_map(client: Path, map_id: int):
    """从客户端 bundle 直接解码 WZJS 地图几何。"""
    import UnityPy
    from wzjs_reader import WzjsMap

    target = f"{int(map_id):09d}"
    for p in sorted(bundle_dir(client).glob("*.bundle")):
        try:
            env = UnityPy.load(str(p))
        except Exception:
            continue
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour":
                continue
            try:
                if str(getattr(obj.read(check_read=False), "m_Name", "")) != target:
                    continue
                return WzjsMap(obj.get_raw_data(), target)
            except Exception:
                continue
    return None


def export_map(client: Path, mcp: Path, map_id: int, catalog: dict) -> dict:
    detail = mcp_call(mcp, "inspect_client_maps", {
        "client_root": str(client), "map_id": int(map_id),
        "hunting_only": False, "limit": 1,
    })
    md = detail.get("map_detail") or {}
    bounds = md.get("world_bounds") or [0, 0, 0, 0]
    l, t, r, b = [float(x) for x in bounds]
    width, height = r - l, b - t
    cat = catalog.get(str(map_id)) or {}

    out = {
        "map_id": str(map_id),
        "name": cat.get("mapName", ""),
        "region": cat.get("streetName", ""),
        "description": cat.get("mapDesc", ""),
        "vr_left": l, "vr_top": t, "vr_right": r, "vr_bottom": b,
        "world_w": width, "world_h": height,
        "minimap": {
            "width": width, "height": height,
            "center_x": width / 2.0, "center_y": height / 2.0,
            "mag": 1.0, "canvas_width": width, "canvas_height": height,
            "derived_from_bounds": True,
        },
        "footholds": [],
        "portals": [],
        "ladders": [],
        "geometry_ready": False,
        "client_meta": {
            "foothold_count": md.get("foothold_count", 0),
            "npc_count": md.get("npc_count", 0),
            "mobs": md.get("mobs", []),
            "drops": md.get("drops", []),
        },
        "geometry_note": "套件只导出 foothold 数量，不含坐标；需 WZJS 解码器补齐",
    }

    wz = load_wzjs_map(client, map_id)
    if wz is not None:
        info = wz.info()
        fhs = wz.footholds(int(md.get("foothold_count") or 0) or None)
        mm = wz.minimap()
        try:
            vl = float(info.get("VRLeft", l)); vr = float(info.get("VRRight", r))
            vt = float(info.get("VRTop", t)); vb = float(info.get("VRBottom", b))
            if vl < vr and vt < vb:
                l, t, r, b = vl, vt, vr, vb
                out.update({"vr_left": l, "vr_top": t, "vr_right": r, "vr_bottom": b,
                            "world_w": r - l, "world_h": b - t})
        except Exception:
            pass
        if mm.get("width") and mm.get("height"):
            out["minimap"] = {
                "width": float(mm["width"]), "height": float(mm["height"]),
                "center_x": float(mm.get("centerX", 0)),
                "center_y": float(mm.get("centerY", 0)),
                "mag": float(mm.get("mag", 1) or 1),
                # WZJS 的 miniMap width/height 即完整底图尺寸，视口匹配需要它
                "canvas_width": float(mm["width"]), "canvas_height": float(mm["height"]),
                "derived_from_bounds": False,
            }
        out["footholds"] = fhs
        out["portals"] = wz.portals()
        out["ladders"] = wz.ladders()
        expected = int(md.get("foothold_count") or 0)
        out["geometry_ready"] = bool(fhs) and (not expected or len(fhs) == expected)
        out["geometry_note"] = (
            f"WZJS 解码：{len(fhs)} foothold"
            + ("" if out["geometry_ready"] else "（与 MCP 数量不符）"))
    return out


def export_panorama(client: Path, mcp: Path, map_id: int, out_dir: Path,
                    timeout: int = 600) -> Optional[Path]:
    tmp = out_dir / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    args = {
        "client_root": str(client),
        "map_id": int(map_id),
        "images_per_map": 1,
        "val_ratio": 0.0,
        "max_workers": 1,
        "seed": 1,
        "output_dir": str(tmp),
        "synthesis_overrides": {
            "full_map_mode": True,
            "render_scale": 1.0,
            "min_mobs_per_image": 0,
            "max_mobs_per_image": 0,
            "enable_drops": False,
            "empty_bg_prob": 1.0,
            "enable_main_character": False,
            "enable_player_negatives": False,
            "enable_pet_negatives": False,
            "enable_random_npc_negatives": False,
            "enable_combat_occlusion": False,
        },
    }
    res = mcp_call(mcp, "generate_dataset", args, timeout=timeout)
    images = list(Path(res["output_dir"]).glob("images/train/*.jpg"))
    if not images:
        return None
    target = out_dir / "panoramas" / f"{map_id}.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(images[0], target)
    return target


def export_databases(client: Path, out_dir: Path) -> int:
    """导出客户端 TextAsset（Mob/Item/Skill/Npc 等数据表）。"""
    import UnityPy

    root = bundle_dir(client)
    db_dir = out_dir / "db"
    db_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    seen = set()
    for p in sorted(root.glob("*.bundle")):
        try:
            env = UnityPy.load(str(p))
        except Exception:
            continue
        for obj in env.objects:
            if obj.type.name != "TextAsset":
                continue
            try:
                d = obj.read()
                name = str(getattr(d, "m_Name", "") or "")
                import re
                if not re.fullmatch(r"[\w-][\w .-]{0,100}",name) or name=="_manifest" or name in seen:
                    continue
                seen.add(name)
                text = d.m_Script
                if not isinstance(text, str):
                    text = bytes(text).decode("utf-8", "replace")
                ext = ".json" if text.lstrip().startswith(("{", "[")) else ".txt"
                target = db_dir / f"{name}{ext}"
                target.write_text(text, encoding="utf-8")
                manifest[name] = {"file": target.name, "bytes": target.stat().st_size}
            except OSError:
                raise
            except Exception:
                continue
    (db_dir / "_manifest.json").write_text(
        json.dumps({"count": len(manifest), "assets": manifest},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[db] {len(manifest)} 个文本数据表 -> {db_dir}")
    return len(manifest)


def export_all_geometry(client: Path, catalog: dict, target: Optional[Path] = None, bundle_name: str = "", subset=None) -> int:
    """一次性从客户端 bundle 解码所有地图几何，默认写入 data/maps。"""
    import UnityPy
    from wzjs_reader import WzjsMap

    target = Path(target) if target else (ROOT / "data" / "maps")
    target.mkdir(parents=True, exist_ok=True)
    count = 0
    seen: set[str] = set()
    bundles = ([bundle_dir(client) / bundle_name] if bundle_name
               else sorted(bundle_dir(client).glob("json_*.bundle")))
    for p in bundles:
        try:
            env = UnityPy.load(str(p))
        except Exception:
            continue
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour":
                continue
            try:
                nm = str(getattr(obj.read(check_read=False), "m_Name", ""))
            except Exception:
                continue
            if not nm.isdigit():
                continue
            mid = str(int(nm))
            if subset is not None and mid not in subset:
                continue
            if mid in seen:
                raise ValueError("重复地图编号："+mid)
            seen.add(mid)
            try:
                wz = WzjsMap(obj.get_raw_data(), nm)
                fhs = wz.footholds(wz.foothold_expected() or None)
                portals = wz.portals()
                ladders = wz.ladders()
                # 有些城镇（明珠港/废弃都市）没有 foothold，但仍有传送门和梯绳；
                # 不能因为 fhs 为空就把整张地图丢掉。
                if not fhs and not portals and not ladders:
                    continue
                cat = catalog.get(mid) or catalog.get(nm) or {}
                info = wz.info()
                mm = wz.minimap()
                vl = float(info.get("VRLeft", 0)); vr = float(info.get("VRRight", 0))
                vt = float(info.get("VRTop", 0)); vb = float(info.get("VRBottom", 0))
                if not (vl < vr and vt < vb):
                    xs = [v for f in fhs for v in (f["x1"], f["x2"])]
                    ys = [v for f in fhs for v in (f["y1"], f["y2"])]
                    if not xs:
                        xs = [p["x"] for p in portals] + [p["x"] for p in ladders]
                        ys = [p["y"] for p in portals] + [p["y1"] for p in ladders] + [p["y2"] for p in ladders]
                    if xs and ys:
                        vl, vr, vt, vb = min(xs), max(xs), min(ys), max(ys)
                    else:
                        vl = vt = 0.0
                        vr = vb = 1.0
                mm_w = float(mm.get("width", 0) or 0)
                mm_h = float(mm.get("height", 0) or 0)
                mm_mag = float(mm.get("mag", 1) or 1)
                if mm_mag <= 0:
                    mm_mag = 1.0
                derived = not (mm_w > 0 and mm_h > 0)
                if derived:
                    mm_w, mm_h = vr - vl, vb - vt
                    center_x, center_y = vl + mm_w / 2.0, vt + mm_h / 2.0
                    canvas_w = round(mm_w)
                    canvas_h = round(mm_h)
                else:
                    center_x = float(mm.get("centerX", 0) or 0)
                    center_y = float(mm.get("centerY", 0) or 0)
                    # 当前 Unity 客户端 miniMap.canvas=0；用源图尺寸/mag
                    # 还原屏幕 canvas，供滚动视口匹配使用。
                    canvas_w = round(mm_w / mm_mag)
                    canvas_h = round(mm_h / mm_mag)
                data = {
                    "map_id": mid,
                    "name": cat.get("mapName", ""),
                    "region": cat.get("streetName", ""),
                    "description": cat.get("mapDesc", ""),
                    "vr_left": vl, "vr_top": vt, "vr_right": vr, "vr_bottom": vb,
                    "world_w": vr - vl, "world_h": vb - vt,
                    "minimap": {
                        "width": mm_w, "height": mm_h,
                        "center_x": center_x, "center_y": center_y,
                        "mag": mm_mag,
                        "canvas_width": canvas_w, "canvas_height": canvas_h,
                        "derived_from_bounds": derived,
                    },
                    "footholds": fhs,
                    "portals": portals,
                    "ladders": ladders,
                    "geometry_ready": bool(fhs),
                    "client_meta": {"foothold_count": len(fhs)},
                    "geometry_note": ("WZJS 解码：" + f"{len(fhs)} foothold"
                                      + ("" if fhs else "；无 foothold，仅 portal/ladder")),
                }
                (target / f"{mid}.json").write_text(
                    json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf-8")
                count += 1
                if count % 100 == 0:
                    print(f"[geometry] {count} ...", flush=True)
            except Exception as exc:
                raise RuntimeError(f"地图几何处理失败：{nm}") from exc
    print(f"[geometry] {count} 张地图 -> {target}")
    return count


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", default=str(DEFAULT_CLIENT))
    ap.add_argument("--mcp", default=str(DEFAULT_MCP))
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--maps", default="", help="逗号分隔的地图 ID；留空只导目录")
    ap.add_argument("--panorama", default="", help="逗号分隔的地图 ID，导出 1:1 全景")
    ap.add_argument("--catalog-only", action="store_true")
    ap.add_argument("--dbs", action="store_true", help="导出 Mob/Item/Skill/Npc 等文本数据表")
    ap.add_argument("--geometry-all", action="store_true", help="解码客户端全部地图几何")
    ap.add_argument("--geometry-out", default="", help="地图 JSON 输出目录；默认 data/maps")
    ap.add_argument("--geometry-bundle", default="", help="只解析指定 bundle（例如含 1750 张地图的 json_*.bundle）")
    args = ap.parse_args()

    client, mcp = Path(args.client), Path(args.mcp)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    catalog = load_map_catalog(client)
    (out / "catalog.json").write_text(
        json.dumps({"count": len(catalog), "maps": catalog}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"[catalog] {len(catalog)} 张地图 -> {out/'catalog.json'}")

    if args.dbs:
        export_databases(client, out)
    if args.geometry_all:
        export_all_geometry(client, catalog, Path(args.geometry_out) if args.geometry_out else None,
                            bundle_name=args.geometry_bundle, subset={str(int(x)) for x in args.maps.split(',')} if args.maps else None)
        return 0

    if args.catalog_only:
        return 0

    ids = [int(x) for x in args.maps.split(",") if x.strip()]
    (out / "maps").mkdir(exist_ok=True)
    for mid in ids:
        t0 = time.time()
        data = export_map(client, mcp, mid, catalog)
        p = out / "maps" / f"{mid}.json"
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[map] {mid} {data['name']} bounds={data['vr_left']},{data['vr_top']},"
              f"{data['vr_right']},{data['vr_bottom']} footholds={data['client_meta']['foothold_count']} "
              f"({time.time()-t0:.1f}s)")

    pan_ids = [int(x) for x in args.panorama.split(",") if x.strip()]
    for mid in pan_ids:
        t0 = time.time()
        p = export_panorama(client, mcp, mid, out)
        print(f"[panorama] {mid} -> {p} ({time.time()-t0:.1f}s)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
