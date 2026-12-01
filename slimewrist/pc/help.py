"""Help page: tips from the setup guide and a link to the full guide."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from .common import (
    BOLD,
    INK,
    MUTED,
    ON_ACCENT,
    SOFT,
    css,
    font,
    lighter_css,
    open_guide,
    text_label,
    ui_icon,
    ui_pixmap,
)
from .help_visuals import FloorCheck, HeightRow

# ---------------------------------------------------------------- help page

HELP = (
    (
        "Перед каждой игрой",
        "#71DDB4",
        "help_check",
        True,
        (
            (
                "Включайте в тепле. ",
                "Трекер, включённый холоднее 15 °C, работает без температурной калибровки и сильнее дрейфует.",
            ),
            ("Дайте полежать. ", "Ровная поверхность, 15–30 минут, не трогать."),
            ("Наденьте ", "стрелкой вверх и затяните ремешки плотно."),
            ("Сделайте полный сброс ", "перед входом в игру."),
        ),
        "",
    ),
    (
        "Нужна калибровка трекеров?",
        "#B7A6FF",
        "help_pen",
        True,
        (
            ("Дрейфует или плохо держит позу — ", "пошаговая калибровка есть в гайде."),
            ("Прошивка v0.5.4 ", "со стиранием старых данных (FRST)."),
            ("Калибровка по осям ", "— шесть положений коробочки."),
            ("Температурная калибровка ", "— около 35 минут, затем проверка в TCAL Checker."),
        ),
        "Открыть гайд по калибровке",
    ),
    (
        "Сбросы",
        "#71C8F2",
        "help_reset",
        False,
        (
            ("Полный сброс — ", "встаньте ровно, стопы на ширине плеч, спина прямая, смотрите вперёд."),
            ("Body — ", "поза лыжника: колени чуть согнуты, наклон вперёд."),
            ("Feet — ", "если есть трекеры на стопах."),
            ("Поворот — ", "если ноги или корпус постепенно уехали в сторону во время игры."),
        ),
        "",
    ),
    (
        "Надевание",
        "#B7A6FF",
        "help_plus",
        False,
        (
            ("Грудь и таз ", "можно носить на спине — укажите в SlimeVR «сзади»."),
            ("Бёдра сбоку ", "— укажите «слева» или «справа»."),
            (
                "Запомните, где какой трекер. ",
                "Неверное место в SlimeVR даёт неправильные наклоны и повороты.",
            ),
        ),
        "",
    ),
    (
        "Прогрев и дрейф",
        "#F0C17A",
        "help_thermo",
        False,
        (
            (
                "Не грейте работающий трекер ",
                "феном или батареей выше 45 °C — запишется неполная калибровка.",
            ),
            (
                "Дрейфует? ",
                "Проверьте в TCAL Checker. При плохом результате повторите только температурную калибровку.",
            ),
            ("После калибровки ", "не обновляйте прошивку — температурная калибровка сбросится."),
        ),
        "",
    ),
    (
        "Как считает SlimeWrist",
        "#71DDB4",
        "help_clock",
        False,
        (
            (
                "30 секунд неподвижности ",
                "сразу после включения, потом минимум 20 минут наблюдения температуры.",
            ),
            ("Зелёный ", "— готов, янтарный — ещё греется, синий — включён холодным."),
            ("15–30 минут из гайда ", "— отдельная подготовка перед игрой, это не таймер приложения."),
        ),
        "",
    ),
    (
        "Рост, ноги и аватар",
        "#F49598",
        "help_up",
        False,
        (
            (
                "Сверьте рост — ",
                "в SlimeVR: Настройки → Утилиты → VRChat Config Warnings."
                " Рост в SlimeVR и VRChat должен совпадать, разница не больше 1 см.",
            ),
            (
                "Проверьте ноги в VRChat — ",
                "трекеры колен и стоп на своих местах, оси трекеров стоп чуть выше пола.",
            ),
            (
                "Стопы уходят в пол или висят — ",
                "заново настройте пропорции в SlimeVR («Пропорции тела»: рост автоматически"
                " или вручную), затем снова измерьте рост в VRChat.",
            ),
            ("Ноги скользят — ", "откалибруйте пол в шлеме и сделайте полный сброс."),
            ("Аватар парит — ", "перенастройте пол в шлеме и проверьте рост."),
            ("Скелет крутится не туда — ", "проверьте место трекера и поворот IMU, затем сделайте Body."),
        ),
        "",
    ),
    (
        "Wi‑Fi",
        "#82BBFF",
        "help_wifi",
        False,
        (
            ("Сеть 2.4 ГГц, WPA2 ", "(не WPA3), не гостевая. 5 ГГц не поддерживается."),
            ("Сменили роутер или пароль — ", "задайте Wi‑Fi заново по USB."),
            (
                "В сети, но SlimeVR не видит — ",
                "разрешите SlimeVR в брандмауэре (firewall.bat от администратора)"
                " и включите сетевое обнаружение.",
            ),
        ),
        "",
    ),
    (
        "Подключение",
        "#A1AFC2",
        "help_plug",
        False,
        (
            ("Компьютер не видит трекер — ", "кабель должен передавать данные, нужен драйвер CH340."),
            (
                "SteamVR не видит трекеры — ",
                "официальный установщик SlimeVR и включённое дополнение SlimeVR в SteamVR.",
            ),
            ("Трекер ударился — ", "проверьте, не сместился ли модуль, и откалибруйте заново."),
            ("Светодиод мигает — ", "обычно это нормально, если трекер работает в SlimeVR."),
        ),
        "",
    ),
)


# Pictures shown under some tips, as in the guide: card title -> {tip index: widget factory}.
VISUALS = {"Рост, ноги и аватар": {0: HeightRow, 1: FloorCheck}}


class HelpPage(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            "QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}"
        )
        self.cols = 0
        self.cards = [self._card(*h) for h in HELP]
        holder = QWidget()
        self.lay = QVBoxLayout(holder)
        self.lay.setSpacing(20)
        head = QHBoxLayout()
        head.setContentsMargins(6, 4, 6, 0)
        head.setSpacing(16)
        words = QVBoxLayout()
        words.setSpacing(6)
        words.addWidget(text_label("Справка", 28, INK, BOLD))
        words.addWidget(
            text_label(
                "Коротко о главном из гайда по SlimeVR на BMI160 и прошивке v0.5.4", 15, MUTED, wrap=True
            )
        )
        head.addLayout(words, 1)
        guide = QPushButton("Полный гайд")
        guide.setIcon(ui_icon("external", theme.ACCENT, 18))
        guide.setIconSize(QSize(18, 18))
        guide.setCursor(Qt.CursorShape.PointingHandCursor)
        guide.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        guide.setFixedHeight(48)
        guide.setStyleSheet(
            f"QPushButton{{background:{css(theme.ACCENT, 36)}; color:#BFE6FA;"
            f" border:1px solid {css(theme.ACCENT, 115)}; border-radius:24px; padding:0 22px;"
            f" font-size:15px; font-weight:600;}}QPushButton:hover{{background:{css(theme.ACCENT, 56)};}}"
        )
        guide.clicked.connect(open_guide)
        head.addWidget(guide, 0, Qt.AlignmentFlag.AlignVCenter)
        self.lay.addLayout(head)
        self.columns = QHBoxLayout()
        self.columns.setSpacing(16)
        self.lay.addLayout(self.columns)
        self.lay.addStretch(1)
        self.setWidget(holder)

    def _card(self, title, color, glyph, highlight, items, link):
        f = QFrame()
        f.setObjectName("help")
        f.setStyleSheet(
            f"#help{{background:{css(color, 18) if highlight else css(theme.SURFACE, 220)};"
            f" border:1px solid {css(color, 90) if highlight else theme.BORDER}; border-radius:24px;}}"
        )
        lay = QVBoxLayout(f)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(12)
        badge = QLabel()
        badge.setPixmap(ui_pixmap(glyph, color, 18))
        badge.setFixedSize(36, 36)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background:{css(color, 41)}; border:1px solid {css(color, 102)}; border-radius:18px;"
        )
        head.addWidget(badge)
        head.addWidget(text_label(title, 17, INK, BOLD), 1)
        lay.addLayout(head)
        items_box = QVBoxLayout()
        items_box.setSpacing(9)
        pictures = VISUALS.get(title, {})
        for index, (bold, rest) in enumerate(items):
            row = QHBoxLayout()
            row.setSpacing(10)
            dot = QFrame()
            dot.setFixedSize(5, 5)
            dot.setStyleSheet(f"background:{color}; border-radius:2px;")
            dot_box = QVBoxLayout()
            dot_box.setContentsMargins(0, 9, 0, 0)
            dot_box.addWidget(dot)
            dot_box.addStretch(1)
            row.addLayout(dot_box)
            line = QLabel(f"<span style='color:{INK}; font-weight:600'>{bold}</span>{rest}")
            line.setWordWrap(True)
            line.setFont(font(15))
            line.setStyleSheet(f"color:{SOFT}; background:transparent;")
            row.addWidget(line, 1)
            items_box.addLayout(row)
            if index in pictures:
                picture = QHBoxLayout()
                picture.setContentsMargins(15, 2, 0, 4)  # in line with the tip text
                picture.addWidget(pictures[index]())
                items_box.addLayout(picture)
        lay.addLayout(items_box)
        if link:
            b = QPushButton(link)
            b.setIcon(ui_icon("arrow_ne", ON_ACCENT, 16))
            b.setIconSize(QSize(16, 16))
            b.setLayoutDirection(Qt.LayoutDirection.RightToLeft)  # arrow after the text
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setFixedHeight(44)
            b.setStyleSheet(
                f"QPushButton{{background:{color}; color:{ON_ACCENT}; border:none; border-radius:22px;"
                f" padding:0 18px; font-size:15px; font-weight:700;}}"
                f"QPushButton:hover{{background:{lighter_css(color)};}}"
            )
            b.clicked.connect(open_guide)
            lay.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        return f

    def apply_size(self, s):
        self.widget().layout().setContentsMargins(s.pad_x, s.pad_y, s.pad_x, s.pad_b)
        cols = 4 if s.wide else 3 if s.roomy else 2 if s.narrow else 1
        if cols != self.cols:
            self.cols = cols
            self._place()
        self._relayout()

    def showEvent(self, e):
        super().showEvent(e)
        # The window may have been resized while this page was hidden: lay the cards out again
        # for the current width, otherwise they keep the old column widths and stick out.
        self._relayout()

    def _relayout(self):
        layout = self.widget().layout()
        layout.invalidate()
        layout.activate()

    def _place(self):
        """Fill columns in order, top to bottom, about the same height each (like CSS columns)."""
        while self.columns.count():
            item = self.columns.takeAt(0)
            old = item.layout()
            if old is not None:
                while old.count():
                    old.takeAt(0)
                old.deleteLater()
        weights = [
            2
            + sum(len(b) + len(t) for b, t in h[4]) / 60
            + (1 if h[5] else 0)
            + 2.5 * len(VISUALS.get(h[0], {}))
            for h in HELP
        ]
        per_col = sum(weights) / self.cols
        cols, acc = [[]], 0.0
        for c, wgt in zip(self.cards, weights):
            if acc + wgt / 2 > per_col * len(cols) and len(cols) < self.cols:
                cols.append([])
            cols[-1].append(c)
            acc += wgt
        while len(cols) < self.cols:
            cols.append([])
        for col_cards in cols:
            col = QVBoxLayout()
            col.setSpacing(16)
            for c in col_cards:
                col.addWidget(c)
            col.addStretch(1)
            self.columns.addLayout(col, 1)
