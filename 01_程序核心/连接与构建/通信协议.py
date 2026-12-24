"""
视觉系 远端协定（台式机代理 ⇄ 笔记本视觉系），走区域网路 TCP。
每则讯息：[4 bytes 标头长度][标头 JSON][4 bytes 资料长度][资料 bytes]
"""
import json
import socket
import struct

DEFAULT_PORT = 47600
PROTO_VERSION = 1


def send_msg(sock: socket.socket, header: dict, payload: bytes = b""):
    h = json.dumps(header, ensure_ascii=False).encode("utf-8")
    sock.sendall(struct.pack(">I", len(h)) + h + struct.pack(">I", len(payload)) + payload)


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(min(1 << 20, n - len(buf)))
        if not chunk:
            raise ConnectionError("连线中断")
        buf += chunk
    return bytes(buf)


def recv_msg(sock: socket.socket):
    (hl,) = struct.unpack(">I", _recv_exact(sock, 4))
    if hl > 1 << 20:
        raise ConnectionError("标头太大")
    header = json.loads(_recv_exact(sock, hl).decode("utf-8"))
    (pl,) = struct.unpack(">I", _recv_exact(sock, 4))
    if pl > 64 << 20:
        raise ConnectionError("资料太大")
    payload = _recv_exact(sock, pl) if pl else b""
    return header, payload
