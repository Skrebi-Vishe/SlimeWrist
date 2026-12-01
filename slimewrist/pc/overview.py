"""Overview page: title and commands, the info bar, four summary cards, the trackers
table and the selected tracker's details. Every gap is ``S``."""

import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget

from ..looks import Look, alerts_for, minutes_up, warnings_word
from ..model import MIN_WARMUP
from .common import draw_icon, elide, font, qcolor, screen_ratio, ui_pixmap
from .style import (
    FAINT,
    INK,
    MUTED,
    RADIUS_CONTROL,
    SEMI,
    SOFT,
    TONE,
    Button,
    ButtonGroup,
    IconButton,
    Panel,
    S,
    paint_avatar,
    paint_panel,
    pct_text,
    s,
    temp_text,
    text_width,
)
from .tracker_table import TrackersPanel
from .trackers import EmptyState

GREEN, AMBER, BLUE, ACCENT, RED = "#6FDCB2", "#F2C27C", "#86BCFF", "#6CC6F0", "#F39497"

JOB_DONE = {
    "Полный сброс": "Полный сброс выполнен",
    "Сброс поворота": "Поворот сброшен",
    "Калибровка Body": "Крепление тела откалибровано",
    "Калибровка Feet": "Крепление ступней откалибровано",
}
HINT = {  # second sentence of the info bar for one problem
    "bad": "Проверьте питание трекера.",
    "warn": "Зарядите трекер.",
    "cold": "Перезапустите его в тепле.",
}


def label(text, size, color, weight=None):
    w = QLabel(text)
    w.setFont(font(size, weight) if weight is not None else font(size))
    w.setStyleSheet(f"color:{color}; background:transparent;")
    return w


# ---------------------------------------------------------------- info bar


class InfoBar(QWidget):
    """Windows-style info bar: icon, a bold sentence, details, «Показать все», close."""

    def __init__(self, on_all, on_close):
        super().__init__()
        self.tone, self.bold, self.rest = "info", "", ""
        self.setMinimumHeight(48)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(S + 16 + 12, s, s, s)
        lay.setSpacing(s)
        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setFont(font(13))
        lay.addWidget(self.text, 1)
        self.all = Button("Показать все", kind="ghost")
        self.all.clicked.connect(on_all)
        lay.addWidget(self.all)
        self.close_btn = IconButton("close", "Скрыть до следующего предупреждения")
        self.close_btn.clicked.connect(on_close)
        lay.addWidget(self.close_btn)

    def set_message(self, tone, bold, rest, more, closable):
        self.tone = tone
        self.text.setText(
            f"<b style='color:{INK}'>{bold}</b>"
            + (f" <span style='color:{SOFT}'>{rest}</span>" if rest else "")
        )
        self.setToolTip(f"{bold} {rest}".strip())
        self.all.setVisible(more)
        self.close_btn.setVisible(closable)
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = TONE[self.tone]
        paint_panel(p, self.rect(), qcolor(color, 23), (color, 64))
        pm = ui_pixmap(
            "warning" if self.tone in ("bad", "warn", "cold") else "refresh", color, 16, screen_ratio(self)
        )
        draw_icon(p, S, (self.height() - 16) / 2, pm)
        p.end()


# ---------------------------------------------------------------- summary


