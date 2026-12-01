"""Settings page: tabs on the left, rows on the right; every change is saved at once."""

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, settings_page, theme
from .common import (
    BOLD,
    INK,
    MUTED,
    SEMI,
    SOFT,
    Clickable,
    SafeSpin,
    Segmented,
    Size,
    Toggle,
    card,
    css,
    elide,
    font,
    info_pill,
    qcolor,
    round_button,
    text_label,
)

# ---------------------------------------------------------------- settings page

SETTINGS_TABS = (
    ("Положение и луч", "Место на руке, наклон луча"),
    ("Показ", "Когда и как видна"),
    ("Окно на ПК", "Вид этого окна"),
    ("Подключение", "Сервер SlimeVR"),
)


def fmt(key, v):
    """Values the way the design writes them."""
    if key == "width_m":
        return f"{round(v * 100)} см"
    if key == "shift_cm":
        return "0 см" if v == 0 else f"{abs(int(v))} {'к кисти' if v > 0 else 'к локтю'}"
    if key == "tilt_deg":
        return f"{int(v):+d}°" if v else "0°"
    if key == "ray_pitch":
        return "0°" if not v else f"{abs(int(v))}° {'вниз' if v < 0 else 'вверх'}"
    if key == "wrist_angle":
        return f"{int(v)}°"
    if key == "low_battery":
        return f"{int(v)} %"
    return str(v)


def notify_parts(pos):
    """«bottom_left» → ("b", "l"): the design chooses height and side separately."""
    v, _, h = (pos or "bottom").partition("_")
    return ("t" if v == "top" else "b"), {"left": "l", "right": "r"}.get(h, "c")


def notify_join(v, h):
    return ("top" if v == "t" else "bottom") + {"l": "_left", "r": "_right", "c": ""}[h]


def settings_rows(cfg, tab):
    """Rows of one tab: (kind, key, title, sub, options or value)."""
    if tab == 0:
        return [
            (
                "info",
                "",
                "Переместить панель рукой",
                "В VR: Настройки → Переместить, затем хват другим контроллером",
                "только в VR",
            ),
            ("seg", "hand", "Рука", "", [("left", "Левая"), ("right", "Правая")]),
            ("seg", "side", "Где на руке", "", [("back", "Как часы"), ("palm", "На ладони")]),
            ("step", "width_m", "Размер панели", "Ширина на руке", None),
            ("step", "shift_cm", "Сдвиг вдоль руки", "Ближе к кисти или к локтю", None),
            ("step", "tilt_deg", "Наклон панели", "", None),
            ("step", "ray_pitch", "Наклон луча", "Если точка не там, куда смотрит контроллер", None),
        ]
    if tab == 1:
        rows = [
            (
                "seg",
                "show_mode",
                "Когда показывать",
                "Панель на руке в VR",
                [("wrist", "Поворот руки"), ("always", "Всегда"), ("button", "По кнопке")],
            )
        ]
        if cfg.get("show_mode") == "button":
            rows.append(
                (
                    "seg",
                    "button",
                    "Кнопка",
                    "Двойное нажатие",
                    [("menu", "Меню"), ("grip", "Grip"), ("a", "A"), ("trigger", "Курок")],
                )
            )
        else:
            rows.append(("step", "wrist_angle", "Угол появления", "Больше — появляется легче", None))
        return rows + [
            ("toggle", "clock", "Часы и дата", "В шапке VR-панели", None),
            (
                "seg",
                "vr_panel",
                "VR-панель",
                "Свёрнута — раскрывается стрелкой · Всегда раскрыта — все трекеры сразу",
                [("collapsed", "Свёрнута"), ("expanded", "Всегда раскрыта")],
            ),
            (
                "seg",
                "vr_background",
                "Фон в VR",
                "Непрозрачный, с мягким оттенком сцены",
                [("solid", "Обычный"), ("soft", "Адаптивный")],
            ),
            (
                "seg",
                "order",
                "Порядок трекеров",
                "И в этом окне, и в VR",
                [("body", "По телу"), ("name", "По имени")],
            ),
            ("step", "low_battery", "Предупреждать о заряде", "Уведомление в VR", None),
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
        return [
            (
                "seg",
                "desktop_layout",
                "Вид трекеров",
                "На вкладке «Обзор»",
                [("tiles", "Плитки"), ("list", "Список")],
            ),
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
                "check_updates",
                "Сообщать о новых версиях",
                f"Сейчас у вас версия {__version__}. Обновление ставится только по кнопке",
                None,
            ),
        ]
    return [
        ("text", "slimevr_host", "Адрес", "Где запущен SlimeVR Server", None),
        ("port", "slimevr_port", "Порт", "SolarXR", None),
        ("state", "", "Состояние", "", None),
    ]


