# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Settings page: title, tabs and a panel of rows; every change is saved at once."""

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIntValidator, QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, settings_page, theme
from ..config import carry_to_hand
from ..settings_spec import SPEC, fmt
from ..settings_spec import row as spec_row
from .common import (
    INK,
    MUTED,
    SEMI,
    SOFT,
    KeyFocus,
    RoundButton,
    Size,
    Toggle,
    css,
    draw_icon,
    elide,
    focus_ring,
    font,
    info_pill,
    qcolor,
    screen_ratio,
    text_field,
    text_label,
    ui_pixmap,
)
from .style import CARD, MEDIUM, RADIUS_CONTROL, SECTION_PANEL_W, Button, S, Segments, of_trackers

# ---------------------------------------------------------------- settings page

SETTINGS_TABS = (
    ("Положение и луч", "Место на руке, наклон луча"),
    ("Показ", "Когда и как видна"),
    ("Окно на ПК", "Вид этого окна"),
    ("Подключение", "Сервер SlimeVR"),
    ("Шлем и устройства", "Заряд шлема, контроллеров и трекеров из SteamVR"),
    ("Сеанс и сон", "Перерывы, режим сна в VR"),
    ("Автозапуск", "Когда SlimeWrist открывается сам"),
)


def notify_parts(pos):
    """«bottom_left» → ("b", "l"): the design chooses height and side separately."""
    v, _, h = (pos or "bottom").partition("_")
    return ("t" if v == "top" else "b"), {"left": "l", "right": "r"}.get(h, "c")


def notify_join(v, h):
    return ("top" if v == "t" else "bottom") + {"l": "_left", "r": "_right", "c": ""}[h]


def settings_rows(cfg, tab):
    """Rows of one tab: (kind, key, title, sub, options or value). Texts: ``settings_spec``."""
    if tab == 0:
        return [
            ("info", "", SPEC["move"]["title"], SPEC["move"]["pc"], "только в VR"),
            spec_row("seg", "hand"),
            spec_row("seg", "side"),
            *(spec_row("step", k) for k in ("width_m", "shift_cm", "tilt_deg", "ray_pitch")),
        ]
    if tab == 1:
        rows = [spec_row("seg", "show_mode")]
        rows.append(
            spec_row("seg", "button") if cfg.get("show_mode") == "button" else spec_row("step", "wrist_angle")
        )
        return rows + [
            spec_row("toggle", "clock"),
            spec_row("seg", "vr_panel"),
            spec_row("seg", "vr_background"),
            spec_row("seg", "order"),
            spec_row("step", "low_battery"),
            (
                "toggle",
                "notify",
                "Уведомления в VR",
                "Плашка перед глазами: трекер без связи, низкий заряд, прогрев",
                None,
            ),
            (
                "seg",
                "notify_v",
                "Уведомления: высота",
                "Где в обзоре VR. Удобнее выбирать на VR-панели",
                [("t", "Сверху"), ("b", "Снизу")],
            ),
            (
                "seg",
                "notify_h",
                "Уведомления: сторона",
                "",
                [("l", "Слева"), ("c", "По центру"), ("r", "Справа")],
            ),
            (
                "seg",
                "notify_size",
                "Уведомления: размер",
                "",
                [("s", "Мелкий"), ("m", "Средний"), ("l", "Крупный")],
            ),
        ]
    if tab == 2:
        # «Список / Плитки» lives only on the overview, next to the trackers it changes
        return [
            (
                "seg",
                "desktop_background",
                "Фон окна",
                "Мягкий — с цветным оттенком",
                [("soft", "Мягкий"), ("solid", "Сплошной")],
            ),
            (
                "seg",
                "desktop_sampling",
                "Отрисовка фона",
                "Видеокарта — плавнее, но нагружает GPU",
                [("balanced", "Сбалансированно"), ("gpu", "Видеокарта")],
            ),
            (
                "seg",
                "pc_scale",
                "Масштаб окна",
                "Меньше — плотнее. Применится после перезапуска SlimeWrist",
                [(80, "80 %"), (90, "90 %"), (100, "100 %"), (110, "110 %")],
            ),
            (
                "toggle",
                "tray",
                "Сворачивать в трей",
                "Крестик и «Свернуть» прячут окно в трей, VR-панель продолжает работать",
                None,
            ),
            (
                "toggle",
                "check_updates",
                "Сообщать о новых версиях",
                "Уведомление в углу окна, когда выходит новая версия",
                None,
            ),
            ("version", "", "Версия SlimeWrist", "", None),
        ]
    if tab == 4:  # 2.0
        return [
            ("toggle", "dev_show", "Шлем и контроллеры", "В «Обзоре» и в раскрытой VR-панели", None),
            (
                "seg",
                "hmd_warn",
                "Шлем: предупреждать",
                "Уведомление в VR о заряде шлема",
                [("both", "20 и 10 %"), ("10", "10 %"), ("off", "Нет")],
            ),
            (
                "toggle",
                "buzz",
                "Вибрация при важном",
                "Контроллер с панелью дрогнет вместе с уведомлением",
                None,
            ),
            (
                "info",
                "",
                "Трекеры Vive, Tundra, PICO Motion",
                "Показываются комплектом, когда трекеры SlimeVR не подключены",
                "из SteamVR",
            ),
        ]
    if tab == 5:
        return [
            ("step", "break_h", "Перерыв через", "Напомнит снять шлем уведомлением в VR", None),
            (
                "seg",
                "wake_hmd",
                "Режим сна: будить, если шлем ниже",
                "Остальные уведомления во сне молчат",
                [("10", "10 %"), ("5", "5 %"), ("off", "Нет")],
            ),
            (
                "info",
                "",
                "Итог сеанса и уведомления за сеанс",
                "Открываются на VR-панели: «Настройки» → «Сеанс»",
                "в VR",
            ),
        ]
    if tab == 6:
        return [
            (
                "toggle",
                "auto_steamvr",
                "Вместе со SteamVR",
                "SteamVR сам откроет SlimeWrist при запуске (включится при следующем подключении к SteamVR)",
                None,
            ),
            (
                "toggle",
                "auto_slimevr",
                "Вместе с SlimeVR Server",
                "Маленький помощник стартует с Windows и открывает SlimeWrist, когда запущен SlimeVR",
                None,
            ),
        ]
    return [
        ("text", "slimevr_host", "Адрес", "Где запущен SlimeVR Server", None),
        ("port", "slimevr_port", "Порт", "SolarXR", None),
        ("state", "", "Состояние", "", None),
    ]


