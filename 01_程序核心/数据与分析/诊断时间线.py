"""Session-local diagnostics. No filesystem or decision side effects."""
from collections import Counter, deque
import math
import threading
import time


def scalar(value):
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, (tuple, list)):
        return [scalar(x) for x in value[:6]]
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError):
        return str(value)[:100]


class Timeline:
    def __init__(self):
        self.lock = threading.Lock()
        self.counts = Counter()
        self.rows = {'hp': deque(maxlen=128), 'nav': deque(maxlen=256)}
        self.seq = 0

    def add(self, channel, stage, journal, stamp, **fields):
        with self.lock:
            self.seq += 1
            now = time.monotonic()
            row = dict(seq=self.seq, stage=stage, t=round(now-journal.start, 5),
                       epoch=getattr(getattr(journal,'review85',None),'epoch',0),
                       event_seq=getattr(journal,'_seq',0))
            if stamp is not None:
                row.update(frame_us=round(stamp*1e6), age_ms=round((now-stamp)*1000,2))
            row.update({k:scalar(v) for k,v in fields.items()})
            self.counts[channel+'/'+stage] += 1
            buf = self.rows[channel]
            if len(buf)==buf.maxlen:
                self.counts[channel+'/evicted'] += 1
            buf.append(row)
            return self.seq

    def snapshot(self):
        with self.lock:
            result=dict(counts=dict(self.counts), hp=list(self.rows['hp']), nav=list(self.rows['nav']))
        if hasattr(self,'stream46e'):
            result['evidence46e']=self.stream46e.snapshot()
        return result


def emit(journal, channel, stage, stamp=None, **fields):
    trace = getattr(journal, 'timeline46', None)
    if trace is None:
        return
    try:
        return trace.add(channel,stage,journal,stamp,**fields)
    except Exception:
        # Diagnostics must not interfere with recognition or navigation.
        if isinstance(trace, Timeline):
            with trace.lock:
                trace.counts['errors'] += 1


def nav(owner, stage, action=None, pos=None, **fields):
    try:
        journal = getattr(owner,'journal',None)
        if getattr(journal,'timeline46',None) is None:
            return
        stamp = None
        if pos is not None:
            stamp = getattr(pos,'position_time85',None)
            if stamp is None:
                stamp = getattr(getattr(owner,'per',None),'frame_captured_at',None)
                fields['fallback_frame'] = True
            fields.update(x=getattr(pos,'x',None), y=getattr(pos,'y',None),
                          raw_x=getattr(pos,'x_raw',None), pid=getattr(pos,'pid',None),
                          valid=getattr(pos,'ok',None), trusted=getattr(pos,'scroll_trusted',None))
        return emit(journal,'nav',stage,stamp, action=action, **fields)
    except Exception:
        return

