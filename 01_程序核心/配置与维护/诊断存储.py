"""V8.5 local diagnostics. Only sealed O6 groups are eligible for retention."""
import errno
import json
import re
import shutil
import stat
import threading
import time
from pathlib import Path
from uuid import uuid4

MIB = 1024**2
MARK = '.astra-o6.json'
GROUP = re.compile(r'(截图|运行日志|按键明细)_\d{8}_\d{6}_O6_[a-f0-9]{32}')
FILES = {'运行日志': '运行日志.log', '按键明细': '按键明细.txt'}
INDEX = '分类索引.jsonl'


def checked(path, directory=False):
    s = path.lstat()
    if (getattr(s,'st_file_attributes',0) & 0x400 or
            not (stat.S_ISDIR if directory else stat.S_ISREG)(s.st_mode) or
            (not directory and s.st_nlink != 1)):
        raise ValueError('链接或文件类型不符')
    return s


def signature(path):
    s = checked(path)
    return [s.st_size,s.st_mtime_ns,s.st_ino]


def allowed(kind, names):
    if kind in FILES:
        return names == {FILES[kind]}
    main = next((n for n in names if re.fullmatch(r'\d{6}_现场\.jpg',n)),None)
    return bool(main and names <= {main,main[:-4]+'_过程.jpg',INDEX})


