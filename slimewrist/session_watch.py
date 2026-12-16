# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""What SlimeWrist notices about SlimeVR trackers over a session (2.0):

* how long each tracker's charge will last, from how fast it drops (``BatteryForecast``);
* trackers to charge before playing — once, when the trackers first come up (``pre_game``);
* how often each tracker lost its link (``LinkDrops``) — for «Итог сеанса»;
* a reminder to reset when there has been no reset for a while (``ResetReminder``, off by default).
"""

from __future__ import annotations

import time
from collections import deque

WINDOW_S = 20 * 60  # the charge rate is taken over the last 20 minutes
MIN_SPAN_S = 5 * 60  # and only once at least 5 minutes and 2 % of drop are seen
MIN_DROP = 2.0


class BatteryForecast:
    """«Хватит ещё …» for each SlimeVR tracker, like the headset's."""

    def __init__(self):
        self.samples: dict = {}  # key -> deque[(time, %)]

    def update(self, trackers, now=None):
        now = time.time() if now is None else now
        for t in trackers:
            b = getattr(t, "battery", None)
            if b is None:
                continue
            q = self.samples.setdefault(t.key, deque())
            if q and b > q[-1][1] + 1:  # charging, or a new battery: start again
                q.clear()
            if not q or now - q[-1][0] >= 20:
                q.append((now, float(b)))
            while q and now - q[0][0] > WINDOW_S:
                q.popleft()

    def left_min(self, key, now=None):
        """Minutes of charge left, or None while there is not enough to tell."""
        q = self.samples.get(key)
        if not q or len(q) < 2:
            return None
        (t0, b0), (t1, b1) = q[0], q[-1]
        span, drop = t1 - t0, b0 - b1
        if span < MIN_SPAN_S or drop < MIN_DROP:
            return None
        rate = drop / (span / 60)  # % a minute
        return max(0.0, b1 / rate)


class LinkDrops:
    """How many times each tracker lost its link this session."""

    def __init__(self):
        self.count: dict = {}
        self.names: dict = {}
        self._online: dict = {}

    def update(self, rows):
        for r in rows:
            key = getattr(r.t, "key", r.name)
            online = (r.state or "") != "нет связи"
            was = self._online.get(key)
            if was and not online:
                self.count[key] = self.count.get(key, 0) + 1
            self._online[key] = online
            self.names[key] = r.name

    def worst(self, n=3):
        """[(name, times)] — the trackers that lost their link most often."""
        top = sorted(self.count.items(), key=lambda kv: -kv[1])[:n]
        return [(self.names.get(k, "?"), c) for k, c in top if c]

    def reset(self):
        self.count.clear()
        self._online.clear()


class ResetReminder:
    """«Давно не было сброса»: after ``reset_remind`` minutes without any reset (0 = off)."""

    def __init__(self):
        self.since = None

    def check(self, minutes, last_reset, live, now=None):
        """True once the time is up (then the count starts again)."""
        now = time.time() if now is None else now
        if not minutes or not live:
            self.since = None
            return False
        if self.since is None or (last_reset and last_reset > self.since):
            self.since = max(now, last_reset or 0) if self.since is None else last_reset
            return False
        if now - self.since >= minutes * 60:
            self.since = now
            return True
        return False


def pre_game(rows, low):
    """Trackers worth charging before playing: at or under the low mark plus 15 %."""
    mark = min(100, int(low) + 15)
    out = []
    for r in rows:
        b = getattr(r.t, "battery", None)
        if b is not None and b <= mark and (r.state or "") != "нет связи":
            out.append((r.name, int(b)))
    return sorted(out, key=lambda x: x[1])


FORECAST = BatteryForecast()
