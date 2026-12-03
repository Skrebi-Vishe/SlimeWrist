# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The SlimeWrist window on the PC (PySide6), built after the «PcNew» design in Claude Design.

Layout: a title bar (logo, navigation, SlimeVR chip, window buttons) and one of three
pages:
  * Обзор — hero card (clock, tracker pillars, counters), one alert line, the trackers
    (tiles or list) with a detail card, and the reset bar;
  * Настройки — tabs on the left, rows on the right; changes are saved at once;
  * Справка — tips from the setup guide and a link to the full guide.

Sizes follow the design's breakpoints (see ``Size``): parts that do not fit are hidden
or shortened instead of being squeezed.
"""