class Storage:
    def __init__(self, root, *, log_limit=128*MIB, shot_limit=256*MIB,
                 segment=8*MIB, keep=3, reserve=256*MIB, days=30):
        self.root = Path(root).absolute()
        self.limits = (log_limit,shot_limit)
        self.segment = max(1,segment)
        self.keep = max(1,keep)
        self.reserve = max(0,reserve)
        self.age = max(1,days)*86400
        self.gate = threading.Lock()
        self.due = self.emergency = 0.
        self.removed = self.freed = self.errors = self.retries = self.failed = 0
        self.last_error = ''
        self.summary = '等待后台盘点'
        self.last_cleanup = '暂无'

    def status(self):
        return (f"\nO6 {self.summary} · 清理 {self.removed} 组 / {self.freed/MIB:.2f} MiB"
                f" · 最近清理 {self.last_cleanup} · 重试 {self.retries} · 写入失败 {self.failed} · 维护异常 {self.errors} {self.last_error}")

    def _check_root(self):
        checked(self.root,True)
        if self.root.resolve()!=self.root:
            raise ValueError('日志根目录含链接')

    def folder(self,kind):
        if self.root.resolve()!=self.root:
            raise ValueError('日志根目录含链接')
        self.root.mkdir(parents=True,exist_ok=True)
        self._check_root()
        path = self.root / (kind+time.strftime('_%Y%m%d_%H%M%S_O6_')+uuid4().hex)
        path.mkdir()
        return path

    def error(self,exc):
        self.errors += 1
        self.last_error = type(exc).__name__

    def retry(self,operation):
        try:
            return operation()
        except OSError as exc:
            self.retries += 1
            if exc.errno==errno.ENOSPC or getattr(exc,'winerror',0) in (39,112):
                self.sweep(pressure=True)
            time.sleep(.025)
            try:
                return operation()
            except OSError as failure:
                self.failed += 1
                self.last_error = type(failure).__name__
                raise

    def save(self,path,data):
        """Publish complete image bytes only. Never overwrite a pre-existing file."""
        def attempt():
            self._check_root()
            if path.parent.parent!=self.root or not GROUP.fullmatch(path.parent.name):
                raise ValueError('写入范围异常')
            checked(path.parent,True)
            temp = path.with_name('.'+uuid4().hex+'.part')
            created = False
            try:
                with temp.open('xb') as fp:
                    created = True
                    if fp.write(data)!=len(data):
                        raise OSError(errno.ENOSPC,'截图写入不完整')
                if path.exists():
                    raise FileExistsError(path)
                temp.rename(path)
            finally:
                if created and temp.exists():
                    temp.unlink()
        self.retry(attempt)

    def seal(self,folder,names):
        """Incomplete or externally modified groups stay outside the deletion set."""
        try:
            self._check_root()
            checked(folder,True)
            match = GROUP.fullmatch(folder.name)
            if (folder.parent!=self.root or not match or not allowed(match[1],set(names))
                    or {x.name for x in folder.iterdir()}!=set(names)):
                raise ValueError('组内容不匹配')
            meta = dict(group=folder.name,files={n:signature(folder/n) for n in names})
            self.save(folder/MARK,json.dumps(meta,ensure_ascii=False).encode("utf8"))
        except (OSError,ValueError) as exc:
            self.error(exc)
            return False
        return True

    def _read(self,folder):
        checked(folder,True)
        mark = folder/MARK
        info = checked(mark)
        if info.st_size>4096:
            raise ValueError('索引超限')
        meta = json.loads(mark.read_text('utf8'))
        if not isinstance(meta,dict) or meta.get('group')!=folder.name:
            raise ValueError('组标识不符')
        files = meta.get('files')
        if not isinstance(files,dict) or not allowed(GROUP.fullmatch(folder.name)[1],set(files)):
            raise ValueError('清单不符')
        if {x.name for x in folder.iterdir()} != set(files)|{MARK}:
            raise ValueError('额外文件')
        if any(signature(folder/n)!=sig for n,sig in files.items()):
            raise ValueError('文件有改动')
        return info.st_mtime,sum(x[0] for x in files.values())+info.st_size,files

    def _remove(self,folder,expected):
        self._check_root()
        if folder.parent!=self.root or not GROUP.fullmatch(folder.name) or self._read(folder)!=expected:
            raise ValueError('清理前复核失败')
        # Move the whole group out of the visible namespace before deleting members.
        retired = folder.with_name('.retired-'+folder.name)
        if retired.exists():
            raise FileExistsError(retired)
        folder.rename(retired)
        self._purge(retired,expected[2])

    def _purge(self,retired,files):
        self._check_root()
        checked(retired,True)
        if retired.parent!=self.root or not retired.name.startswith('.retired-'):
            raise ValueError('隔离目录不符')
        name = retired.name[len('.retired-'):]
        match = GROUP.fullmatch(name)
        if not match or not allowed(match[1],set(files)):
            raise ValueError('隔离组不符')
        checked(retired/MARK)
        if not {x.name for x in retired.iterdir()} <= set(files)|{MARK}:
            raise ValueError('存在非托管文件')
        for n,sig in files.items():
            p = retired/n
            try:
                if signature(p)!=sig:
                    raise ValueError('隔离文件有改动')
            except FileNotFoundError:
                continue
            p.unlink()
        checked(retired/MARK)
        (retired/MARK).unlink()
        retired.rmdir()

    def sweep(self,pressure=False,force=False):
        now = time.monotonic()
        if not self.gate.acquire(False):
            return
        try:
            if not force and now < (self.emergency if pressure else self.due):
                return
            self.due = now+60
            if pressure:
                self.emergency = now+10
            self._check_root()
            free = shutil.disk_usage(self.root).free
            rows = []
            skipped = 0
            for folder in self.root.iterdir():
                if folder.name.startswith('.retired-') and GROUP.fullmatch(folder.name[9:]):
                    try:
                        checked(folder,True)
                        mark = folder/MARK
                        if checked(mark).st_size>4096:
                            raise ValueError()
                        meta = json.loads(mark.read_text('utf8'))
                        if (not isinstance(meta,dict) or meta.get('group')!=folder.name[9:]
                                or not isinstance(meta.get('files'),dict)):
                            raise ValueError()
                        self._purge(folder,meta['files'])
                        self.removed += 1
                    except (OSError,ValueError,RecursionError) as exc:
                        self.error(exc)
                    continue
                match = GROUP.fullmatch(folder.name)
                if not match:
                    continue
                try:
                    row = self._read(folder)
                except (OSError,ValueError,RecursionError):
                    skipped += 1
                    continue
                rows.append((row[0],folder,match[1],row))
            rows.sort(reverse=True)
            total = [0,0]
            seen = {}
            protected_sequence = False
            candidates = []
            for stamp,folder,kind,row in rows:
                ix = int(kind=='截图')
                total[ix] += row[1]
                seen[kind] = seen.get(kind,0)+1
                if ix and not protected_sequence and any(n.endswith('_过程.jpg') for n in row[2]):
                    protected_sequence = True
                    continue
                if seen[kind] > (self.keep if ix else 1):
                    candidates.append((stamp,folder,ix,row))
            budget = 8
            target = self.reserve
            if pressure:
                target = max(target,free+self.segment)
            for stamp,folder,ix,row in reversed(candidates):
                if total[ix]<=self.limits[ix] and free>=target and time.time()-stamp<=self.age:
                    continue
                if budget<=0:
                    break
                budget -= 1
                try:
                    self._remove(folder,row)
                    self.last_cleanup = time.strftime("%H:%M:%S")+" "+folder.name.split("_")[0]
                except (OSError,ValueError,RecursionError) as exc:
                    self.error(exc)
                    continue
                self.removed += 1
                self.freed += row[1]
                free += row[1]
                total[ix] -= row[1]
            alarm = ' · 容量告警' if free<self.reserve or any(x>y for x,y in zip(total,self.limits)) else ''
            self.summary = (f"封存日志 {total[0]/MIB:.2f}/{self.limits[0]/MIB:g} MiB"
                            f" · 截图 {total[1]/MIB:.2f}/{self.limits[1]/MIB:g} MiB"
                            f" · 未封存或跳过 {skipped} · {time.strftime('%H:%M:%S')}"+alarm)
        except (OSError,ValueError) as exc:
            self.error(exc)
        finally:
            self.gate.release()


