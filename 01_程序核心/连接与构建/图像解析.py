# -*- coding: utf-8 -*-
"""
读客户端 Data 资料夹里的 .img（WZ 属性格式）。只读取静态资料档，不碰游戏程式本身。
支援 GMS / 零 IV 两种字串加密，会自动判断。
"""
from 配置与维护 import 目录布局 as _layout
import struct

USER_KEY = bytes([0x13, 0, 0, 0, 0x08, 0, 0, 0, 0x06, 0, 0, 0, 0xB4, 0, 0, 0,
                  0x1B, 0, 0, 0, 0x0F, 0, 0, 0, 0x33, 0, 0, 0, 0x52, 0, 0, 0])
IVS = {"GMS": bytes([0x4D, 0x23, 0xC7, 0x2B]), "KMS": bytes([0xB9, 0x7D, 0x63, 0xE9]), "ZERO": bytes(4)}


def make_key(iv, n=0x10000):
    if iv == bytes(4):
        return bytes(n)
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        enc = Cipher(algorithms.AES(USER_KEY), modes.ECB()).encryptor()
    except ImportError:
        from Crypto.Cipher import AES
        enc = AES.new(USER_KEY, AES.MODE_ECB)
    out, block = bytearray(), iv * 4
    while len(out) < n:
        block = enc.update(block)
        out += block
    return bytes(out[:n])


class Canvas:
    __slots__ = ("w", "h", "props", "fmt", "fmt2", "raw", "key")

    def __init__(self, w, h, props):
        self.w, self.h, self.props = w, h, props

    def __repr__(self):
        return f"Canvas({self.w}x{self.h})"


class Uol(str):
    pass


class ImgReader:
    def __init__(self, data, key=None):
        self.d = data
        self.p = 0
        if key is None:
            key = self.detect_key(data)
        self.key = key

    @classmethod
    def detect_key(cls, data):
        for name, iv in IVS.items():
            k = make_key(iv)
            try:
                r = cls(data, k)
                if r._str_block_obj() == "Property":
                    return k
            except Exception:
                pass
        raise ValueError("认不出这个 .img 的加密方式")

    # ---- 基本 ----
    def u8(self):
        v = self.d[self.p]
        self.p += 1
        return v

    def s8(self):
        v = struct.unpack_from("<b", self.d, self.p)[0]
        self.p += 1
        return v

    def u16(self):
        v = struct.unpack_from("<H", self.d, self.p)[0]
        self.p += 2
        return v

    def s16(self):
        v = struct.unpack_from("<h", self.d, self.p)[0]
        self.p += 2
        return v

    def s32(self):
        v = struct.unpack_from("<i", self.d, self.p)[0]
        self.p += 4
        return v

    def cint(self):
        b = self.s8()
        return self.s32() if b == -128 else b

    def clong(self):
        b = self.s8()
        if b == -128:
            v = struct.unpack_from("<q", self.d, self.p)[0]
            self.p += 8
            return v
        return b

    def enc_str(self):
        s = self.s8()
        if s == 0:
            return ""
        k = self.key
        if s > 0:
            n = self.s32() if s == 127 else s
            mask = 0xAAAA
            out = []
            for i in range(n):
                c = struct.unpack_from("<H", self.d, self.p)[0]
                self.p += 2
                c ^= mask ^ (k[2 * i] | (k[2 * i + 1] << 8))
                mask = (mask + 1) & 0xFFFF
                out.append(chr(c))
            return "".join(out)
        n = self.s32() if s == -128 else -s
        mask = 0xAA
        out = bytearray()
        for i in range(n):
            out.append(self.d[self.p] ^ mask ^ k[i])
            self.p += 1
            mask = (mask + 1) & 0xFF
        return out.decode("latin-1")

    def _at(self, off):
        save = self.p
        self.p = off
        s = self.enc_str()
        self.p = save
        return s

    def _str_block_obj(self):
        b = self.u8()
        if b == 0x73:
            return self.enc_str()
        if b == 0x1B:
            return self._at(self.s32())
        raise ValueError(f"bad obj string marker {b:#x} @ {self.p - 1}")

    def _str_block(self):
        b = self.u8()
        if b == 0x00:
            return self.enc_str()
        if b == 0x01:
            return self._at(self.s32())
        raise ValueError(f"bad string marker {b:#x} @ {self.p - 1}")

    # ---- 属性 ----
    def parse(self):
        self.p = 0
        return self._object(len(self.d))

    def _plist(self):
        out = {}
        for _ in range(self.cint()):
            name = self._str_block()
            t = self.u8()
            if t == 0:
                out[name] = None
            elif t in (2, 11):
                out[name] = self.s16()
            elif t in (3, 19):
                out[name] = self.cint()
            elif t == 20:
                out[name] = self.clong()
            elif t == 4:
                if self.u8() == 0x80:
                    out[name] = struct.unpack_from("<f", self.d, self.p)[0]
                    self.p += 4
                else:
                    out[name] = 0.0
            elif t == 5:
                out[name] = struct.unpack_from("<d", self.d, self.p)[0]
                self.p += 8
            elif t == 8:
                out[name] = self._str_block()
            elif t == 9:
                size = self.s32()
                end = self.p + size
                try:
                    out[name] = self._object(end)
                except Exception:
                    out[name] = None
                self.p = end
            else:
                raise ValueError(f"unknown prop type {t} @ {self.p - 1}")
        return out

    def _object(self, end):
        kind = self._str_block_obj()
        if kind == "Property":
            self.p += 2
            return self._plist()
        if kind == "Canvas":
            self.p += 1
            props = {}
            if self.u8() == 1:
                self.p += 2
                props = self._plist()
            w, h = self.cint(), self.cint()
            fmt = self.cint()
            fmt2 = self.u8()
            self.p += 4
            n = self.s32()
            self.p += 1
            c = Canvas(w, h, props)
            c.fmt, c.fmt2, c.raw = fmt, fmt2, self.d[self.p:self.p + n - 1]
            c.key = self.key
            self.p = end
            return c
        if kind == "Shape2D#Vector2D":
            return (self.cint(), self.cint())
        if kind == "UOL":
            self.p += 1
            return Uol(self._str_block())
        self.p = end
        return None


