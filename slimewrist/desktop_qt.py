"""Стабильное desktop-окно SlimeWrist на Qt."""
import os
import sys
import threading
import time

from PySide6.QtCore import QEvent, QRect, QTimer, Qt
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QMainWindow, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

BG = "#0c0b14"
SURFACE = "#15141f"
SURFACE_2 = "#1d1b2b"
LINE = "#2a2840"
TEXT = "#ecebf5"
MUTED = "#aaa7bf"
FAINT = "#8d8aa8"
PURPLE = "#8b5cf6"
GREEN = "#34d399"
AMBER = "#fbbf24"
RED = "#f87171"

STYLE = f"""
QMainWindow, QWidget {{ background:{BG}; color:{TEXT}; font-family:'Segoe UI'; }}
QLabel {{ background:transparent; }}
QFrame#titlebar {{ background:#161321; border-bottom:1px solid {LINE}; }}
QLabel#windowTitle {{ color:{MUTED}; font-size:10px; }}
QPushButton#windowButton {{ background:transparent; border:0; color:{MUTED}; font-size:13px; }}
QPushButton#windowButton:hover {{ background:#332b49; color:{TEXT}; }}
QPushButton#windowClose:hover {{ background:#c42b3c; color:white; }}
QFrame#summary, QFrame#card, QFrame#surface {{ background:{SURFACE}; border:1px solid {LINE}; border-radius:12px; }}
QFrame#summary {{ border-top:1px solid {LINE}; }}
QLabel#brand {{ color:{PURPLE}; font-size:11px; font-weight:700; letter-spacing:1px; }}
QLabel#title {{ color:{TEXT}; font-size:25px; font-weight:700; }}
QLabel#muted {{ color:{MUTED}; font-size:13px; }} QLabel#faint {{ color:{FAINT}; font-size:13px; }}
QLabel#value {{ color:{TEXT}; font-size:30px; font-weight:700; }}
QLabel#cardName {{ color:{TEXT}; font-size:14px; font-weight:700; }}
QLabel#cardValue {{ color:{TEXT}; font-size:15px; font-weight:700; }}
QLabel#badge {{ background:#2b2540; border-radius:5px; padding:4px 8px; font-size:11px; font-weight:700; }}
QProgressBar {{ background:#302b45; border:0; border-radius:3px; height:6px; }}
QProgressBar::chunk {{ background:{GREEN}; border-radius:3px; }}
QPushButton#action, QPushButton#secondary {{ border:1px solid {LINE}; border-radius:8px; padding:10px 12px; font-weight:600; outline:0; }}
QPushButton#action {{ background:#302647; color:{TEXT}; }} QPushButton#action:hover {{ background:#40345f; }}
QPushButton#secondary {{ background:#242536; color:{MUTED}; }} QPushButton#secondary:hover {{ background:#332b49; color:{TEXT}; }}
"""


def label(text="", name=None):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    return w