class Evidence46E:
    """Session-local bounded observations; input acknowledgements are not hits."""
    def __init__(self, sid, mid):
        self.sid, self.mid = sid, mid
        self.lock = threading.Lock()
        self.frames = {}
        self.rows = deque(maxlen=2048)
        self.count = Counter()
        self.seq = 0
        self.marks = {}
        self.inputs = deque(maxlen=32)
        self.pending_x7 = deque()
        self.saved_x7 = self.last_x7 = 0
        self.closed_x7 = False
        self.batch_x7 = None
        self.source = None
        self.raw_frames = {}
        self.started_x71 = time.monotonic()

    def due_x71(self, now):
        with self.lock:
            n = len(self.pending_x7)
            return n >= 2048 or (n and now-self.started_x71 >= (1 if not self.saved_x7 else 5))

    def record(self, epoch, kind, stamp, **data):
        with self.lock:
            now = time.monotonic()
            if self.closed_x7:
                self.count['after_close']+=1
                return
            if len(self.pending_x7)>=32768:
                self.count['lost_x7']+=1
                return
            if kind=='target' and not {'skill','pid','tid','mark'} <= data.keys():
                raise KeyError('target')
            if not isinstance(kind,str) or data.keys() & {'id','epoch','frame','mono_us','target_event','input_candidates','fresh','capture_us','age_us'}:
                raise ValueError('reserved evidence field')
            if kind == 'frame':
                scope = (epoch, data['source'], data['map_id'])
                hash((stamp,data['tag'],scope))
                if scope != self.source:
                    self.raw_frames.clear()
                    self.frames.clear()
                    self.marks.clear()
                    self.inputs.clear()
                    self.source = scope
                self.raw_frames[data['tag']]=stamp
                if len(self.raw_frames)>256:
                    self.raw_frames.pop(next(iter(self.raw_frames)))
                if stamp in self.frames and self.frames[stamp]!=data['tag']:
                    self.frames[stamp] = None
                    self.count['duplicate_stamp'] += 1
                else:
                    self.frames[stamp] = data['tag']
                if len(self.frames)>256:
                    self.frames.pop(next(iter(self.frames)))
            seq = self.seq + 1
            tag = self.frames.get(stamp) if self.source and epoch==self.source[0] else None
            raw = data.get('tag') if kind=='frame' else data.get('raw_tag')
            if raw is not None:
                tag = raw if self.source and epoch==self.source[0] and raw in self.raw_frames and self.raw_frames[raw]==stamp else None
                if tag is None:self.count['raw_conflict']+=1
            row = dict(id=seq,kind=kind,epoch=epoch,frame=tag,
                       source=self.source[1] if self.source else None,
                       mono_us=round(now*1e6))
            if stamp is not None:
                row.update(capture_us=round(stamp*1e6),age_us=round((now-stamp)*1e6),
                           fresh=bool(tag and 0<=now-stamp<.350))
            row.update({k:scalar(v) for k,v in data.items()})
            if kind=='input':
                self.inputs.append((epoch,data['pid'],data['skill'],data['at'],seq,data['valid']))
            if kind=='target':
                candidates=[n for ep,p,key,t,n,ok in self.inputs if ok and ep==epoch and
                            p==data['pid'] and key==data['skill'] and 0<=data['mark']-t<.350]
                row['input_candidates']=candidates
                key=(epoch,data['pid'],data['tid'],data['mark'])
                if len(self.marks)>=256:
                    self.marks.pop(next(iter(self.marks)))
                self.marks[key]=seq if key not in self.marks else None
            if kind=='bar':
                row['target_event']=self.marks.get((epoch,data['pid'],data['tid'],data['mark']))
            self.seq=seq
            if len(self.rows)==self.rows.maxlen:
                self.count['evicted']+=1
            self.rows.append(row)
            self.pending_x7.append(row)
            self.count[kind]+=1

    def persist_x7(self, root, done=False):
        """Single consumer under Session._flush_lock. Never hold producer lock during IO."""
        import gzip
        import json
        import shutil
        from itertools import islice
        from 配置与维护 import 配置存储 as storage
        folder = root / (self.sid + '.x7')
        with self.lock:
            if done:self.closed_x7=True
            self.started_x71=time.monotonic()
            limit = len(self.pending_x7)
        if self.saved_x7 and (folder.is_symlink() or not folder.is_dir()):
            raise IOError('诊断目录不可用')
        if not limit:
            if self.count['lost_x7']:
                raise IOError('诊断队列曾溢出')
            return 'unchanged'
        folder.mkdir(exist_ok=True)
        if folder.is_symlink() or shutil.disk_usage(folder).free < 64*1024*1024:
            raise IOError('诊断目录或剩余容量异常')
        while limit:
            if self.batch_x7 is None:
                with self.lock:
                    rows=list(islice(self.pending_x7,min(512,limit)))
                if any(row['id']!=self.last_x7+i for i,row in enumerate(rows,1)):
                    raise ValueError('诊断序号不连续')
                raw=json.dumps(dict(version=1,session=self.sid,map_id=self.mid,rows=rows),
                               ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
                self.batch_x7=(rows,gzip.compress(raw,compresslevel=1,mtime=0))
            rows,payload=self.batch_x7
            first,last=rows[0]['id'],rows[-1]['id']
            path=folder/f'{first:012d}-{last:012d}.json.gz'
            if path.is_symlink():
                raise IOError('诊断文件链接')
            if path.exists():
                if path.stat().st_size!=len(payload) or path.read_bytes()!=payload:
                    raise IOError('诊断批次冲突')
            else:
                storage.verified(path,payload,expected=None)
            with self.lock:
                if self.pending_x7[0] is not rows[0]:
                    raise IOError('诊断队列变化')
                for _ in rows:
                    self.pending_x7.popleft()
                self.saved_x7+=len(rows)
                self.last_x7=last
                self.batch_x7=None
            limit-=len(rows)
        if self.count['lost_x7']:
            raise IOError('诊断队列曾溢出')
        return 'saved'

    def snapshot(self):
        with self.lock:
            result=dict(session=self.sid,map_id=self.mid,counts=dict(self.count),rows=list(self.rows))
            result['archive']=dict(version=1,folder=self.sid+'.x7',saved=self.saved_x7,
                last=self.last_x7,pending=len(self.pending_x7),lost=self.count['lost_x7'])
            return result


def replay_x7(folder, expected=None):
    """Stream ordered rows, rejecting wrong sessions, gaps and truncated batches."""
    import gzip
    import json
    last=0
    if folder.is_symlink() or not folder.is_dir() or folder.suffix!='.x7':
        raise IOError('无效诊断目录')
    for path in sorted(folder.glob('*.json.gz')):
        if path.is_symlink():
            raise IOError('无效诊断文件')
        with gzip.open(path,'rt',encoding='utf8') as src:
            data=json.load(src)
        rows=data['rows']
        if (data['version']!=1 or data['session']!=folder.stem or not rows or
            path.name!=f"{rows[0]['id']:012d}-{rows[-1]['id']:012d}.json.gz"):
            raise ValueError('诊断批次不匹配')
        for row in rows:
            if row['id']!=last+1:
                raise ValueError('诊断序号不连续')
            last+=1
            yield row
    if expected is not None and last!=expected:
        raise ValueError('诊断总数不匹配')




def image_tag_x71(stamp, motion=None, view=None):
    # Only a capture already registered by the desktop can disambiguate a stamp.
    try:
        if view is None:
            result = getattr(motion, '_mob_result', None)
            if not result or result[0]!=stamp:return None
            view=result[2]
        from 界面组件 import 预览性能 as perf
        return perf.r2.exact(perf.token(view[0]),stamp) or None
    except Exception:
        return None


def evidence46e(journal,kind,stamp=None,**fields):
    try:
        stream=getattr(getattr(journal,'timeline46',None),'stream46e',None)
        if stream is not None:
            stream.record(getattr(getattr(journal,'review85',None),'epoch',0),kind,stamp,**fields)
    except Exception as exc:
        if 'stream' in locals() and isinstance(stream,Evidence46E):
            with stream.lock:
                stream.count['rejected_'+type(exc).__name__]+=1


def position46e(per,tag,stamp,s):
    try:
        journal=getattr(per,'_journal46e',None)
        if journal is None:return
        p=getattr(s,'platform',None)
        stage,first,candidate=getattr(per,'_support46e',('未定位',None,None))
        surface=p.surface_y_at(s.x) if p is not None else None
        evidence46e(journal,'frame',stamp,tag=tag,source=getattr(per,'source_epoch85',0),
            map_id=per.md.id,stage=stage,first=first,candidate=candidate,
            pid=getattr(p,'id',None),x=s.x,y=s.y,surface=surface,
            delta=s.y-surface if surface is not None else None,
            dot=getattr(per,'_last_dot',None) if s.ok else None,
            anchor=getattr(per,'_anchor46e',None) if s.ok else None,
            valid=s.ok,trusted=getattr(s,'scroll_trusted',None))
    except Exception:
        stream=getattr(getattr(getattr(per,'_journal46e',None),'timeline46',None),'stream46e',None)
        if isinstance(stream,Evidence46E):
            with stream.lock:stream.count['position_error']+=1
