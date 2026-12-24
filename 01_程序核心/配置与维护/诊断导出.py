"""Shared report contains only an explicit set of aggregate numeric fields."""
import io, json, math, zipfile
from pathlib import Path
from 配置与维护.配置存储 import atomic

METRICS=("内存 MB","线程数","整卡显存 MB","进程 CPU %","整卡 GPU %","识别 FPS","界面 ms","距新帧 ms")


def summary(samples):
    stats={}
    for key in METRICS:
        values=[r[key] for r in samples if type(r.get(key)) in (float,int) and math.isfinite(r[key])]
        if values:
            stats[key]={"样本数":len(values),"均值":round(sum(values)/len(values),2),"峰值":round(max(values),2)}
    return {"指标汇总":stats,"隐私":"不含日志、图片、身份、地址、路径和时间线"}


def write(dest,samples,raw=None):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("summary.json",json.dumps(summary(samples),ensure_ascii=False,indent=2))
        if raw is not None:
            z.writestr("performance.json",json.dumps(samples,ensure_ascii=False))
            z.writestr("recent.log","\n".join(raw[-1000:]))
    atomic(Path(dest),out.getvalue())
