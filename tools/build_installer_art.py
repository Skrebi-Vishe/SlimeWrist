# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Pictures for the installer (Inno Setup): the logo with its name on the left of the
first and last pages, the small logo in the corner of the other pages.

Run once after the logo changes:  python tools/build_installer_art.py
Writes tools/installer/wizard-*.bmp and tools/installer/small-*.bmp (32-bit BMP with
premultiplied alpha, one per screen scale), which tools/build_release.ps1 hands to Inno Setup.
The pictures are transparent, so they lie on whatever colour the installer's pages are.
"""

import os
import struct

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "installer")
LOCKUP = os.path.join(HERE, "installer", "logo-name.png")  # the logo with «SlimeWrist» under it
MARK = os.path.join(HERE, "..", "slimewrist", "assets", "logo.png")

# Inno Setup's recommended sizes for 100 %, 125 %, 150 %, 175 %, 200 %, 225 % and 250 %
WIZARD = [(164, 314), (192, 386), (246, 459), (273, 556), (328, 604), (355, 700), (410, 797)]
SMALL = [(55, 55), (64, 68), (83, 80), (92, 97), (110, 106), (119, 123), (138, 140)]


def picture(src, size, share):
    """``src`` centred on a transparent picture of ``size``, as big as ``share`` of it."""
    w, h = size
    art = Image.open(src).convert("RGBA")
    art = art.crop(art.getbbox())
    scale = min(w * share / art.width, h * share / art.height)
    art = art.resize((max(1, round(art.width * scale)), max(1, round(art.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    canvas.alpha_composite(art, ((w - art.width) // 2, (h - art.height) // 2))
    return canvas


def save_bmp(img, path):
    """A 32-bit BMP with premultiplied alpha (Pillow drops the alpha when it writes BMP)."""
    w, h = img.size
    rows = []
    px = img.load()
    for y in range(h - 1, -1, -1):  # bottom-up
        row = bytearray()
        for x in range(w):
            r, g, b, a = px[x, y]
            row += bytes((b * a // 255, g * a // 255, r * a // 255, a))
        rows.append(bytes(row))
    data = b"".join(rows)
    header = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 32, 0, len(data), 2835, 2835, 0, 0)
    with open(path, "wb") as f:
        f.write(struct.pack("<2sIHHI", b"BM", 14 + 40 + len(data), 0, 0, 14 + 40))
        f.write(header)
        f.write(data)


def main():
    os.makedirs(OUT, exist_ok=True)
    for w, h in WIZARD:
        save_bmp(picture(LOCKUP, (w, h), 0.74), os.path.join(OUT, f"wizard-{w}x{h}.bmp"))
    for w, h in SMALL:
        save_bmp(picture(MARK, (w, h), 0.7), os.path.join(OUT, f"small-{w}x{h}.bmp"))
    print("installer pictures written to", OUT)


if __name__ == "__main__":
    main()
