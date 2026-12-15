# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Ed25519 signatures (RFC 8032) in plain Python, for checking that an update is the author's.

Small and dependency-free on purpose: the app only verifies one signature per update; the
author's release script signs with the secret key that never leaves his PC.
"""

from __future__ import annotations

import hashlib
import os

P = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P
SQRT_M1 = pow(2, (P - 1) // 4, P)


def _H(m: bytes) -> bytes:
    return hashlib.sha512(m).digest()


def _xrecover(y):
    xx = (y * y - 1) * pow(D * y * y + 1, P - 2, P)
    x = pow(xx, (P + 3) // 8, P)
    if (x * x - xx) % P:
        x = x * SQRT_M1 % P
    if x % 2:
        x = P - x
    return x


_BY = 4 * pow(5, P - 2, P) % P
_B = (_xrecover(_BY), _BY, 1, _xrecover(_BY) * _BY % P)  # extended coordinates


def _add(p, q):
    x1, y1, z1, t1 = p
    x2, y2, z2, t2 = q
    a = (y1 - x1) * (y2 - x2) % P
    b = (y1 + x1) * (y2 + x2) % P
    c = 2 * t1 * t2 * D % P
    d = 2 * z1 * z2 % P
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % P, g * h % P, f * g % P, e * h % P)


def _mul(s, p):
    q = (0, 1, 1, 0)
    while s:
        if s & 1:
            q = _add(q, p)
        p = _add(p, p)
        s >>= 1
    return q


def _encode(p):
    x, y, z, _t = p
    zi = pow(z, P - 2, P)
    x, y = x * zi % P, y * zi % P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decode(s: bytes):
    if len(s) != 32:
        raise ValueError("bad point")
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    if y >= P:
        raise ValueError("bad point")
    x = _xrecover(y)
    if (x & 1) != sign:
        x = P - x
    if (-x * x + y * y - 1 - D * x * x * y * y) % P:
        raise ValueError("point not on the curve")
    return (x, y, 1, x * y % P)


def _secret(seed: bytes):
    h = _H(seed)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def public_key(seed: bytes) -> bytes:
    a, _prefix = _secret(seed)
    return _encode(_mul(a, _B))


def new_seed() -> bytes:
    return os.urandom(32)


def sign(seed: bytes, msg: bytes) -> bytes:
    a, prefix = _secret(seed)
    pub = _encode(_mul(a, _B))
    r = int.from_bytes(_H(prefix + msg), "little") % L
    R = _encode(_mul(r, _B))
    k = int.from_bytes(_H(R + pub + msg), "little") % L
    return R + ((r + k * a) % L).to_bytes(32, "little")


def verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    try:
        if len(sig) != 64 or len(pub) != 32:
            return False
        R = _decode(sig[:32])
        A = _decode(pub)
        s = int.from_bytes(sig[32:], "little")
        if s >= L:
            return False
        k = int.from_bytes(_H(sig[:32] + pub + msg), "little") % L
        return _encode(_mul(s, _B)) == _encode(_add(R, _mul(k, A)))
    except ValueError:
        return False


def file_message(path: str) -> bytes:
    """What gets signed for an archive: «SlimeWrist-portable.zip sha256:<hex>»."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return f"SlimeWrist-portable.zip sha256:{h.hexdigest()}".encode()
