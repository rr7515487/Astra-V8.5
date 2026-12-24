"""本地设置事务与版本保留。"""
import math
from contextlib import contextmanager
from copy import deepcopy
import json, os, tempfile, time, threading
from pathlib import Path

def history(path):
    return sorted(path.with_name("配置备份").glob("astra-*.json"), reverse=True)

def read(path):
    return _decode(path.read_bytes())


def _decode(raw):
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data,dict) or any(not isinstance(data.get(k,{}),dict) for k in ("PLANS","PROFILES")):
        raise ValueError("方案或职业配置结构错误")
    if any(not isinstance(item, dict) for section in ("PLANS", "PROFILES")
           for item in data.get(section, {}).values()):
        raise ValueError("角色或方案条目格式错误")
    try:
        raw_version = data.get("CFG_VER", 0)
        version = int(raw_version)
        if (isinstance(raw_version, bool) or version < 0
                or isinstance(raw_version, float) and raw_version != version):
            raise ValueError("配置版本须为非负整数")
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("配置版本格式错误") from exc
    if version > 4:
        raise ValueError("配置版本高于当前程序支持的版本")
    return data

LIMITS={'LOOT_MAX_SEC':(0,600,60,'巡图基础限时（秒）'),
        'LOOT_VIEW_FRESH':(10,600,90,'近期站位覆盖时间（秒）')}
PAIRS={'LOOT_EVERY':(30,7200,(180,300),'巡图间隔（秒）'),
       'LOOT_DWELL':(0,60,(3,5),'巡图每层停留（秒）')}

def number(value,lo,hi):
    try:
        x=float(value)
        return not isinstance(value,bool) and math.isfinite(x) and lo<=x<=hi
    except (TypeError,ValueError,OverflowError):
        return False

def sanitize(cfg,strict=False):
    out=dict(cfg)
    for key,(lo,hi,default,name) in {**LIMITS,**PAIRS}.items():
        if key not in cfg:continue
        value=cfg[key]
        pair=key in PAIRS
        if (isinstance(value,(list,tuple)) and len(value)==2 if pair else True) and all(
                number(x,lo,hi) for x in (value if pair else [value])):
            out[key]=sorted(map(float,value)) if pair else float(value)
        elif strict:
            raise ValueError(f'{name}须在 {lo} 至 {hi} 之间')
        else:out[key]=default
    return out

def normalize(data, *, strict=False):
    """不更改原档案。旧档宽松迁移，新编辑严格校验。"""
    cfg = sanitize(data, strict=strict)
    if cfg.get("MODE") == "patrol":
        cfg["MODE"] = "fixed"
    return cfg


def runtime_values(cfg, namespace):
    """仅投影启动阶段登记的运行参数。编辑器和未知字段仍保存在磁盘。"""
    from copy import deepcopy
    data = normalize(cfg)
    for mapping in namespace["MODE_OVERRIDES"].values():
        for base, alias in mapping.items():
            if alias not in data and base in data:
                data[alias] = deepcopy(data[base])
    if data.get("RUN_MODE") == "本机":
        data["REMOTE_HOST"] = ""
    values = {}
    for key in namespace["_CONFIG_KEYS85"].intersection(data):
        value = data[key]
        if key in namespace["_TUPLE_KEYS85"] and isinstance(value, list):
            value = tuple(value)
        values[key] = deepcopy(value)
    return values


