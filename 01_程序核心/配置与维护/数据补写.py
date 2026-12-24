"""Persistent bounded single-writer CSV outbox. No hooks or network."""
from 配置与维护 import 目录布局 as _layout
import csv, io, json, os, time, uuid, threading, stat
from pathlib import Path
from 配置与维护.配置存储 import atomic

CAP=256
_lock=threading.RLock()
_memory={}
HEADERS={
 "事件记录.csv":["时间","角色","地图","事件","内容"],
 "经验分段.csv":["结束时间","角色","地图","方案","模式","采样秒","经验增量","回平台"],
 "经验记录.csv":["时间","角色","地图","模式","EXP","EXP%","本次获得","均速/h","近5分/h","漏段","升级","死亡"],
}


def _line(row):
    out=io.StringIO(newline="")
    csv.writer(out).writerow(row)
    return out.getvalue().encode("utf8")


def _safe(p):
    if p.is_symlink() or p.exists() and getattr(p.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError("unsafe record location")
    return p


def _queue(path):
    return _safe(path.parent/("待补写_"+path.stem))


def _drain(path,folder,table):
    pending=sorted(folder.glob("r-*.json"))
    for op in pending:
        item=json.loads(_safe(op).read_text(encoding="utf8"))
        row=item["row"]
        if not isinstance(row,list) or len(row)!=len(table):raise ValueError("记录字段不完整")
        with _safe(path).open("a+b") as f:
            f.seek(0,2)
            if "offset" not in item:
                item["offset"]=f.tell()
                atomic(op,json.dumps(item,ensure_ascii=False).encode())
            start=item["offset"]
            if not isinstance(start,int) or start<0 or start>f.tell():raise OSError("CSV 已改变，需核对")
            expected=(b"\xef\xbb\xbf"+_line(table) if start==0 else b"")+_line(row)
            f.seek(start)
            received=f.read(len(expected))
            if not expected.startswith(received):raise OSError("CSV 已改变，需核对")
            if len(received)<len(expected):
                f.seek(0,2)
                if f.tell()!=start+len(received):raise OSError("文件正在被其他程序写入")
                f.write(expected[len(received):])
            f.flush()
            os.fsync(f.fileno())
        op.unlink()


def submit(path,row,log=print):
    """Accept a row once. On interruption its offset permits idempotent replay."""
    path=Path(_layout.locate(path)).absolute()
    table=HEADERS[path.name]
    with _lock:
        waiting=_memory.setdefault(path,[])
        if row is not None:
            if len(waiting)>=CAP:
                submit(path,None,log)
            if len(waiting)>=CAP:
                log("⚠ "+path.name+" 补写缓存已满，当前记录未接收，请立即检查磁盘")
                return False
            waiting.append(("r-"+str(time.time_ns())+"-"+uuid.uuid4().hex+".json",list(row)))
        try:
            folder=_queue(path)
            if not waiting and not folder.exists():return True
            folder.mkdir(exist_ok=True)
            count=sum(1 for _ in folder.glob("r-*.json"))
            if count>=CAP:_drain(path,folder,table);count=0
            while waiting and count<CAP:
                name,values=waiting[0]
                atomic(folder/name,json.dumps({"row":values},ensure_ascii=False).encode())
                waiting.pop(0)
                count+=1
            _drain(path,folder,table)
        except (ValueError,KeyError,TypeError,OSError) as e:
            local="有数据暂留内存，关闭前请重试" if waiting else "已暂存在本机，下次写入时补写"
            log(f"⚠ {path.name} 写入失败（{type(e).__name__}），{local}")
        return True


def retry(base,log=print):
    for name in HEADERS:
        submit(_layout.locate(Path(base)/name),None,log)
    return sum(len(q) for q in _memory.values())