class TabButton(Clickable):
    """Settings tab: bold title and, in a wide window, a grey hint under it."""

    def __init__(self, title, hint):
        super().__init__()
        self.title, self.hint = title, hint
        self.on, self.show_hint, self.size_ = False, True, 15
        self.setAccessibleName(title)

    def set_look(self, on, show_hint, size):
        if (on, show_hint, size) != (self.on, self.show_hint, self.size_):
            self.on, self.show_hint, self.size_ = on, show_hint, size
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.on:
            p.setPen(QPen(qcolor(theme.ACCENT, 102), 1))
            p.setBrush(qcolor(theme.ACCENT, 46 if self.underMouse() else 36))
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 15) if self.underMouse() else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 18, 18)
        pad = 20 if self.show_hint else 8
        f = font(self.size_, BOLD)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF" if self.on else SOFT))
        w = self.width() - 2 * pad
        if self.show_hint:
            p.drawText(
                QRectF(pad, self.height() / 2 - 21, w, 22),
                Qt.AlignmentFlag.AlignVCenter,
                elide(self.title, f, w),
            )
            p.setFont(font(13))
            p.setPen(QColor(MUTED))
            p.drawText(
                QRectF(pad, self.height() / 2 + 1, w, 20),
                Qt.AlignmentFlag.AlignVCenter,
                elide(self.hint, font(13), w),
            )
        else:
            p.drawText(
                QRectF(pad, 0, w, self.height()), Qt.AlignmentFlag.AlignCenter, elide(self.title, f, w)
            )
        p.end()


class SettingsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.tab = 0
        self.state_label = self.state_sub = None
        self.size_ = Size(1440, 900)
        self.lay = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.side = QWidget()
        self.side_lay = QBoxLayout(QBoxLayout.Direction.TopToBottom, self.side)
        self.side_lay.setContentsMargins(0, 0, 0, 0)
        self.side_lay.setSpacing(6)
        self.heading = text_label("Настройки", 28, INK, BOLD)
        self.heading.setContentsMargins(16, 4, 16, 14)
        self.side_lay.addWidget(self.heading)
        self.tab_buttons = []
        for i, (title, hint) in enumerate(SETTINGS_TABS):
            b = TabButton(title, hint)
            b.clicked.connect(lambda _c=False, n=i: self.open_tab(n))
            self.side_lay.addWidget(b)
            self.tab_buttons.append(b)
        self.side_lay.addStretch(1)
        self.note = text_label(
            "Изменения применяются сразу — и в этом окне, и на панели в VR.", 13, MUTED, wrap=True
        )
        self.note.setContentsMargins(16, 0, 16, 0)
        self.side_lay.addWidget(self.note)
        self.lay.addWidget(self.side)

        self.body = card("settings", 220)
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(
            "QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}"
        )
        body.addWidget(self.scroll)
        self.lay.addWidget(self.body, 1)
        self.rebuild()

    def apply_size(self, s):
        self.size_ = s
        wide = s.w >= 900
        D = QBoxLayout.Direction
        self.lay.setDirection(D.LeftToRight if wide else D.TopToBottom)
        self.lay.setSpacing(24 if wide else 12)
        self.lay.setContentsMargins(s.pad_x, s.pad_y, s.pad_x, s.pad_b)
        self.side_lay.setDirection(D.TopToBottom if wide else D.LeftToRight)
        if wide:
            self.side.setFixedWidth(360 if s.roomy else 260)
            self.side.setMinimumHeight(0)
            self.side.setMaximumHeight(16777215)
        else:
            self.side.setMinimumWidth(0)
            self.side.setMaximumWidth(16777215)
            self.side.setFixedHeight(48)
        self.heading.setVisible(wide)
        self.note.setVisible(wide)
        self._style_tabs()

    def _style_tabs(self):
        s = self.size_
        wide = s.w >= 900
        for i, b in enumerate(self.tab_buttons):
            b.setFixedHeight(64 if wide else 48)
            b.setSizePolicy(
                QSizePolicy.Policy.Preferred if wide else QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
            )
            b.set_look(i == self.tab, wide, 15 if s.narrow else 13)

    def open_tab(self, n):
        self.tab = n
        self.rebuild()

    def rebuild(self):
        self._style_tabs()
        holder = QWidget()
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(0)
        self.state_label = self.state_sub = None
        for n, row in enumerate(settings_rows(self.window_.panel.cfg, self.tab)):
            lay.addWidget(self._row(row, n == 0))
        lay.addStretch(1)
        self.scroll.setWidget(holder)
        self.update_state()

    def _value(self, key):
        cfg = self.window_.panel.cfg
        if key in ("notify_v", "notify_h"):
            v, h = notify_parts(cfg.get("notify_pos", "bottom"))
            return v if key == "notify_v" else h
        return cfg.get(key)

    def _row(self, row, first):
        kind, key, title, sub, opts = row
        w = QFrame()
        w.setObjectName("srow")
        w.setStyleSheet(
            "#srow{border:none;}"
            if first
            else f"#srow{{border:none; border-top:1px solid {css('#FFFFFF', 18)};}}"
        )
        w.setMinimumHeight(76)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 12, 4, 12)
        lay.setSpacing(16)
        words = QVBoxLayout()
        words.setSpacing(4)
        words.addStretch(1)
        words.addWidget(text_label(title, 17, INK, SEMI))
        sub_label = text_label(sub, 13, MUTED, wrap=True)
        words.addWidget(sub_label)
        if not sub and kind != "state":
            # hide() only: showing a widget before it has a parent opens it as a separate window
            sub_label.hide()
        words.addStretch(1)
        lay.addLayout(words, 1)
        value = self._value(key) if key else None
        if kind == "seg":
            control = Segmented(opts, value, lambda v, k=key: self.save(k, v), height=40, size=15, pad=18)
        elif kind == "toggle":
            control = Toggle(value, lambda on, k=key: self.save(k, on))
        elif kind == "step":
            control = self._stepper(key)
        elif kind == "text":
            control = QLineEdit(str(value))
            control.setFixedSize(220, 44)
            control.setFont(font(15, mono=True))
            control.setStyleSheet(
                f"QLineEdit{{background:{css('#000000', 61)}; color:{INK};"
                f" border:1px solid transparent; border-radius:22px; padding:0 18px;}}"
                f"QLineEdit:focus{{border-color:{theme.ACCENT};}}"
            )
            control.editingFinished.connect(
                lambda k=key, c=control: self.save(k, c.text().strip() or "127.0.0.1")
            )
        elif kind == "port":
            control = SafeSpin()
            control.setRange(1, 65535)
            control.setValue(int(value))
            control.setFixedSize(220, 44)
            control.editingFinished.connect(lambda k=key, c=control: self.save(k, c.value()))
        elif kind == "state":
            control = info_pill()
            self.state_label, self.state_sub = control, sub_label
        else:
            control = info_pill(opts)
        lay.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        return w

    def _stepper(self, key):
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        value = QLabel(fmt(key, self.window_.panel.cfg.get(key)))
        value.setFixedWidth(120)
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value.setFont(font(17, SEMI, mono=True))
        value.setStyleSheet(f"color:{theme.AMBER if key == 'low_battery' else INK}; background:transparent;")
        minus, plus = round_button("−"), round_button("+")
        minus.setAccessibleName("Меньше")
        plus.setAccessibleName("Больше")
        for b, sign in ((minus, "-"), (plus, "+")):
            b.setAutoRepeat(True)
            b.clicked.connect(lambda _c=False, s=sign: self.step(key, s, value))
        lay.addWidget(minus)
        lay.addWidget(value)
        lay.addWidget(plus)
        return box

    def step(self, key, sign, label):
        cfg = self.window_.panel.cfg
        if settings_page.apply(cfg, f"step:{key}:{sign}"):
            label.setText(fmt(key, cfg.get(key)))
            self.window_.config_changed()

    def save(self, key, value):
        cfg = self.window_.panel.cfg
        if key in ("notify_v", "notify_h"):
            v, h = notify_parts(cfg.get("notify_pos", "bottom"))
            v, h = (value, h) if key == "notify_v" else (v, value)
            key, value = "notify_pos", notify_join(v, h)
        previous = cfg.data.get(key)
        if previous == value:
            return
        cfg.data[key] = value
        try:
            cfg.save()
        except OSError as exc:
            cfg.data[key] = previous
            self.note.setText(f"Не удалось сохранить: {exc}")
            self.rebuild()
            return
        self.window_.config_changed()
        if key == "show_mode":  # «По кнопке» adds its own row
            QTimer.singleShot(0, self.rebuild)

    def update_state(self):
        if self.state_label is None:
            return
        link = self.window_.link
        looks = self.window_.overview.looks
        online = sum(lk.kind != "off" for lk in looks)
        text = {"ok": "подключено", "notrackers": "подключено", "connecting": "подключение…"}.get(
            link, "нет связи"
        )
        color = (
            theme.GREEN
            if link in ("ok", "notrackers")
            else theme.ACCENT
            if link == "connecting"
            else theme.RED
        )
        self.state_label.setText(text)
        self.state_label.setStyleSheet(
            f"background:{css('#000000', 61)}; color:{color}; border-radius:22px; padding:0 18px;"
        )
        self.state_sub.setText(
            f"{online} из {len(looks)} трекеров на связи"
            if link == "ok"
            else "Трекеров пока нет"
            if link == "notrackers"
            else "Сервер не отвечает"
        )
