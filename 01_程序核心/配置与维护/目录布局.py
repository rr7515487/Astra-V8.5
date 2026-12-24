"""源码版的逻辑资源名与实体目录。发行版及隔离测试副本沿用自己的平铺布局。"""
import os
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
PROJECT = CORE.parent
GROUPS = {
    "00_常用入口": "*.bat",
    "02_配置与数据": "profiles 配置备份 学习数据 config.json astra_ui.json 工作台.json 工作台草稿.json 路线学习.json 梯子校正.json 本图掉落.json 平台用途63.json 人物框校正.json 跳梯学习.json 界面45.json 测谎提醒设定.json 地图拾取.json 掉落表.json 草稿45 代理连线码.txt agent_token.txt",
    "03_资源与模型": "地图库 地图数据 国服资料库 模型 mobs ladders voice62",
    "03_资源与模型/界面图标": "icon.ico icon.png",
    "03_资源与模型/人物模板": "*_名牌.png *_整体人物.png player_body.png player_nametag.png feature_left.png feature_right.png",
    "03_资源与模型/识别模板": "测谎*.png 神圣祈祷图示.png 通用梯子.png inventory_title.png ammo_features.npz hud65.npz",
    "03_资源与模型/提示音": "枫叶风铃.wav",
    "03_资源与模型/基础资料": "astra_drops.sqlite map_names.json map_names_cn.json monster_names.json maps_json.zip 官方掉落表.json",
    "04_日志与诊断": "日志 运行分析 诊断截图 掉落截图 错误记录.log 平台图.png 不捡样本",
    "04_日志与诊断/运行数据": "事件记录.csv 经验分段.csv 经验记录.csv 录像分析65.json 效率对比64.json 手动录像分析.txt",
    "05_开发与测试": "audit80 audit85 开发溯源 资源核对61 UI设计参考_七阶段 client_export_toolkit selftest",
    "05_开发与测试/回放基准": "stage1.json frames71.jsonl",
    "06_维护文档": "教程 快速上手.txt 更新日志.txt 使用说明.txt 使用说明_原稿.txt",
}
CLASSIFIED = (not getattr(sys, 'frozen', False) and CORE.name == '01_程序核心'
              and (PROJECT / '02_配置与数据').is_dir())
DEST = {name.casefold(): PROJECT / group for group, names in GROUPS.items()
        for name in names.split() if '*' not in name}
DEV = PROJECT / '05_开发与测试' if CLASSIFIED else CORE
SCRIPTS = PROJECT / '00_常用入口' if CLASSIFIED else CORE


def category(name):
    key = name.casefold()
    if key.startswith('stage') and key.endswith('.json') and key[5:-5].isdigit():
        return DEST['stage1.json']
    if key.endswith('.bat'):
        return SCRIPTS
    if key.startswith('测谎') and key.endswith('.png'):
        return DEST['通用梯子.png']
    if key.endswith(('_名牌.png', '_整体人物.png', '_朝左.png', '_朝右.png', '_特征朝左.png', '_特征朝右.png')):
        return DEST['player_body.png']
    if key.startswith(('待补写_', '运行日志_')):
        return DEST['事件记录.csv']
    if key.startswith('导入方案_') or (key.startswith('方案_') and key.endswith(('.zip', '.json'))):
        return DEST['profiles']
    return DEST.get(key)


def locate(value):
    """只处理核心目录内的已知逻辑名，不改外部文件、用户自选位置或临时目录。"""
    if not CLASSIFIED or not isinstance(value, (str, Path)) or not value:
        return value
    p = Path(value)
    if p.is_absolute():
        try:
            p = p.relative_to(CORE)
        except ValueError:
            return value
    elif Path.cwd() != CORE:
        return value
    if not p.parts or '..' in p.parts:
        return value
    dest = category(p.parts[0])
    if dest is None:
        return value
    actual = dest / p
    return actual if isinstance(value, Path) else str(actual)


def logical(value):
    """把已分类项目文件写回可移植的相对名，避免把本机盘符带进方案。"""
    if not CLASSIFIED:
        return value
    path = Path(os.path.abspath(value))
    for parent in set(DEST.values()) | {SCRIPTS}:
        if path.is_relative_to(parent):
            rel = path.relative_to(parent)
            if rel.parts and category(rel.parts[0]) == parent:
                return str(rel)
    return value


def fixtures(pattern):
    """仅按测试清单选择样例，不遍历或复制个人配置、日志。"""
    if not CLASSIFIED:
        yield from ((p, p.relative_to(CORE)) for p in CORE.glob(pattern))
        return
    first = pattern.split('/')[0]
    directories = ([category(first) or CORE] if not any(ch in first for ch in '*?[')
                   else [CORE, SCRIPTS, *sorted(set(DEST.values()))])
    for parent in directories:
        for p in parent.glob(pattern):
            rel = p.relative_to(parent)
            if (category(rel.parts[0]) or CORE) == parent:
                yield p, rel

def relative(value, base):
    if CLASSIFIED and Path(base).absolute() == CORE:
        result = logical(value)
        if result != value:
            return result
    return os.path.relpath(value, base)
