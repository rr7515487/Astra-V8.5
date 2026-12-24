"""把 catalog/地图/数据库整理成 client_export；无需整个项目也能运行。"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
import zipfile
from pathlib import Path


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")


def enrich(pkg, project_name="", wz_export=""):
    from export_guard import clean, number
    project=Path(project_name) if project_name else None
    client = pkg / "data" / "client"

    catalog = load(client / "catalog.json").get("maps") or {}

    existing = []
    local_file = (project / "data" / "client" / "local_maps.json") if project else None
    if local_file and local_file.is_file():
        existing = load(local_file)
    by_id = {str(e.get("map_id", "")): e for e in existing}

    local = []
    for mid, cat in catalog.items():
        name = str(cat.get("mapName", "") or "").strip()
        if not name:
            continue
        entry = by_id.get(str(mid)) or {
            "map_id": int(mid) if str(mid).isdigit() else mid,
            "name_cn": name,
            "name_en": "",
            "street": str(cat.get("streetName", "") or "").strip(),
            "ocr_aliases": [],
            "mob_ids": [],
        }
        entry["name_cn"] = name
        if cat.get("streetName"):
            entry["street"] = str(cat["streetName"]).strip()
        entry.setdefault("name_en", "")
        entry.setdefault("ocr_aliases", [])
        entry.setdefault("mob_ids", [])
        if not entry["ocr_aliases"] and entry.get("street"):
            entry["ocr_aliases"] = [f"{entry['street']}{name}"]
        local.append(entry)
    seen_ids = {str(x.get("map_id", "")) for x in local}
    for e in existing:
        if str(e.get("map_id", "")) not in seen_ids:
            local.append(e)
    write(client / "local_maps.json", local)

    meta_src = (project / "data" / "client" / "minimap_meta.json") if project else None
    img_src = (project / "data" / "client" / "minimap_images") if project else None
    if meta_src and meta_src.is_file():
        meta = load(meta_src)
        maps = meta.get("maps") or {}
        out_img = client / "minimap_images"
        out_img.mkdir(parents=True, exist_ok=True)
        copied = 0
        for mid in list(maps):
            number(mid)
            src = img_src / f"{mid}.png"
            if not src.is_file():
                maps.pop(mid, None)
                continue
            shutil.copyfile(clean(src), out_img / src.name)
            copied += 1
            rec = maps[mid]
            rec.setdefault("source", "external_canvas")
            try:
                data = load(pkg / "data" / "maps" / f"{mid}.json")
                mm = data.get("minimap") or {}
                ratio = max(
                    abs(float(rec["width"]) - float(mm.get("width", 0))) / max(1.0, float(rec["width"])),
                    abs(float(rec["height"]) - float(mm.get("height", 0))) / max(1.0, float(rec["height"])),
                )
                rec["compatible"] = ratio <= 0.08
                rec["compatibility_ratio"] = round(ratio, 4)
            except Exception:
                rec["compatible"] = False
        meta["count"] = len(maps)
        meta["compatible_count"] = sum(1 for r in maps.values() if r.get("compatible"))
        meta["coverage_note"] = (
            f"可用 canvas {len(maps)} 张，与当前客户端尺寸兼容 "
            f"{meta['compatible_count']} 张；不伪造缺失 PNG。")
    else:
        maps = {}
        copied = 0
        meta = {"count": 0, "compatible_count": 0, "maps": {},
                "coverage_note": "未提供 minimap canvas 资源；未伪造 PNG。"}
    write(client / "minimap_meta.json", meta)

    if wz_export:
        placements = Path(wz_export) / "map_placements.json"
        if placements.is_file():
            shutil.copyfile(clean(placements), client / "client_placements.json")

def main() -> int:
    from export_guard import publish,members,number
    ap=argparse.ArgumentParser()
    ap.add_argument("--package",required=True)
    ap.add_argument("--out",help="New destination, default <package>-verified")
    ap.add_argument("--project",default="")
    ap.add_argument("--wz-export",default="")
    ap.add_argument("--subset",default="")
    args=ap.parse_args()
    root=Path(args.package)
    subset=[number(x.strip()) for x in args.subset.split(",")] if args.subset else None
    def prepare(pkg):
        for name,p in members(root).items():
            dest=pkg/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p,dest)
        enrich(pkg,args.project,args.wz_export)
    publish(args.out or root.with_name(root.name+"-verified"),prepare,subset)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
