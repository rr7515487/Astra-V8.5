"""Run only in a fresh test copy, including the historical editor fixtures."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from pathlib import Path
import shutil,subprocess,tempfile,sys,re

UI='回归测试.测试_路线编辑中心 回归测试.测试_功能中心 回归测试.测试_路线收益 回归测试.测试_地图预览 回归测试.测试_巡图拾取 回归测试.测试_设置审查'
REGRESSION='回归测试.测试_地图编辑 回归测试.测试_版本64 回归测试.测试_版本65 回归测试.测试_版本66 回归测试.测试_版本70 回归测试.测试_版本71 回归测试.测试_版本72 回归测试.测试_版本80 回归测试.测试_移动边界 回归测试.测试_控制入口 回归测试.测试_全图路线驻留 回归测试.测试_巡逻路线恢复 回归测试.测试_无双矛 回归测试.测试_标记点 回归测试.测试_重构回归 回归测试.测试_双机接管 回归测试.测试_复盘30 回归测试.测试_平台判空 回归测试.测试_版本25 回归测试.测试_版本40 回归测试.测试_平台扫图等待 离线验证.版本测试85 回归测试.测试_进度检查 回归测试.测试_启动体检 回归测试.测试_地图布局 回归测试.测试_效率对比 回归测试.测试_巡逻修复 回归测试.测试_首段路径 回归测试.测试_桌面工作流 回归测试.测试_操作辅助 回归测试.测试_巡逻掉落对齐 回归测试.测试_巡逻证据 回归测试.测试_巡逻启动 回归测试.测试_巡逻定位 回归测试.测试_巡逻精度 回归测试.测试_巡逻回放 回归测试.测试_巡逻时间线 回归测试.测试_零驻留 回归测试.测试_巡逻控制 回归测试.测试_远程巡逻 回归测试.测试_智能巡逻 回归测试.测试_核心功能'

def test_modules():
    folder = Path(__file__).resolve().parents[1] / '回归测试'
    return {'回归测试.' + p.stem for p in folder.glob('测试_*.py') if p.stem.isidentifier()} | {'离线验证.版本测试85'}

def summarize(output, code, planned=()):
    """保留 unittest 的失败码，缺少汇总或零用例也不可判为通过。"""
    totals = re.findall(r'^Ran (\d+) tests? in ', output, re.M)
    count = int(totals[-1]) if totals else 0
    skipped = re.findall(r'skipped=(\d+)', output)
    skip = int(skipped[-1]) if skipped else 0
    seen = set(re.findall(r'\(((?:回归测试|离线验证)\.\w+)\.', output))
    missing = sorted(set(planned) - seen)
    if planned:
        print(f'模块核对 计划={len(planned)} 有用例记录={len(set(planned) & seen)} 缺失={missing}', flush=True)
    if not count or skip == count or missing:
        code = code or 2
    print(f'验收统计 执行={count} 跳过={skip} 退出码={code}', flush=True)
    return code


def main():
    if '--list' in sys.argv or '--all' in sys.argv or '--full' in sys.argv:
        candidates = test_modules()
        fixed = set(UI.split()+REGRESSION.split())
        selected = fixed if '--full' in sys.argv and '--all' not in sys.argv else candidates
        print(f'候选={len(candidates)} 选择={len(selected)} 未选={len(candidates-selected)} '
              f'独立样例={selected==candidates}',flush=True)
        for name in sorted(candidates | fixed):
            print('选择' if name in selected else '未选', name)
        if fixed - candidates:
            print('清单失效', sorted(fixed - candidates))
            return 2
        if '--list' in sys.argv:
            return 0
    if '--all' in sys.argv:
        suite = set(UI.split()+REGRESSION.split())
        other = sorted(test_modules() - suite)
        code=0
        for args in ([],['--regression'],*[['--extra',*other[i:i+20]] for i in range(0,len(other),20)],['--fixtures']):
            result=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),*args])
            code=code or result.returncode
        return code
    if '--full' in sys.argv:
        for args in ([],['--regression']):
            r=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),*args])
            if r.returncode:return r.returncode
        return 0
    here=Path(__file__).resolve().parent.parent
    root=_layout.locate(here/'audit85')
    root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root,prefix='review85_') as d:
        dst=Path(d)
        broad='--regression' in sys.argv
        extra='--extra' in sys.argv or '--fixtures' in sys.argv
        assets=('audit80/*.py','国服资料库/国服技能.sqlite','国服资料库/技能参数索引85.json','国服资料库/武器目录85.json','国服资料库/技能逐级参数.csv','astra_drops.sqlite','地图数据/*.json','地图库/*.json') if broad or extra else ()
        if extra:
            assets+=('*.npz','selftest/*','mobs/**/*','*.bat','voice62/*.wav','client_export_toolkit/*.py','client_export_toolkit/*.bat','资源核对61/*','神圣祈祷图示.png','feature*.png','inventory_title.png')
        for pattern in (*assets,*['主窗口与设置/*.py', '回归测试/*.py', '地图与寻路/*.py', '战斗与巡逻/*.py', '数据与分析/*.py', '界面组件/*.py', '离线验证/*.py', '视觉识别/*.py', '连接与构建/*.py', '配置与维护/*.py'],'icon*','地图库/101030404*','地图库/200010300*','地图数据/101030112.json','map_names*.json','map_regions*.json'):
            for p,rel in _layout.fixtures(pattern):
                if p.is_file() and not p.is_symlink():
                    file=dst/rel
                    file.parent.mkdir(exist_ok=True,parents=True)
                    shutil.copyfile(_layout.locate(p),file)
        suite=UI
        if broad or extra:
            (_layout.locate(dst/'config.json')).write_text('{"SPEED_PCT":133,"JUMP_PCT":123,"SPEED_BONUS":0,"EXIT_ABOVE":48,"NAV_MODE":"auto"}',encoding='utf8')
        if broad:
            suite=REGRESSION
        args=suite.split()
        if extra:
            args = (['discover','-s','selftest','-v'] if '--fixtures' in sys.argv else sys.argv[2:])
            if not args or ('--fixtures' not in sys.argv and not all(arg in test_modules() for arg in args)):
                raise ValueError('invalid suite')
        print('本组计划', *args, flush=True)
        result=subprocess.run([sys.executable,'-B','-X','utf8','-m','unittest',*(['-v'] if args[0]!='discover' else []),*args],
                              cwd=dst,timeout=140,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log=root/(dst.name+'.txt')
        log.write_bytes(result.stdout)
        result.returncode = summarize(result.stdout.decode('utf8','replace'), result.returncode,
                                      args if args[0] != 'discover' else ())
        if not broad and not extra and not result.returncode:
            (_layout.locate(dst/'config.json')).write_text('{"LOOT_MAX_SEC":0,"LOOT_VIEW_FRESH":91,"LOOT_AUTO_TIME85":false,"LOOT_ROUTE":[7,6,4,2,3,5],"LOOT_POLICY85":"严格按表","MAP_JSON":"地图数据/101030112.json"}',encoding='utf8')
            code="import 战斗与巡逻.核心运行 as bot; assert bot.LOOT_POLICY85=='严格按表' and bot.LOOT_MAX_SEC==0 and bot.LOOT_VIEW_FRESH==91 and not bot.LOOT_AUTO_TIME85 and len(bot.normalize_route(bot.LOOT_ROUTE))==6"
            subprocess.run([sys.executable,'-B','-X','utf8','-c',code],cwd=dst,timeout=30,check=True)
            with log.open('a',encoding='utf8') as f:f.write('配置跨进程读取通过\n')
        print(log,flush=True)
        print(result.stdout.decode('utf8','replace')[-470 if not result.returncode else -1650:])
        return result.returncode
if __name__=='__main__':sys.exit(main())

