# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Render the pinned SlimeVR SVG sources to the PNG masks used by Pillow/Qt."""

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import hashlib
import json
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

root = Path(__file__).resolve().parent.parent / 'slimewrist/icons'
manifest = json.loads((root / 'SOURCES.json').read_text(encoding='utf-8'))
app = QApplication.instance() or QApplication([])
for name, source in manifest['icons'].items():
    svg = (root / 'svg' / (name + '.svg')).read_bytes()
    assert hashlib.sha256(svg).hexdigest() == source['svg_sha256'], name
    renderer = QSvgRenderer(QByteArray(svg))
    assert renderer.isValid(), name
    size = manifest['render_size']
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    destination = root / (name + '.png')
    assert image.save(str(destination)), name
    with Image.open(destination) as rendered:
        assert rendered.getchannel('A').getbbox(), 'Empty icon: ' + name
print('OK:', len(manifest['icons']), 'icons from SlimeVR', manifest['commit'])
