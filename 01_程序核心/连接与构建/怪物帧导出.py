from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import json,struct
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
 return {k:rect[v] for k,v in lookup.items() if v<len(rect)}
root=Path('D:/MXD/mxdclassic/Maplestory_Classic_Data/StreamingAssets/aa/w')
cache=Path(str(Path.home() / 'Desktop/视觉系/yolo训练工具/1_WZ_YOLO_Generator/.cache'))
idx=json.loads(next(cache.glob('unity*')).read_bytes())
import sys
sys.path.append(str(Path.home() / 'Desktop/视觉系/.venv/Lib/site-packages'))
import UnityPy
ids={str(m['id']).zfill(7) for f in _layout.locate(Path('地图数据')).glob('*.json') if f.stem.isdigit() for m in json.loads(f.read_bytes()).get('mobs',[])}
import re
env=UnityPy.load(str(root/idx['json']['Mob/0100100.img'][0]))
links={}
for o in env.objects:
 if o.type.name!='MonoBehaviour':continue
 r=o.get_raw_data()
 k=r[32:39].decode()
 if k in ids and ('Mob/'+k not in idx['sheet'] or k=='6130103'):
  nums=re.findall(rb'(?<![0-9])[0-9]{7}(?![0-9])',r)
  if b'info/link' in r:
   ref=re.findall(rb'\d{7,}',r)[-1][-7:].decode()
   if 'Mob/'+ref in idx['sheet'] and (k!='6130103' or ref=='6130102'):links[k]=ref
del env
target={links.get(k,k) for k in ids}
env=UnityPy.load(str(root/idx['sheet']['Mob/0100100'][0]))
sheets={};textures={}
for o in env.objects:
 if o.type.name not in ('Texture2D','MonoBehaviour'):continue
 r=o.get_raw_data()
 if o.type.name=='Texture2D':
  k=string(r,0)[0]
  if k.endswith('_0') and k[:-2] in target:textures[k[:-2]]=o
 else:
  k=string(r,28)[0]
  if k in target:sheets[k]=r
import io,zipfile
out=_layout.locate(Path('mobs/client'))
out.mkdir(exist_ok=True)
manifest={}
for k in sorted(sheets.keys() & textures.keys()):
 rects=parse(sheets[k])
 im=textures[k].read().image
 frames={}
 for action in ['stand','move','fly','jump','hit1','attack1','attack2','stand1','move1']:
  choices=sorted(n for n in rects if re.fullmatch(action+r'/\d+',n))
  for name in choices[:8]:
   x,y,w,h=rects[name]
   if not (10<=w<=600 and 10<=h<=600 and 0<=x<=im.width-w and 0<=y<=im.height-h):continue
   frame=im.crop((x,im.height-y-h,x+w,im.height-y))
   if not frame.getbbox():continue
   buf=io.BytesIO();frame.save(buf,'PNG')
   frames[name]=buf.getvalue()
 if not frames:
  print('EMPTY',k,list(rects)[:4]);continue
 with zipfile.ZipFile(out/(k+'.zip'),'w') as z:
  for name,data in frames.items():z.writestr(name+'.png',data)
 for m in ids:
  if links.get(m,m)==k:manifest[str(int(m))]=dict(source=k,frames=list(frames))
(out/'index.json').write_text(json.dumps(manifest,separators=(',',':')),'utf8')
print(len(manifest),sorted(ids-{i.zfill(7) for i in manifest}),sum(len(v['frames']) for v in manifest.values()))

