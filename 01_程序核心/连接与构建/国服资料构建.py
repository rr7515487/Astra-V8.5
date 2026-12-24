"""从 D:/MXD 国服经典版只读提取。运行 python -B 连接与构建/国服资料构建.py。"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from pathlib import Path
import sys,sqlite3,json,hashlib,csv,os,re,gc,tempfile
sys.path.append(str(Path.home()/'Desktop/视觉系/.venv/Lib/site-packages'))
import UnityPy
from 连接与构建.客户端资源 import parse_wzjs as decode
import struct
def parse_wzjs(blob):
 # 此国服版本的类型 9 使用头部 17/18 双精度池。仅在本次提取的私有副本上适配。
 i=blob.index(b'WZJS')
 h=struct.unpack_from('<36i',blob,i-144)
 if not h[16] and h[18]:
  assert h[17]+8*h[18]<=len(blob)-i
  blob=bytearray(blob)
  struct.pack_into('<ii',blob,i-144+15*4,h[17],h[18])
 return decode(blob)
root=Path('D:/MXD/mxdclassic/Maplestory_Classic_Data/StreamingAssets/aa/w')
out=_layout.locate(Path(sys.executable if getattr(sys,'frozen',False) else Path(__file__).parent).resolve().parent/'国服资料库')
def enc(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def build(tmp):
 db=sqlite3.connect(tmp/'国服技能.sqlite')
 db.executescript("""
 create table sources(bundle text primary key,sha256 text,client text);
 create table strings(id integer primary key,name text,description text,level_hint text,source text);
 create table skills(id integer primary key,job_file text,action text,metadata text,source text,bundle text references sources);
 create table levels(id integer references skills,lv integer,range_px,lt_x,lt_y,rb_x,rb_y,mobs,attacks,bullets,cooltime,duration,mp,damage,speed_bonus,jump_bonus,raw text,primary key(id,lv));
 create table animation(body text,action text,frame integer,delay_raw,source text,primary key(body,action,frame));
 create table equipment(id integer primary key,incSpeed,incJump,source text);
 create table map_motion(id integer primary key,properties text,source text);
 create table item_motion(id integer primary key,properties text,source text);\n create table physics(key text primary key,value,source text);
 create view skill_data as select levels.*,strings.name,skills.job_file,skills.action,skills.source,skills.bundle from levels join skills using(id) left join strings using(id);
 create index names on strings(name);
 """)
 db.execute('pragma foreign_keys=on')
 db.executemany("insert into physics values(?,NULL,'未核实')",[(k,) for k in ('speed_cap','jump_cap')])
 for path in sorted(root.glob('json_*.bundle')):
  e=UnityPy.load(str(path));bundle=path.name
  db.execute('insert into sources values(?,?,?)',(bundle,sha(path),str(root)))
  for k,o in e.container.items():
   p=k.split('/Json/')[-1]; stem=Path(p).stem
   if p=='Map/Physics.wzjson':
    raw=o.deref().get_raw_data()
    data=parse_wzjs(raw)
    assert len(data)>=19 and all(isinstance(v,(float,int)) for v in data.values())
    db.executemany('insert into physics values(?,?,?)',[(a,v,p) for a,v in data.items()])
    print(data,flush=True)
   elif p.startswith('Item/Consume/') and p.endswith('.wzjson'):
    for item,r in parse_wzjs(o.deref().get_raw_data()).items():
     if item.isdecimal() and isinstance(r,dict):
      spec=r.get('spec',{})
      if isinstance(spec,dict) and any(a in spec for a in ('speed','jump','incSpeed','incJump')):
       db.execute('insert into item_motion values(?,?,?)',(int(item),enc(spec),p))
   elif p=='String/CN/Skill.json':
    for i,r in json.loads(o.read().m_Script).items():
     if i.isdecimal():db.execute('insert into strings values(?,?,?,?,?)',(int(i),r.get('Name'),r.get('Desc'),enc(r.get('H')),p))
   elif p.endswith('.wzjson') and stem.isdecimal() and p.startswith(('Skill/','Character/','Map/Map/')):
    if p.startswith(('Character/Face/','Character/Hair/')):continue
    t=parse_wzjs(o.deref().get_raw_data())
    if p.startswith('Skill/'):
     for i,s in t.get('skill',{}).items():
      assert i.isdecimal()
      meta={a:b for a,b in s.items() if a in ('req','weapon','type','CharLevel','skillType','invisible','masterLevel','common','maxLevel')}
      db.execute('insert into skills values(?,?,?,?,?,?)',(int(i),stem,enc(s.get('action')),enc(meta),p,bundle))
      for lv,r in s.get('level',{}).items():
       assert lv.isdecimal() and isinstance(r,dict),(p,i,lv)
       vals=[int(i),int(lv),r.get('range'),*(r.get('lt') or (None,None)),*(r.get('rb') or (None,None)),*[r.get(a) for a in ('mobCount','attackCount','bulletCount','cooltime','time','mpCon','damage','speed','jump')],enc(r)]
       db.execute('insert into levels values('+','.join('?'*len(vals))+')',vals)
    elif p.startswith('Map/Map/'):
     info=t.get('info',{})
     fields={a:b for a,b in info.items() if re.search('speed|jump|gravity|friction|drag|force|swim|fieldLimit|^fs$|^fly$|^vrLimit|^link$',a,re.I)}
     db.execute('insert into map_motion values(?,?,?)',(int(stem),enc(fields),p))
    else:
     info=t.get('info',{})
     if isinstance(info,dict) and ('incSpeed' in info or 'incJump' in info):
      db.execute('insert into equipment values(?,?,?,?)',(int(stem),info.get('incSpeed'),info.get('incJump'),p))
     if stem=='00002000':
      for a,v in t.items():
       if isinstance(v,dict):
        for i,r in v.items():
         if i.isdecimal() and isinstance(r,dict) and 'delay' in r:
          db.execute('insert into animation values(?,?,?,?,?)',(stem,a,int(i),r['delay'],p))
  del e
  gc.collect()
 db.execute("update levels set speed_bonus=json_extract(raw,'$.x'),jump_bonus=json_extract(raw,'$.y') where exists(select 1 from strings where strings.id=levels.id and level_hint like '%移动速度 +#x%跳跃力 +#y%')")
 for table in ['physics','item_motion','sources','skills','levels','strings','animation','equipment','map_motion']:
  print(table,db.execute('select count(*) from '+table).fetchone()[0],flush=True)
 assert db.execute("select count(*) from physics where key in ('walkSpeed','jumpSpeed','gravityAcc','fallSpeed') and value>0").fetchone()[0]==4
 assert db.execute('pragma integrity_check').fetchone()==('ok',)
 assert not db.execute('pragma foreign_key_check').fetchall()
 assert db.execute('select min(range_px),max(range_px),count(*) from levels where id=5001003').fetchone()==(245,380,20)
 assert db.execute('select lt_x,lt_y,rb_x,rb_y from levels where id=2311003 and lv=30').fetchone()==(-300,-200,300,200)
 assert db.execute('select speed_bonus,jump_bonus from levels where id=4101004 and lv=20').fetchone()==(40,20)
 assert db.execute('select count(*) from levels where id=5001005 and speed_bonus is not null').fetchone()[0]==10
 for name,sql,head in [('基础物理','select * from physics','字段 原始值 来源'),('技能逐级参数','select id,name,lv,range_px,lt_x,lt_y,rb_x,rb_y,mobs,attacks,bullets,cooltime,duration,mp,damage,speed_bonus,jump_bonus,action,source,raw from skill_data order by id,lv','技能ID 名称 等级 range 左 上 右 下 目标数 攻击数 子弹数 冷却 持续 MP 伤害 移速加成 跳跃加成 动作 来源 逐级原文'),('装备移动属性','select * from equipment order by id','装备ID 移速加成 跳跃加成 来源'),('动作帧','select * from animation order by action,frame','身体 动作 帧 delay原值 来源')]:
  with (tmp/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(head.split());w.writerows(db.execute(sql))
 db.commit();db.close()
if __name__=='__main__':
 if len(sys.argv)>1:root=Path(sys.argv[1])/'mxdclassic/Maplestory_Classic_Data/StreamingAssets/aa/w'
 if not list(root.glob('json_*.bundle')):raise FileNotFoundError('请选择包含 mxdclassic 的国服目录')
 out.mkdir(exist_ok=True)
 with tempfile.TemporaryDirectory(dir=out) as d:
  tmp=Path(d);build(tmp)
  from 数据与分析.技能目录 import export_catalog,install_snapshot
  export_catalog(tmp)
  install_snapshot(tmp,out)

