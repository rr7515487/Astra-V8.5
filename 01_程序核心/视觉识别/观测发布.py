"""感知实例持有全部状态。仅在同一个条件锁下更新快照及序号。"""
import threading
import time

from .观测规则 import same_observation85


def initialize(owner):
    owner._alock = threading.Lock()
    owner._frame_ready = threading.Condition(owner._alock)
    owner._snap = None
    owner._seq = 0
    owner._seen = -1
    owner._astop = False


def source(owner):
    return getattr(getattr(owner, 'md', None), 'id', None), getattr(owner, 'source_epoch85', None)


def commit(owner, frame, state, box, captured, origin, stop):
    with owner._alock:
        if owner._astop or stop.is_set() or source(owner) != origin:
            return False
        previous = owner._snap
        if previous is not None and not (captured > previous[4]):
            return False
        state.map_id85, state.source_epoch85 = origin
        state.position_time85 = captured
        owner._seq += 1
        owner._snap = (owner._seq, frame, state, box, captured)
        owner._frame_ready.notify_all()
        return True


def _current(owner):
    snap = owner._snap
    if snap is None or getattr(owner, '_astop', False):
        return None
    if time.monotonic() - snap[4] > 0.8:
        return None
    return snap if same_observation85(owner, snap[2], snap[4]) else None


def snapshot(owner):
    if getattr(owner, '_athread', None) is None:
        return None
    with owner._alock:
        return _current(owner)


def wait_frame(owner, seq):
    with owner._frame_ready:
        if getattr(owner, '_astop', False):
            return
        if owner._seq == seq or _current(owner) is None:
            owner._frame_ready.wait(timeout=0.05)


def stop(owner):
    ready = getattr(owner, '_frame_ready', None)
    if ready is None:
        owner._astop = True
        return
    with ready:
        owner._astop = True
        owner._snap = None
        ready.notify_all()