class Card(QFrame):
    def __init__(self, row):
        super().__init__(); self.setObjectName("card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed); self.setMinimumHeight(158)
        box = QVBoxLayout(self); box.setContentsMargins(14, 12, 14, 12); box.setSpacing(7)
        top = QHBoxLayout(); self.dot = label("●"); self.name = label(row.name, "cardName"); self.badge = label("", "badge")
        top.addWidget(self.dot); top.addWidget(self.name); top.addStretch(1); top.addWidget(self.badge); box.addLayout(top)
        values = QHBoxLayout(); left = QVBoxLayout(); right = QVBoxLayout()
        left.addWidget(label("ТЕМПЕРАТУРА", "faint")); self.temp = label("—", "cardValue"); left.addWidget(self.temp)
        right.addWidget(label("ЗАРЯД", "faint")); self.battery = label("—", "cardValue"); right.addWidget(self.battery)
        values.addLayout(left); values.addSpacing(28); values.addLayout(right); values.addStretch(1); box.addLayout(values)
        self.bar = QProgressBar(); self.bar.setTextVisible(False); box.addWidget(self.bar)
        self.uptime = label("", "muted"); box.addWidget(self.uptime); self.update_row(row)

    def update_row(self, row):
        color = {"green":GREEN, "amber":AMBER, "red":RED, "blue":"#75e6f4"}.get(row.color, MUTED)
        self.dot.setStyleSheet(f"color:{color};"); self.badge.setText(row.state or "нет данных"); self.badge.setStyleSheet(f"color:{color};")
        self.temp.setText(row.temp_txt or "—"); battery = row.t.battery; self.battery.setText(f"{battery} %" if battery is not None else "—")
        self.bar.setValue(max(0, min(100, int(battery or 0))))
        chunk = GREEN if battery is None or battery > 40 else AMBER if battery > 20 else RED
        self.bar.setStyleSheet(f"QProgressBar::chunk {{ background:{chunk}; border-radius:3px; }}")
        self.uptime.setText(f"в сети {row.online_min} мин" if row.online_min else "только что подключён")


class Window(QMainWindow):
    def __init__(self, panel, cfg_reload, on_image=None, on_vr_tick=None, on_config=None):
        super().__init__(); self.panel = panel; self.cfg_reload = cfg_reload; self.on_image = on_image; self.on_vr_tick = on_vr_tick; self.on_config = on_config
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self._drag_offset = None; self._resizing = None; self._cursor_set = False; self._normal_geometry = None; self._maximized = False
        self.setWindowTitle("SlimeWrist — панель на запястье"); icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "slimewrist.ico")
        if os.path.isfile(icon): self.setWindowIcon(QIcon(icon))
        self.setMinimumSize(780, 620); self.resize(1120, 780); self.setStyleSheet(STYLE); self.cards = {}; self.cards_key = None; self.cols = 0
        QApplication.instance().installEventFilter(self)
        self._resize_timer = QTimer(self); self._resize_timer.setSingleShot(True); self._resize_timer.setInterval(160); self._resize_timer.timeout.connect(self.relayout)
        self.build_ui(); self.data_timer = QTimer(self); self.data_timer.setInterval(700); self.data_timer.timeout.connect(self.refresh); self.data_timer.start()
        if on_vr_tick:
            self.vr_timer = QTimer(self); self.vr_timer.setInterval(11); self.vr_timer.timeout.connect(lambda: on_vr_tick(self)); self.vr_timer.start()
        self.refresh()

    def build_ui(self):
        root = QWidget(); self.setCentralWidget(root); outer = QVBoxLayout(root); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        titlebar = QFrame(); titlebar.setObjectName("titlebar"); titlebar.setFixedHeight(36); title_layout = QHBoxLayout(titlebar); title_layout.setContentsMargins(12, 0, 0, 0); title_layout.setSpacing(8)
        icon = QLabel(); icon.setPixmap(self.windowIcon().pixmap(18, 18)); title_layout.addWidget(icon); title_layout.addWidget(label("SlimeWrist — панель на запястье", "windowTitle")); title_layout.addStretch(1)
        for text, slot, obj in (("—", self.showMinimized, "windowButton"), ("□", self.toggle_max, "windowButton"), ("×", self.close, "windowClose")):
            button = QPushButton(text); button.setObjectName(obj); button.setFixedSize(46, 36); button.clicked.connect(slot); title_layout.addWidget(button)
        titlebar.installEventFilter(self); outer.addWidget(titlebar)
        content = QWidget(); content.setMaximumWidth(1200); content_layout = QVBoxLayout(content); content_layout.setContentsMargins(26, 22, 26, 20); content_layout.setSpacing(14); outer.addWidget(content, 1, Qt.AlignmentFlag.AlignHCenter)
        outer = content_layout
        hero = QHBoxLayout(); brand = QVBoxLayout(); brand.addWidget(label("SLIMEWRIST", "brand")); brand.addWidget(label("Панель состояния трекеров", "title")); self.date = label("", "muted"); brand.addWidget(self.date); hero.addLayout(brand); hero.addStretch(1)
        self.status = label("", "badge"); self.status.setMinimumWidth(230); self.status.setMaximumHeight(38); self.status.setAlignment(Qt.AlignmentFlag.AlignCenter); hero.addWidget(self.status); outer.addLayout(hero)
        self.summary = QGridLayout(); self.summary.setSpacing(12); outer.addLayout(self.summary); self.summary.setColumnStretch(0, 1); self.summary.setColumnStretch(1, 1); self.summary.setColumnStretch(2, 1); self.stats = []
        for title, accent in (("ТРЕКЕРЫ", PURPLE), ("ГОТОВНОСТЬ", GREEN), ("ВРЕМЯ В СЕТИ", "#75e6f4")):
            box = QFrame(); box.setObjectName("summary"); layout = QVBoxLayout(box); layout.setContentsMargins(16, 12, 16, 12); layout.addWidget(label(title, "muted")); value = label("—", "value"); hint = label("", "faint"); layout.addWidget(value); layout.addWidget(hint); self.stats.append((value, hint)); self.summary.addWidget(box, 0, len(self.stats)-1)
        self.alert = QFrame(); self.alert.setObjectName("surface"); self.alert.setMinimumHeight(42); self.alert.setMaximumHeight(42); alert_layout = QHBoxLayout(self.alert); alert_layout.setContentsMargins(14, 6, 10, 6); self.alert_text = label("", "muted"); alert_layout.addWidget(self.alert_text); alert_layout.addStretch(1); self.retry = QPushButton("Повторить"); self.retry.setObjectName("secondary"); self.retry.setFixedHeight(30); self.retry.clicked.connect(self.retry_connection); alert_layout.addWidget(self.retry); outer.addWidget(self.alert); head = QHBoxLayout(); head.addWidget(label("ТРЕКЕРЫ", "muted")); self.updated = label("", "faint"); head.addStretch(1); head.addWidget(self.updated); outer.addLayout(head)
        self.grid = QGridLayout(); self.grid.setSpacing(12); outer.addLayout(self.grid, 1)
        actions = QFrame(); actions.setObjectName("surface"); act = QHBoxLayout(actions); act.setContentsMargins(12, 10, 12, 10); act.setSpacing(8)
        for bid, text, accent in (("full", "↻  Полный сброс", True), ("yaw", "↔  Сброс поворота", True), ("mount", "▣  Крепление тела", True), ("feet", "◉  Крепление ступней", True), ("pause", "Ⅱ  Пауза трекинга", False)):
            button = QPushButton(text); button.setObjectName("action" if accent else "secondary"); button.clicked.connect(lambda _=False, x=bid: self.do_action(x)); act.addWidget(button, 1)
        actions.setMinimumHeight(72); actions.setMaximumHeight(72); outer.addWidget(actions)

    def toggle_max(self):
        if self._maximized:
            self._maximized = False
            if self._normal_geometry:
                self.setGeometry(self._normal_geometry)
            return
        self._normal_geometry = self.geometry(); self._maximized = True
        screen = self.screen() or QApplication.primaryScreen()
        self.setGeometry(screen.availableGeometry())

    def _edges_at(self, pos):
        if self._maximized or not self.isVisible(): return Qt.Edge(0)
        p = self.mapFromGlobal(pos); r = self.rect(); edge = 6; edges = Qt.Edge(0)
        if p.y() < 36: return Qt.Edge(0)
        if p.x() < edge: edges |= Qt.Edge.LeftEdge
        if p.x() >= r.width() - edge: edges |= Qt.Edge.RightEdge
        if p.y() >= r.height() - edge: edges |= Qt.Edge.BottomEdge
        return edges

    def _cursor_for(self, edges):
        if edges in (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge): return Qt.CursorShape.SizeFDiagCursor
        if edges in (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.Edge.LeftEdge | Qt.Edge.BottomEdge): return Qt.CursorShape.SizeBDiagCursor
        return Qt.CursorShape.SizeHorCursor if edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge) else Qt.CursorShape.SizeVerCursor

    def eventFilter(self, obj, event):
        if obj is self and event.type() in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.HoverMove):
            edges = self._edges_at(QCursor.pos())
            if edges:
                if not self._cursor_set: QApplication.setOverrideCursor(self._cursor_for(edges)); self._cursor_set = True
                else: QApplication.changeOverrideCursor(self._cursor_for(edges))
                if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                    self._resizing = (edges, QCursor.pos(), self.geometry()); self.grabMouse(); return True
            elif self._cursor_set:
                QApplication.restoreOverrideCursor(); self._cursor_set = False
        if self._resizing:
            if event.type() == QEvent.Type.MouseMove:
                edges, start, geometry = self._resizing; dx = QCursor.pos().x() - start.x(); dy = QCursor.pos().y() - start.y(); rect = QRect(geometry)
                if edges & Qt.Edge.LeftEdge: rect.setLeft(min(geometry.left() + dx, geometry.right() - self.minimumWidth()))
                if edges & Qt.Edge.RightEdge: rect.setRight(max(geometry.right() + dx, geometry.left() + self.minimumWidth()))
                if edges & Qt.Edge.BottomEdge: rect.setBottom(max(geometry.bottom() + dy, geometry.top() + self.minimumHeight()))
                self.setGeometry(rect); return True
            if event.type() == QEvent.Type.MouseButtonRelease:
                self._resizing = None; self.releaseMouse(); return True
        if isinstance(obj, QFrame) and obj.objectName() == "titlebar":
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                # Передаём перемещение Windows: работают Aero Snap и правильное
                # восстановление размера при перетаскивании развёрнутого окна.
                handle = self.windowHandle()
                if handle is not None and handle.startSystemMove():
                    return True
            if event.type() == QEvent.Type.MouseButtonDblClick: self.toggle_max(); return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event); self._resize_timer.start()

    def relayout(self):
        self.cols = 2 if self.width() < 900 else 3 if self.width() < 1250 else 4
        self.rebuild_cards(getattr(self, "last_rows", []))

    def rebuild_cards(self, rows):
        while self.grid.count():
            item = self.grid.takeAt(0); widget = item.widget()
            if widget: widget.deleteLater()
        self.cards.clear()
        for i, row in enumerate(rows):
            card = Card(row); key = getattr(row.t, "key", row.name); self.cards[key] = card; self.grid.addWidget(card, i // max(1, self.cols), i % max(1, self.cols))

    def do_action(self, bid):
        try: self.panel._do(bid, hide_cb=lambda: None); self.panel.urgent = True; self.refresh()
        except Exception as exc: print(f"Не удалось выполнить «{bid}»: {exc}")

    def retry_connection(self):
        client = self.panel.client
        try:
            if not client.is_alive():
                client._quit.clear()
                threading.Thread(target=client.run, daemon=True, name="SlimeVR-retry").start()
            elif client._ws is not None:
                client._ws.close()
        except Exception as exc:
            print(f"Не удалось переподключиться к SlimeVR: {exc}")

    def refresh(self):
        if self.cfg_reload():
            self.panel.last_key = None
            if self.on_config:
                self.on_config()
        now = time.time(); trackers, connected, _paused, _reset = self.panel.client.snapshot(); rows, warns = self.panel.model.build(trackers, now); self.last_rows = rows
        cols = 2 if self.width() < 900 else 3 if self.width() < 1250 else 4; key = (cols, tuple((getattr(r.t, "key", r.name), r.name) for r in rows))
        if key != self.cards_key: self.cols = cols; self.rebuild_cards(rows); self.cards_key = key
        for row in rows:
            card = self.cards.get(getattr(row.t, "key", row.name))
            if card: card.update_row(row)
        online = sum(r.state != "нет связи" for r in rows); ready = sum(getattr(r, "ready", False) for r in rows); mins = min((r.online_min for r in rows if r.state != "нет связи"), default=0)
        good = bool(rows and ready == len(rows)); self.status.setText(f"●  онлайн {online}/{len(rows)} · готовы {ready}/{len(rows)}"); self.status.setStyleSheet(f"color:{GREEN if good else AMBER}; background:{'#173b2a' if good else '#3b3020'}; border-radius:7px; padding:8px;")
        self.stats[0][0].setText(str(len(rows))); self.stats[0][1].setText(f"{online} подключены" if rows else "ожидание данных"); self.stats[1][0].setText(f"{ready}/{len(rows)}" if rows else "—"); self.stats[1][1].setText("можно пользоваться" if good else "идёт подготовка"); self.stats[2][0].setText(f"{mins} мин" if rows else "—"); self.stats[2][1].setText("самый новый трекер" if rows else "нет активных трекеров")
        message = "Нет связи со SlimeVR" if not connected else warns[0][1] if warns else "Система готова к работе"; color = RED if not connected else AMBER if warns else GREEN; self.alert_text.setText(message); self.alert.setStyleSheet(f"background:{'#241923' if not connected else '#282219' if warns else '#17251f'}; border:1px solid {color}; border-radius:8px;"); self.retry.setVisible(not connected)
        local = time.localtime(now); self.date.setText(f"{time.strftime('%H:%M', local)}  ·  {time.strftime('%d.%m.%Y', local)}"); self.updated.setText(f"обновлено {time.strftime('%H:%M:%S', local)}")
        if self.on_image: self.on_image(self.panel.draw(force=False, compose=False))


def run(panel, cfg_reload, on_image=None, on_vr_tick=None, on_config=None):
    app = QApplication.instance() or QApplication(sys.argv); app.setApplicationName("SlimeWrist"); app.setQuitOnLastWindowClosed(True)
    Window(panel, cfg_reload, on_image, on_vr_tick, on_config).show(); app.exec()
