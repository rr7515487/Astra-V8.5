"""按角色和地图保存观测。只用有界小步试验，不覆盖手动设置。"""
from 配置与维护 import 目录布局 as _layout
from 配置与维护.运行会话 import atomic
from 配置与维护 import 配置存储 as storage
import hashlib,math,json,statistics,time,re,stat,uuid
from pathlib import Path

MODES=('关闭','仅记录','自动学习')
LIMITS={'路线失败':(0,1,.1),'怪量':(0,500,1),'平台收益':(0,1000000,1),'滑行':(0,22,2),'延迟':(0,80,5),'起跳':(-8,8,2),'抓绳':(-8,8,2),
        '寻路':(0,6,.5),'刷新':(3,40,2),'技能':(0,15,.05),'站位':(.68,.9,.02),
        '接花':(0,40,1),'拾取':(.2,6,.15),'移速':(40,320,5),'滞空':(.1,2,.05),'跳距':(0,1000,5)}
def read(path):
    try:
        if path.stat().st_size>4_000_000:return {}
        val=json.loads(path.read_text(encoding='utf8'))
        return val if isinstance(val,dict) else {}
    except (ValueError,OSError):return {}

def settings(root):
    data=read(_layout.locate(Path(root)/'学习数据')/'设置.json')
    mode=data.get('mode')
    off=data.get('off',[])
    return (mode if mode in MODES else '仅记录',
            {k for k in off if isinstance(k,str) and k in LIMITS} if isinstance(off,list) else set())

def _row(k,r):
    if not isinstance(k,str) or len(k)>400 or k.partition('/')[0] not in LIMITS or not isinstance(r,dict):
        raise ValueError('学习项目异常')
    out={a:r.get(a) for a in ('n','accepted','reverted')}
    if not all(type(v)==int and 0<=v<=10**10 for v in out.values()):
        raise ValueError('学习计数异常')
    def samples(key,size):
        x=r.get(key,[])
        if not isinstance(x,list) or len(x)>size or any(type(v) not in (int,float) or not -1e6<v<1e6 for v in x):
            raise ValueError('学习样本异常')
        return list(x)
    lo,hi,_=LIMITS[k.partition('/')[0]]
    if 'best' in r:
        v=r['best']
        if type(v) not in (float,int) or not lo<=v<=hi:raise ValueError('学习参数越界')
        out['best']=v
    return dict(out,x=samples('x',32),scores=samples('scores',12))

def checked(data,key):
    if not isinstance(data,dict) or data.get('key')!=key or data.get('schema')!=1:
        raise ValueError('地图、角色、方案或档案版本不匹配')
    rows=data.get('rows')
    if not isinstance(rows,dict) or len(rows)>5000:raise ValueError('记录数量异常')
    return dict(schema=1,key=key,rows={k:dict(_row(k,r),scores=[]) for k,r in rows.items()})

def safe_file(path):
    try:
        info=path.lstat()
        return stat.S_ISREG(info.st_mode) and not path.is_symlink() and not (getattr(info,'st_file_attributes',0)&0x400)
    except OSError:return False

def backups(path):
    return sorted((p for p in path.parent.glob(path.stem+'.*.bak.json')
                   if re.fullmatch(r'\d{8}_\d{6}_[0-9a-f]{8}',p.name[len(path.stem)+1:-9])
                   and safe_file(p)),reverse=True)

def replace_archive(path,key,data):
    data=checked(data,key)
    if path.exists():
        if not safe_file(path):raise ValueError('当前档案不是普通文件')
        original=checked(read(path),key)
        stamp=time.strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
        atomic(path.with_name(path.stem+'.'+stamp+'.bak.json'),original)
    atomic(path,data)

def roll_back(path,key,source):
    legacy=path.with_suffix('.bak')
    if source not in backups(path) and not (source==legacy and safe_file(legacy)):
        raise ValueError('请选择当前角色和地图的备份')
    replace_archive(path,key,read(source))

