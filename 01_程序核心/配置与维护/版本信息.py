import sys
if getattr(sys,"frozen",False):
    from 发行版本 import VERSION
else:
    VERSION="V8.5"

def release_notes(text):
    """核对当前版本，只取历史日志中第一版的正文。"""
    import re
    lines = text.lstrip("\ufeff").strip().splitlines()
    header = re.compile(r"^(?:正式版\s*)?([Vv]\d+(?:\.\d+)+)(?![\d.])")
    first = header.match(lines[0]) if lines else None
    if not first or first.group(1) != VERSION:
        raise ValueError(f"更新日志首行应为 {VERSION}，实际为 {lines[:1]}")
    end = next((i for i, line in enumerate(lines[1:], 1) if header.match(line)), len(lines))
    notes = "\n".join(lines[:end]).strip()
    if not any(line.strip() for line in lines[1:end]):
        raise ValueError("当前版本缺少更新内容")
    return notes