def atomic(path, data, *, before_replace=None):
    path.parent.mkdir(exist_ok=True,parents=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            if f.write(data) != len(data):
                raise OSError("临时文件写入不完整")
            f.flush()
            os.fsync(f.fileno())
        if before_replace is not None:
            before_replace()
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

_ANY = object()
_write_gate = threading.RLock()


def current(path):
    if path.is_symlink():
        raise PermissionError("不能替换链接")
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def verified(path, data, *, expected=_ANY):
    """只认完整候选字节。替换后异常先查提交结果，不盲目再写。"""
    def check():
        if expected is not _ANY and current(path) != expected:
            raise BlockingIOError("保存期间文件已变化")
    try:
        atomic(path, data, before_replace=check)
    except OSError:
        if current(path) != data:
            raise
    if current(path) != data:
        raise OSError("写入后校验失败")


def _save_locked(path, cfg, *, expected=_ANY):
    data = json.dumps(cfg,ensure_ascii=False,indent=2,allow_nan=False).encode()
    with _write_gate:
        old = current(path)
        if expected is not _ANY and old != expected:
            raise BlockingIOError("配置已经更新")
        if old == data:
            return
        if old is not None:
            folder = path.with_name("配置备份")
            verified(folder/f"astra-{time.time_ns()}.json",old,expected=None)
        verified(path,data,expected=old)


@contextmanager
def _writer(path):
    """进程内按线程串行，跨实例锁同一稳定文件。替换目标时锁仍有效。"""
    with _write_gate:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = path.with_name('.' + path.name + '.lock')
        if lock.is_symlink():
            raise PermissionError("锁文件不能是链接")
        with lock.open('a+b') as handle:
            deadline = time.monotonic() + 0.5
            while True:
                try:
                    if os.name == 'nt':
                        import msvcrt
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise BlockingIOError("另一实例正在保存，请稍后重试") from exc
                    time.sleep(.01)
            yield  # 关闭句柄释放锁，不删除文件以免竞争者锁定不同对象。


def save(path, cfg, *, expected=_ANY, _locked=False):
    if _locked:
        return _save_locked(path, cfg, expected=expected)
    with _writer(path):
        _save_locked(path, cfg, expected=expected)


def _seconds(value):
    if value is None or value == '':
        return 0
    if isinstance(value, bool):
        raise ValueError("累计时长错误")
    n = value if isinstance(value, int) else float(value)
    if n < 0 or not math.isfinite(n):
        raise ValueError("累计时长错误")
    return n


class Revision:
    """记录窗口实际见过的值。未显示的外部变化不能当成本地下一次编辑的起点。"""
    def __init__(self, cfg, existed=True):
        self.view = deepcopy(cfg)
        self.existed = existed
        self.seconds = _seconds(cfg.get('TOTAL_RUN_SEC'))
        self.floor = self.seconds
        self.pending = None

    def reconcile(self, raw):
        # 替换成功但复读中断时，只能以原件或完整候选确认结果。
        if self.pending is None:
            return
        previous, candidate, view, elapsed, total = self.pending
        if raw == candidate:
            self.view = view
            self.seconds = elapsed
            self.floor = total
            self.existed = True
        elif raw != previous:
            raise BlockingIOError("上次提交结果无法确认，请重新载入")
        self.pending = None


def _same(a, b):
    if a is _ANY or b is _ANY:
        return a is b
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _merge(base, local, disk, level=0):
    """根及记录只提交提供的字段。仅集合层允许按名称删除。"""
    out = disk.copy()
    keys = list(local)
    if level == 1:
        if (base.keys() - local.keys() - disk.keys()) and (local.keys() - base.keys() - disk.keys()):
            raise BlockingIOError("改名来源已被删除")
        keys.extend(k for k in base if k not in local)
    for key in keys:
        before, edit, now = (obj.get(key, _ANY) for obj in (base, local, disk))
        if _same(edit, before) or _same(edit, now):
            continue
        if level == 0 and key in ('PLANS', 'PROFILES'):
            if now is _ANY and before is not _ANY:
                raise BlockingIOError("集合已被删除")
            out[key] = _merge(base.get(key, {}), edit, disk.get(key, {}), 1)
        elif level == 1 and all(isinstance(v, dict) for v in (before, edit, now)):
            out[key] = _merge(before, edit, now, 2)
        elif not _same(now, before):
            raise BlockingIOError("同一设置在另一窗口已更改")
        elif edit is _ANY:
            out.pop(key, None)
        else:
            out[key] = edit
    return out


def update(path, changes, *, existing=False, revision=None, elapsed=None):
    with _writer(path):
        original = current(path)
        if revision is not None:
            revision.reconcile(original)
        if revision is not None and revision.existed != (original is not None):
            raise BlockingIOError("配置文件已被创建或删除")
        if existing and original is None:
            return
        disk = _decode(original) if original is not None else {}
        if revision is None:
            # 兼容无窗口的局部更新调用。
            cfg = disk.copy()
            for key, value in changes.items():
                if key in ('PLANS', 'PROFILES'):
                    prior = disk.get(key, {})
                    value = {k:{**prior.get(k,{}), **v} for k,v in value.items()}
                cfg[key] = value
        else:
            local = json.loads(json.dumps(changes, allow_nan=False))
            local.pop('TOTAL_RUN_SEC', None)
            cfg = _merge(revision.view, local, disk)
            for select, group in [('PLAN','PLANS'), ('PROFILE','PROFILES')]:
                name = cfg.get(select)
                if local and name and name in revision.view.get(group,{}) and name not in cfg.get(group,{}):
                    raise BlockingIOError("所选条目已删除")
            if local and any(k in local and cfg.get(k) != local[k] for k in ("PLAN","PROFILE","PROFILE_NAME")):
                raise BlockingIOError("当前方案或角色已切换")
            total = _seconds(disk.get('TOTAL_RUN_SEC'))
            if total < revision.floor:
                raise BlockingIOError("磁盘累计时长已回退")
            elapsed = _seconds(revision.seconds if elapsed is None else elapsed)
            delta = max(0, int(elapsed) - int(revision.seconds))
            cfg['TOTAL_RUN_SEC'] = total + delta
            view = _merge(revision.view, local, revision.view)
        try:
            save(path, cfg, expected=original, _locked=True)
        except OSError as failure:
            if revision is not None and not isinstance(failure, BlockingIOError):
                candidate = json.dumps(cfg, ensure_ascii=False, indent=2, allow_nan=False).encode()
                revision.pending = (original, candidate, view, elapsed, cfg['TOTAL_RUN_SEC'])
                try:
                    revision.reconcile(current(path))
                except OSError:
                    pass
            raise
        if revision is not None:
            revision.view = view
            revision.existed = True
            revision.floor = cfg['TOTAL_RUN_SEC']
            revision.seconds = int(revision.floor) + (elapsed - int(elapsed))
        return cfg


def recovery_candidate(path):
    for item in history(path):
        try:
            if item.is_symlink() or item.stat().st_size>32_000_000:continue
            data=read(item)
            if not any(k in data for k in ('MAP_JSON','PLANS','PROFILES')):continue
            return item
        except (ValueError,TypeError,OSError,RecursionError,OverflowError):
            continue
    return None
