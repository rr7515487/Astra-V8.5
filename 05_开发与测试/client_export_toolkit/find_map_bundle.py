"""扫描客户端 bundle，打印包含最多 9 位地图 MonoBehaviour 的 bundle 文件名。"""
from __future__ import annotations

import argparse
from pathlib import Path

import UnityPy


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", required=True)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    root = Path(args.client) / "Maplestory_Classic_Data" / "StreamingAssets" / "aa" / "w"
    if not root.is_dir():
        raise SystemExit(f"bundle 目录不存在：{root}")
    best = ("", 0)
    for path in sorted(root.glob("*.bundle")):
        count = 0
        try:
            env = UnityPy.load(str(path))
        except Exception:
            continue
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour":
                continue
            try:
                name = str(getattr(obj.read(check_read=False), "m_Name", ""))
            except Exception:
                continue
            if len(name) == 9 and name.isdigit():
                count += 1
        if count and not args.quiet:
            print(f"[scan] {path.name}: {count}", flush=True)
        if count > best[1]:
            best = (path.name, count)
    if not best[0]:
        raise SystemExit("没有找到 9 位地图 MonoBehaviour bundle")
    print(best[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