class Learner:
    def __init__(self,root,key,event):
        self.mode,self.off=settings(root)
        self.event=event or (lambda *args,**kwargs:None)
        self.key=key
        name=hashlib.sha256(json.dumps(key,ensure_ascii=False).encode()).hexdigest()[:24]
        self.path=_layout.locate(Path(root)/'学习数据')/(name+'.json')
        self._source85 = None
        self._readonly85 = False
        obj = {}
        try:
            if self.path.exists() and self.path.stat().st_size > 4_000_000:
                raise ValueError("学习文件过大")
            self._source85 = storage.current(self.path)
            if self._source85 is not None:
                parsed = json.loads(self._source85.decode('utf8'))
                if isinstance(parsed,dict):
                    obj = parsed
                checked(obj,key)
        except (OSError,ValueError,TypeError,RecursionError,OverflowError):
            # 仍允许旧读者使用合格行，禁止自动冲掉不完整的原件。
            self._readonly85 = True
        self.rows={}
        rows=obj.get('rows')
        if obj.get('key')==key and obj.get('schema')==1 and isinstance(rows,dict) and len(rows)<=5000:
            for k,r in rows.items():
                try:self.rows[k]=_row(k,r)
                except ValueError:continue
        self.pending=None
        self.dirty=False
    def enabled(self,k):
        return self.mode!='关闭' and k.partition('/')[0] not in self.off
    def _expire(self):
        if self.pending and time.monotonic()-self.trial_start>90:
            prev=self.rows[self.pending]
            prev.pop('trial',None)
            prev['scores']=[]
            prev['reverted']+=1
            key,self.pending=self.pending,None
            self.dirty=True
            self.event('学习回退',item=key,reason='样本超时')
    def value(self,k,base):
        self._expire()
        if self.mode!='自动学习' or not self.enabled(k):return base
        row=self.rows.get(k,{})
        lo,hi,_=LIMITS[k.partition('/')[0]]
        v=row.get('trial' if k==self.pending else 'best')
        return v if type(v) in (int,float) and lo<=v<=hi else base
    def add(self,k,target,base=None,score=None):
        self._expire()
        if not self.enabled(k) or k.partition('/')[0] not in LIMITS or not -1e6<target<1e6:return
        lo,hi,step=LIMITS[k.partition('/')[0]]
        row=self.rows.setdefault(k,dict(n=0,x=[],scores=[],accepted=0,reverted=0))
        self.dirty=True
        row['n']+=1
        row['x']=(row['x']+[round(target,3)])[-32:]
        if base is None or self.mode!='自动学习' or not lo<=base<=hi:return
        if self.pending and self.pending!=k:return
        current=self.value(k,base)
        quality=-abs(target-current) if score is None else score
        if not math.isfinite(quality):return
        row['scores']=(row['scores']+[round(quality,4)])[-12:]
        if len(row['scores'])<6:return
        mean=statistics.mean(row['scores'])
        if self.pending==k:
            accept=mean>row['baseline']+.001
            if accept:row['best']=row['trial']
            row['accepted' if accept else 'reverted']+=1
            self.event('学习采纳' if accept else '学习回退',item=k,old=row['baseline'],new=round(mean,3),value=row.get('best',base))
            self.pending=None
            row.pop('trial',None)
            row['scores']=[]
            return
        if k.startswith(('抓绳/','起跳/')):
            offsets=[v-current for v in row['x'][-6:]]
            # Do not tune a launch point from alternating overshoots and undershoots.
            if max(sum(v>0 for v in offsets),sum(v<0 for v in offsets))<4:return
        candidate=max(lo,min(hi,current+max(-step,min(step,statistics.median(row['x'][-8:])-current))))
        if abs(candidate-current)<step*.35:return
        row.update(baseline=mean,trial=round(candidate,4),scores=[])
        self.trial_start=time.monotonic()
        self.pending=k
        self.event('学习试验',item=k,manual=base,trial=row['trial'])
    def save(self):
        if self.dirty:
            rows={k:{a:b for a,b in r.items() if a!='trial'} for k,r in self.rows.items()}
            if self.pending:rows[self.pending]['scores']=[]
            if self._readonly85:
                raise ValueError("学习文件只读")
            obj = dict(schema=1,key=self.key,rows=rows)
            checked(obj,self.key)
            payload = json.dumps(obj,ensure_ascii=False,allow_nan=False).encode()
            if len(payload)>4_000_000:
                raise ValueError("学习文件过大")
            storage.verified(self.path,payload,expected=self._source85)
            self._source85 = payload
            self.dirty=False
            return
        return 'unchanged'
