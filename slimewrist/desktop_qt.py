"""Окно SlimeWrist на Qt с обновлением существующих карточек."""
import os
import sys
import time

from PySide6.QtCore import QTimer, Qt, QSize, QRectF, QEvent
from PySide6.QtGui import QFont, QIcon, QPainter, QColor, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QMainWindow, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QSpinBox, QStyle, QTabWidget, QVBoxLayout, QWidget, QStackedWidget, QButtonGroup, QStyleOptionButton, QBoxLayout,
)

from . import settings_page
from .panel import _body_icon

from .theme import *
from .desktop_style import icon, load_fonts, stylesheet, SafeCombo, SafeSpin, SafeDoubleSpin, Switch, FlatButton, FIELD_WIDTH, FIELD_HEIGHT, FIELD_INSET, numeric_font
from .desktop_backdrop import Backdrop
from .sidebar import WatchMark, NavButton
from .windows_frame import WindowsFrame
from .desktop_surface import GradientFrame
from .backdrop_color import BackdropSampler

COLORS = {"green": GREEN, "amber": AMBER, "red": RED, "blue": BLUE, "muted": MUTED}


def set_style(widget, value):
    """Avoid repolishing an entire Qt subtree when the color is unchanged."""
    if widget.styleSheet() != value:
        widget.setStyleSheet(value)


def label(text="", name=None):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        widget.setObjectName(name)
    if name in ("metric", "value", "statusText"):
        numeric_font(widget)
    return widget


