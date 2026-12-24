
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import sys,json,importlib.util,statistics,subprocess,ast
from pathlib import Path
base=Path(__file__).resolve().parent.parent
root=base.parent.parent/'Astra_离线模拟器'/'P1无双枪'
def check(matched=False,executor=None):
    import 战斗与巡逻.无双矛 as sp
    spec=importlib.util.spec_from_file_location('fixture',root/'finalcheck.py')
    f=importlib.util.module_from_spec(spec)
    # 外部模拟器沿用 V8.0 模块名，仅加载夹具时映射。
    previous = sys.modules.get('spear80')
    sys.modules['spear80'] = sp
    try:
        spec.loader.exec_module(f)
    finally:
        if previous is None:
            sys.modules.pop('spear80', None)
        else:
            sys.modules['spear80'] = previous
    assert f.env['sp'] is sp and Path(sp.__file__).parent.parent==base
    # Exercise the production arbitration with the simulator's own clock and IDs.
    expr="sp.fight_first(self.x,(-458,998),270,t-self.since,bool(self.prior),4 in self.opts and bool(groups[side]&self.marks))"
    assert f.s.count(expr)==1
    def decide(w,t,ids):
        w.stats.since=w.since
        w.stats.targets=w.marks
        return w.stats.decide(t,t,w.x,(-458,998),270,ids,bool(w.prior),True,False)
    f.env["decide85"]=decide
    exec(f.s.replace(expr,"decide85(self,t,groups[side])"),f.env)
    if matched:
        # Same P1 repositioning and attack budget for both route policies.
        source=f.s.replace(expr,"decide85(self,t,groups[side])")
        for token in ("if group and not self.full and","if here and self.p==1 and not self.full:"):
            assert source.count(token)==1
        source=source.replace("if group and not self.full and","if group and").replace("if here and self.p==1 and not self.full:","if here and self.p==1:")
        if executor is not None:
            marker="            self._cast_clock=t"
            assert source.count(marker)==1
            f.env["accept85"]=executor
            source=source.replace(marker,"            if not accept85(self,t):return '等待'\n"+marker)
        exec(source,f.env)
    f.Model=f.env["Model"]
    baseline=importlib.util.spec_from_file_location('original_spear',base.parent.parent/'Astra_V8.0'/'spear80.py')
    old=importlib.util.module_from_spec(baseline)
    baseline.loader.exec_module(old)
    rows={}
    for full in [False,True]:
        for scenario in ['原图','原图接花','慢刷新']:
            rows[str(full)+scenario]=[f.trial([3,4,7],seed,scenario,full,300) for seed in range(1,5)]
    for file in ['录像观测','手动观测']:
        frames=json.loads((root/(file+'.json')).read_text('utf8'))
        stats=sp.Stats()
        old_stats=old.Stats()
        last=-999
        for i,x,xs in frames:
            if i-last>2:stats.reset();old_stats.reset()
            last=i
            side=sp.near_side(xs,1)
            assert side==old.near_side(xs,1)
            n=sum(0<=d*side<=120 for d in xs)
            if n:
                ids={round((x+d)/32) for d in xs if 0<=d*side<=120}
                keep=stats.decide(i,i/10,x,(-458,998),270,ids,False,True,False)
                expected=old_stats.allow(i/10,x,(-458,998),270,ids,False)
                assert keep==expected,(file,i,keep,expected)
                old_stats.targets=ids
                stats.targets=ids
                stats.add(i,side,n)
            else:stats.reset();old_stats.reset()
        rows[file]=[len(frames),dict(stats.c)]
    return rows
if __name__=='__main__':
    stage=sys.argv[1]
    for file in base.glob('*/*.py'):ast.parse(file.read_bytes())
    subprocess.run([sys.executable,'-m','unittest','回归测试.测试_无双矛','回归测试.测试_重构回归','回归测试.测试_进度检查','离线验证.版本测试85'],check=True)
    data=check()
    _layout.locate(Path('stage'+stage+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=1),'utf8')
    if stage!='1':
        ref=json.loads(_layout.locate(Path('stage1.json')).read_text('utf8'))
        assert ref==data,'inspect regression'
    print(stage,list(data.values())[-2:],sum(row[0] for group in list(data.values())[:6] for row in group))