class SectionButton(KeyFocus, QAbstractButton):
    """A section in the list under the title: icon and name in a 40 px row.

    The open one has a light rounded band and white text; hovering, a fainter band.
    No coloured bar: colour is kept for meaning.
    """

    H = 44

    def __init__(self, title, hint, icon, on_click):
        super().__init__()
        self.title, self.hint, self.icon_name, self.on = title, hint, icon, False
        self.setAccessibleName(title)
        self.setToolTip(hint)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedHeight(self.H)
        self.clicked.connect(on_click)

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        if self.on or self.underMouse():  # a clear band for the open one, a faint one on hover
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 30 if self.on else 12))
            p.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)
        ink = INK if self.on else SOFT
        draw_icon(p, 12, (r.height() - 16) / 2, ui_pixmap(self.icon_name, ink, 16, screen_ratio(self)))
        f = font(15, SEMI if self.on else QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor(ink))
        w = r.width() - 40 - 12
        p.drawText(QRectF(40, 0, w, r.height()), Qt.AlignmentFlag.AlignVCenter, elide(self.title, f, w))
        if self.key_ring():
            focus_ring(p, r, RADIUS_CONTROL)
        p.end()


class SettingsPage(QWidget):
    """Settings in the layout of SlimeVR's own settings, in this app's colours.

    On the left, a panel with the page title and the sections in groups; on the right, the
    sections of the open group, each a card with a round icon, its name and what it holds, then
    its rows. Clicking a section opens its group and scrolls to it; scrolling highlights the
    section in view. In a narrow window the panel hides and every section is shown.
    """

    MAX_W = 2000
    NAV_W = SECTION_PANEL_W  # the same as in «Справка»: switching pages must not jump
    ICONS = ("move", "sliders", "monitor", "help_plug", "help_check", "help_clock", "power")
    GROUPS = (("VR-панель", (0, 1)), ("Это приложение", (2, 3)), ("SteamVR · 2.0", (4, 5, 6)))
    LINE = "rgba(255,255,255,0.07)"  # between rows: a hairline, no dark bands under the text

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.tab = 0
        self.pinned = None  # the section clicked last: wins while the scroll is at its end
        self.state_label = self.state_sub = None
        self.size_ = Size(1440, 900)
        self.cards = []
        root = QHBoxLayout(self)
        root.setContentsMargins(S, 0, S, S)  # the same left edge as «Обзор»: no jump between pages
        root.setSpacing(S)

        # the section list: a panel with the title on top, sections in groups, a note below
        self.nav = QFrame()
        self.nav.setObjectName("snav")
        self.nav.setStyleSheet(
            f"#snav{{background:{CARD}; border:1px solid {css('#FFFFFF', 12)}; border-radius:8px;}}"
        )
        self.nav.setFixedWidth(self.NAV_W)
        nav = QVBoxLayout(self.nav)
        nav.setContentsMargins(12, 20, 12, 16)
        nav.setSpacing(2)
        title = text_label("Настройки", 22, INK, SEMI)
        title.setContentsMargins(8, 0, 0, 8)
        nav.addWidget(title)
        self.sections = [None] * len(SETTINGS_TABS)
        for group, members in self.GROUPS:
            head = text_label(group, 14, INK, SEMI)
            head.setContentsMargins(8, 14, 0, 6)
            nav.addWidget(head)
            for i in members:
                t, hint = SETTINGS_TABS[i]
                b = SectionButton(t, hint, self.ICONS[i], lambda _c=False, n=i: self.open_tab(n))
                nav.addWidget(b)
                self.sections[i] = b
        nav.addStretch(1)
        self.note = text_label(
            "Изменения применяются сразу — и в этом окне, и на панели в VR", 12, MUTED, wrap=True
        )
        self.note.setContentsMargins(8, 0, 4, 0)
        nav.addWidget(self.note)
        root.addWidget(self.nav)

        # every section in one scroll
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(
            "QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}"
        )
        self.scroll.verticalScrollBar().valueChanged.connect(self._spy)
        root.addWidget(self.scroll, 1)
        self.rebuild()

    def apply_size(self, size):
        self.size_ = size
        self.nav.setVisible(size.w >= 1000)  # a narrow window: just the cards, one under another
        self._show_group(self.tab)

    def _group_of(self, n):
        return next(members for _g, members in self.GROUPS if n in members)

    def _show_group(self, n):
        """Only the cards of the group holding section ``n`` («VR-панель» or «Это приложение»):
        each group is its own page. A narrow window has no list to switch, so it shows all."""
        members = self._group_of(n) if not self.nav.isHidden() else range(len(self.cards))
        changed = False
        for i, c in enumerate(self.cards):
            if c.isHidden() == (i in members):
                c.setVisible(i in members)
                changed = True
        if changed and self.scroll.widget():
            self.scroll.widget().layout().activate()
        return changed

    def resizeEvent(self, e):
        super().resizeEvent(e)
        right = max(S, self.width() - S - self.MAX_W)
        m = self.layout().contentsMargins()
        if m.right() != right:
            self.layout().setContentsMargins(m.left(), 0, right, S)

    def open_tab(self, n):
        """Scroll to section ``n`` and mark it."""
        n = int(n)
        if self._show_group(n):
            self.scroll.verticalScrollBar().setValue(0)  # another group: its own page, from the top
        self.pinned = n
        self._mark(n)
        self.scroll.verticalScrollBar().setValue(self.cards[n].y())

    def _mark(self, n):
        self.tab = n
        for i, b in enumerate(self.sections):
            b.on = i == n
            b.update()

    def _spy(self, value):
        """The section whose card is at the top of the view is the marked one."""
        bar = self.scroll.verticalScrollBar()
        if self.pinned is not None and value >= bar.maximum() and value > 0:
            self._mark(self.pinned)  # the last cards cannot reach the top: keep the clicked one
            return
        self.pinned = None
        line = value + 48
        current = next((i for i, c in enumerate(self.cards) if not c.isHidden()), 0)
        for i, c in enumerate(self.cards):
            if not c.isHidden() and c.y() <= line:
                current = i
        self._mark(current)

    def rebuild(self):
        keep = self.scroll.verticalScrollBar().value()
        self.state_label = self.state_sub = None
        self.version_btn = self.version_sub = None
        self.fields = {}  # key -> the stepper's value field (tests type into it)
        holder = QWidget()
        outer = QVBoxLayout(holder)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(S)
        self.cards = [self._section(i) for i in range(len(SETTINGS_TABS))]
        for c in self.cards:
            outer.addWidget(c)
        outer.addStretch(1)
        self.scroll.setWidget(holder)
        self._show_group(self.tab)
        self.scroll.verticalScrollBar().setValue(keep)
        self._mark(self.tab)
        self.update_state()

    def _section(self, tab):
        """A section card: a round icon, the name and what it holds, then the rows."""
        card = QFrame()
        card.setObjectName("scard")
        card.setStyleSheet(
            f"#scard{{background:{CARD}; border:1px solid {css('#FFFFFF', 12)}; border-radius:8px;}}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 10)
        lay.setSpacing(0)  # rows touch: the hairline between them is the only divider
        head = QHBoxLayout()
        head.setSpacing(14)
        badge = QLabel()
        badge.setFixedSize(40, 40)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setPixmap(ui_pixmap(self.ICONS[tab], theme.ON_ACCENT, 20))
        badge.setStyleSheet(f"background:{theme.ACCENT}; border-radius:20px;")
        head.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(2)
        title, hint = SETTINGS_TABS[tab]
        words.addWidget(text_label(title, 22, INK, SEMI))
        words.addWidget(text_label(hint, 13, MUTED))
        head.addLayout(words, 1)
        lay.addLayout(head)
        lay.addSpacing(10)
        for row in settings_rows(self.window_.panel.cfg, tab):
            lay.addWidget(self._row(row))
        return card

    def _value(self, key):
        cfg = self.window_.panel.cfg
        if key in ("notify_v", "notify_h"):
            v, h = notify_parts(cfg.get("notify_pos", "bottom"))
            return v if key == "notify_v" else h
        return cfg.get(key)

    def _row(self, row):
        kind, key, title, sub, opts = row
        w = QFrame()
        w.setObjectName("srow")
        # rows lie on the card itself, split by hairlines (as in Windows 11 settings groups):
        # a dark band under every line drew more attention than the settings
        w.setStyleSheet(f"#srow{{background:transparent; border:none; border-top:1px solid {self.LINE};}}")
        w.setMinimumHeight(64)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 12, 0, 12)
        lay.setSpacing(S)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addStretch(1)
        words.addWidget(text_label(title, 15, INK, MEDIUM))
        sub_label = text_label(sub, 13, MUTED, wrap=True)
        words.addWidget(sub_label)
        if not sub and kind not in ("state", "version"):  # those fill their line in later
            # hide() only: showing a widget before it has a parent opens it as a separate window
            sub_label.hide()
        words.addStretch(1)
        lay.addLayout(words, 1)
        value = self._value(key) if key else None
        if kind == "seg":
            control = Segments(opts, value, 36)
            control.changed.connect(lambda v, k=key: self.save(k, v))
        elif kind == "toggle":
            control = Toggle(value, lambda on, k=key: self.save(k, on))
        elif kind == "step":
            control = self._stepper(key)
        elif kind == "text":
            control = text_field(value)
            control.editingFinished.connect(
                lambda k=key, c=control: self.save(k, c.text().strip() or "127.0.0.1")
            )
        elif kind == "port":
            control = text_field(int(value))  # the same field as the address: one look, one width
            control.setValidator(QIntValidator(1, 65535, control))
            control.editingFinished.connect(
                lambda k=key, c=control: c.text().isdigit() and self.save(k, int(c.text()))
            )
        elif kind == "state":
            control = info_pill()
            self.state_label, self.state_sub = control, sub_label
        elif kind == "version":
            # the update is always here too, also after «Позже» on the corner notice
            control = Button("Проверить", None, "normal", height=36)
            control.clicked.connect(self._version_clicked)
            self.version_btn, self.version_sub = control, sub_label
            self.version_shown = None
        else:  # a note, not a control: quiet text in the place a control would be
            control = text_label(opts, 13, MUTED)
        lay.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        return w

    def _stepper(self, key):
        """«− 18 см +» as one control: a 36 px dark well with the buttons at its ends and the
        value in the middle (a field: click it and type «20» instead of pressing «+» ten times)."""
        box = QFrame()
        box.setObjectName("stepper")
        box.setFixedHeight(36)
        box.setStyleSheet(
            f"#stepper{{background:#222C3A; border:1px solid {css('#FFFFFF', 18)}; border-radius:4px;}}"
        )
        lay = QHBoxLayout(box)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(0)
        value = QLineEdit(fmt(key, self.window_.panel.cfg.get(key)))
        value.setFixedSize(112, 30)  # «15 см к локтю» fits
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value.setFont(font(14, SEMI))
        value.setToolTip("Можно вписать число")
        value.setStyleSheet(
            f"QLineEdit{{color:{INK}; background:transparent; border:none; border-radius:2px; font-size:14px;}}"
            f"QLineEdit:hover{{background:{css('#FFFFFF', 8)};}}"
            f"QLineEdit:focus{{background:{css('#FFFFFF', 10)};}}"
        )
        value.editingFinished.connect(lambda k=key, v=value: self.type_value(k, v))
        self.fields[key] = value
        for sign, glyph, name in (("-", "−", "Меньше"), ("+", "+", "Больше")):
            b = RoundButton(glyph)
            b.setAccessibleName(name)
            b.setFixedSize(30, 30)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setAutoRepeat(True)
            b.setStyleSheet(
                f"QPushButton{{background:transparent; color:{SOFT}; border:none; border-radius:2px;"
                f" font-size:18px; font-weight:500;}}"
                f"QPushButton:hover{{background:{css('#FFFFFF', 12)}; color:{INK};}}"
                f"QPushButton:pressed{{background:{css('#FFFFFF', 6)};}}"
            )
            b.clicked.connect(lambda _c=False, s=sign: self.step(key, s, value))
            if sign == "-":
                lay.addWidget(b)
                lay.addWidget(value)
            else:
                lay.addWidget(b)
        return box

    def step(self, key, sign, label):
        cfg = self.window_.panel.cfg
        if settings_page.apply(cfg, f"step:{key}:{sign}"):
            label.setText(fmt(key, cfg.get(key)))
            self.window_.config_changed()

    def type_value(self, key, field):
        cfg = self.window_.panel.cfg
        v = settings_page.typed(key, field.text())
        if v is not None and v != cfg.get(key):
            self.save(key, v)
        field.setText(fmt(key, cfg.get(key)))  # back to «20 см», or the old value after nonsense
        field.clearFocus()

    def save(self, key, value):
        cfg = self.window_.panel.cfg
        if key in ("notify_v", "notify_h"):
            v, h = notify_parts(cfg.get("notify_pos", "bottom"))
            v, h = (value, h) if key == "notify_v" else (v, value)
            key, value = "notify_pos", notify_join(v, h)
        previous = cfg.data.get(key)
        if previous == value:
            return
        if key == "hand":
            carry_to_hand(cfg.data, value)
        cfg.data[key] = value
        try:
            cfg.save()
        except OSError as exc:
            cfg.data[key] = previous
            self.note.setText(f"Не удалось сохранить: {exc}")
            self.rebuild()
            return
        self.window_.config_changed()
        if key == "auto_slimevr":  # 2.0: the Windows helper is switched at once
            self.window_.panel.sync_autostart()
        if key == "show_mode":  # «По кнопке» adds its own row
            QTimer.singleShot(0, self.rebuild)

    def update_version(self):
        """«Версия SlimeWrist»: what is installed, whether a newer one is out, and the button
        for it («Обновить» or «Проверить»), in step with the corner notice."""
        if self.version_btn is None or not hasattr(self.window_, "updater"):
            return
        u = self.window_.updater
        new = u.release.version if u.release else ""
        if u.state == "available":
            view = (f"Доступна версия {new}, у вас {__version__}", "Обновить", "primary", True)
        elif u.state in ("downloading", "ready", "installing"):
            view = (f"Скачиваю версию {new} · {round(u.progress * 100)} %", "", "normal", False)
        elif u.state == "checking":
            view = ("Проверяю…", "Проверить", "normal", False)
        elif u.state == "latest":
            view = (f"У вас последняя версия, {__version__} · автор Skrebi", "Проверить", "normal", True)
        else:
            view = (f"У вас версия {__version__} · автор Skrebi", "Проверить", "normal", True)
        if view == self.version_shown:
            return
        self.version_shown = view
        sub, label, kind, on = view
        self.version_sub.setText(sub)
        self.version_btn.kind = kind
        self.version_btn.set_content(label)
        self.version_btn.setVisible(bool(label))
        self.version_btn.setEnabled(on)

    def _version_clicked(self):
        w = self.window_
        if w.updater.state == "available":
            w._update_later = False
            w._update_clicked()
        else:
            w.updater.check()  # asked by hand: check even if the notices are off
        self.update_version()

    def update_state(self):
        self.update_version()
        if self.state_label is None:
            return
        link = self.window_.link
        looks = self.window_.overview.looks
        online = sum(lk.kind != "off" for lk in looks)
        text = {"ok": "подключено", "notrackers": "подключено", "connecting": "подключение…"}.get(
            link, "нет связи"
        )
        color = (
            theme.ACCENT
            if link in ("ok", "notrackers")
            else theme.ACCENT
            if link == "connecting"
            else theme.RED
        )
        self.state_label.setText(text)
        self.state_label.setStyleSheet(
            f"background:#222C3A; color:{color}; border:1px solid {css('#FFFFFF', 18)};"
            f" border-radius:4px; padding:0 14px;"
        )
        self.state_sub.setText(
            f"{online} {of_trackers(len(looks))} на связи"
            if link == "ok"
            else "Трекеров пока нет"
            if link == "notrackers"
            else "Сервер не отвечает"
        )