class Summary(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setObjectName("summary")
        self.setFixedHeight(80)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(4)
        layout.addWidget(label(title, "muted"))
        self.value = label("—", "value")
        self.hint = label("", "muted")
        self.hint.setWordWrap(True)
        layout.addWidget(self.value)
        self.hint.hide()

    def update_value(self, value, hint):
        self.value.setText(value)
        self.hint.setText(hint)


class Card(QFrame):
    def __init__(self, row, tiles=True):
        super().__init__()
        from .telemetry_ui import SmoothProgress, TemperatureTrace, StatusLabel
        self.tiles = tiles
        self.setObjectName('trackerTile' if tiles else 'tracker')
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(216 if tiles else 104)
        self.icon = label('', 'iconTile')
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name = label(row.name, 'cardName')
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.state = StatusLabel()
        self.state.setObjectName('muted')
        self.state.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.temp = label('—', 'metric')
        self.battery = label('—', 'metric')
        self.uptime = label('—', 'muted')
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.warm_bar = SmoothProgress()
        self.warm_caption = label('', 'muted')
        self.trace = TemperatureTrace()
        self.trace.setMinimumWidth(0)
        self._icon_part = self._row_key = self._compact = None
        for metric in (self.temp, self.battery, self.uptime, self.warm_caption):
            numeric_font(metric)
        if tiles:
            box = QVBoxLayout(self)
            box.setContentsMargins(16, 16, 16, 16)
            box.setSpacing(8)
            head = QHBoxLayout()
            head.setSpacing(8)
            self.icon.setFixedSize(32, 32)
            copy = QVBoxLayout()
            copy.setSpacing(0)
            copy.addWidget(self.name)
            copy.addWidget(self.state)
            head.addWidget(self.icon)
            head.addLayout(copy, 1)
            box.addLayout(head)
            metrics = QHBoxLayout()
            metrics.setSpacing(16)
            for value, title in ((self.temp, 'Температура'), (self.battery, 'Заряд')):
                stack = QVBoxLayout()
                stack.setSpacing(0)
                stack.addWidget(label(title, 'muted'))
                stack.addWidget(value)
                metrics.addLayout(stack, 1)
            box.addLayout(metrics)
            # Battery scale is independent of warm-up. It never uses readiness color.
            box.addWidget(self.bar)
            warm = QHBoxLayout()
            warm.setSpacing(8)
            warm.addWidget(self.warm_caption, 1)
            warm.addWidget(self.uptime)
            box.addLayout(warm)
            box.addWidget(self.warm_bar)
            box.addWidget(self.trace)
        else:
            box = QHBoxLayout(self)
            box.setContentsMargins(16, 16, 16, 16)
            box.setSpacing(16)
            self.icon.setFixedSize(32, 32)
            box.addWidget(self.icon)
            copy = QVBoxLayout()
            copy.setSpacing(4)
            copy.addWidget(self.name)
            copy.addWidget(self.state)
            copy.addWidget(self.warm_bar)
            box.addLayout(copy, 1)
            for kind, title, width in (('temp', 'Температура', 120), ('battery', 'Заряд', 100), ('uptime', 'В сети', 88)):
                stack = QVBoxLayout()
                stack.setSpacing(4)
                caption = label(title, 'muted')
                caption.setFixedWidth(width)
                setattr(self, kind + '_caption', caption)
                stack.addWidget(caption)
                stack.addWidget(getattr(self, kind))
                if kind == 'battery':
                    stack.addWidget(self.bar)
                box.addLayout(stack)
            self.trace.hide()
            self.warm_caption.hide()
        self.update_row(row, 20)

    def set_dense(self, dense):
        if not self.tiles or getattr(self, "_dense", None) == dense:
            return
        self._dense = dense
        self.setFixedHeight(144 if dense==2 else 176 if dense else 216)
        self.layout().setContentsMargins(12 if dense else 16,12 if dense else 16,12 if dense else 16,12 if dense else 16)
        self.layout().setSpacing(4 if dense else 8)
        self.trace.setVisible(not dense)
        for metric in (self.temp,self.battery):
            set_style(metric,f"font-size:{22 if dense else 26}px; font-weight:600;")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.tiles:
            return
        compact = self.width() < 680
        if compact == self._compact:
            return
        self._compact = compact
        self.layout().setSpacing(8 if compact else 16)
        for kind, wide, narrow in (('temp',120,96),('battery',100,88),('uptime',88,64)):
            getattr(self, kind + '_caption').setFixedWidth(narrow if compact else wide)
        # Narrow list retains all values; spacious list uses display numerals.
        for value in (self.temp, self.battery):
            set_style(value, f'font-size:{20 if compact else 26}px; font-weight:600;')

    def update_row(self, row, low_battery):
        from .presentation import warmup_progress
        history = getattr(row, 'history', ())
        fraction, caption = warmup_progress(row)
        key = (row.name, row.state, row.color, row.temp_txt, row.t.battery,
               row.t.body_part, row.online_min, low_battery, history, fraction)
        if key == self._row_key:
            return
        self._row_key = key
        offline = row.state == 'нет связи'
        color = COLORS.get(row.color, MUTED)
        self.state.set_color(color)
        self.state.setText(('Нет связи' if offline else 'Температура стабильна' if row.ready else row.state or 'Нет данных'))
        set_style(self.state, f'color:{color}; font-size:11px;')
        self.state.setToolTip(row.state + '\nОценка температуры, не подтверждение калибровки гироскопа.')
        self.name.setText(row.name)
        self.name.setToolTip(row.name)
        if self._icon_part != row.t.body_part:
            icon_name = _body_icon(row.t.body_part)
            path = os.path.join(os.path.dirname(__file__), 'icons', (icon_name or 'warning') + '.png')
            self.icon.setPixmap(QIcon(path).pixmap(20,20))
            self._icon_part = row.t.body_part
        self.temp.setText('—' if offline or not row.temp_txt else row.temp_txt.replace('.', ',').replace('°', ' °') + 'C')
        battery = None if offline else row.t.battery
        self.battery.setText('—' if battery is None else f'{battery} %')
        self.bar.setValue(max(0, min(100, int(battery or 0))))
        battery_color = MUTED if battery is None else RED if battery <= low_battery else AMBER if battery <= 40 else GREEN
        set_style(self.bar, f'QProgressBar::chunk {{ background:{battery_color}; border-radius:2px; }}')
        self.warm_caption.setText(caption)
        self.warm_caption.setToolTip('Шкала — доля минимального времени прогрева (20 минут). Затем требуется стабильная температура. Это не индикатор калибровки гироскопа.')
        self.warm_bar.setToolTip(self.warm_caption.toolTip())
        set_style(self.warm_bar, f'QProgressBar::chunk {{ background:{color}; border-radius:2px; }}')
        self.warm_bar.show_fraction(fraction)
        self.uptime.setText('—' if offline else f'{row.online_min} мин')
        self.trace.set_samples(() if offline else history, color)

class Settings(QWidget):
    """Settings with one label column and one consistently aligned field column."""
    def __init__(self, panel, changed, parent):
        super().__init__(parent)
        self.panel, self.changed = panel, changed
        self.controls = {}
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(24, 16, 24, 20)
        self.layout.setSpacing(10)
        self.layout.addWidget(label("Настройки", "heading"))
        sub = label("Положение панели на запястье, отображение и способы управления.", "muted")
        sub.setWordWrap(True)
        self.layout.addWidget(sub)
        self.sections_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.sections_layout.setSpacing(24)
        self.section_nav = QWidget()
        self.section_nav_layout = QBoxLayout(QBoxLayout.Direction.TopToBottom,self.section_nav)
        self.section_nav_layout.setContentsMargins(0,12,0,0)
        self.section_nav_layout.setSpacing(8)
        self.tabs = QStackedWidget()
        self.section_buttons = []
        self.section_group = QButtonGroup(self)
        for index,title in enumerate(settings_page.TABS):
            button = FlatButton(title)
            button.setObjectName("settingsNav")
            button.setCheckable(True)
            button.setFixedHeight(FIELD_HEIGHT)
            button.clicked.connect(lambda _checked,i=index:self.tabs.setCurrentIndex(i))
            self.section_group.addButton(button)
            self.section_buttons.append(button)
            self.section_nav_layout.addWidget(button)
        self.section_nav_layout.addStretch(1)
        self.tabs.currentChanged.connect(self.sync_section)
        self.sections_layout.addWidget(self.section_nav)
        self.sections_layout.addWidget(self.tabs,1)
        self.layout.addLayout(self.sections_layout,1)
        self.error = label("Изменения сохраняются сразу", "muted")
        self.error.setWordWrap(True)
        self.layout.addWidget(self.error)
        self.rebuild()

    def sync_section(self,index):
        if 0 <= index < len(self.section_buttons):
            self.section_buttons[index].setChecked(True)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        narrow = self.width() < 900
        self.sections_layout.setDirection(QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
        self.section_nav_layout.setDirection(QBoxLayout.Direction.LeftToRight if narrow else QBoxLayout.Direction.TopToBottom)
        self.section_nav.setMinimumWidth(0 if narrow else 160)
        self.section_nav.setMaximumWidth(16777215 if narrow else 160)

    def rebuild(self):
        current = max(0, self.tabs.currentIndex())
        while self.tabs.count():
            widget = self.tabs.widget(0)
            self.tabs.removeWidget(widget)
            widget.deleteLater()
        self.controls = {}
        self.field_slots = {}
        self.setting_rows = {}
        self.toggle_labels = {}
        for title, rows in settings_page.rows_for(self.panel.cfg):
            rows=list(rows)
            if title == "Показ":
                rows.insert(0,("seg","desktop_background","Фон окна на ПК","Оттенок окружения по краям окна",[("soft","От окружения"),("solid","Обычный")]))
                rows.insert(1,("seg","desktop_sampling","Источник цвета","Окна позади: возможна рамка Windows",[("balanced","Окружение"),("gpu","Окна позади — тест")]))
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.viewport().setObjectName("pageViewport")
            body = QWidget()
            body.setObjectName("scrollBody")
            form = QVBoxLayout(body)
            form.setContentsMargins(0, 0, 0, 0)
            form.setSpacing(8)
            for kind, key, text, hint, options in rows:
                row = QFrame()
                row.setObjectName("settingRow")
                note_text = hint or ("Доступно в панели на запястье: «Настройки» → «Положение»." if kind == "action" else "")
                has_hint = bool(note_text)
                row.setProperty("hasHint",has_hint)
                row.setFixedHeight(64 if has_hint else 56)
                row_box = QGridLayout(row)
                row_box.setContentsMargins(16,12 if has_hint else 10,16,12 if has_hint else 10)
                row_box.setHorizontalSpacing(24)
                row_box.setVerticalSpacing(0)
                row_box.setColumnStretch(0,1)
                copy = QWidget()
                copy_layout = QVBoxLayout(copy)
                copy_layout.setContentsMargins(0,0,0,0)
                copy_layout.setSpacing(2)
                name = label(text,"settingTitle")
                name.setFixedHeight(20)
                copy_layout.addWidget(name)
                if has_hint:
                    note = label(note_text,"settingHint")
                    note.setFixedHeight(18)
                    copy_layout.addWidget(note)
                copy.setFixedHeight(40 if has_hint else 20)
                row_box.addWidget(copy,0,0,Qt.AlignmentFlag.AlignVCenter)
                self.setting_rows[key] = row
                value = self.panel.cfg.get(key)
                if kind == "action":
                    row_box.addWidget(copy,0,0,1,2,Qt.AlignmentFlag.AlignVCenter)
                    form.addWidget(row)
                    continue
                if options:
                    control = SafeCombo()
                    for option, caption in options:
                        control.addItem(caption, option)
                    control.setCurrentIndex(control.findData(value))
                    control.currentIndexChanged.connect(lambda _i, k=key, w=control: self.save(k, w.currentData()))
                elif kind == "toggle":
                    control = Switch()
                    control.setChecked(bool(value))
                    control.toggled.connect(lambda checked, k=key: self.save(k, checked))
                else:
                    step, low, high = settings_page.STEPS[key]
                    control = SafeDoubleSpin() if isinstance(step, float) else SafeSpin()
                    if isinstance(control, QDoubleSpinBox):
                        control.setDecimals(2)
                    control.setRange(low, high)
                    control.setSingleStep(step)
                    control.setValue(value)
                    control.setSuffix({"width_m":" м", "wrist_angle":" °", "tilt_deg":" °", "ray_pitch":" °", "shift_cm":" см", "low_battery":" %"}.get(key, ""))
                    control.valueChanged.connect(lambda v, k=key: self.save(k, v))
                control.setToolTip(hint or text)
                control.setAccessibleName(text)
                name.setBuddy(control)
                self.controls[key] = control
                slot = QFrame()
                slot.setFixedSize(FIELD_WIDTH,FIELD_HEIGHT)
                slot.setObjectName("toggleField" if kind == "toggle" else "fieldSlot")
                slot_layout = QHBoxLayout(slot)
                slot_layout.setSpacing(12)
                if kind == "toggle":
                    slot_layout.setContentsMargins(FIELD_INSET,0,10,0)
                    status = label("Вкл." if control.isChecked() else "Выкл.","fieldValue")
                    self.toggle_labels[key] = status
                    slot_layout.addWidget(status,1)
                    slot_layout.addWidget(control,0,Qt.AlignmentFlag.AlignVCenter)
                else:
                    slot_layout.setContentsMargins(0,0,0,0)
                    control.setMinimumWidth(0)
                    control.setMaximumWidth(16777215)
                    control.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
                    control.setFixedHeight(FIELD_HEIGHT)
                    slot_layout.addWidget(control)
                row_box.addWidget(slot,0,1,Qt.AlignmentFlag.AlignVCenter)
                self.field_slots[key] = slot
                form.addWidget(row)
            form.addStretch(1)
            scroll.setWidget(body)
            self.tabs.addWidget(scroll)
        self.tabs.setCurrentIndex(current)

    def save(self, key, value):
        previous = self.panel.cfg.data[key]
        self.panel.cfg.data[key] = value
        try:
            self.panel.cfg.save()
            self.changed()
            self.error.setText("Настройки сохранены")
            if key == "show_mode":
                QTimer.singleShot(0, self.rebuild)
        except OSError as exc:
            self.panel.cfg.data[key] = previous
            control = self.controls[key]
            control.blockSignals(True)
            if isinstance(control, QComboBox):
                control.setCurrentIndex(control.findData(previous))
            elif isinstance(control, QCheckBox):
                control.setChecked(previous)
            else:
                control.setValue(previous)
            control.blockSignals(False)
            self.error.setText(f"Не удалось сохранить настройки. {exc}")
        finally:
            if key in self.toggle_labels:
                self.toggle_labels[key].setText("Вкл." if self.controls[key].isChecked() else "Выкл.")


class TitleBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("systemTitleBar", True)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle:
                handle.startSystemMove()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.window().toggle_maximized()


class WindowButton(QPushButton):
    def __init__(self, kind, callback):
        super().__init__()
        self.kind = kind
        self.native_hover = self.native_pressed = False
        self.setFixedSize(46, 32)
        self.setObjectName("winClose" if kind == "close" else "winBtn")
        text = {"min":"Свернуть", "max":"Развернуть", "close":"Закрыть"}[kind]
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.clicked.connect(callback)

    def paintEvent(self, event):
        p = QPainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        if self.native_hover:
            option.state |= QStyle.StateFlag.State_MouseOver
        if self.native_pressed:
            option.state |= QStyle.StateFlag.State_Sunken
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, p, self)
        p.setPen(QPen(QColor(SECONDARY), 1))
        x, y = self.width() // 2 - 5, self.height() // 2 - 5
        if self.kind == "min":
            p.drawLine(x, y+5, x+10, y+5)
        elif self.kind == "close":
            p.drawLine(x, y, x+10, y+10)
            p.drawLine(x+10, y, x, y+10)
        elif self.window().isMaximized():
            p.drawRect(x+2, y, 8, 8)
            p.fillRect(x, y+2, 8, 8, QColor(BG))
            p.drawRect(x, y+2, 8, 8)
        else:
            p.drawRect(x, y, 10, 10)
        p.end()


class Window(QMainWindow):
    def __init__(self, panel, cfg_reload, on_image=None, on_vr_tick=None, on_config=None):
        super().__init__()
        self.panel = panel
        self.cfg_reload = cfg_reload
        self.on_image = on_image
        self.on_vr_tick = on_vr_tick
        self.on_config = on_config
        self.cards = {}
        self.cards_key = None
        self._rows = []
        self.tracker_layout = panel.cfg.get("desktop_layout", "tiles")
        self._layout_busy = False
        self.feedback_until = 0.0
        self.settings_dialog = None
        self._backdrop_sampler=None
        self._backdrop_rgb=None
        self.setWindowTitle("SlimeWrist")
        self.setWindowIcon(QIcon(os.path.join(os.path.dirname(__file__), "slimewrist.ico")))
        QApplication.instance().setWindowIcon(self.windowIcon())
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window |
                            Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint)
        self.setMinimumSize(640, 480)
        self.resize(1200, 880)
        self.setStyleSheet(stylesheet())
        self.build_ui()
        self._chrome = WindowsFrame(self)
        self._chrome.install()
        self.backdrop_timer=QTimer(self)
        self.backdrop_timer.setInterval(50)
        self.backdrop_timer.timeout.connect(self.refresh_backdrop)
        self.data_timer = QTimer(self)
        self.data_timer.setInterval(700)
        self.data_timer.timeout.connect(self.refresh)
        self.data_timer.start()
        self.vr_timer = QTimer(self)
        if on_vr_tick:
            self.vr_timer.setInterval(1000)
            self.vr_timer.timeout.connect(lambda: on_vr_tick(self))
            self.vr_timer.start()
        self.refresh()

    def build_ui(self):
        root = self.background_surface = GradientFrame()
        root.setObjectName("frame")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(1,1,1,1)
        root_layout.setSpacing(0)
        self.setCentralWidget(root)

        self.titlebar = TitleBar()
        self.titlebar.setObjectName("appBar")
        self.titlebar.setFixedHeight(56)
        bar = QHBoxLayout(self.titlebar)
        bar.setContentsMargins(20,0,0,0)
        bar.setSpacing(8)
        bar.addWidget(WatchMark())
        self.brand = label("SlimeWrist","brand")
        bar.addWidget(self.brand)
        bar.addSpacing(24)
        self.nav_group = QButtonGroup(self)
        self.nav_buttons = []
        for key,title,glyph in (("trackers","Обзор","trackers"),("settings","Настройки","settings"),("help","Справка","info")):
            button = FlatButton(title)
            button.setObjectName("topNav")
            button.setCheckable(True)
            button.setIcon(icon(glyph,SECONDARY,18))
            button.setAccessibleName(title)
            button.setToolTip(title)
            button.clicked.connect(lambda _checked,k=key:self.navigate(k))
            self.nav_group.addButton(button)
            self.nav_buttons.append((key,title,button))
            bar.addWidget(button)
        bar.addStretch(1)
        self.btn_min = WindowButton("min",self.showMinimized)
        self.btn_max = WindowButton("max",self.toggle_maximized)
        self.btn_close = WindowButton("close",self.close)
        self.caption_controls = QWidget()
        caption_layout = QHBoxLayout(self.caption_controls)
        caption_layout.setContentsMargins(0,0,0,0)
        caption_layout.setSpacing(0)
        for button in (self.btn_min,self.btn_max,self.btn_close):
            caption_layout.addWidget(button)
        self.caption_controls.setFixedSize(138,32)
        bar.addWidget(self.caption_controls,0,Qt.AlignmentFlag.AlignTop)
        root_layout.addWidget(self.titlebar)
        self.stack = QStackedWidget()
        root_layout.addWidget(self.stack,1)
        self.dashboard = QWidget()
        self.dashboard_grid = QGridLayout(self.dashboard)
        self.dashboard_grid.setContentsMargins(24,24,24,16)
        self.dashboard_grid.setSpacing(16)
        self.stack.addWidget(self.dashboard)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setObjectName("pageViewport")
        self.scroll.viewport().installEventFilter(self)
        canvas = QWidget()
        canvas.setObjectName("scrollBody")
        self.scroll.setWidget(canvas)
        outer = QHBoxLayout(canvas)
        outer.setContentsMargins(0,0,0,0)
        self.content = QWidget()
        outer.addWidget(self.content,1)
        layout = QVBoxLayout(self.content)
        layout.setContentsMargins(0,0,8,0)
        layout.setSpacing(16)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        header = QHBoxLayout()
        self.dashboard_heading=label("Обзор трекеров","heading")
        header.addWidget(self.dashboard_heading)
        header.addStretch(1)
        self.updated = label("","muted")
        header.addWidget(self.updated)
        layout.addLayout(header)
        self.subtitle = label("Температура, заряд и состояние трекеров.","muted")
        self.subtitle.hide()
        self.summary_panel = QFrame()
        self.summary_panel.setObjectName("summaryPanel")
        summary = QHBoxLayout(self.summary_panel)
        summary.setContentsMargins(8,0,8,0)
        summary.setSpacing(8)
        self.stats = [Summary(title) for title in ("На связи","Стабильно","Время сеанса")]
        for item in self.stats:
            summary.addWidget(item,1)
        self.stats[1].setToolTip("Текущая стабильность температуры. После надевания она может измениться. Не подтверждает калибровку гироскопа.")
        layout.addWidget(self.summary_panel)
        self.alert = QFrame()
        self.alert.setObjectName("notice")
        notice = QHBoxLayout(self.alert)
        notice.setContentsMargins(16,12,16,12)
        notice.setSpacing(12)
        copy = QVBoxLayout()
        copy.setSpacing(4)
        self.alert_title = label("","cardName")
        self.alert_title.setWordWrap(True)
        self.alert_text = label("","muted")
        self.alert_text.setWordWrap(True)
        copy.addWidget(self.alert_title)
        copy.addWidget(self.alert_text)
        notice.addLayout(copy,1)
        self.retry = FlatButton("Повторить")
        self.retry.clicked.connect(self.retry_connection)
        notice.addWidget(self.retry)
        layout.addWidget(self.alert)
        section = QHBoxLayout()
        self.tracker_count = label("Трекеры","section")
        section.addWidget(self.tracker_count)
        section.addStretch(1)
        self.layout_buttons = {}
        self.layout_group = QButtonGroup(self)
        for key,caption in (("tiles","Плитки"),("list","Список")):
            button = FlatButton(caption)
            button.setCheckable(True)
            button.setChecked(self.tracker_layout == key)
            button.setAccessibleName("Вид трекеров: " + caption)
            button.setObjectName("viewSwitch")
            button.clicked.connect(lambda _checked,k=key:self.set_tracker_layout(k))
            self.layout_group.addButton(button)
            self.layout_buttons[key] = button
            section.addWidget(button)
        layout.addLayout(section)
        self.grid = QGridLayout()
        self.grid.setSpacing(16)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addLayout(self.grid)
        self.empty = QFrame()
        self.empty.setObjectName("empty")
        empty_layout = QVBoxLayout(self.empty)
        empty_layout.setContentsMargins(20,24,20,24)
        self.empty_title = label("","section")
        self.empty_text = label("","muted")
        self.empty_text.setWordWrap(True)
        empty_layout.addWidget(self.empty_title)
        empty_layout.addWidget(self.empty_text)
        layout.addWidget(self.empty)

        self.actions = QFrame()
        self.actions.setObjectName("actions")
        action_layout = QVBoxLayout(self.actions)
        action_layout.setContentsMargins(16,12,16,12)
        action_layout.setSpacing(8)
        self.action_title = label("Управление трекерами","section")
        self.actions.setAccessibleName("Управление трекерами")
        action_layout.addWidget(self.action_title)
        self.button_grid = QGridLayout()
        self.button_grid.setSpacing(8)
        self.mount_label = label("КРЕПЛЕНИЕ","muted")
        self.action_separator = QFrame()
        self.action_separator.setFixedHeight(1)
        self.action_separator.setStyleSheet(f"background:{LINE};")
        self.buttons = {}
        definitions = [("full","Полный сброс","Встаньте ровно, стопы на ширине плеч."),
                       ("yaw","Горизонтальный сброс","Встаньте ровно и смотрите вперёд."),
                       ("mount","Body","Крепление тела: примите позу лыжника."),
                       ("feet","Feet","Калибровка крепления трекеров стоп."),
                       ("pause","Пауза трекинга","Приостановить или продолжить трекинг.")]
        for bid,text,tip in definitions:
            button = FlatButton(text)
            button.setIcon(icon(bid,WHITE,20 if bid in ("mount","feet") else 18))
            button.setIconSize(QSize(20,20))
            button.setMinimumHeight(48)
            button.setToolTip(tip)
            button.setObjectName("primary" if bid == "full" else "secondary")
            button.setCheckable(bid == "pause")
            button.clicked.connect(lambda _checked=False,key=bid:self.do_action(key))
            self.buttons[bid] = button
        action_layout.addLayout(self.button_grid)
        self.feedback = label("","muted")
        self.feedback.setWordWrap(True)
        action_layout.addWidget(self.feedback)
        self.action_columns = None
        self.dashboard_grid.addWidget(self.scroll,0,0)
        self.dashboard_grid.addWidget(self.actions,1,0)
        self.dashboard_grid.setRowStretch(0,1)

        self.help_page = QScrollArea()
        self.help_page.setWidgetResizable(True)
        self.help_page.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.help_page.viewport().setObjectName("pageViewport")
        help_body = QWidget()
        help_body.setObjectName("scrollBody")
        self.help_page.setWidget(help_body)
        help_box = QVBoxLayout(help_body)
        help_box.setContentsMargins(28,24,28,24)
        help_box.setSpacing(16)
        help_box.addWidget(label("Как пользоваться","heading"))
        for title,text in (("Подключение","Запустите SlimeVR Server. Для панели на запястье подключите шлем и запустите SteamVR."),
                           ("Прогрев и надевание","Первые 30 секунд — напоминание о неподвижности, не подтверждение калибровки. После надевания температура может снова измениться: это адаптация, а не новый отсчёт 20 минут. Надпись «стабильно» относится к температуре сейчас и не гарантирует отсутствие дрейфа."),
                           ("Перед игрой","После надевания дождитесь, пока температура перестанет заметно меняться. Затем встаньте ровно: полный сброс → Body в позе лыжника → Feet, если есть трекеры стоп. Эти команды не заменяют калибровку IMU."),
                           ("Во время игры","Горизонтальный сброс исправляет направление. Пауза временно приостанавливает трекинг."),
                           ("Панель на запястье","В настройках выберите руку, размер, появление и способ нажатия. Перемещение панели рукой доступно внутри VR.")):
            card = QFrame()
            card.setObjectName("settingRow")
            copy = QVBoxLayout(card)
            copy.setContentsMargins(18,16,18,16)
            copy.addWidget(label(title,"section"))
            note = label(text,"muted")
            note.setWordWrap(True)
            copy.addWidget(note)
            help_box.addWidget(card)
        help_box.addStretch(1)
        self.stack.addWidget(self.help_page)
        statusbar = QFrame()
        statusbar.setObjectName("statusbar")
        statusbar.setFixedHeight(30)
        status_layout = QHBoxLayout(statusbar)
        status_layout.setContentsMargins(20,0,20,0)
        self.status = label("","statusText")
        self.date = label("","statusText")
        status_layout.addWidget(self.status,1)
        status_layout.addWidget(self.date)
        root_layout.addWidget(statusbar)
        self.navigate("trackers")
        self.apply_density()

    def navigate(self, key):
        if key == "settings":
            self.open_settings()
            return
        self.stack.setCurrentWidget(self.dashboard if key == "trackers" else self.help_page)
        for page, _text, button in self.nav_buttons:
            button.setChecked(page == key)

    def set_tracker_layout(self, mode):
        if mode not in ("tiles","list") or mode == self.tracker_layout:
            return
        cfg = self.panel.cfg
        previous = cfg.get("desktop_layout","tiles")
        cfg.data["desktop_layout"] = mode
        try:
            cfg.save()
        except OSError as exc:
            cfg.data["desktop_layout"] = previous
            self.layout_buttons[self.tracker_layout].setChecked(True)
            self.feedback.setText("Не удалось сохранить вид трекеров. " + str(exc))
            self.feedback_until = time.monotonic() + 5
            self.feedback.show()
            return
        self.tracker_layout = mode
        for card in self.cards.values():
            self.grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards.clear()
        self.cards_key = None
        self.update_cards(self._rows)

    def toggle_maximized(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "btn_max"):
            text = "Восстановить" if self.isMaximized() else "Развернуть"
            self.btn_max.setToolTip(text)
            self.btn_max.setAccessibleName(text)
            self.btn_max.update()

    def nativeEvent(self, event_type, message):
        chrome = getattr(self, "_chrome", None)
        if chrome is not None:
            handled, result = chrome.handle(message)
            if handled:
                return True, result
        return super().nativeEvent(event_type, message)

    def set_vr_active(self, active):
        interval = 11 if active else 1000
        if self.vr_timer.interval() != interval:
            self.vr_timer.setInterval(interval)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "grid"):
            if hasattr(self, "action_title"):
                self.apply_density()

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.Resize and hasattr(self, "buttons")
                and watched is self.scroll.viewport()):
            # Reflow only when a column threshold changes. Do not wait for the
            # data timer, rebuild the model or repolish cards while resizing.
            self.update_cards(self._rows)
        return super().eventFilter(watched, event)

    def apply_density(self):
        narrow = self.width() < 820
        for key,title,button in self.nav_buttons:
            button.setText("" if narrow else title)
            button.setFixedWidth(42 if narrow else 112)
        # A stable bottom command bar at every size; only buttons wrap.
        self.dashboard_grid.setColumnStretch(0,1)
        compact = self.height() < 660
        self.summary_panel.setVisible(self.height() >= 700)
        self.updated.setVisible(self.width() >= 1000)
        self.dashboard_grid.setContentsMargins(24,16 if self.height()<700 else 24,24,16)
        for card in self.cards.values():card.set_dense(2 if self.height()<600 else 1 if self.height()<700 else 0)
        set_style(self.dashboard_heading,f"font-size:{22 if self.height()<600 else 28}px; font-weight:600;")
        self.content.layout().setSpacing(8 if self.height()<600 else 16)
        self.alert.setVisible(getattr(self,"_notice_requested",True) and (not self._rows or self.height()>=600))
        self.action_title.setVisible(self.height()>=600)
        for button in self.buttons.values():button.setMinimumHeight(44 if self.height()<600 else 48)
        self.mount_label.setVisible(False)
        self.action_separator.setVisible(False)
        self.alert_text.setVisible(not compact)
        self.alert.setToolTip(self.alert_text.text())
        self.feedback.setVisible(getattr(self,"feedback_active",False))
        wide = self.width() >= 1100
        if self.action_columns != wide:
            while self.button_grid.count():self.button_grid.takeAt(0)
            for column in range(8):
                self.button_grid.setColumnStretch(column,1 if column<8 else 0)
                self.button_grid.setColumnMinimumWidth(column,0)
            if wide:
                for key,col,span in (("full",0,2),("yaw",2,2),("mount",4,1),("feet",5,1),("pause",6,2)):
                    self.button_grid.addWidget(self.buttons[key],0,col,1,span)
            else:
                self.button_grid.addWidget(self.buttons['full'],0,0,1,4)
                self.button_grid.addWidget(self.buttons['yaw'],0,4,1,4)
                self.button_grid.addWidget(self.buttons['mount'],1,0,1,2)
                self.button_grid.addWidget(self.buttons['feet'],1,2,1,2)
                self.button_grid.addWidget(self.buttons['pause'],1,4,1,4)
            self.action_columns = wide

    def open_settings(self):
        if self.settings_dialog is None:
            self.settings_dialog = Settings(self.panel, self.config_changed, self)
            self.stack.addWidget(self.settings_dialog)
        else:
            self.settings_dialog.rebuild()
        self.stack.setCurrentWidget(self.settings_dialog)
        for page, _text, button in self.nav_buttons:
            button.setChecked(page == "settings")

    def config_changed(self):
        self.panel.apply_config()
        if self.on_config:
            self.on_config()
        self.refresh()

    def retry_connection(self):
        self.panel.client.reconnect()
        self.feedback.setText("Подключаемся к SlimeVR…")
        self.feedback_until = time.monotonic() + 5

    def do_action(self, bid):
        if not self.buttons[bid].isEnabled():
            return
        try:
            self.panel._do(bid, hide_cb=lambda: None)
            self.panel.urgent = True
            self.feedback.setText("Команда отправлена в SlimeVR")
        except Exception as exc:
            self.feedback.setText(f"Команда не выполнена. {exc}")
        self.feedback_until = time.monotonic() + 5
        self.refresh()

    def update_cards(self, rows):
        if self._layout_busy:
            return
        self._layout_busy = True
        try:
            self._update_cards(rows)
        finally:
            self._layout_busy = False

    def _update_cards(self, rows):
        available = self.scroll.viewport().width() - 8
        tiles = self.tracker_layout == "tiles"
        columns = (max(1,min(4,(available+16)//264)) if tiles else
                   max(1,min(2,(max(560,available)+6)//740)))
        key = (columns, tuple(row.t.key for row in rows), self.tracker_layout)
        if key != self.cards_key:
            valid = {row.t.key for row in rows}
            for tracker_key in list(self.cards):
                if tracker_key not in valid:
                    self.cards.pop(tracker_key).deleteLater()
            while self.grid.count():
                self.grid.takeAt(0)
            for column in range(4):
                self.grid.setColumnStretch(column, int(column < columns))
                self.grid.setColumnMinimumWidth(column, 0)
            for index, row in enumerate(rows):
                card = self.cards.get(row.t.key)
                if card is None:
                    card = self.cards[row.t.key] = Card(row, tiles=tiles)
                self.grid.addWidget(card, index // columns, index % columns)
            self.cards_key = key
        for row in rows:
            self.cards[row.t.key].set_dense(2 if self.height()<600 else 1 if self.height()<700 else 0)
            self.cards[row.t.key].update_row(row, self.panel.cfg.get("low_battery", 20))

    def refresh(self):
        if self.cfg_reload():
            self.panel.apply_config()
            if self.on_config:
                self.on_config()
        self.refresh_backdrop()
        now = time.time()
        trackers, connected, paused, reset = self.panel.client.snapshot()
        rows, warnings = self.panel.model.build(trackers, now)
        self._rows = rows
        online = sum(row.state != "нет связи" for row in rows)
        ready = sum(row.ready for row in rows)
        from .model import duration_text
        total=self.panel.model.total_online_seconds
        complete = bool(connected and rows and ready == len(rows))
        self.stats[0].update_value(f"{online} / {len(rows)}" if rows else "0", "трекеров на связи" if rows else "трекеров пока нет")
        self.stats[1].update_value(f"{ready} / {len(rows)}" if rows else "—", "температура стабильна" if complete else "ожидание трекеров" if not rows else "температура стабильна сейчас")
        self.stats[2].update_value(duration_text(total) if online or total else "—", "Время, пока хотя бы один трекер на связи")
        history = getattr(self.panel, 'event_history', ())
        history_text = '' if not history else "\nПоследние действия: " + " · ".join(f"{time.strftime('%H:%M:%S', time.localtime(ts))} {kind}" for ts, kind in history[-4:])
        self.stats[2].setToolTip("Время сеанса с запуска SlimeWrist: идёт, пока на связи хотя бы один физический трекер. Одновременная работа нескольких трекеров считается один раз. Когда все отключены, отсчёт стоит; при переподключении продолжается." + history_text)
        if not connected:
            status, title, detail, color = "Нет соединения", "SlimeVR недоступен", "Запустите SlimeVR Server. Подключение восстановится автоматически.", RED
        elif not rows:
            status, title, detail, color = "SlimeVR подключён", "Можно включать трекеры", "Положите их на ровную поверхность. После обнаружения начнётся отсчёт прогрева.", MUTED
        elif warnings:
            status, title, detail, color = "Требуется внимание", "Проверьте трекеры", "\n".join(text for _color, text in warnings[:2]), AMBER
            if len(warnings) > 2:
                detail += f"\nЕщё предупреждений: {len(warnings) - 2}. Проверьте строки трекеров."
        elif paused:
            status, title, detail, color = "Трекинг на паузе", "Передача движений приостановлена", "Нажмите «Продолжить трекинг», когда будете готовы.", AMBER
        elif complete:
            status, title, detail, color = "Температура стабильна", "Температура трекеров стабильна сейчас", "После надевания проверьте её ещё раз: тело может дополнительно нагреть датчики. Это не сигнал завершения калибровки гироскопа.", GREEN
        else:
            status, title, detail, color = "Стабилизация температуры", "Подготовка трекеров", "Начальный прогрев и изменение температуры после надевания — разные этапы. Повторный отсчёт 20 минут не запускается.", AMBER
        if self.panel.cfg.error:
            title, detail, color = "Проверьте настройки", self.panel.cfg.error, RED
        self.status.setText("●  " + status)
        set_style(self.status, f"color:{color};")
        self.alert_title.setText(title)
        set_style(self.alert_title, f"color:{color}; font-size:15px;")
        self.alert_text.setText(detail)
        self.retry.setVisible(not connected)
        self.empty.setVisible(not rows)
        self.tracker_count.setText(f"Трекеры · {len(rows)}" if rows else "Трекеры")
        self._notice_requested = bool(warnings) or not connected or not rows
        self.empty_title.setText("Ждём подключения" if not connected else "Трекеры появятся здесь")
        self.empty_text.setText("После запуска сервера включите трекеры SlimeVR." if not connected else "Проверьте питание трекеров и подключение к той же сети Wi-Fi.")
        self.update_cards(rows)
        resetting = bool(reset and reset[1] > now)
        for bid, button in self.buttons.items():
            button.setEnabled(bool(connected and online and (not resetting or bid == "pause")))
        self.buttons["pause"].setEnabled(bool(connected and online and paused is not None))
        self.buttons["pause"].setChecked(paused is True)
        self.buttons["pause"].setText("Продолжить трекинг" if paused else "Пауза трекинга")
        if getattr(self, "_pause_icon_state", None) != bool(paused):
            self.buttons["pause"].setIcon(icon("play" if paused else "pause", WHITE, 18))
            self._pause_icon_state = bool(paused)
        if resetting:
            self.feedback.setText(f"Сброс через {max(1, int(reset[1] - now + 0.99))} с. Сохраняйте нужную позу.")
        elif time.monotonic() > self.feedback_until:
            self.feedback.setText("Перед сбросом примите нужную позу. Подсказки доступны при наведении на кнопки.")
        self.date.setText(time.strftime("%H:%M  ·  %d.%m.%Y", time.localtime(now)))
        self.updated.setText("Обновлено " + time.strftime("%H:%M:%S", time.localtime(now)))
        self.feedback_active = resetting or time.monotonic() < self.feedback_until
        self.apply_density()
        # The VR loop owns rendering/uploads; do not redraw a hidden/unconnected
        # wrist panel from the desktop data timer as well.
        if self.on_image and not self.on_vr_tick:
            self.on_image(self.panel.draw(compose=False))

    def refresh_backdrop(self):
        dynamic=self.panel.cfg.get("desktop_background","soft")=="soft"
        chrome=getattr(self,"_chrome",None)
        if (dynamic and chrome and chrome.enabled and self.isVisible() and not self.isMinimized()
                and not self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)):
            from ctypes import wintypes as W
            import ctypes as C
            bounds=W.RECT()
            if chrome.api.GetWindowRect(chrome.hwnd,C.byref(bounds)):
                rect=(bounds.left,bounds.top,bounds.right,bounds.bottom)
                if self._backdrop_sampler is None:
                    self._backdrop_sampler=BackdropSampler(notify=lambda:chrome.api.PostMessageW(chrome.hwnd,0x8427,0,0))
                result=self._backdrop_sampler.take(rect)
                if result is not None:self._backdrop_rgb=result[1]
                self._backdrop_sampler.request(chrome.hwnd,rect,self.panel.cfg.get("desktop_sampling","balanced"))
                if not self.backdrop_timer.isActive():self.backdrop_timer.start()
        else:
            if hasattr(self,"backdrop_timer"):self.backdrop_timer.stop()
            if self._backdrop_sampler is not None:self._backdrop_sampler.pause()
        # Keep a single sampler for this window's lifetime. Switching modes must
        # never create another thread if a third-party render is still blocked.
        self.background_surface.set_tint(self._backdrop_rgb if dynamic else None)

    def closeEvent(self, event):
        self.backdrop_timer.stop()
        self.background_surface.close_renderer()
        if self._backdrop_sampler is not None:self._backdrop_sampler.close()
        self.data_timer.stop()
        self.vr_timer.stop()
        if self.settings_dialog is not None:
            self.settings_dialog.close()
        super().closeEvent(event)

    def showEvent(self,event):
        super().showEvent(event)
        if hasattr(self,"_chrome"):
            self._chrome.install()
            self.refresh_backdrop()

    def hideEvent(self,event):
        if hasattr(self,"backdrop_timer"):self.backdrop_timer.stop()
        if getattr(self,"_backdrop_sampler",None) is not None:self._backdrop_sampler.pause()
        super().hideEvent(event)

    def moveEvent(self,event):
        super().moveEvent(event)
        if hasattr(self,"_chrome"):self.refresh_backdrop()


def run(panel, cfg_reload, on_image=None, on_vr_tick=None, on_config=None):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("SlimeWrist")
    font = QFont("Segoe UI")
    font.setPixelSize(14)
    app.setFont(font)
    app.setQuitOnLastWindowClosed(True)
    window = Window(panel, cfg_reload, on_image, on_vr_tick, on_config)
    window.show()
    app.exec()