class StatCard(QWidget):
    def __init__(self, icon, color, title):
        super().__init__()
        self.icon_name, self.color, self.title = icon, color, title
        self.value, self.sub, self.value_color = "—", "", INK
        self.setFixedHeight(68)
        self.setMinimumWidth(0)

    def set_value(self, value, sub, value_color=INK):
        if (value, sub, value_color) != (self.value, self.sub, self.value_color):
            self.value, self.sub, self.value_color = value, sub, value_color
            self.setAccessibleName(f"{self.title}: {value} {sub}")
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_panel(p, self.rect())
        cy = self.height() / 2
        box = QRectF(S, cy - 18, 36, 36)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(self.color, 26))
        p.drawRoundedRect(box, 9, 9)
        draw_icon(
            p, box.left() + 9, box.top() + 9, ui_pixmap(self.icon_name, self.color, 18, screen_ratio(self))
        )
        x = box.right() + 12
        room = self.width() - x - S
        f = font(12)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(x, cy - 19, room, 16), Qt.AlignmentFlag.AlignVCenter, elide(self.title, f, room))
        fv = font(20, SEMI)
        p.setFont(fv)
        p.setPen(QColor(self.value_color))
        vw = text_width(self.value, fv)
        p.drawText(QRectF(x, cy - 3, vw + 2, 24), Qt.AlignmentFlag.AlignVCenter, self.value)
        if self.sub and vw + 4 < room:
            fs = font(13)
            p.setFont(fs)
            p.setPen(QColor(MUTED))
            p.drawText(
                QRectF(x + vw + 4, cy - 3, room - vw - 4, 24),
                Qt.AlignmentFlag.AlignVCenter,
                elide(self.sub, fs, room - vw - 4),
            )
        p.end()


# ---------------------------------------------------------------- details


