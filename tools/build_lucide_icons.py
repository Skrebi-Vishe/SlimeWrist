# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Render exact pinned Lucide SVG sources; preserves the official 2px strokes."""

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import hashlib
import json
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

root = Path(__file__).resolve().parent.parent / 'slimewrist/icons'
source = root / 'lucide'
manifest = json.loads((source / 'SOURCES.json').read_text(encoding='utf-8'))
app = QApplication.instance() or QApplication([])
for name, info in manifest['icons'].items():
    svg = (source / (name + '.svg')).read_bytes()
    assert hashlib.sha256(svg).hexdigest() == info['sha256']
    # currentColor is resolved to white for the reusable alpha-mask PNG only.
    renderer = QSvgRenderer(QByteArray(svg.replace(b'currentColor', b'#ffffff')))
    assert renderer.isValid()
    image = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    assert image.save(str(root / ('lucide_' + name.replace('-', '_') + '.png')))
print('Lucide lock + lock-open: exact SVGs, pinned', manifest['commit'])
