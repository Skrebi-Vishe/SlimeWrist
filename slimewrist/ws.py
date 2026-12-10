# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""A minimal WebSocket client (RFC 6455) using only the standard library.

Used to talk to SlimeVR Server (ws://127.0.0.1:21110). Supports binary messages,
ping/pong and closing the connection — enough for SolarXR.
"""

import base64
import hashlib
import os
import socket
import struct
import threading


class WSClosed(Exception):
    pass


class WebSocket:
    def __init__(self, host="127.0.0.1", port=21110, timeout=3.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self._closed = False
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            "GET / HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(1024)
            if not chunk:
                self.sock.close()
                raise WSClosed("сервер закрыл соединение при рукопожатии")
            head += chunk
            if len(head) > 65536:
                self.sock.close()
                raise WSClosed("слишком длинный ответ WebSocket")
        status, _, rest = head.partition(b"\r\n\r\n")
        if b" 101 " not in status.split(b"\r\n")[0]:
            self.sock.close()
            raise WSClosed("сервер не принял WebSocket: " + status.split(b"\r\n")[0].decode(errors="replace"))
        fields = dict(line.split(b":", 1) for line in status.split(b"\r\n")[1:] if b":" in line)
        accept = {name.lower(): value.strip() for name, value in fields.items()}.get(b"sec-websocket-accept")
        expected = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
        )
        if accept != expected:
            self.sock.close()
            raise WSClosed("неверное подтверждение WebSocket")
        self.buf = rest
        self._wlock = threading.Lock()
        self.sock.settimeout(10.0)

    MAX_MESSAGE = 8 * 1024 * 1024  # SlimeVR sends kilobytes; a bigger message is not SlimeVR

    # --- reading ---
    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WSClosed("соединение закрыто")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return bytes(out)

    def recv(self):
        """Return the next message (bytes for binary, str for text)."""
        data, opcode0 = b"", None
        while True:
            b1, b2 = self._read(2)
            fin, opcode = b1 & 0x80, b1 & 0x0F
            ln = b2 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read(8))[0]
            if ln > self.MAX_MESSAGE or len(data) + ln > self.MAX_MESSAGE:
                # another program on this port could ask for gigabytes and take the memory
                raise WSClosed("слишком большое сообщение")
            mask = self._read(4) if b2 & 0x80 else None
            payload = self._read(ln)
            if mask:
                payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
            if opcode == 0x8:
                raise WSClosed("сервер закрыл соединение")
            if opcode == 0x9:
                self._send(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode in (0x1, 0x2):
                opcode0, data = opcode, payload
            elif opcode == 0x0:
                data += payload
            if fin:
                return data.decode("utf-8", "replace") if opcode0 == 0x1 else data

    # --- writing ---
    def _send(self, opcode, payload):
        n = len(payload)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        body = _xor(payload, mask)
        with self._wlock:
            self.sock.sendall(head + mask + body)

    def send_binary(self, data: bytes):
        self._send(0x2, data)

    def close(self):
        if self._closed:
            return
        self._closed = True
        # shutdown interrupts recv on another thread, including on Windows.
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


def _xor(data, mask):
    """WebSocket masking, done fast with integers instead of byte by byte."""
    if not data:
        return b""
    n = len(data)
    m = (mask * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(m, "big")).to_bytes(n, "big")
