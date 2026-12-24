"""地图和平台仅定义适用范围，动作条件仍由调用方检查。"""
from types import MappingProxyType

SCOPES = MappingProxyType({
    "wall_right": ("211040000", (2,)),
    "jump_retry": ("101030404", (16,)),
    "departure_review": ("101030404", (1, 24)),
})

def matches(key, mid, platform):
    target, platforms = SCOPES[key]
    return str(mid) == target and platform in platforms

def candidates(mid):
    return [key for key, (target, _) in SCOPES.items() if str(mid) == target]
