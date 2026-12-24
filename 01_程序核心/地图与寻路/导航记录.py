"""路线风险记录的校验、只读恢复和原子提交。时钟和学习开关由调用方决定。"""
from contextlib import contextmanager
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import threading

from 配置与维护 import 配置存储 as storage


def decode_risk(records, map_id, version, now, half_life):
    """仅取当前地图，沿用原版本、衰减、阈值及结构异常语义。"""
    if records.get("_ver") != version:
        return {}
    raw = records.get(str(map_id), {})
    result = {}
    for key, (value, stamp) in raw.items():
        value = float(value) * 0.5 ** ((now - float(stamp)) / max(60.0, half_life))
        if value >= 0.3:
            result[key] = value
    return result



def encode_risk(records, map_id, version, now, risk):
    """返回可写入 JSON 的新顶层字典，其他地图的记录只读复用。"""
    result = records.copy() if records.get("_ver") == version else {"_ver": version}
    result[str(map_id)] = {
        key: [round(value, 2), now] for key, value in risk.items() if value >= 0.3
    }
    return result


# 文件级事务。锁文件固定保留，避免另一进程锁住已被删除的旧文件。
@dataclass
class Snapshot:
    path: Path
    key: str
    records: dict
    risk: dict
    status: str
    raw: bytes = None

    @property
    def writable(self):
        return self.status in ('ok', 'new')


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate')
    return result


def _number(x):
    if isinstance(x, bool):
        raise ValueError('boolean')
    n = float(x)
    if not math.isfinite(n):
        raise ValueError('nonfinite')
    return n


def _inspect(path, raw, key, version, now, half):
    def reject(reason):
        return Snapshot(path, key, {}, {}, reason, raw)

    if not raw.strip():
        return reject('empty')
    try:
        data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return reject('json')
    if not isinstance(data, dict):
        return reject('root')
    if data.get('_ver') != version:
        return reject('version')
    if not key.strip() or key == '_ver':
        return reject('map_id')
    status = 'ok'
    result = {}
    for mid, entries in data.items():
        # 仅检查当前地图和数字地图。未知顶层元数据原样参与序列化。
        if mid != key and not mid.isdecimal():
            continue
        if not isinstance(entries, dict):
            status = 'map'
            continue
        for name, pair in entries.items():
            if not isinstance(pair, list) or len(pair) != 2:
                status = 'pair'
                continue
            try:
                value, stamp = map(_number, pair)
                if stamp < 0 or stamp > 253402300799:
                    status = 'timestamp'
                    continue
                decoded = decode_risk({'_ver': version, mid: {name: pair}},
                                      mid, version, now, half)
                if not all(math.isfinite(v) for v in decoded.values()):
                    raise OverflowError
            except (TypeError, ValueError, OverflowError):
                status = 'number'
                continue
            if mid == key:
                result.update(decoded)
    return Snapshot(path, key, data, result, status, raw)


def _read(path):
    try:
        if path.is_symlink():
            raise PermissionError('link')
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _backup(path):
    return path.with_name(path.name + '.bak')


def location(logical, classified):
    old = Path(logical).absolute()
    new = Path(classified).absolute()
    if old == new:
        return new
    def present(path):
        for candidate in (path, _backup(path)):
            try:
                candidate.lstat()
                return True
            except FileNotFoundError:
                continue
        return False
    try:
        if present(old):
            return None if present(new) else old
        return new
    except OSError:
        return None


def load(path, map_id, version, now, half):
    if path is None:
        return Snapshot(None, str(map_id), {}, {}, 'conflict')
    path, key = Path(path).absolute(), str(map_id)
    if map_id is None or isinstance(map_id, bool) or not key.strip() or key == '_ver':
        return Snapshot(path, key, {}, {}, 'map_id')
    try:
        raw = _read(path)
        if raw is not None:
            current = _inspect(path, raw, key, version, now, half)
            if current.status not in ('empty', 'json', 'root'):
                return current
        backup = _read(_backup(path))
        if backup is not None:
            prior = _inspect(path, backup, key, version, now, half)
            if prior.writable:
                return Snapshot(path, key, {}, prior.risk, 'backup', raw)
            if raw is None:
                return Snapshot(path, key, {}, {}, 'bad_backup')
        if raw is None:
            return Snapshot(path, key, {'_ver': version}, {}, 'new')
        return current
    except OSError:
        return Snapshot(path, key, {}, {}, 'io')


_gates = {}
_registry = threading.Lock()


@contextmanager
def writer(path):
    path = Path(path).absolute()
    with _registry:
        gate = _gates.setdefault(path, threading.Lock())
    with gate:
        lock = path.with_name(path.name + '.lock')
        if lock.is_symlink():
            raise PermissionError('lock')
        with lock.open('a+b') as stream:
            try:
                if os.name == 'nt':
                    import msvcrt
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise BlockingIOError('busy') from exc
            # 关闭流自动释放系统锁，进程异常终止后也不会遗留占用。
            yield


def _expect(path, original):
    # 防止外部编辑器在临时写入期间改动文件。协作进程另由 writer 互斥。
    if _read(path) != original:
        raise BlockingIOError('changed')


def commit(path, map_id, version, now, half, risk, previous):
    if path is None:
        return previous, 'conflict'
    path, key = Path(path).absolute(), str(map_id)
    if previous is not None:
        if (previous.path, previous.key) != (path, key):
            return previous, 'conflict'
        if not previous.writable:
            return previous, previous.status
    with writer(path):
        current = load(path, map_id, version, now, half)
        if not current.writable:
            return current, current.status
        if previous is not None and (
            (previous.raw is not None and current.raw is None)
            or previous.records.get(key) != current.records.get(key)
        ):
            return previous, 'conflict'
        values = dict(risk)
        for name, value in values.items():
            if not isinstance(name, str) or not isinstance(value, (int, float)):
                raise ValueError('risk')
            _number(value)
        records = encode_risk(current.records, key, version, now, values)
        payload = json.dumps(records, ensure_ascii=False, allow_nan=False).encode()
        candidate = _inspect(path, payload, key, version, now, half)
        if not candidate.writable or candidate.records != records:
            raise ValueError('roundtrip')
        if payload == current.raw:
            return current, 'unchanged'
        if current.raw is not None:
            backup = _backup(path)
            prior = _read(backup)
            if prior is not None and not _inspect(path, prior, key, version, now, half).writable:
                return current, 'bad_backup'
            storage.atomic(backup, current.raw, before_replace=lambda: _expect(backup, prior))
            if _read(backup) != current.raw:
                raise OSError('backup')
        def check_source():
            _expect(path, current.raw)
            _expect(_backup(path), current.raw)

        try:
            storage.atomic(path, payload, before_replace=check_source)
        except BlockingIOError:
            raise
        except OSError:
            if _read(path) == payload:
                return candidate, 'committed_warning'
            raise
        if _read(path) != payload:
            raise OSError('verify')
        return candidate, 'saved'


def notify(owner, status):
    previous = vars(owner).get('_risk_status85')
    owner._risk_status85 = status
    if status in ('ok', 'new', 'saved', 'unchanged') or previous == status:
        return
    reason = {'conflict': '写入冲突，未覆盖', 'backup': '正在只读使用备份',
              'committed_warning': '已提交，清理异常', 'io': '读写失败，请检查权限及文件',
              'version': '版本不匹配，只读'}.get(status, '数据异常，只读')
    try:
        owner.log(f'路线学习 · {reason}（{status}）')
    except Exception:
        pass
