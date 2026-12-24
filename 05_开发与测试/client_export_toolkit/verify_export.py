"""校验 client_export 的地图必填字段和基础数量。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

REQUIRED = {
    "map_id", "name", "region", "description",
    "vr_left", "vr_top", "vr_right", "vr_bottom",
    "world_w", "world_h", "minimap", "footholds",
    "portals", "ladders", "geometry_ready", "client_meta",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", required=True)
    ap.add_argument("--subset", default="")
    ap.add_argument("--structure-only",action="store_true",help="Legacy basic checks only; not a release gate")
    ap.add_argument("--archive",default="")
    args = ap.parse_args()
    pkg = Path(args.package)
    if not args.structure_only:
        from export_guard import number, verify
        subset=[number(i.strip()) for i in args.subset.split(",")] if args.subset else None
        archive=Path(args.archive) if args.archive else pkg.with_name(pkg.name+".zip")
        ids=verify(pkg,archive,subset)
        print("PASS: verified",len(ids),"maps and checksums")
        return 0
    maps = sorted((pkg / "data" / "maps").glob("*.json"))
    bad, not_ready, bad_canvas = [], [], []
    for path in maps:
        data = json.loads(path.read_text(encoding="utf-8"))
        missing = REQUIRED - set(data)
        if missing:
            bad.append((path.name, sorted(missing)))
        if not data.get("geometry_ready"):
            not_ready.append((path.stem, len(data.get("footholds", [])),
                              len(data.get("portals", [])), len(data.get("ladders", []))))
        mm = data.get("minimap") or {}
        if not mm.get("canvas_width") or not mm.get("canvas_height"):
            bad_canvas.append(path.name)
    catalog = json.loads((pkg / "data" / "client" / "catalog.json").read_text(encoding="utf-8"))
    local_file = pkg / "data" / "client" / "local_maps.json"
    local = json.loads(local_file.read_text(encoding="utf-8")) if local_file.is_file() else []
    db_dir = pkg / "data" / "client" / "db"
    db = [p for p in db_dir.iterdir() if p.name != "_manifest.json"] if db_dir.is_dir() else []
    catalog_maps = catalog.get("maps") or {}
    catalog_count = catalog.get("count", len(catalog_maps))
    def normalized(value):
        v = str(value)
        return str(int(v)) if v.isdigit() else v
    missing_ids = sorted({normalized(p.stem) for p in maps} - {normalized(k) for k in catalog_maps})
    consistent = bool(maps) and bool(catalog_maps) and catalog_count == len(catalog_maps) and not missing_ids and len(maps)==len(catalog_maps)
    report = {
        "catalog_consistent": consistent,
        "maps_missing_from_catalog": missing_ids,
        "maps": len(maps),
        "bad_keys": bad,
        "not_ready": not_ready,
        "bad_canvas": bad_canvas,
        "catalog": catalog.get("count", len(catalog.get("maps", {}))),
        "local_maps": len(local),
        "db": len(db),
        "minimap_meta": (json.loads((pkg / "data" / "client" / "minimap_meta.json").read_text(encoding="utf-8")).get("count", 0)
                         if (pkg / "data" / "client" / "minimap_meta.json").is_file() else 0),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if consistent and not bad and not bad_canvas and not not_ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