def load_img(path, key=None):
    with open(_layout.locate(path), "rb") as f:
        return ImgReader(f.read(), key).parse()



def canvas_bgra(c):
    """Canvas → BGRA numpy 图（支援常见的 4444 / 8888 / 565 格式）。"""
    import zlib
    import numpy as np
    raw = c.raw
    if raw[:2] in (b"\x78\x9c", b"\x78\x01", b"\x78\xda", b"\x78\x5e"):
        data = zlib.decompressobj().decompress(raw)
    else:                                   # 分块加密的旧格式
        out, p = bytearray(), 0
        while p + 4 <= len(raw):
            n = struct.unpack_from("<i", raw, p)[0]
            p += 4
            out += bytes(raw[p + i] ^ c.key[i] for i in range(n))
            p += n
        data = zlib.decompressobj().decompress(bytes(out))
    fmt = c.fmt + c.fmt2
    w, h = c.w, c.h
    if fmt == 1:                            # BGRA4444
        a = np.frombuffer(data[:w * h * 2], np.uint8).reshape(h, w, 2)
        lo, hi = a[..., 0], a[..., 1]
        b = (lo & 0x0F) * 17
        g = (lo >> 4) * 17
        r = (hi & 0x0F) * 17
        al = (hi >> 4) * 17
        return np.dstack([b, g, r, al]).astype(np.uint8)
    if fmt == 2:                            # BGRA8888
        return np.frombuffer(data[:w * h * 4], np.uint8).reshape(h, w, 4).copy()
    if fmt == 513:                          # RGB565
        v = np.frombuffer(data[:w * h * 2], "<u2").reshape(h, w)
        b = ((v & 0x1F) * 255 // 31).astype(np.uint8)
        g = (((v >> 5) & 0x3F) * 255 // 63).astype(np.uint8)
        r = (((v >> 11) & 0x1F) * 255 // 31).astype(np.uint8)
        return np.dstack([b, g, r, np.full_like(b, 255)])
    raise ValueError(f"不支援的图片格式 {fmt}")