class Chart(QWidget):
    """Temperature of the selected tracker, 15–35 °C, with axis labels and the 15 °C line."""

    AXIS = 28

    def __init__(self):
        super().__init__()
        self.samples, self.color = (), GREEN
        self.setMinimumHeight(140)

    def set_data(self, samples, color):
        self.samples, self.color = tuple(samples), color
        self.update()

    def minutes(self):
        return minutes_up(self.samples[-1][0] - self.samples[0][0]) if len(self.samples) > 1 else 0

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        left = self.AXIS + s
        area = QRectF(left, 8, self.width() - left, self.height() - 8 - 4 - 18)
        lo, hi = 15.0, 35.0
        p.setFont(font(12))
        for frac, val in ((0.0, hi), (0.5, 25.0), (1.0, lo)):
            y = area.top() + area.height() * frac
            p.setPen(QColor(FAINT))
            p.drawText(
                QRectF(0, y - 9, self.AXIS, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{val:.0f}°",
            )
            if frac < 1:
                p.setPen(QPen(qcolor("#FFFFFF", 15), 1))
                p.drawLine(QPointF(area.left(), y + 0.5), QPointF(area.right(), y + 0.5))
        pen = QPen(qcolor(BLUE, 153), 1)
        pen.setDashPattern([3, 3])
        p.setPen(pen)
        p.drawLine(QPointF(area.left(), area.bottom() - 0.5), QPointF(area.right(), area.bottom() - 0.5))
        minutes = self.minutes()
        if len(self.samples) > 1:
            t0, t1 = self.samples[0][0], self.samples[-1][0]
            span = max(1.0, t1 - t0)
            pts = [
                QPointF(
                    area.left() + area.width() * (t - t0) / span,
                    area.top() + area.height() * (hi - max(lo, min(hi, v))) / (hi - lo),
                )
                for t, v in self.samples
            ]
            fill = QPainterPath(QPointF(pts[0].x(), area.bottom()))
            for pt in pts:
                fill.lineTo(pt)
            fill.lineTo(QPointF(pts[-1].x(), area.bottom()))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(self.color, 20))
            p.drawPath(fill)
            line = QPainterPath(pts[0])
            for pt in pts[1:]:
                line.lineTo(pt)
            p.setPen(
                QPen(
                    QColor(self.color),
                    2,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(line)
        else:
            p.setPen(QColor(MUTED))
            p.setFont(font(12))
            p.drawText(area, Qt.AlignmentFlag.AlignCenter, "Данные появятся через минуту")
        p.setFont(font(12))
        p.setPen(QColor(FAINT))
        y = area.bottom() + 4
        labels = (f"−{minutes} мин", f"−{minutes // 2} мин", "сейчас") if minutes >= 2 else ("", "", "сейчас")
        p.drawText(
            QRectF(area.left(), y, 100, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            labels[0],
        )
        p.drawText(QRectF(area.center().x() - 50, y, 100, 18), Qt.AlignmentFlag.AlignCenter, labels[1])
        p.drawText(
            QRectF(area.right() - 100, y, 100, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            labels[2],
        )
        p.end()


class Legend(QWidget):
    def __init__(self):
        super().__init__()
        self.color = GREEN
        self.setFixedHeight(18)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setFont(font(12))
        x = 0.0
        for color, text in ((self.color, "температура"), (BLUE, "15 °C, холодный старт")):
            p.fillRect(QRectF(x, 8, 14, 2), QColor(color))
            p.setPen(QColor(MUTED))
            w = text_width(text, font(12))
            p.drawText(QRectF(x + 20, 0, w + 2, 18), Qt.AlignmentFlag.AlignVCenter, text)
            x += 20 + w + 16
        p.end()


class Fact(QWidget):
    """One cell of the 2×2 grid: grey label over a value, on an inset tile."""

    def __init__(self, title):
        super().__init__()
        self.title, self.value, self.color = title, "—", INK
        self.setFixedHeight(58)

    def set_value(self, value, color=INK):
        if (value, color) != (self.value, self.color):
            self.value, self.color = value, color
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor("#000000", 56))
        p.drawRoundedRect(QRectF(self.rect()), RADIUS_CONTROL, RADIUS_CONTROL)
        p.setFont(font(12))
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(12, 10, self.width() - 24, 16), Qt.AlignmentFlag.AlignVCenter, self.title)
        p.setFont(font(15, SEMI))
        p.setPen(QColor(self.color))
        p.drawText(QRectF(12, 28, self.width() - 24, 20), Qt.AlignmentFlag.AlignVCenter, self.value)
        p.end()


class Head(QWidget):
    """Avatar, name and state of the selected tracker."""

    def __init__(self):
        super().__init__()
        self.look = None
        self.setFixedHeight(44)

    def set_look(self, look):
        self.look = look
        self.update()

    def paintEvent(self, _e):
        if self.look is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_avatar(p, QPointF(22, 22), 44, self.look, 22)
        room = self.width() - 56
        f = font(15, SEMI)
        p.setFont(f)
        p.setPen(QColor(INK))
        p.drawText(QRectF(56, 2, room, 20), Qt.AlignmentFlag.AlignVCenter, elide(self.look.name, f, room))
        f2 = font(13)
        p.setFont(f2)
        p.setPen(QColor(self.look.color))
        p.drawText(QRectF(56, 22, room, 20), Qt.AlignmentFlag.AlignVCenter, elide(self.look.state, f2, room))
        p.end()


class DetailPanel(Panel):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(1, 0, 1, 1)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setFixedHeight(56)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(S - 1, 0, S - 1, 0)
        bl.addWidget(label("Подробно", 14, INK, SEMI))
        lay.addWidget(bar)
        line = QWidget()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(255,255,255,17);")
        lay.addWidget(line)
        body = QVBoxLayout()
        body.setContentsMargins(S - 1, S, S - 1, S - 1)
        body.setSpacing(S)
        self.head = Head()
        body.addWidget(self.head)
        grid = QGridLayout()
        grid.setSpacing(s)
        self.facts = [Fact(t) for t in ("Температура", "Заряд", "На связи", "Порог заряда")]
        for i, f in enumerate(self.facts):
            grid.addWidget(f, i // 2, i % 2)
        body.addLayout(grid)
        chart = QVBoxLayout()  # title, chart and legend sit closer together: s
        chart.setSpacing(s)
        chart.addWidget(label("Температура за сеанс", 12, MUTED))
        self.chart = Chart()
        chart.addWidget(self.chart, 1)
        self.legend = Legend()
        chart.addWidget(self.legend)
        body.addLayout(chart, 1)
        lay.addLayout(body, 1)

    def set_look(self, look, low):
        self.head.set_look(look)
        self.facts[0].set_value(temp_text(look.temp))
        self.facts[1].set_value(pct_text(look.bat), RED if look.low_bat else INK)
        seen = getattr(look.row, "observed_seconds", 0)
        self.facts[2].set_value("—" if look.kind == "off" else f"{max(1, int(seen // 60))} мин")
        self.facts[3].set_value(pct_text(low))
        self.chart.set_data(getattr(look.row, "history", ()), look.color)
        self.legend.color = look.color
        self.legend.update()


# ---------------------------------------------------------------- page


class Overview(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.picked, self.alert_i = 0, 0
        self.looks, self.alerts = [], []
        self.toast = ("", "calm", 0.0)  # text, tone, until (monotonic)
        self.job = None  # (label, end time) of the running reset countdown
        self.dismissed = None  # the alerts the user closed; they stay hidden until they change
        self.started = time.monotonic()
        self.detail_w = 300
        self._layout_key = None  # (detail shown, detail width): the grid is rebuilt only when it changes

        lay = self.lay = QVBoxLayout(self)
        lay.setContentsMargins(S, 0, S, S)
        lay.setSpacing(S)

        # title + commands (the commands move under the title in a narrow window)
        self.head = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.head.setSpacing(S)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(label("Обзор", 22, INK, SEMI))
        self.subtitle = label("", 13, MUTED)
        titles.addWidget(self.subtitle)
        self.head.addLayout(titles)
        self.head.addStretch(1)
        cmd = self.cmd = QHBoxLayout()
        cmd.setSpacing(s)
        self.b_full = Button("Полный сброс", "reset_full", "primary")
        self.b_full.setToolTip("Полный сброс: встаньте ровно, стопы на ширине плеч, смотрите вперёд")
        self.b_yaw = Button("Поворот", "reset_yaw")
        self.b_yaw.setToolTip("Сброс поворота: если ноги или корпус постепенно уехали в сторону")
        self.b_body = Button("Крепление тела")
        self.b_body.setToolTip("Калибровка крепления тела (Body): поза лыжника, колени чуть согнуты")
        self.b_feet = Button("Ступни")
        self.b_feet.setToolTip("Калибровка крепления ступней (Feet): если есть трекеры на стопах")
        self.b_pause = Button("Пауза", "pause")
        self.b_pause.setToolTip("Пауза трекинга: SlimeVR перестаёт передавать движения")
        self.group = ButtonGroup([self.b_yaw, self.b_body, self.b_feet])
        self.sep = QWidget()
        self.sep.setFixedSize(1, 20)
        self.sep.setStyleSheet("background: rgba(255,255,255,26);")
        cmd.addWidget(self.b_full)
        cmd.addWidget(self.group)
        cmd.addWidget(self.sep)
        cmd.addWidget(self.b_pause)
        self.head.addLayout(cmd)
        lay.addLayout(self.head)
        self.commands = {
            "full": self.b_full,
            "yaw": self.b_yaw,
            "mount": self.b_body,
            "feet": self.b_feet,
            "pause": self.b_pause,
        }
        for key, b in self.commands.items():
            b.setAccessibleName(b.toolTip().split(":")[0])
            b.clicked.connect(lambda _c=False, k=key: window.do_action(k))

        self.info = InfoBar(self.show_all_alerts, self.dismiss)
        lay.addWidget(self.info)

        self.empty = EmptyState(window.retry_connection)
        lay.addWidget(self.empty, 1)

        # summary row and master–detail share one column grid, so their gaps line up
        self.body = QWidget()
        grid = self.grid = QGridLayout(self.body)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(S)
        grid.setVerticalSpacing(S)
        self.cards = [
            StatCard("help_check", GREEN, "Готовы к игре"),
            StatCard("help_wifi", ACCENT, "На связи"),
            StatCard("help_thermo", AMBER, "Прогрев"),
            StatCard("power", RED, "Низкий заряд"),
        ]
        for i, c in enumerate(self.cards):
            grid.addWidget(c, 0, i)
        self.trackers = TrackersPanel(
            self.pick, window.set_tracker_layout, window.panel.cfg.get("desktop_layout", "list")
        )
        self.detail = DetailPanel()
        grid.addWidget(self.trackers, 1, 0, 1, 3)
        grid.addWidget(self.detail, 1, 3)
        grid.setRowStretch(1, 1)
        lay.addWidget(self.body, 1)

    # interactions
    def pick(self, i):
        self.picked = i
        self.window_.refresh(data=False)

    def say(self, text, tone, seconds=3.0):
        self.toast = (text, tone, time.monotonic() + seconds)

    def dismiss(self):
        self.dismissed = tuple(a[0] for a in self.alerts)
        self.window_.refresh(data=False)

    def show_all_alerts(self):
        menu = QMenu(self)
        for text, index, _tone in self.alerts:
            act = menu.addAction(text)
            if index is not None:
                act.triggered.connect(lambda _c=False, i=index: self.pick(i))
        menu.exec(self.info.all.mapToGlobal(self.info.all.rect().bottomLeft()))

    # layout for the window size
    def _apply_size(self, w, with_detail):
        page_w = w - (72 if w < 1200 else 240)  # the sidebar takes the rest
        narrow = page_w < 900  # the commands no longer fit beside the title
        self.head.setDirection(
            QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
        )
        self.b_body.set_content("Тело" if page_w < 1100 else "Крепление тела")
        key = (with_detail, 340 if w >= 1700 else 300)
        if key == self._layout_key:
            return
        self._layout_key = key
        grid = self.grid
        grid.removeWidget(self.trackers)
        grid.removeWidget(self.detail)
        if with_detail:
            self.detail_w = 340 if w >= 1700 else 300
            self.detail.setFixedWidth(self.detail_w)
            self.cards[3].setFixedWidth(self.detail_w)
            for c in range(3):
                grid.setColumnStretch(c, 1)
            grid.setColumnStretch(3, 0)
            grid.addWidget(self.trackers, 1, 0, 1, 3)
            grid.addWidget(self.detail, 1, 3)
        else:
            self.cards[3].setMinimumWidth(0)
            self.cards[3].setMaximumWidth(16777215)
            for c in range(4):
                grid.setColumnStretch(c, 1)
            grid.addWidget(self.trackers, 1, 0, 1, 4)
        self.detail.setVisible(with_detail)

    # data
    def update_view(self, rows, paused, reset, now, size, link):
        panel = self.window_.panel
        cfg = panel.cfg
        low = int(cfg.get("low_battery", 20))
        live = link == "ok"
        looks = self.looks = [Look(r, live, low) for r in rows]
        n = len(looks)
        self.picked = min(self.picked, max(0, n - 1))
        ready = sum(lk.kind == "ready" for lk in looks)
        online = sum(lk.kind != "off" for lk in looks) if live else 0
        low_n = sum(bool(lk.low_bat) for lk in looks)
        warm_left = 0.0
        for lk in looks:
            if lk.kind == "warm":
                warm_left = max(warm_left, MIN_WARMUP - getattr(lk.row, "observed_seconds", 0))
            elif lk.kind == "hold":
                warm_left = max(warm_left, MIN_WARMUP)

        w = size.w  # the window width decides the layout, like the design
        with_detail = live and bool(looks) and w >= 1100
        self._apply_size(w, with_detail)

        # subtitle
        minutes = int((time.monotonic() - self.started) // 60)
        session = (
            f"сеанс {minutes // 60} ч {minutes % 60:02d} мин" if minutes >= 60 else f"сеанс {minutes} мин"
        )
        if not live:
            self.subtitle.setText(
                {
                    "connecting": "Подключение к SlimeVR…",
                    "noserver": "Нет связи с SlimeVR Server",
                    "notrackers": "SlimeVR подключён, трекеров нет",
                }[link]
            )
        elif paused:
            self.subtitle.setText(f"Трекинг на паузе · {session}")
        else:
            self.subtitle.setText(f"{ready} из {n} трекеров готовы к игре · {session}")

        # commands
        if not live:
            self.job = None
        self._update_job(reset if live else None, now, panel)
        counting = self.job is not None
        left = max(1, round(self.job[1] - now)) if self.job else 0
        self.b_full.set_content(
            f"Сброс через {left}" if counting and self.job[0] == "Полный сброс" else "Полный сброс",
            "reset_full",
        )
        self.b_pause.set_content("Продолжить" if paused else "Пауза", "play" if paused else "pause")
        for key, b in self.commands.items():
            b.setEnabled(
                bool(live and (not counting or key == "pause") and (key != "pause" or paused is not None))
            )

        # info bar: countdown, a short message, the link state, then problems
        alerts = self.alerts = alerts_for(looks) if live else []
        toast_text, toast_tone, toast_until = self.toast
        if self.job:
            msg = ("info", f"{self.job[0]} через {left} с.", "Примите позу и не двигайтесь.", False, False)
        elif time.monotonic() < toast_until:
            msg = (toast_tone if toast_tone in TONE else "info", toast_text + ".", "", False, False)
        elif link == "noserver":
            msg = ("bad", "Нет связи с SlimeVR Server.", "Проверьте, что SlimeVR запущен.", False, False)
        elif alerts and tuple(a[0] for a in alerts) != self.dismissed:
            text, _index, tone = alerts[0]
            more = len(alerts) - 1
            rest = (
                HINT.get(tone, "")
                if not text.startswith(("Нет связи ·", "Низкий заряд ·", "Включены"))
                else ""
            )
            if more:
                rest = (rest + " " if rest else "") + f"Ещё {more} {warnings_word(more)}."
            msg = (tone, text + ".", rest, more > 0, True)
        else:
            msg = None
        self.info.setVisible(msg is not None)
        if msg:
            self.info.set_message(*msg)
        self.window_.sidebar.items["trackers"].set_badge(len(alerts))

        # empty state or data
        self.empty.setVisible(not live)
        self.body.setVisible(live)
        if not live:
            self.empty.show_state(
                link, f"{cfg.get('slimevr_host', '127.0.0.1')}:{cfg.get('slimevr_port', 21110)}"
            )
            return
        self.cards[0].set_value(str(ready), f"из {n}", GREEN if n and ready == n else INK)
        self.cards[1].set_value(str(online), f"из {n}", RED if online < n else INK)
        if warm_left > 0:
            self.cards[2].set_value(f"≈ {minutes_up(warm_left)} мин", "до готовности")
        else:
            self.cards[2].set_value("Готово", "все прогреты" if n and ready == n else "")
        self.cards[3].set_value(str(low_n), f"ниже {low} %", RED if low_n else INK)

        mode = cfg.get("desktop_layout", "list")
        self.trackers.update_view(looks, self.picked, mode, size, w >= 1600)
        if with_detail:
            self.detail.set_look(looks[self.picked], low)

    def _update_job(self, reset, now, panel):
        rtype, rend = reset or (None, 0)
        if reset and rend > now:
            if rtype == 2:
                name = "Калибровка Feet" if panel.ui.get("reset") == "feet" else "Калибровка Body"
            else:
                name = {1: "Полный сброс", 0: "Сброс поворота"}.get(rtype, "Сброс")
            self.job = (name, rend)
        elif self.job:
            self.say(JOB_DONE.get(self.job[0], "Сброс выполнен"), "ok")
            self.job = None