class Segments:
    def __init__(self,store,kind):
        self.store,self.kind = store,kind
        self.fp = None
        self.day = ''
        self.size = 0

    def _open(self):
        folder = self.store.folder(self.kind)
        self.fp = (folder/FILES[self.kind]).open('xb',buffering=0)
        self.size = 0
        self.day = time.strftime('%Y%m%d')

    def write(self,line):
        self._append(line.encode('utf8'))
        return len(line)

    def write_lines(self,lines):
        # Coalesce only complete records that fit the same segment.
        pending = bytearray()
        for line in lines:
            data = (line+"\n").encode("utf8")
            if pending and self.size+len(pending)+len(data)>self.store.segment:
                self._append(pending)
                pending.clear()
            if self.size+len(data)>self.store.segment:
                self._append(data)
            else:
                pending.extend(data)
        if pending:
            self._append(pending)

    def _append(self,data):
        if self.fp and (self.day!=time.strftime('%Y%m%d') or
                        (self.size and self.size+len(data)>self.store.segment)):
            self.close()
        def attempt():
            if self.fp is None:
                self._open()
            try:
                if self.fp.write(data)!=len(data):
                    raise OSError(errno.ENOSPC,'日志写入不完整')
            except OSError:
                try:
                    self.fp.truncate(self.size)
                    self.fp.seek(self.size)
                except OSError as exc:
                    self.store.error(exc)
                    bad,self.fp = self.fp,None
                    bad.close()
                raise
            self.size += len(data)
        try:
            self.store.retry(attempt)
        except OSError:
            if self.fp is not None:
                self.close()
            raise

    def flush(self):
        if self.fp:
            self.fp.flush()

    def close(self):
        if self.fp:
            fp,self.fp = self.fp,None
            fp.close()
            self.store.seal(Path(fp.name).parent,[FILES[self.kind]])

