# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Convert the approved transparent logo into PNG/Windows ICO sizes.

Rasterize the code-native smooth silhouette with original owner RGB colors.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def main():
    assets = ROOT / 'slimewrist/assets'
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter, QPainterPath, QPainterPathStroker
    from PySide6.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication([])  # Qt painting needs a live application
    import re
    import xml.etree.ElementTree as ET

    document = ET.fromstring((assets / 'logo-smooth.svg').read_text(encoding='utf-8'))
    data = document.find('.//{http://www.w3.org/2000/svg}path').attrib['d']
    tokens = iter(re.findall(r'[MCLZ]|-?\d+(?:\.\d+)?', data))
    path = QPainterPath()
    for command in tokens:
        if command == 'M':
            path.moveTo(float(next(tokens)), float(next(tokens)))
        elif command == 'L':
            path.lineTo(float(next(tokens)), float(next(tokens)))
        elif command == 'C':
            path.cubicTo(*[float(next(tokens)) for _ in range(6)])
        elif command == 'Z':
            path.closeSubpath()
        else:
            raise ValueError('Unsupported logo path command')
    # Inset the clipping edge by 10 source pixels (under 0.6 screen px at 40px)
    # so the original white studio matte cannot contaminate edge colors.
    stroker = QPainterPathStroker()
    stroker.setWidth(20)
    path = path.subtracted(stroker.createStroke(path))
    image = QImage(2048, 2048, QImage.Format.Format_RGBA8888)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.scale(2048 / 730, 2048 / 730)
    painter.translate(-260, -280)
    painter.setClipPath(path)
    painter.drawImage(0, 0, QImage(str(assets / 'logo-owner-original.png')))
    painter.end()
    # Render the continuous vector mask first, then filter once for icon sizes.
    logo = Image.frombytes('RGBA', (2048, 2048), bytes(image.constBits())).resize(
        (512, 512), Image.Resampling.LANCZOS
    )
    logo.save(assets / 'logo.png', optimize=True)
    logo.save(ROOT / 'slimewrist/slimewrist.ico', format='ICO', sizes=[(size, size) for size in SIZES])
    with Image.open(ROOT / 'slimewrist/slimewrist.ico') as icon:
        assert icon.ico.sizes() == {(size, size) for size in SIZES}
    print('PNG + Windows icon sizes OK:', ', '.join(map(str, SIZES)))


if __name__ == '__main__':
    main()
