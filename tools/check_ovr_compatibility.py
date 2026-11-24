"""Read-only compatibility audit for SlimeWrist and OVR Toolkit.

This does not start SteamVR, OVR Toolkit or a headset. It verifies the isolation
rules that allow both applications to coexist as independent OpenVR overlays.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
source = (ROOT / 'slimewrist' / 'overlay.py').read_text(encoding='utf-8')
required = ('slimewrist.panel', 'slimewrist.panel.b', 'setOverlaySortOrder',
            'setOverlayInputMethod', 'set_input_lock')
missing = [item for item in required if item not in source]
if missing:
    raise SystemExit('Missing OpenVR isolation rule(s): ' + ', '.join(missing))
keys = re.findall(r'createOverlay\("([^"]+)"', source)
if len(keys) != len(set(keys)):
    raise SystemExit('Overlay namespace collision detected')
if 'OVRToolkit' in source or 'OVR Toolkit' in source:
    raise SystemExit('Unexpected direct OVR Toolkit coupling')
print('OVR Toolkit compatibility audit OK: independent OpenVR namespace, input lock, no direct coupling.')
print('Live check still requires launching both applications in the same SteamVR session.')
