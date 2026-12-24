"""Staged, explicit file set. Does not import or access a game client."""
from pathlib import Path
import hashlib, json, os, re, shutil, stat, tempfile, zipfile

def _publish_new(stage, destination):
    """Windows rename fails if the destination exists. POSIX rename overwrites."""
    if os.name == "nt":
        os.rename(stage, destination)
    else:
        os.link(stage, destination)



MAP_KEYS = {"map_id","name","region","description","vr_left","vr_top","vr_right","vr_bottom",
            "world_w","world_h","minimap","footholds","portals","ladders","geometry_ready","client_meta"}
FIXED={"data/client/"+n for n in ("catalog.json","local_maps.json","minimap_meta.json","client_placements.json","db/_manifest.json")}


def number(v):
    if not re.fullmatch("[0-9]{1,12}",str(v)):
        raise ValueError("Invalid map ID")
    return str(int(v))


def unique(items):
    values=[number(n) for n in items]
    if not values or len(set(values))!=len(values):
        raise ValueError("Map IDs empty or duplicated")
    return set(values)


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def clean(path):
    if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Links not allowed")
    return path


def digest(f):
    h=hashlib.sha256()
    for chunk in iter(lambda:f.read(1024*1024),b""):
        h.update(chunk)
    return h.hexdigest()


def members(root):
    root=clean(Path(root))
    paths={}
    client=root/"data"/"client"
    for folder in (root/"data",client,root/"data"/"maps",client/"db",client/"minimap_images"):
        if folder.exists():
            clean(folder)
    assets=client/"db"/"_manifest.json"
    db=set()
    if assets.exists():
        doc=load(clean(assets))
        for record in doc["assets"].values():
            filename=record["file"]
            if not re.fullmatch(r"[\w-][\w .-]{0,100}\.(?:txt|json)",filename) or filename=="_manifest.json":
                raise ValueError("Invalid database name")
            db.add("data/client/db/"+filename)
        if len(db)!=doc["count"] or len(db)!=len(doc["assets"]) or len({n.casefold() for n in db})!=len(db):
            raise ValueError("Database count mismatch")
    for name in FIXED|db:
        p=root/name
        if p.is_file():
            paths[name]=clean(p)
        elif name in db:
            raise ValueError("Missing database")
    for folder,pattern in ((root/"data"/"maps",r"\d+\.json"),(client/"minimap_images",r"\d+\.png")):
        if folder.is_dir():
            for p in folder.iterdir():
                if p.is_file() and re.fullmatch(pattern,p.name):
                    paths[p.relative_to(root).as_posix()]=clean(p)
    return paths


def structure(root, subset=None):
    maps=sorted((root/"data"/"maps").glob("*.json"))
    catalog=load(root/"data"/"client"/"catalog.json")
    keys=unique(catalog["maps"])
    actual=unique(p.stem for p in maps)
    wanted=keys if subset is None else unique(subset)
    if len(keys)!=catalog["count"] or not wanted<=keys or actual!=wanted:
        raise ValueError("Incomplete or unexpected maps for selected mode")
    for p in maps:
        d=load(clean(p));mm=d.get("minimap") or {}
        if (MAP_KEYS-set(d) or number(d["map_id"])!=number(p.stem) or d["geometry_ready"] is not True
                or not d["footholds"] or any(not isinstance(mm.get(k),int) or mm[k]<=0 for k in ("canvas_width","canvas_height"))):
            raise ValueError("Invalid map: "+p.name)
    return sorted(actual)


def records(files):
    rows=[]
    for key,p in sorted(files.items()):
        with p.open("rb") as f:
            h=digest(f)
        rows.append({"path":key,"bytes":p.stat().st_size,"sha256":h})
    return rows


def verify(root,archive=None,subset=None):
    root=Path(root)
    files=members(root)
    expected=set(files)|{"manifest.json"}
    actual=set()
    for directory,dirs,names in os.walk(root,onerror=lambda e: (_ for _ in ()).throw(e)):
        for d in dirs:
            clean(Path(directory)/d)
        for name in names:
            p=clean(Path(directory)/name)
            actual.add(p.relative_to(root).as_posix())
    if actual!=expected:
        raise ValueError("Unexpected or missing package member")
    doc=load(clean(root/"manifest.json"))
    ids=structure(root,subset)
    if (doc.get("mode")!=("full" if subset is None else "subset") or doc.get("ids")!=ids
            or doc.get("files")!=records(files) or doc.get("count")!=len(files)):
        raise ValueError("Manifest mismatch")
    if archive is not None:
        with zipfile.ZipFile(archive) as z:
            names=set(files)|{"manifest.json"}
            if names!=set(z.namelist()) or len(names)!=len(z.namelist()):
                raise ValueError("Unexpected archive member")
            for item in doc["files"]+[{"path":"manifest.json","bytes":(root/"manifest.json").stat().st_size,
                                      "sha256":hashlib.sha256((root/"manifest.json").read_bytes()).hexdigest()}]:
                if z.getinfo(item["path"]).file_size!=item["bytes"]:raise ValueError("Size mismatch")
                with z.open(item["path"]) as f:
                    if digest(f)!=item["sha256"]:raise ValueError("Checksum mismatch")
    return ids


def seal(root,archive,subset=None):
    root=Path(root)
    files=members(root)
    ids=structure(root,subset)
    doc={"mode":"full" if subset is None else "subset","ids":ids,"count":len(files),"files":records(files)}
    manifest=root/"manifest.json"
    with manifest.open("x",encoding="utf8") as f:
        json.dump(doc,f,ensure_ascii=False,indent=2)
    verify(root,subset=subset)
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for name,p in sorted(files.items()):z.write(p,name)
        z.write(manifest,"manifest.json")
    verify(root,archive,subset)


def publish(out,prepare,subset=None):
    out=Path(out).absolute()
    archive=out.with_name(out.name+".zip")
    if out.exists() or archive.exists() or out.is_symlink() or archive.is_symlink():
        raise FileExistsError("Use a NEW output folder and archive name; existing data never overwritten")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".verified-export-") as td:
        tmp=Path(td)
        src=tmp/"input"
        src.mkdir()
        prepare(src)
        selected=members(src)
        pkg=tmp/"publish"
        for name,path in selected.items():
            dest=pkg/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(path,dest)
        stage=tmp/"sealed.zip"
        seal(pkg,stage,subset)
        if out.exists() or archive.exists():raise FileExistsError("Output changed")
        pkg.rename(out)
        try:
            _publish_new(stage,archive)
        except Exception:
            out.rename(pkg)
            raise
    return out,archive
