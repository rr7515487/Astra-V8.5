"""Guarded launcher. Source data is created only inside a fresh staging folder."""
import argparse
from pathlib import Path
import subprocess, sys
from export_guard import publish, number


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--client",required=True)
    parser.add_argument("--out",required=True)
    parser.add_argument("--bundle",required=True)
    parser.add_argument("--project",default="")
    parser.add_argument("--wz-export",default="")
    parser.add_argument("--subset",default="",help="Explicit comma-separated map IDs")
    args=parser.parse_args()
    if Path(args.bundle).name!=args.bundle or not args.bundle.lower().endswith(".bundle"):
        raise ValueError("Invalid bundle name")
    subset=[number(i.strip()) for i in args.subset.split(",")] if args.subset else None
    scripts=Path(__file__).resolve().parent
    def prepare(stage):
        subprocess.run([sys.executable,"-B",str(scripts/"export_client_data.py"),"--client",args.client,
                       "--out",str(stage/"data"/"client"),"--geometry-out",str(stage/"data"/"maps"),
                       "--dbs","--geometry-all","--geometry-bundle",args.bundle,
                       "--maps",",".join(subset or [])],check=True)
        from build_client_export_package import enrich
        enrich(stage,args.project,args.wz_export)
    publish(args.out,prepare,subset)
    print("Validated and published")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
