from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import json,sqlite3,struct,io,hashlib,os
import sys
sys.path.append(str(Path.home() / 'Desktop/视觉系/.venv/Lib/site-packages'))
import UnityPy

d=Path(str(Path.home() / 'Desktop/视觉系/yolo训练工具/1_WZ_YOLO_Generator'))
idx=json.loads(next((d/'.cache').glob('unity*')).read_bytes())
root=next(Path('D:/MXD').rglob(idx['str_json']['String/CN/Item.json'][0])).parent
env=UnityPy.load(str(root/idx['str_json']['String/CN/Item.json'][0]))
names=next(json.loads(o.read().m_Script) for o in env.objects if o.type.name=='TextAsset' and o.read().m_Name=='Item')
book=json.loads(_layout.locate(Path('官方掉落表.json')).read_bytes())['mobs']
maps={k:v.get("mapName",k) for k,v in next(json.loads(o.read().m_Script) for o in env.objects if o.type.name=='TextAsset' and o.read().m_Name=='Map').items()}
maps.update(json.loads(_layout.locate(Path('map_names.json')).read_bytes()))
backup={int(k):v for row in json.loads(_layout.locate(Path('本图掉落.json')).read_bytes()).values() if isinstance(row,dict) for k,v in row.get('items',{}).items()}
out=_layout.locate(Path('astra_drops.sqlite'))
tmp=out.with_suffix('.building')
db=sqlite3.connect(_layout.locate(tmp))
db.executescript("""
DROP TABLE IF EXISTS maps; DROP TABLE IF EXISTS life; DROP TABLE IF EXISTS rewards; DROP TABLE IF EXISTS items; DROP TABLE IF EXISTS icons;
CREATE TABLE maps(mid INTEGER PRIMARY KEY,name TEXT);
CREATE TABLE life(mid INTEGER,mob INTEGER,PRIMARY KEY(mid,mob));
CREATE TABLE rewards(mob INTEGER,item INTEGER,PRIMARY KEY(mob,item));
CREATE TABLE items(item INTEGER PRIMARY KEY,name TEXT,kind TEXT,hash TEXT);
CREATE TABLE icons(hash TEXT PRIMARY KEY,png BLOB);
CREATE VIEW IF NOT EXISTS drops AS SELECT DISTINCT mid,items.* FROM life JOIN rewards USING(mob) JOIN items USING(item);
""")
ids=set()
for f in sorted([*_layout.locate(Path('地图库')).glob('[0-9]*.json'),*_layout.locate(Path('地图数据')).glob('[0-9]*.json')]):
 if not f.stem.isdigit():continue
 j=json.loads(f.read_bytes())
 mobs={int(m['id']) for m in j.get('mobs',[])}
 if not mobs:continue
 db.execute('insert or replace into maps values(?,?)',(int(f.stem),maps.get(f.stem,f.stem)))
 for m in mobs:
  db.execute('insert or ignore into life values(?,?)',(int(f.stem),m))
  for i in book.get(str(m),[]):
   ids.add(int(i));db.execute('insert or ignore into rewards values(?,?)',(m,int(i)))
def num(r,p):return struct.unpack_from('<I',r,p)[0]
def string(r,p):
 n=num(r,p);return r[p+4:p+4+n].decode(),p+4+((n+3)//4)*4
def parse(r):
 name,p=string(r,28);path,p=string(r,p)
 if num(r,p)!=1:return {}
 _,p=string(r,p+4);p+=8
 n=num(r,p);p+=4
 rect=[];lookup={}
 for i in range(n):
  key,p=string(r,p);lookup[key]=i
  rect.append(tuple(map(int,struct.unpack_from('<4f',r,p+4))));p+=28
 if p+4<=len(r):
  n=num(r,p);p+=4
  for _ in range(n):
   key,p=string(r,p);lookup[key]=num(r,p);p+=4
 return {k:rect[v] for k,v in lookup.items() if k.endswith('info/iconRaw') and v<len(rect)}
target={}
for i in ids:
 kind='卷轴' if i//10000==204 else '装备' if i//1000000==1 else '其他'
 db.execute('insert into items values(?,?,?,NULL)',(i,names.get(str(i),{}).get('name') or backup.get(i,str(i)),kind))
 if kind!='其他':target.setdefault(str(i).zfill(8) if kind=='装备' else '0204',[]).append(i)
for bundle in set(v[0] for k,v in idx['sheet'].items() if k.split('/')[-1] in target):
 env=UnityPy.load(str(_layout.locate(root/bundle)))
 textures={};sheets={}
 for o in env.objects:
  if o.type.name not in ('MonoBehaviour','Texture2D'):continue
  r=o.get_raw_data()
  if o.type.name=='Texture2D':
   k=string(r,0)[0]
   if k.endswith('_0') and k[:-2] in target:textures[k[:-2]]=o
  else:
   k=string(r,28)[0]
   if k in target:sheets[k]=r
 for k in sheets.keys() & textures.keys():
  rects=parse(sheets[k])
  if not rects:continue
  im=textures[k].read().image
  for i in target[k]:
   key=('0'+str(i)+'/' if k=='0204' else '')+'info/iconRaw'
   if key not in rects:continue
   x,y,w,h=rects[key]
   if not (6<=w<=64 and 6<=h<=64):continue
   icon=im.crop((x,im.height-y-h,x+w,im.height-y))
   if not icon.getbbox():continue
   b=io.BytesIO();icon.save(b,format='PNG');png=b.getvalue();digest=hashlib.sha256(png).hexdigest()
   db.execute('insert or ignore into icons values(?,?)',(digest,png))
   db.execute('update items set hash=? where item=?',(digest,i))
print(db.execute('select kind,count(*),count(hash),count(distinct hash) from items group by kind').fetchall())
print(db.execute('select count(*),count(distinct mid) from drops').fetchall(),db.execute('select count(*) from maps').fetchone())
print(db.execute("select item,name,substr(hash,1,4) from drops where mid=101030112 and kind='卷轴'").fetchall())
assert db.execute("select count(*) from items where hash is not null").fetchone()[0]>50
db.commit();db.close();os.replace(tmp,out)
