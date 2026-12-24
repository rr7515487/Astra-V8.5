"""后台回放，不创建 Bot、输入设备、窗口或网络连接。
python -B -m 数据与分析.原帧回放 录像.avi [--source cv --map 101030404]
"""
import argparse,json,time
from pathlib import Path
from types import SimpleNamespace
import cv2

def read_index(path,n):
    f=Path(str(path)+'.g8.json')
    if not f.exists():return None
    if f.stat().st_size>64*1024**2:raise ValueError('索引超限')
    data=json.loads(f.read_bytes())
    if data['schema']!=1 or data['frames']!=n or len(data['rows'])!=n:
        raise ValueError('录像与索引帧数不符')
    if 'integrity' in data:
        if data['integrity']!='crc32-bgr-padded':raise ValueError('未知校验格式')
        prev=-1
        for i,row in enumerate(data['rows']):
            if row.get('index')!=i or row.get('sample_ns',-1)<prev or not isinstance(row.get('crc32'),int):
                raise ValueError('帧索引或时间顺序异常')
            prev=row['sample_ns']
    return data

def frames(path,limit=0):
    path=Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in ('.avi','.mp4','.mkv','.mov'):
        raise ValueError('只接受本地录像')
    cap=cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():raise ValueError('无法解码')
        count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        data=read_index(path,count)
        i=0
        while not limit or i<limit:
            ok,f=cap.read()
            if not ok:
                if i==0 or (data and i!=count):raise ValueError('录像缺帧')
                break
            if data:
                w,h=data['size']
                if f.shape[:2]!=(h+h%2,w+w%2):raise ValueError('原始尺寸不符')
                if 'integrity' in data:
                    import zlib
                    if zlib.crc32(f)!=data['rows'][i]['crc32']:raise ValueError(f'第{i}帧像素与索引不一致')
                elif 'crc32' in data['rows'][i]:raise ValueError('缺失校验格式')
                f=f[:h,:w]
            yield i,f,data['rows'][i] if data else {}
            i+=1
    finally:cap.release()

def detector(mid,source,model):
    from 战斗与巡逻 import 核心运行 as api
    if not mid or not mid.isascii() or not mid.isdigit() or len(mid)!=9:raise ValueError('指定九位地图编号')
    root=Path(__file__).resolve().parents[2]/'03_资源与模型'
    path=next((root/k/(mid+'.json') for k in ['地图库','地图数据'] if (root/k/(mid+'.json')).is_file()),None)
    if not path:raise ValueError('未找到地图数据')
    data=json.loads(path.read_bytes())
    if not data.get('mobs'):raise ValueError('地图无刷怪数据')
    if source=='yolo' and not model:raise ValueError('YOLO 必须显式指定本地模型')
    if model and (not Path(model).is_file() or Path(model).suffix.lower()!='.onnx'):raise ValueError('模型无效')
    previous=api.MOB_SOURCE,api.YOLO_MODEL
    try:
        api.MOB_SOURCE=source
        api.YOLO_MODEL=str(Path(model).resolve()) if model else ''
        det=api.make_mob_detector(SimpleNamespace(id=mid,raw=data,mobs=data['mobs']),device='cpu')
        if det is None:raise ValueError('后端不可用')
        return det
    finally:api.MOB_SOURCE,api.YOLO_MODEL=previous

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('--limit',type=int,default=0)
    parser.add_argument('--source',choices=['cv','yolo','auto'])
    parser.add_argument('--map')
    parser.add_argument('--model')
    parser.add_argument('--strict',action='store_true',help='仅接受逐帧校验、完整检测证据及有效帧龄')
    args=parser.parse_args()
    if args.limit<0:parser.error('limit 不能为负')
    cv2.setNumThreads(1)
    det=detector(args.map,args.source,args.model) if args.source else None
    from 数据与分析.全局诊断 import Trace
    from 数据与分析.怪物性能 import measure
    journal=SimpleNamespace(trace85=Trace(SimpleNamespace(MOB_SOURCE=args.source),args.map))
    n=matched=hits=0
    evidence=dict(verified=0,unverified=0,complete=0,center_difference=0,expired=0)
    previous=object()
    evidence["pet_review_frames"]=0
    comparison=dict(same=0,different=0,unknown=0)
    try:
        for i,f,row in frames(args.path,args.limit):
            n+=1
            scan=row.get('scan')
            evidence['verified' if 'crc32' in row and 'index' in row else 'unverified']+=1
            if args.strict and ('crc32' not in row or not scan or row.get('session') is None
                    or scan.get('partial_evidence',True) or 'centers' not in scan or 'excluded' not in scan
                    or scan.get('status') in ('error','unavailable') or not 0<=scan.get('age_ms',-1)<=350):
                raise ValueError(f'第{i}帧缺少有效同帧证据')
            if scan and (scan.get('age_ms') or 0)>350:evidence['expired']+=1
            if scan:
                matched+=1
                if scan.get('pet_review'):evidence['pet_review_frames']+=1
            if det is not None:
                if scan and str(scan['map'])!=args.map:raise ValueError('跨图录像，请按地图分别回放')
                session=row.get('session')
                if n>1 and session!=previous:raise ValueError('跨会话录像，请分段复扫')
                previous=session
                boxes=(scan or {}).get('excluded',())
                detected=measure(det,f,boxes,args.map,args.source,journal)
                hits+=len(detected)
                if scan and 'crc32' in row and 0<=scan.get('age_ms',-1)<=350 and 'centers' in scan and not scan.get('partial_evidence') and scan.get('status') not in ('error','unavailable'):
                    evidence['complete']+=1
                    evidence['center_difference']+=int(sorted(map(tuple,scan['centers']))!=sorted(h.center for h in detected))
                original=(scan or {}).get("source")
                actual=journal.trace85.last.get("source")
                key="unknown" if not original or not actual else ("same" if original==actual else "different")
                comparison[key]+=1
    finally:
        pool=getattr(det,'_worker',None)
        if pool:pool.shutdown(wait=True)
    print(json.dumps(dict(decoded=n,evidence=evidence,source_comparison=comparison if det else None,matched=matched,unmatched=n-matched,
                     rescan=journal.trace85.snapshot() if det else None,
                     boxes=hits if det else None),ensure_ascii=False))

if __name__=='__main__':main()
