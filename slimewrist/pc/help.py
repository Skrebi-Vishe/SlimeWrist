# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Help page: tips from the setup guide and a link to the full guide."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from .common import (
    INK,
    MUTED,
    SOFT,
    css,
    font,
    open_guide,
    text_field,
    text_label,
    ui_pixmap,
)
from .help_visuals import FloorCheck, HeightRow
from .style import CARD, SECTION_PANEL_W, SEMI, Button, S

# ---------------------------------------------------------------- help page

BODY = "#D6DEE8"  # body text: a touch softer than headings, far brighter than hints

# every card in the app's one colour: the icons tell the topics apart
HELP = (
    (
        "Перед каждой игрой",
        theme.ACCENT,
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
        theme.ACCENT,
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
        theme.ACCENT,
        "help_reset",
        False,
        (
            ("Полный сброс — ", "встаньте ровно, стопы на ширине плеч, спина прямая, смотрите вперёд."),
            ("Тело (Body) — ", "поза лыжника: колени чуть согнуты, наклон вперёд."),
            ("Ступни (Feet) — ", "если есть трекеры на стопах."),
            ("Поворот — ", "если ноги или корпус постепенно уехали в сторону во время игры."),
        ),
        "",
    ),
    (
        "Надевание",
        theme.ACCENT,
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
        theme.ACCENT,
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
        theme.ACCENT,
        "help_clock",
        False,
        (
            (
                "30 секунд неподвижности ",
                "сразу после включения, потом минимум 20 минут наблюдения температуры.",
            ),
            (
                "Голубой ",
                "— готов, жёлтый — подождите, красный — нужно действие: включён холодным или нет связи.",
            ),
            ("15–30 минут из гайда ", "— отдельная подготовка перед игрой, это не таймер приложения."),
        ),
        "",
    ),
    (
        "Рост, ноги и аватар",
        theme.ACCENT,
        "help_up",
        False,
        (
            (
                "Сверьте рост — ",
                (
                    "в SlimeVR: Настройки → Утилиты → VRChat Config Warnings."
                    " Рост в SlimeVR и VRChat должен совпадать, разница не больше 1 см."
                ),
            ),
            (
                "Проверьте ноги в VRChat — ",
                "трекеры колен и стоп на своих местах, оси трекеров стоп чуть выше пола.",
            ),
            (
                "Стопы уходят в пол или висят — ",
                (
                    "заново настройте пропорции в SlimeVR («Пропорции тела»: рост автоматически"
                    " или вручную), затем снова измерьте рост в VRChat."
                ),
            ),
            ("Ноги скользят — ", "откалибруйте пол в шлеме и сделайте полный сброс."),
            ("Аватар парит — ", "перенастройте пол в шлеме и проверьте рост."),
            (
                "Скелет крутится не туда — ",
                "проверьте место трекера и поворот IMU, затем сделайте сброс «Тело».",
            ),
        ),
        "",
    ),
    (
        "Wi‑Fi",
        theme.ACCENT,
        "help_wifi",
        False,
        (
            ("Сеть 2.4 ГГц, WPA2 ", "(не WPA3), не гостевая. 5 ГГц не поддерживается."),
            ("Сменили роутер или пароль — ", "задайте Wi‑Fi заново по USB."),
            (
                "В сети, но SlimeVR не видит — ",
                (
                    "разрешите SlimeVR в брандмауэре (firewall.bat от администратора)"
                    " и включите сетевое обнаружение."
                ),
            ),
        ),
        "",
    ),
    (
        "Подключение",
        theme.MUTED,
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


# Topics grouped the way people come to help: getting ready, playing, something is wrong.
# Each group gets a short header, like the groups in Windows 11 Settings.
GROUPS = (
    ("Подготовка", ("Перед каждой игрой", "Надевание", "Прогрев и дрейф", "Нужна калибровка трекеров?")),
    ("В игре", ("Сбросы", "Рост, ноги и аватар", "Как считает SlimeWrist")),
    ("Если что-то не работает", ("Wi\u2011Fi", "Подключение")),
)
# one line under each topic's name: what is inside, so the right one is found without opening
ABOUT = {
    "Перед каждой игрой": "Тепло, неподвижность, ремешки, полный сброс",
    "Надевание": "Где носить трекеры и как указать это в SlimeVR",
    "Прогрев и дрейф": "Что портит калибровку и как проверить дрейф",
    "Нужна калибровка трекеров?": "Когда калибровать и где пошаговая инструкция",
    "Сбросы": "Полный, «Тело», «Ступни» и «Поворот» — когда какой",
    "Рост, ноги и аватар": "Рост в SlimeVR и VRChat, ноги на уровне пола",
    "Как считает SlimeWrist": "Отсчёт неподвижности, прогрев и цвета состояний",
    "Wi\u2011Fi": "Какая сеть нужна и что делать, если трекер не в сети",
    "Подключение": "Кабель, драйвер, SteamVR и трекер после удара",
}


def tips_view(title, items, link):
    """A topic's tips: paragraphs with a grey dot, its pictures inline, its guide link."""
    w = QWidget()
    body = QVBoxLayout(w)
    body.setContentsMargins(0, 0, 0, 0)
    body.setSpacing(16)
    pictures = VISUALS.get(title, {})
    for index, (bold, rest) in enumerate(items):
        row = QHBoxLayout()
        row.setSpacing(12)
        dot = QFrame()
        dot.setFixedSize(5, 5)
        dot.setStyleSheet(f"background:{SOFT}; border-radius:2px;")
        dot_box = QVBoxLayout()
        dot_box.setContentsMargins(0, 10, 0, 0)
        dot_box.addWidget(dot)
        dot_box.addStretch(1)
        row.addLayout(dot_box)
        line = QLabel(
            f"<p style='line-height:140%'><span style='color:{INK}; font-weight:700'>{bold}</span>{rest}</p>"
        )
        line.setWordWrap(True)
        line.setFont(font(15))
        line.setStyleSheet(f"color:{BODY}; background:transparent;")
        row.addWidget(line, 1)
        body.addLayout(row)
        if index in pictures:
            picture = QHBoxLayout()
            picture.setContentsMargins(17, 0, 0, 0)
            pic = pictures[index]()
            pic.setMaximumWidth(520)
            picture.addWidget(pic)
            picture.addStretch(1)
            body.addLayout(picture)
    if link:
        b = Button(link, "arrow_ne")
        b.clicked.connect(open_guide)
        body.addSpacing(4)
        body.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
    return w


class HelpPage(QWidget):
    """Help in the same layout as «Настройки» (and SlimeVR's own settings), in the app's colours.

    On the left, a panel with the title, a search field, the topics in groups and the link to
    the full guide; on the right, the topics of the open group, each a card with a round icon,
    its name and what it holds, then its tips. Clicking a topic opens its group and scrolls to
    it; typing in the search looks through every topic and keeps only the matching ones.
    """

    NAV_W = SECTION_PANEL_W  # the same as in «Настройки»; fits «Нужна калибровка трекеров?»

    def __init__(self):
        super().__init__()
        from .settings import SectionButton

        self.by_title = {h[0]: h for h in HELP}
        self.order = [t for _g, ts in GROUPS for t in ts]
        self.topic = 0
        self.pinned = None
        self.query, self.hits = "", []  # the search text and which topics match it
        root = QHBoxLayout(self)
        root.setContentsMargins(S, 0, S, S)  # the same left edge as «Обзор»: no jump between pages
        root.setSpacing(S)

        self.nav = QFrame()
        self.nav.setObjectName("hnav")
        self.nav.setStyleSheet(
            f"#hnav{{background:{CARD}; border:1px solid {css('#FFFFFF', 12)}; border-radius:8px;}}"
        )
        self.nav.setFixedWidth(self.NAV_W)
        nav = QVBoxLayout(self.nav)
        nav.setContentsMargins(12, 20, 12, 16)
        nav.setSpacing(2)
        title = text_label("Справка", 22, INK, SEMI)
        title.setContentsMargins(8, 0, 0, 10)
        nav.addWidget(title)
        self.search = text_field("", self.NAV_W - 24)
        self.search.setPlaceholderText("Поиск по справке")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        nav.addWidget(self.search)
        self.topics = []
        self.heads = []
        for group, titles in GROUPS:
            head = text_label(group, 14, INK, SEMI)
            head.setContentsMargins(8, 14, 0, 6)
            nav.addWidget(head)
            members = []
            for t in titles:
                i = self.order.index(t)
                b = SectionButton(
                    t, ABOUT.get(t, ""), self.by_title[t][2], lambda _c=False, n=i: self.open_topic(n)
                )
                nav.addWidget(b)
                self.topics.append(b)
                members.append(b)
            self.heads.append((head, members))
        nav.addStretch(1)
        guide = Button("Полный гайд", "external")
        guide.setToolTip("Открыть гайд по SlimeVR в браузере")
        guide.clicked.connect(open_guide)
        nav.addWidget(guide, 0, Qt.AlignmentFlag.AlignLeft)
        root.addWidget(self.nav)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(
            "QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}"
        )
        holder = QWidget()
        outer = QVBoxLayout(holder)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(S)
        self.cards = [self._card(t) for t in self.order]
        for c in self.cards:
            outer.addWidget(c)
        self.empty = text_label(
            "Ничего не нашлось. Попробуйте другое слово или откройте полный гайд.", 14, MUTED
        )
        self.empty.hide()
        outer.addWidget(self.empty)
        outer.addStretch(1)
        self.scroll.setWidget(holder)
        self.scroll.verticalScrollBar().valueChanged.connect(self._spy)
        root.addWidget(self.scroll, 1)
        self.hits = [True] * len(self.cards)
        self._show_group(0)
        self._mark(0)

    def _card(self, title):
        """A topic card: round icon, name and summary, then the tips on a darker sheet."""
        _t, _color, glyph, _hl, items, link = self.by_title[title]
        card = QFrame()
        card.setObjectName("hcard")
        card.setStyleSheet(
            f"#hcard{{background:{CARD}; border:1px solid {css('#FFFFFF', 12)}; border-radius:8px;}}"
        )
        card.words = (title + " " + " ".join(b + r for b, r in items)).lower()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 24)
        lay.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(14)
        badge = QLabel()
        badge.setFixedSize(40, 40)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setPixmap(ui_pixmap(glyph, theme.ON_ACCENT, 20))
        badge.setStyleSheet(f"background:{theme.ACCENT}; border-radius:20px;")
        head.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(text_label(title, 22, INK, SEMI))
        words.addWidget(text_label(ABOUT.get(title, ""), 13, MUTED))
        head.addLayout(words, 1)
        lay.addLayout(head)
        lay.addSpacing(16)
        sheet = QFrame()
        sheet.setObjectName("hsheet")
        # the tips lie on the card, under a hairline: no dark sheet drawing the eye
        sheet.setStyleSheet(
            "#hsheet{background:transparent; border:none; border-top:1px solid rgba(255,255,255,0.07);}"
        )
        sl = QVBoxLayout(sheet)
        sl.setContentsMargins(0, 18, 0, 0)
        tips = tips_view(title, items, link)
        tips.setMaximumWidth(980)  # lines stay readable on a wide monitor
        sl.addWidget(tips)
        lay.addWidget(sheet)
        return card

    def apply_size(self, s):
        self.nav.setVisible(s.w >= 1000)
        self._show_group(self.topic)

    def _show_group(self, n):
        """Only the topics of the group holding topic ``n`` («Подготовка», «В игре», «Если
        что-то не работает»): each group is its own page. While searching, every hit shows;
        a narrow window has no list to switch, so it shows all."""
        if self.query or self.nav.isHidden():
            members = set(range(len(self.cards)))
        else:
            title = self.order[n]
            group = next(ts for _g, ts in GROUPS if title in ts)
            members = {i for i, t in enumerate(self.order) if t in group}
        changed = False
        for i, c in enumerate(self.cards):
            want = i in members and (not self.query or self.hits[i])
            if c.isHidden() == want:
                c.setVisible(want)
                changed = True
        if changed:
            self.scroll.widget().layout().activate()
        return changed

    def open_topic(self, n):
        if self._show_group(n):
            self.scroll.verticalScrollBar().setValue(0)  # another group: its own page, from the top
        self.pinned = n
        self._mark(n)
        self.scroll.verticalScrollBar().setValue(self.cards[n].y())

    def _mark(self, n):
        self.topic = n
        title = self.order[n]
        for b in self.topics:
            b.on = b.title == title
            b.update()

    def _spy(self, value):
        bar = self.scroll.verticalScrollBar()
        if self.pinned is not None and value >= bar.maximum() and value > 0:
            self._mark(self.pinned)
            return
        self.pinned = None
        current = next((i for i, c in enumerate(self.cards) if not c.isHidden()), 0)
        for i, c in enumerate(self.cards):
            if not c.isHidden() and c.y() <= value + 48:
                current = i
        self._mark(current)

    def filter(self, text):
        """Keep the topics whose name or tips contain every word typed, in the list and on the right."""
        query = self.query = text.strip().lower()
        shown = 0
        self.hits = []
        for c, t in zip(self.cards, self.order, strict=True):
            hit = not query or all(word in c.words for word in query.split())
            self.hits.append(hit)
            next(b for b in self.topics if b.title == t).setVisible(hit)
            shown += hit
        self._show_group(self.topic)
        for head, members in self.heads:
            head.setVisible(any(not b.isHidden() for b in members))
        self.empty.setVisible(shown == 0)
        self.scroll.verticalScrollBar().setValue(0)
