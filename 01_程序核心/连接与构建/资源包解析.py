# -*- coding: utf-8 -*-
"""
最小的 UnityFS 资源包读取器：只为了读出官方怀旧服客户端里的 TextAsset（地图 .wzjson）。
支援 LZ4 / LZ4HC 压缩（有装 lz4 套件就用它，比较快；没有就用纯 Python 解压）。
只读，不修改任何档案。
"""
from 配置与维护 import 目录布局 as _layout
import struct

try:
    import lz4.block as _lz4
except Exception:          # 没装 lz4：用下面的纯 Python 版本
    _lz4 = None


def lz4_block_decompress(src, out_size):
    if _lz4 is not None:
        return _lz4.decompress(src, uncompressed_size=out_size)
    dst = bytearray()
    i, n = 0, len(src)
    while i < n:
        tok = src[i]
        i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        dst += src[i:i + lit]
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                b = src[i]
                i += 1
                ml += b
                if b != 255:
                    break
        ml += 4
        start = len(dst) - off
        if off >= ml:
            dst += dst[start:start + ml]
        else:
            for k in range(ml):
                dst.append(dst[start + k])
    return bytes(dst)


def _decomp(data, size, kind):
    if kind == 0:
        return data
    if kind in (2, 3):
        return lz4_block_decompress(data, size)
    raise ValueError(f"不支援的压缩方式 {kind}")


class _R:
    def __init__(self, b, pos=0, big=True):
        self.b, self.p, self.e = b, pos, ">" if big else "<"

    def u8(self):
        v = self.b[self.p]
        self.p += 1
        return v

    def _f(self, fmt, n):
        v = struct.unpack_from(self.e + fmt, self.b, self.p)[0]
        self.p += n
        return v

    def u16(self): return self._f("H", 2)
    def u32(self): return self._f("I", 4)
    def i32(self): return self._f("i", 4)
    def i64(self): return self._f("q", 8)
    def u64(self): return self._f("Q", 8)

    def cstr(self):
        j = self.b.index(b"\0", self.p)
        s = self.b[self.p:j].decode("utf-8", "replace")
        self.p = j + 1
        return s

    def align(self, n=4):
        self.p = (self.p + n - 1) // n * n

    def raw(self, n):
        v = self.b[self.p:self.p + n]
        self.p += n
        return v


def read_bundle(path):
    """回传 {节点名称: bytes}（解压后的内部档案）。"""
    with open(_layout.locate(path), "rb") as f:
        buf = f.read()
    r = _R(buf)
    if r.cstr() != "UnityFS":
        raise ValueError("不是 UnityFS 资源包")
    ver = r.u32()
    r.cstr()
    r.cstr()
    r.i64()
    csize, usize, flags = r.u32(), r.u32(), r.u32()
    if ver >= 7:
        r.align(16)
    if flags & 0x80:                                   # 区块资讯在档尾
        info_raw = buf[len(buf) - csize:]
    else:
        info_raw = r.raw(csize)
    info = _decomp(info_raw, usize, flags & 0x3F)
    if flags & 0x200:
        r.align(16)
    ir = _R(info)
    ir.raw(16)
    blocks = [(ir.u32(), ir.u32(), ir.u16()) for _ in range(ir.i32())]
    nodes = []
    for _ in range(ir.i32()):
        off, size, fl = ir.i64(), ir.i64(), ir.u32()
        nodes.append((off, size, ir.cstr()))
    data = bytearray()
    for us, cs, fl in blocks:
        data += _decomp(r.raw(cs), us, fl & 0x3F)
    return {name: bytes(data[off:off + size]) for off, size, name in nodes}


def text_assets(sf):
    """从序列化档（SerializedFile）挑出 TextAsset（class 49）：产生 (名称, bytes)。
    只解析到物件表，TextAsset 本身的格式固定：名称字串 + 内容字串。"""
    r = _R(sf)
    r.u32()
    r.u32()
    ver = r.u32()
    r.u32()
    if ver < 22:
        raise ValueError(f"序列化档版本太旧：{ver}")
    big = r.u8()
    r.raw(3)
    r.u32()                       # metadata size
    r.u64()                       # file size
    data_off = r.u64()
    r.u64()
    r = _R(sf, r.p, big=bool(big))
    r.cstr()                      # unity version
    r.u32()                       # target platform
    tree = bool(r.u8())
    types = []
    for _ in range(r.i32()):
        cid = r.i32()
        r.u8()                    # stripped
        r.i16 = None
        r.p += 2                  # script type index
        if cid == 114:
            r.raw(16)
        r.raw(16)                 # old type hash
        if tree:
            nn, sl = r.i32(), r.i32()
            r.raw(nn * 32 + sl)
            r.raw(4 * r.i32())    # type dependencies
        types.append(cid)
    out = []
    for _ in range(r.i32()):
        r.align(4)
        r.i64()                   # path id
        off = r.u64()             # byte start（v22 以后 64 位元）
        size = r.u32()
        ti = r.i32()
        if 0 <= ti < len(types) and types[ti] == 49:
            out.append((data_off + off, size))
    le = _R(sf, big=False)        # 物件内容是 little endian
    for off, size in out:
        le.p = off
        n = le.i32()
        name = sf[le.p:le.p + n].decode("utf-8", "replace")
        le.p += n
        le.align(4)
        m = le.i32()
        yield name, sf[le.p:le.p + m]
