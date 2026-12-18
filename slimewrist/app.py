# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Main loop: SlimeVR data → wrist panel image → SteamVR overlay and the PC window."""

import os
import sys
import time

from . import log, motion, session_watch, settings_page, wrist_panel
from .config import Config
from .i18n import tr
from .model import Model
from .panel import highlight
from .runtime_probe import ProcessMonitor, process_running
from .slime import SlimeClient

SUBPAGES = (
    "settings",
    "move",
    "notify",
    "sleep",
    "history",
    "summary",
    "pill",
    "lang",
)  # pages that replace the main one


class Panel:
    """Shared by VR and the PC window: data, drawing and presses."""

    # «← Назад» goes to the page a subpage was opened from (settings → «Итог сеанса» → settings),
    # not always to the main page: every change of page remembers where it came from
    _page = "main"

    @property
    def page(self):
        return self._page

    @page.setter
    def page(self, new):
        old = self._page
        if new != old and new in SUBPAGES and new != "pill" and not self.__dict__.get("_going_back"):
            parents = self.__dict__.setdefault("_parents", {})
            parents[new] = old if old not in ("pill", "sleep") else "main"
        self._page = new

    def back_target(self):
        """Where «← Назад» leads from the current page."""
        target = self.__dict__.get("_parents", {}).get(self._page, "main")
        return "main" if target == self._page else target

    def go_back(self):
        self._going_back = True
        try:
            self.page = self.back_target()
        finally:
            self._going_back = False

    anim = None  # 2.0: the running transition (see ``transition``)
    # the design's own motion between pictures (see ``motion``); class defaults for demo panels
    tween = False  # a property (fill, glow, knob…) is still moving: draw every frame
    endless = None  # pulses and spins over the finished picture
    press_fx = None  # (box, start, the button before the press): .vr-btn:active
    spin_from = 0.0  # reconnect pressed: its icon turns for 2 s
    economy = False  # few frames in VR: no in-between frames (``VrLoop._economy``)
    wave: list = []
    next_frame = 0.0
    _pulse_start = 0.0
    base_split = 0
    _struct = None

    @property
    def v2(self):
        """2.0 data: SteamVR devices, notices and the session (created on first use)."""
        v = self.__dict__.get("_v2")
        if v is None:
            from .v2 import V2

            v = self.__dict__["_v2"] = V2(self.cfg)
        return v

    @v2.setter
    def v2(self, value):
        self.__dict__["_v2"] = value

    def __init__(self, cfg, log):
        self.cfg, self.log = cfg, log
        self.model = Model(cfg)
        self.client = SlimeClient(cfg["slimevr_host"], int(cfg["slimevr_port"]), log=log)
        self.client.start()
        self.regions = []
        self.flash = None
        self.flash_until = 0.0
        self.last_key = None
        self.content_key = None
        self.base = None
        self.base_time = 0.0
        self.urgent = False  # redraw at once after a press
        self.data_interval = 1.0  # how often new tracker data triggers a redraw, s
        self.page = "main"  # "main" or one of SUBPAGES
        self.ui = {"picked": 0, "open": False, "alert": 0}  # view state of the wrist panel
        self.settings_tab = 0  # open settings tab
        self.vr_locked = False
        self.event_history = []
        self._last_event = ""
        self.last_rows = ()
        self.last_warns = ()
        self._pulse_start = time.monotonic()

    def draw(self, hover_xy=None, force=False, compose=True):
        """Draw if anything changed; return the image or None.

        The heavy part (the whole panel) is redrawn only when data changes: trackers, clock, reset,
        settings. The hover highlight and the press flash are laid over the finished image —
        almost free, so hovering does not load the computer.
        """
        now = time.time()
        if self.anim is not None:  # a transition: in-between frames until it ends
            frame = None if self.urgent else self.anim.frame()  # a new press ends it at once
            if frame is not None and not self.anim.done:
                self.last_key = None
                return frame
            self.anim = None
            self.last_key = None
            force = True
        if self.flash and now > self.flash_until:
            self.flash = None
        trackers, connected, paused, reset = self.client.snapshot()
        rows, warns = self.model.build(trackers, now, connected=connected)
        self.last_rows, self.last_warns = tuple(rows), tuple(warns)
        session_watch.FORECAST.update(trackers, now)
        self._drops().update(rows)
        locked = bool(getattr(self, "vr_locked", False))
        ckey = self._content_key(rows, warns, connected, paused, reset, now, locked)
        # new tracker data redraws at most once a second (temperature changes all the time);
        # after a button press — at once
        due = force or self.urgent or self.base is None or now - self.base_time >= self.data_interval
        if ckey != self.content_key and due:
            old, old_split, old_struct = self.base, self.base_split, self._struct
            self._old_head = getattr(self, "base_head", wrist_panel.HEAD_SPLIT)
            self._render((rows, connected, paused, locked, warns, reset, self.ui), now)
            self._start_transition(
                old, old_split, old_struct, (rows, connected, paused, locked, warns, reset, self.ui), now
            )
            self.content_key = ckey
            self.base_time, self.urgent = now, False
            if self.tween and self.press_fx is not None:  # its parts move themselves: no cross-fade
                self.press_fx = self.press_fx[:2] + (None,)
            self.last_key = None
            if self.anim is not None:  # the transition's first frame, not the finished picture
                return self.anim.frame()
        elif self.tween and self.base is not None:  # a property is moving: the next frame of it
            self._render((rows, connected, paused, locked, warns, reset, self.ui), now, moving_only=True)
            self.last_key = None
        elif force and self.base is not None:
            self.last_key = None
        mono = time.monotonic()
        if (self.endless or self.press_fx) and mono >= self.next_frame:
            self.next_frame = mono + 1 / 30  # pulses and spins: 30 frames a second is plenty
            self.last_key = None
        return self._compose(hover_xy, force, compose)

    @property
    def moving(self):
        """Frames are due: a transition, a moving property, a pulse or spin, or a press."""
        if self.press_fx and time.monotonic() - self.press_fx[1] > motion.PRESS_IN + motion.PRESS_OUT:
            self.press_fx = None
        return bool(self.anim is not None or self.tween or self.endless or self.press_fx)

    def _frame(self):
        """The picture to show now: the base with this moment's pulses, spins and press."""
        img = self.endless.frame() if self.endless else self.base
        fx = self.press_fx
        if fx is not None and img is not None:
            img = motion.press_frame(img, fx[0], time.monotonic() - fx[1], fx[2])
        return img

    def _content_key(self, rows, warns, connected, paused, reset, now, locked):
        """Everything the picture depends on, except hover and flash (laid over it later).

        On the main page a config error is added to ``warns`` here, before drawing.
        """
        if self.page in SUBPAGES:
            ckey = (
                self.page,
                self.settings_tab,
                time.strftime("%H:%M"),
                repr(sorted(self.cfg.data.items())),
                connected,
                paused,
                reset,
                tuple(sorted(self.ui.items())),
                locked,
                tuple((r.name, r.state, r.color, r.t.battery, r.temp_txt) for r in rows),
            )
        else:
            if self.cfg.error:
                warns.insert(0, ("red", self.cfg.error))
            left = round(max(0, reset[1] - now)) if reset else None
            ckey = (
                "main",
                time.strftime("%H:%M"),
                connected,
                paused,
                left,
                bool(self.cfg.get("clock", True)),
                bool(self.cfg.get("vr_compact", False)),
                self.cfg.get("vr_background", "soft"),
                tuple(
                    (
                        r.name,
                        r.state,
                        r.color,
                        r.temp_txt,
                        r.t.battery,
                        r.t.body_part,
                        int(r.history[-1][0] // 5) if r.history else None,
                    )
                    for r in rows
                ),
                tuple(warns),
                tuple(sorted(self.ui.items())),
                self.cfg.get("vr_panel", "collapsed"),
            )
        ckey += (self.v2.digest(), len(self.v2.history), time.monotonic() < self.spin_from + 2)
        ckey += (
            bool(getattr(self.cfg, 'gpu_material', False)),
            int(getattr(self.cfg, '_ambient_revision', 0)),
            bool(getattr(self, 'vr_locked', False)),
        )
        if self.page == 'main':
            ckey += (int(self.model.total_online_seconds // 60), tuple(r.online_min for r in rows))
        return ckey

    def sync_autostart(self):
        """Apply «Запуск вместе с SlimeVR» (HKCU Run + the helper) right away."""
        try:
            from . import autostart

            autostart.sync_windows(self.cfg, self.log)
        except Exception as e:
            self.log(f"Автозапуск с SlimeVR не настроен: {e}")

    @property
    def animating(self):
        return self.anim is not None

    def _view_ui(self, rows, connected):
        """``self.ui`` plus the 2.0 data the wrist panel needs (not part of the saved view state)."""
        ui = dict(self.ui)
        slime_live = bool(connected and rows)
        sections, kit, extra = self.v2.view(slime_live)
        ui.update(
            sections=sections,
            kit=kit,
            extra_alerts=extra,
            hide_icon="eye_off" if self.cfg.get("show_mode") == "button" else "minimize",
            history=list(self.v2.history),
            summary=self.v2.last_summary or self.v2.summary(),
        )
        self._kit_ids = [it.id for it in sections[0][1]] if kit and sections else []
        return ui

    def _structure(self):
        return (
            self.page,
            self.settings_tab,
            bool(self.ui.get("open")),
            self.ui.get("picked"),
            self.ui.get("dev_picked"),
            bool(self.ui.get("tr_detail")),
        )

    def _start_transition(self, old, old_split, old_struct, state, now):
        """A press changed the layout: animate from the old picture (see ``transition``)."""
        from .transition import Transition

        struct = self._structure()
        self._struct = struct
        if (
            old is not None
            and struct == old_struct
            and not self.urgent
            and not self.economy
            and self.anim is None
            and old.width == self.base.width
            and old.height != self.base.height
            and getattr(self, "_old_head", None) == getattr(self, "base_head", None)
        ):
            # New data changed the height (an alert line came or went): the panel grows and
            # shrinks smoothly instead of jumping — the same height curve and fade as a press
            try:
                self.anim = Transition(old, old_split, self.base, self.base_split, self.base_head)
            except Exception as e:
                self.log(f"Анимация пропущена: {e}")
                self.anim = None
            return
        if old is None or old_struct is None or struct == old_struct or not self.urgent or self.economy:
            return
        new, new_split = self.base, self.base_split
        if struct[:3] == old_struct[:3] and new.height == old.height:
            return  # another tracker picked: the arrow, glow and bar move by themselves (``motion``)
        if "pill" in (struct[0], old_struct[0]):  # folding into the pill and back
            try:
                self.anim = Transition(
                    old,
                    old_split,
                    new,
                    new_split,
                    wrist_panel.HEAD_SPLIT,
                    swap="to_pill" if struct[0] == "pill" else "from_pill",
                )
                self.press_fx = None
            except Exception as e:
                self.log(f"Анимация пропущена: {e}")
                self.anim = None
            return
        header = None
        old_head = getattr(self, "_old_head", wrist_panel.HEAD_SPLIT)
        new_head = getattr(self, "base_head", wrist_panel.HEAD_SPLIT)
        # pillars ↔ title trade places only when the header keeps its height; the slim header of
        # the open grid instead shrinks/grows with the panel and its content cross-fades
        swap_head = (
            struct[0] == old_struct[0] == "main"
            and struct[2] != old_struct[2]
            and not self.ui.get("kit")
            and old_head == new_head
        )
        ghost, tiles, plain, rings = None, (), None, ()
        opening = struct[0] == "main" and struct[2] and not (old_struct[0] == "main" and old_struct[2])
        wave = list(self.wave) if struct[0] != old_struct[0] else []
        saved = self.base, self.regions, self.base_split, getattr(self, "base_head", wrist_panel.HEAD_SPLIT)
        if wave:  # history and summary rows come in one after another
            self._render_raw(state[:6] + (dict(self.ui, _ghost=True),), now)
            ghost = self.base
        if opening:
            # one drawing serves both: no tiles (they fly in) and no pillars (they leave upwards)
            self._render_raw(state[:6] + (dict(self.ui, _ghost=True, _nostrip=swap_head),), now)
            ghost = self.base
            if swap_head:
                header = (ghost, wrist_panel.LAST_STRIP, True)
            wrist_panel.RINGS.clear()
            self._render_raw(state[:6] + (dict(self.ui, _ghost="noarc"),), now)
            plain, rings = self.base, list(wrist_panel.RINGS)
        elif swap_head:  # closing: the header without pillars or title, as a background
            self._render_raw(state[:6] + (dict(self.ui, _nostrip=True),), now)
            header = (self.base, wrist_panel.LAST_STRIP, False)
        self.base, self.regions, self.base_split, self.base_head = saved
        if opening:
            tiles = sorted(
                (box for box, bid in self.regions if bid.startswith(("pick:", "dev:"))),
                key=lambda b: (b[1], b[0]),
            )
        pressed = getattr(self, "pressed_at", None)
        start = pressed if pressed is not None and 0 <= time.monotonic() - pressed < 0.25 else None
        try:
            self.anim = Transition(
                old,
                old_split,
                new,
                new_split,
                (old_head, new_head),
                ghost,
                tiles,
                plain=plain,
                rings=rings,
                header=header,
                wave=wave,
                start=start,
            )
            self.press_fx = None  # the whole picture moves: no separate press
        except Exception as e:  # never let an animation break the panel
            self.log(f"Анимация пропущена: {e}")
            self.anim = None

    def _render(self, state, now, moving_only=False):
        """Draw the current page into ``self.base`` and its ``self.regions``, with its motion:
        properties that move (``motion.MOTION``), and pulses and spins drawn by ``_frame``.

        ``moving_only``: the next frame of a moving property — only the rows it is drawn in
        are drawn again (``wrist_panel.BAND``) and laid over the last picture."""
        if "_motion" not in self.__dict__:
            self._motion, self._motion_areas = {}, {}
        motion.MOTION.props = self._motion  # each panel remembers its own moving values
        motion.MOTION.areas = self._motion_areas
        bands = motion.MOTION.bands() if moving_only and self.page != "pill" else None
        old = self.base
        motion.MOTION.begin()
        motion.clear_endless()
        settings_page.WAVE.clear()
        try:
            if bands:
                img = old.copy()
                for band in bands:
                    if not self._render_strip(state, now, img, band):
                        self._render_raw(state, now)  # the page changed size meanwhile: whole
                        break
                else:
                    self.base = img
            else:
                self._render_raw(state, now)
        finally:
            motion.MOTION.end()
        self.tween = motion.MOTION.busy() and not self.economy
        pulses, spins = list(motion.PULSES), list(motion.SPINS)
        self.wave = list(settings_page.WAVE)
        self.endless = None
        if self.tween or self.economy:
            pulses, spins = [], []  # pulses wait while something moves (and in economy, always)
        if pulses or spins:
            self.endless = motion.Endless(
                self.base, self._faded(pulses, state, now), pulses, spins, start=self._pulse_start
            )
        motion.clear_endless()

    def _faded(self, pulses, state, now):
        """The pulsing spots at their faintest. Kept while a spot looks the same, so the page
        is drawn a second time only when a pulsing element itself changed."""
        cache = self.__dict__.setdefault("_dim_cache", {})
        crops = {box: self.base.crop(box).tobytes() for box, _p, _l in pulses}
        if pulses and any(cache.get(box, (None,))[0] != crops[box] for box in crops):
            saved = self.base, self.regions, self.base_split
            motion.DIM = True
            try:
                self._render_raw(state, now)
            finally:
                motion.DIM = False
            dim = self.base
            self.base, self.regions, self.base_split = saved
            cache.clear()
            for box in crops:
                cache[box] = (crops[box], dim.crop(box))
        return lambda box: cache.get(box, (None, None))[1]

    def set_economy(self, on):
        """Economy: pictures change at once — no transitions, moving values, pulses or press."""
        self.economy = bool(on)
        motion.MOTION.enabled = not on
        if on:
            self.anim = self.endless = self.press_fx = None
            self.tween = False
            self.content_key = None  # draw the finished picture now

    def _drops(self):
        if "drops" not in self.__dict__:
            self.drops = session_watch.LinkDrops()
            self.v2.drops = self.drops  # «Итог сеанса» lists the trackers that lost their link most
            self.reset_watch = session_watch.ResetReminder()
            self.pre_game_done = False
        return self.drops

    def watch_notices(self, now=None):
        """2.0 reminders about the SlimeVR trackers: charge them before playing (once, when they
        first come up) and «Давно не было сброса» (``reset_remind`` minutes, off by default)."""
        from .notices import BATTERY, COLOR, RESET, Notice

        now = time.time() if now is None else now
        self._drops()
        rows = list(self.last_rows)
        live = bool(rows) and bool(getattr(self.client, "connected", True))
        out = []
        if live and not self.pre_game_done:
            self.pre_game_done = True  # at the start only: later, low charge has its own notices
            low = session_watch.pre_game(rows, int(self.cfg.get("low_battery", 20)))
            if low:
                parts = tuple(r.t.body_part for r in rows if any(r.name == n for n, _b in low))[:4]
                out.append(
                    Notice(
                        BATTERY,
                        tr("Зарядите перед игрой"),
                        " · ".join(f"{n} {b}%" for n, b in low[:3]),
                        COLOR[BATTERY],
                        parts[0] if parts else None,
                        parts=parts if len(parts) > 1 else (),
                    )
                )
        value = str(self.cfg.get("reset_remind", "off"))
        minutes = int(value) if value.isdigit() else 0
        if self.reset_watch.check(minutes, getattr(self.client, "last_reset", 0.0), live, now):
            out.append(
                Notice(
                    RESET,
                    tr("Давно не было сброса"),
                    tr("{m} мин · если аватар уплыл, сделайте сброс", m=minutes),
                    COLOR[RESET],
                    "ui_refresh",
                )
            )
        return out

    def _render_strip(self, state, now, img, band):
        """Draw rows ``band`` of the page and lay them over ``img``; False if the page changed size."""
        pad = 8  # the strip is drawn a little taller: its edges are not exact after scaling
        b0, b1 = max(0, band[0]), min(img.height, band[1])
        y0, y1 = max(0, b0 - pad), min(img.height, b1 + pad)
        if b1 <= b0:
            return True
        wrist_panel.BAND = (y0, y1)
        keep = self.regions, self.base_split  # a strip skips most of the page: keep its buttons
        try:
            self._render_raw(state, now)
        finally:
            wrist_panel.BAND = None
            self.regions, self.base_split = keep
        strip = self.base
        if strip.width != img.width or strip.height != y1 - y0:
            return False
        img.paste(strip.crop((0, b0 - y0, strip.width, b1 - y0)), (0, b0))
        return True

    def _render_raw(self, state, now):
        """Draw the current page into ``self.base`` and its button ``self.regions``."""
        rows, connected, paused, locked, warns, reset, _ui = state
        vui = self._view_ui(rows, connected)
        for k in ("_ghost", "_nostrip"):
            if _ui.get(k):
                vui[k] = _ui[k]
        if time.monotonic() < self.spin_from + 2:
            vui["_spin"] = self.spin_from
        state = (rows, connected, paused, locked, warns, reset, vui)
        self._full_height(state, now)
        if self.page == "pill":
            alerts = wrist_panel.collect_alerts(list(rows), list(warns), int(self.cfg.get("low_battery", 25)))
            alerts = list(vui.get("extra_alerts", [])) + list(alerts)
            if alerts:
                tone, text, _ = alerts[0]
            else:
                live = bool(connected and rows)
                ready = sum(1 for r in rows if getattr(r, "ready", False))
                text, tone = (
                    (
                        tr("SlimeWrist · {ready}/{n} готовы", ready=ready, n=len(rows))
                        if live
                        else "SlimeWrist"
                    ),
                    None,
                )
            self.base, self.regions = wrist_panel.render_pill(self.cfg, text, tone)
            self.base_split = self.base.height
            return
        if self.page == "sleep":
            self.base, self.regions = settings_page.render_sleep(self.cfg, now=now, state=state)
        elif self.page == "history":
            self.base, self.regions = settings_page.render_history(self.cfg, now=now, state=state)
        elif self.page == "summary":
            self.base, self.regions = settings_page.render_summary(self.cfg, now=now, state=state)
        else:
            self._render_page(state, now, vui)
        self.base_split = wrist_panel.LAST_BOTTOM
        self.base_head = wrist_panel.LAST_HEAD

    def _full_height(self, state, now):
        """The tallest the main page gets (``wrist_panel.FULL_NATURAL``): the panel's height the
        user set is measured against it. Worked out again only when what it depends on changes."""
        rows, connected, _p, _l, warns, reset, vui = state
        key = (
            len(rows),
            bool(connected),
            tuple(len(x[1]) for x in (vui.get("sections") or ())),
            bool(vui.get("kit")),
            len(warns),
            len(vui.get("extra_alerts", ())),
            reset is not None,
            self.cfg.get("lang"),
        )
        if key != getattr(self, "_full_key", None) or wrist_panel.FULL_NATURAL is None:
            self._full_key = key
            wrist_panel.FULL_NATURAL = None
            wrist_panel.full_height(rows, warns, connected, reset, self.cfg, ui=vui, now=now)

    def _render_page(self, state, now, vui):
        rows, connected, paused, locked, warns, reset, _ui = state
        if self.page == "settings":
            self.base, self.regions = settings_page.render_settings(
                self.cfg, now=now, tab=self.settings_tab, state=state
            )
        elif self.page == "move":
            full = wrist_panel.full_height(rows, warns, connected, reset, self.cfg, ui=vui, now=now)
            self.base, self.regions = settings_page.render_move(self.cfg, now=now, state=state, min_h=full)
        elif self.page == "notify":
            self.base, self.regions = settings_page.render_notify(self.cfg, now=now, state=state)
        elif self.page == "lang":
            self.base, self.regions = settings_page.render_lang(self.cfg, now=now, state=state)
        else:
            self.base, self.regions = wrist_panel.render(
                rows, warns, connected, paused, reset, self.cfg, ui=vui, now=now, locked=locked
            )

    def _compose(self, hover_xy, force, compose):
        """The finished picture, or None when nothing changed since the last one."""
        ckey = self.content_key
        if not compose:  # VR: a separate overlay draws the highlight
            if ckey == self.last_key and not force:
                return None
            self.last_key = ckey
            return self._frame()
        hover = self.hit(hover_xy)
        key = (ckey, hover, self.flash)
        if key == self.last_key and not force:
            return None
        self.last_key = key
        frame = self._frame()
        if not hover and not self.flash:
            return frame
        img = frame.copy()
        for box, bid in self.regions:
            if bid == self.flash:
                highlight(img, box, "flash")
            elif bid == hover:
                highlight(img, box, "hover")
        return img

    def hit(self, xy, regions=None):
        if not xy:
            return None
        x, y = xy
        for (x0, y0, x1, y1), bid in self.regions if regions is None else regions:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return bid if not getattr(self, 'vr_locked', False) or bid == 'lock' else None
        return None

    def apply_config(self):
        self.client.configure(self.cfg["slimevr_host"], int(self.cfg["slimevr_port"]))
        self.content_key = self.last_key = None
        self.urgent = True

    def press(self, xy, hide_cb=None, regions=None):
        bid = self.hit(xy, regions)
        if not bid:
            return None
        self.urgent = True
        self.pressed_at = time.monotonic()  # the animation it starts counts from here, not from
        # when its pictures are ready: it does not begin late by the time they take to draw
        box = next((b for b, r in (self.regions if regions is None else regions) if r == bid), None)
        if box is not None and self.base is not None and not self.economy:  # .vr-btn:active — scale(.97)
            self.press_fx = (box, time.monotonic(), self.base.crop(tuple(int(v) for v in box)))
        try:
            self.do_command(bid, hide_cb)
        except Exception as e:  # e.g. config.json was edited by hand with a bad value
            self.log(f"Не удалось выполнить «{bid}»: {type(e).__name__}: {e}")
        self.flash, self.flash_until = bid, time.time() + 0.35
        self.log(f"Нажата кнопка: {bid}")
        return bid

    def _pick_alert(self):
        """Select the tracker named by the alert that is now shown."""
        rows = list(self.last_rows)
        alerts = wrist_panel.collect_alerts(rows, list(self.last_warns), int(self.cfg.get("low_battery", 25)))
        if alerts:
            index = alerts[self.ui["alert"] % len(alerts)][2]
            if index is not None:
                self.ui["picked"] = index

    def do_command(self, bid, hide_cb):
        c = self.client
        if bid == 'lock':
            self.vr_locked = not getattr(self, 'vr_locked', False)
            self.page = 'main'
        elif bid == 'reconnect':
            c.reconnect()
            self.spin_from = time.monotonic()  # the icon turns for 2 s, as in the design
            self._last_event = 'Переподключение к SlimeVR'
            self.cfg._last_event = self._last_event
        elif bid == "settings":  # the gear opens the settings and closes them again
            self.page = "main" if self.page in SUBPAGES else "settings"
        elif bid == "back":
            self.page = "main"
        elif bid == "nav_back":  # «← Назад» in the bottom row: back where this page was opened from
            if self.page == "sleep":
                target = self.back_target()
                self.do_command("wake", hide_cb)
                self._going_back = True
                try:
                    self.page = target
                finally:
                    self._going_back = False
                return
            self.go_back()
        elif bid.startswith("tab:"):
            self.settings_tab = int(bid.split(":")[1])
        elif bid == "move":
            self.page = "move"
        elif bid in ("move_done", "notify_done"):
            self.page = "settings"
        elif bid == "notify_page":
            self.page = "notify"
        elif bid == "lang_page":
            self.page = "lang"
        elif bid == "lang_done":
            self.page = "settings"
        elif bid.startswith("lang:"):
            settings_page.apply(self.cfg, bid)
        elif bid == "restart":  # a new language: the app starts again (the PC window does it)
            cb = getattr(self, "restart_cb", None)
            if cb:
                cb()
        elif bid == "notify_test":
            self.test_notice = True  # the SteamVR loop shows a sample notice
        elif bid == "move_reset":
            settings_page.reset_position(self.cfg)
        elif bid.startswith(("set:", "tog:", "step:")):
            settings_page.apply(self.cfg, bid)
            if bid == "tog:auto_slimevr":
                self.sync_autostart()
            if bid.startswith(("set:notify_", "step:notify_")):  # place, size, fine-tuning
                self.test_notice = True  # show the notice where it will now appear
        elif bid == "expand":
            self.ui["open"] = not self.ui.get("open")
        elif bid.startswith("dev:"):  # 2.0: a headset, controller or SteamVR tracker
            self.ui["dev_picked"] = bid[4:]
            self.ui["open"] = True
            self.ui["tr_detail"] = False
        elif bid == "show_panel":
            self.page = "main"
        elif bid in ("sleep_page", "history_page", "summary_page"):
            self.page = bid[:-5]
            if bid == "sleep_page":
                c.set_paused(True)
        elif bid == "wake":
            self.page = "main"
            c.set_paused(False)
        elif bid.startswith("pick:") and getattr(self, "_kit_ids", None):  # 2.0: a kit tracker's pillar
            i = int(bid[5:])
            if 0 <= i < len(self._kit_ids):
                self.ui["dev_picked"] = self._kit_ids[i]
                self.ui["open"] = False
        elif bid.startswith("pick:"):
            i = int(bid[5:])
            open_now = bool(self.ui.get("open")) or self.cfg.get("vr_panel", "collapsed") == "expanded"
            if open_now:
                # the grid stays open; the tracker's card opens under it (a second tap closes it),
                # as a headset's or controller's does
                same = (
                    self.ui.get("tr_detail") and self.ui.get("picked") == i and not self.ui.get("dev_picked")
                )
                self.ui["tr_detail"] = not same
            self.ui["dev_picked"] = None
            self.ui["picked"] = i
        elif bid == "alert":
            self.ui["alert"] = self.ui.get("alert", 0) + 1
            self._pick_alert()
        elif bid == "full":
            result = c.reset_full()
        elif bid == "yaw":
            result = c.reset_yaw()
        elif bid == "mount":
            result = c.reset_mounting()
        elif bid == "feet":
            result = c.reset_mounting(feet=True)
        elif bid == "pause":
            _, _, paused, _ = c.snapshot()
            result = c.set_paused(not paused)
        elif bid == "hide":
            if self.cfg.get("show_mode") == "button":
                if hide_cb:
                    hide_cb()  # «Кнопка»: hidden completely, a double press brings it back
            else:
                self.page = "pill"  # wrist or «always»: folded into the compact pill
        if bid in ("full", "yaw", "mount", "feet", "pause") and result is False:
            raise RuntimeError(tr("Нет связи со SlimeVR. Дождитесь подключения."))
        if bid in ("full", "yaw", "mount", "feet"):
            self.ui["reset"] = bid  # the countdown is shown on this button
            labels = {"full": "полный сброс", "yaw": "горизонтальный сброс", "mount": "Body", "feet": "Feet"}
            stamp = time.strftime("%H:%M:%S")
            self._last_event = f"{stamp} · {labels[bid]}"
            self.cfg._last_event = self._last_event
            history = getattr(self, "event_history", [])
            self.event_history = history
            history.append((time.time(), labels[bid]))
            del history[:-24]


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _steamvr_has_headset():
    """Do not call openvr.init until an active SteamVR compositor exists.

    openvr.init may start SteamVR by itself. That is unwelcome: if the headset is not
    connected yet, SteamVR shows «headset not found» and ends up in an error state.
    The compositor only starts once a working HMD driver is present.
    """
    if sys.platform != "win32":
        return True
    try:
        return process_running("vrcompositor.exe")
    except OSError:
        # Do not start SteamVR automatically when presence cannot be checked.
        return False


def desktop_module():
    """The PC window module (imported lazily so VR-only checks stay light)."""
    from .pc import window

    return window


class VrLoop:
    """The SteamVR side of the app, ticked by the PC window's timer.

    Connects the wrist overlay when SteamVR is up, passes presses to the panel, redraws it
    when due and keeps hover and flash highlights; a broken overlay is closed and retried
    without stopping the PC window.
    """

    def __init__(self, panel, cfg, log, monitor):
        self.panel, self.cfg, self.log, self.monitor = panel, cfg, log, monitor
        self.ov = None
        self.attempts = 0
        self.next_try = 0.0
        self.errors = 0
        self.last_hover = None
        self.next_draw = 0.0
        self.fine = False

    # ------------------------------------------------------------ connection

    def set_active(self, root, active):
        if self.fine != active:
            fine_timer(active)
            self.fine = active
        if hasattr(root, "set_vr_active"):
            root.set_vr_active(active)

    def disconnect(self, root, delay=2.0):
        old, self.ov = self.ov, None
        if old is not None:
            try:
                old.close()
            except Exception as exc:
                self.log(f"Не удалось полностью закрыть оверлей: {exc}")
        self.last_hover = None
        self.next_try = time.monotonic() + delay
        self.set_active(root, False)

    def upload(self, img):
        if self.ov is not None:
            # in-between frames carry the buttons of the page they lead to: a press never waits
            # for an animation (it ends it and acts at once)
            self.ov.set_image(img, regions=self.panel.regions)

    def on_config(self):
        if self.ov is not None:
            self.ov.apply_config(self.cfg)
            if bool(self.cfg.get("auto_steamvr", False)) != getattr(self, "_auto_steamvr", None):
                self._auto_steamvr = bool(self.cfg.get("auto_steamvr", False))
                try:
                    from . import autostart

                    autostart.sync_steamvr(self.cfg, self.log)
                except Exception as e:
                    self.log(f"Автозапуск со SteamVR не настроен: {e}")
        self.panel.last_key = self.panel.content_key = None
        self.panel.urgent = True
        self.log("Настройки обновлены")

    def _wait(self, now, text):
        self.attempts += 1
        self.next_try = now + 1.0
        if self.attempts == 1 or self.attempts % 5 == 0:
            self.log(text)

    def _connect(self, root, now):
        from .overlay import WristOverlay

        self.set_active(root, False)
        if now < self.next_try:
            return
        if not self.monitor.ready:
            self._wait(now, "Жду подключения шлема и запуска SteamVR…")
            return
        try:
            self.ov = WristOverlay(self.cfg, self.log)
            self.ov.on_notice = self.panel.v2.log_tracker_notice
            self.set_active(root, True)
            self.attempts = 0
            try:
                from . import autostart

                autostart.sync_steamvr(self.cfg, self.log)
            except Exception as e:
                self.log(f"Автозапуск со SteamVR не настроен: {e}")
            self.log("Панель подключена к SteamVR. Окно SlimeWrist остаётся доступным на компьютере.")
            self.upload(self.panel.draw(force=True, compose=False))
        except KeyboardInterrupt:
            raise
        except Exception as e:
            self._wait(now, f"SteamVR пока недоступен ({e}). Ожидаю запуск SteamVR…")

    # ------------------------------------------------------------ one tick

    def tick(self, root):
        now = time.monotonic()
        if self.ov is None:
            self._connect(root, now)
            return
        try:
            self._step(root, now, self.ov)
            self.errors = 0
        except KeyboardInterrupt:
            raise
        except Exception as e:
            self.errors += 1
            if self.errors <= 3 or self.errors % 100 == 0:
                self.log(f"Ошибка в цикле SteamVR ({self.errors}): {e}. Продолжаю работу.")
            if self.errors >= 10:
                self.log("Связь с оверлеем потеряна. Повторю подключение без остановки окна ПК.")
                self.disconnect(root)
                self.errors = 0

    def _regions(self, ov):
        return getattr(ov, "presented_regions", self.panel.regions)

    def _step(self, root, now, ov):
        panel = self.panel
        self._sync_lock(ov)
        press, quit_now = ov.update()
        if quit_now:
            panel.v2.end_session()
            self.log("SteamVR закрыт. Окно SlimeWrist продолжает работу.")
            self.disconnect(root)
            return
        if press:
            bid = panel.press(press, hide_cb=ov.hide_by_user, regions=getattr(ov, "presented_regions", None))
            if bid and (bid.startswith(("set:", "tog:", "step:")) or bid == "move_reset"):
                # config.save() marks its own write as seen, so the reload never fires for a VR
                # press: apply here, or size, shift, tilt and hand change only after a restart
                self.on_config()
        self._v2(ov)
        self._economy(now, ov)
        self._reset_watch(now)
        self._draw_if_due(now, ov)
        if hasattr(ov, "update_notifications"):
            ov.update_notifications(getattr(panel, "last_rows", ()))
        if getattr(panel, "test_notice", False) and hasattr(ov, "show_notice"):
            from .notices import sample

            ov.show_notice(sample(), seconds=4.0)
            panel.test_notice = False
        self._highlight(ov)

    def _v2(self, ov):
        """2.0: read SteamVR devices; headset, controller and break notices."""
        panel = self.panel
        try:
            panel.v2.poll(getattr(ov, "sys", None), getattr(ov, "poses", None))
            if hasattr(ov, "show_notice"):
                for notice in panel.v2.notices():
                    if self.cfg.get("notify", True) and panel.page != "sleep":
                        ov.show_notice(notice)
                        if self.cfg.get("buzz", True):
                            self._buzz(ov)
                self._watch(ov)
        except Exception as e:
            self.errors_v2 = getattr(self, "errors_v2", 0) + 1
            if self.errors_v2 <= 3:
                self.log(f"Устройства SteamVR: {type(e).__name__}: {e}")

    ECO_ON, ECO_OFF = 0.25, 0.08  # share of frames SteamVR had to drop or reproject

    def _economy(self, now, ov):
        """Few frames in VR (the game or the PC can't keep up): the panel drops its in-between
        frames (animations, pulses) until SteamVR has enough again. Checked once a second."""
        st = self.__dict__.setdefault("_eco", {"at": 0.0, "last": None, "bad": 0, "good": 0})
        if now - st["at"] < 1.0:
            return
        st["at"] = now
        panel = self.panel
        if not self.cfg.get("economy", True):
            if panel.economy:
                panel.set_economy(False)
            return
        stats = ov.frame_stats() if hasattr(ov, "frame_stats") else None
        if stats is None:
            return
        last, st["last"] = st["last"], stats
        if last is None or stats[0] <= last[0]:
            return
        share = max(0, stats[1] - last[1]) / (stats[0] - last[0])
        st["bad"], st["good"] = (
            (st["bad"] + 1, 0)
            if share >= self.ECO_ON
            else (0, st["good"] + 1 if share <= self.ECO_OFF else 0)
        )
        if not panel.economy and st["bad"] >= 3:
            panel.set_economy(True)
            self.log(f"VR: мало кадров ({share:.0%} пропущено) — панель без анимаций")
        elif panel.economy and st["good"] >= 8:
            panel.set_economy(False)
            self.log("VR: кадров снова хватает — анимации панели включены")

    def _watch(self, ov):
        """2.0: reminders about the SlimeVR trackers themselves (``session_watch``)."""
        for notice in self.panel.watch_notices():
            if self.cfg.get("notify", True) and self.panel.page != "sleep":
                ov.show_notice(notice)
                self.panel.v2._log("info", notice.title, notice.detail, time.time())

    def _buzz(self, ov):
        """2.0: a short vibration of the controller wearing the panel (best effort: the old
        OpenVR pulse, which not every driver plays)."""
        try:
            hand = ov.sys.getTrackedDeviceIndexForControllerRole(ov.hand_role())
            for _ in range(3):
                ov.sys.triggerHapticPulse(hand, 0, 3999)
        except Exception:
            pass

    def _sync_lock(self, ov):
        """Move mode and the input lock follow the panel; the lock keeps its own unlock button live."""
        locked = getattr(self.panel, "vr_locked", False)
        ov.move_mode = self.panel.page == "move" and not locked
        if hasattr(ov, "set_input_lock"):
            unlock = next((box for box, bid in self._regions(ov) if bid == "lock"), None)
            ov.set_input_lock(locked, unlock)

    def _reset_watch(self, now):
        """A reset's countdown: shown the moment it starts, and each second as it ticks."""
        c, panel = self.panel.client, self.panel
        due = False
        if getattr(c, "reset_event", False):
            c.reset_event = False
            due = True
        reset = getattr(c, "reset", None)
        if reset and reset[1] > time.time() - 0.5 and now >= getattr(self, "_reset_tick", 0):
            self._reset_tick = now + 0.25  # the number changes on time, not up to a second late
            due = True
        if due:  # redraw now — as fresh data, not as a press (no press fade)
            panel.base_time = 0.0
            self.next_draw = now

    def _draw_if_due(self, now, ov):
        panel = self.panel
        if getattr(ov, "layout_changed", False):  # the corner was pulled: draw at the new size
            ov.layout_changed = False
            panel.content_key = None
            panel.urgent = True
        recover_frame = bool(getattr(ov, "needs_frame", lambda: False)())
        if panel.animating or (panel.moving and ov.visible):
            # Frames in a pipeline: while SteamVR loads one, the next is already drawn and waits
            # (``queued_image``), so drawing and loading overlap — twice the frames of
            # «draw, upload, wait, draw…».
            if getattr(ov, "queued_image", None) is None or panel.urgent:
                # a press does not wait behind a frame already in the queue: its picture
                # replaces that frame (only the newest one is kept)
                image = panel.draw(compose=False)
                if image is not None:
                    self.upload(image)
                    if panel.anim is not None or panel.tween:
                        self._count_frame(panel)
            if panel.anim is None and not panel.tween:
                self._count_frame(panel, end=True)
            return
        self._count_frame(panel, end=True)
        if panel.urgent or recover_frame or now >= self.next_draw:
            # A hidden panel updates less often; once shown, state and temperature
            # stay responsive. The OpenVR queue keeps only the latest frame.
            panel.data_interval = 1.0 if ov.visible else 3.0
            pressed = panel.urgent and not recover_frame
            alert_was = wrist_panel.LAST_ALERT
            image = panel.draw(force=recover_frame, compose=False)
            if image is not None:
                alert_new = alert_was is not None and wrist_panel.LAST_ALERT != alert_was
                if (
                    alert_new
                    and not pressed
                    and ov.visible
                    and not panel.moving
                    and hasattr(ov, "fade_next_image")
                ):
                    ov.fade_next_image()  # a new alert line fades in, not pops
                # a press: the new picture fades in, as in the design — unless the press started
                # an animation: that draws its own crossfade inside the picture, and a fading
                # second buffer of another height showed through as a double image while
                # SteamVR was slow to take frames
                animating = panel.anim is not None
                if pressed and ov.visible and not panel.moving and not animating:
                    if hasattr(ov, "fade_next_image"):
                        ov.fade_next_image()
                self.upload(image)
            self.next_draw = now + (0.7 if ov.visible else 3.0)

    def _count_frame(self, panel, end=False):
        """Frames per second of each animation, in the log (to check smoothness in the headset)."""
        st = self.__dict__.get("_fps")
        now = time.monotonic()
        if not end:
            if st is None:
                self._fps = [now, 0]
            self._fps[1] += 1
            return
        if st is not None:
            self._fps = None
            took = now - st[0]
            if took > 0.3 and st[1] > 2:
                self.log(f"VR: анимация {st[1]} кадров за {took:.2f} с ({st[1] / took:.0f} к/с)")

    def _highlight(self, ov):
        """Hover under the ray (with a haptic tick on a new target) and the press flash."""
        panel = self.panel
        if panel.flash and time.time() > panel.flash_until:
            panel.flash = None
        if getattr(panel, "anim", None) is not None:
            # the layout is moving (opening the grid, a page change): buttons slide under the ray,
            # so the highlight would jump and blink — it waits until the picture settles
            ov.set_highlight(None, None)
            return
        hov = panel.hit(ov.hover_xy(), regions=getattr(ov, "presented_regions", None))
        if hov and hov != self.last_hover:
            ov.tick()
        self.last_hover = hov
        hl = panel.flash or hov
        box = next((b for b, bid in self._regions(ov) if bid == hl), None) if hl else None
        ov.set_highlight(box, "flash" if panel.flash else ("hover" if hov else None))


def run_vr():
    desktop = desktop_module()
    cfg = Config(os.path.join(base_dir(), "config.json"))
    say = print  # the journal line printer (the module ``log`` holds the journal helpers)
    lower_priority()
    panel = Panel(cfg, say)
    panel.data_interval = 1.0  # visible VR panel: fresh telemetry about once a second
    monitor = ProcessMonitor(_steamvr_has_headset)
    monitor.start()
    vr = VrLoop(panel, cfg, say, monitor)
    try:
        desktop.run(panel, cfg.reload, on_image=vr.upload, on_vr_tick=vr.tick, on_config=vr.on_config)
    except KeyboardInterrupt:
        pass
    finally:
        monitor.stop()
        fine_timer(False)
        panel.client.stop()
        if vr.ov is not None:
            vr.ov.close()


def fine_timer(on):
    """On Windows a plain sleep() steps in 15.6 ms increments, which would make tracking jerky.
    Enable the 1 ms timer while the panel runs and turn it off on exit."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        winmm = ctypes.WinDLL("winmm")
        (winmm.timeBeginPeriod if on else winmm.timeEndPeriod)(ctypes.c_uint(1))
    except Exception as e:
        log.once("Точный таймер Windows", e)


def lower_priority():
    """Lower the process priority on Windows so the game and SteamVR always come first."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes as W

        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        # Typed: GetCurrentProcess returns a 64-bit pseudo-handle that a plain int would truncate.
        k.GetCurrentProcess.restype = W.HANDLE
        k.SetPriorityClass.argtypes = [W.HANDLE, W.DWORD]
        k.SetPriorityClass.restype = W.BOOL
        if not k.SetPriorityClass(k.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS):
            raise ctypes.WinError(ctypes.get_last_error())
    except Exception as e:
        log.once("Пониженный приоритет процесса", e)


def run_desktop():
    """The PC window only: check the panel and the SlimeVR link without a headset."""
    desktop = desktop_module()
    cfg = Config(os.path.join(base_dir(), "config.json"))
    panel = Panel(cfg, print)
    try:
        desktop.run(panel, cfg.reload)
    finally:
        panel.client.stop()


def run_panel_preview():
    """The wrist panel in a window, driven by the mouse: check it without the headset."""
    from . import panel_preview

    cfg = Config(os.path.join(base_dir(), "config.json"))
    panel = Panel(cfg, print)
    try:
        panel_preview.run(panel, cfg.reload)
    finally:
        panel.client.stop()


def main():
    if "--panel" in sys.argv:
        run_panel_preview()
    elif "--desktop" in sys.argv:
        run_desktop()
    else:
        run_vr()
