# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The main window: sidebar, window strip, the three pages, size handling and data refresh."""

import os
import sys
import time

from PySide6.QtCore import QEasingCurve, QEvent, Qt, QTimer, QUrl, QVariantAnimation
from PySide6.QtGui import (
    QDesktopServices,
    QIcon,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QMenu,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..backdrop_color import BackdropSampler
from ..desktop_surface import GradientFrame
from ..i18n import tr
from ..windows_frame import WindowsFrame
from . import common, window_state
from .common import HERE, INK, Size, css, drop_focus, text_font, ui_qfont
from .help import HelpPage
from .overview import Overview
from .settings import SettingsPage
from .shell import Sidebar, TopStrip, UpdateCard
from .style import CARD, S

# ---------------------------------------------------------------- window

WINDOW_QSS = f"""
QPushButton:focus, QAbstractButton:focus {{ outline: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {css('#FFFFFF', 36)}; border-radius: 3px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {css('#FFFFFF', 66)}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {theme.POPUP}; color: {INK}; border: 1px solid {theme.BORDER}; padding: 6px 8px; }}
QSpinBox {{ background: {css('#000000', 61)}; color: {INK}; border: 1px solid transparent; border-radius: 22px;
           padding: 0 18px; font-size: 15px; }}
QSpinBox:focus {{ border-color: {theme.ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
"""


class Window(QMainWindow):
    def __init__(self, panel, cfg_reload, on_image=None, on_vr_tick=None, on_config=None):
        super().__init__()
        self.panel, self.cfg_reload = panel, cfg_reload
        panel.restart_cb = self.restart_app  # «Перезапустить» on the VR language page
        self.on_image, self.on_vr_tick, self.on_config = on_image, on_vr_tick, on_config
        self._backdrop_sampler = self._backdrop_rgb = None
        self.link = "connecting"
        self.connecting_until = 0.0
        self._last = ((), False, None, None)  # rows, connected, paused, reset
        self.setWindowTitle("SlimeWrist")
        self.setWindowIcon(QIcon(os.path.join(HERE, "slimewrist.ico")))
        self._quitting = False  # «Выйти» or an update restart: close for real, not to the tray
        self._tray_told = False
        self._was_maximized = False
        self.tray = None  # made by run(): tests and snapshots stay out of the tray
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setMinimumSize(640, 480)
        self.resize(1440, 900)
        self.setStyleSheet(WINDOW_QSS)
        self._build()
        self._chrome = WindowsFrame(self)
        self._chrome.install()

        self.backdrop_timer = QTimer(self)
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

    def _build(self):
        root = self.background_surface = GradientFrame()
        root.setObjectName("frame")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(0)
        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self.navigate)
        self.sidebar.status.clicked.connect(self._status_clicked)
        lay.addWidget(self.sidebar)
        column = QWidget()
        col = QVBoxLayout(column)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(TopStrip(self))
        self.stack = QStackedWidget()
        self.overview = Overview(self)
        self.sidebar.devices.picked.connect(self.overview.pick_dev)  # 2.0: headset or controller
        self.settings = SettingsPage(self)
        self.help = HelpPage()
        for page in (self.overview, self.settings, self.help):
            self.stack.addWidget(page)
        col.addWidget(self.stack, 1)
        lay.addWidget(column, 1)
        self.sidebar.set_current("trackers")
        self._setup_updates()

    # navigation and commands
    def navigate(self, key):
        page = {"trackers": self.overview, "settings": self.settings, "help": self.help}[key]
        if page is self.settings:
            self.settings.rebuild()
        self.stack.setCurrentWidget(page)
        self.sidebar.set_current(key)

    def _status_clicked(self):
        if self.link != "ok":
            self.retry_connection()

    def set_tracker_layout(self, mode):
        cfg = self.panel.cfg
        if cfg.data.get("desktop_layout") == mode:
            return
        cfg.data["desktop_layout"] = mode
        try:
            cfg.save()
        except OSError:
            return
        self.config_changed()

    def set_tile_size(self, size):
        """2.0: «S | M | L» next to «Список | Плитки»."""
        cfg = self.panel.cfg
        if cfg.data.get("tile_size") == size:
            return
        cfg.data["tile_size"] = size
        try:
            cfg.save()
        except OSError:
            return
        self.config_changed()

    def config_changed(self):
        self._apply_tray()
        self.panel.apply_config()
        if self.on_config:
            self.on_config()
        self.refresh()

    def retry_connection(self):
        self.panel.client.reconnect()
        self.connecting_until = time.monotonic() + 3
        if self.link == "ok":
            self.overview.say(tr("Переподключение к SlimeVR…"), "info", 2)
        self.refresh(data=False)

    def do_action(self, bid):
        try:
            self.panel.do_command(bid, hide_cb=lambda: None)
            self.panel.urgent = True
        except Exception as exc:
            self.overview.say(tr("Команда не выполнена. {e}", e=exc), "bad", 5)
            self.refresh(data=False)
            return
        # no notice for a pressed button: the button itself shows the countdown or new state
        self.refresh()

    def toggle_maximized(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    # size handling
    def size_info(self):
        return Size(self.width(), self.height())

    def apply_size(self):
        s = self.size_info()
        self.sidebar.set_compact(s.w < 1200)
        self.settings.apply_size(s)
        self.help.apply_size(s)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "overview"):
            self.apply_size()
            self.refresh(data=False)
            # settle the new layout now, before this frame is drawn: otherwise the page shows
            # one frame of the old layout squeezed into the new size, then jumps
            self.centralWidget().layout().activate()
            card = getattr(self.sidebar, "update_card", None)
            if card is not None and card.isVisible():
                self._move_update_card()  # stays in the corner while the window is resized

    # ---- tray: like SlimeVR, the window hides there and the VR panel keeps running ----

    def _make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(self.windowIcon(), self)
        tray.setToolTip("SlimeWrist")
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: {css(CARD)}; color: {css(INK)}; border: 1px solid {css('#FFFFFF', 30)};"
            " border-radius: 8px; padding: 4px; }"
            " QMenu::item { padding: 6px 20px; border-radius: 4px; }"
            f" QMenu::item:selected {{ background: {css('#FFFFFF', 20)}; }}"
            f" QMenu::separator {{ height: 1px; background: {css('#FFFFFF', 26)}; margin: 4px 8px; }}"
        )
        menu.addAction(tr("Открыть SlimeWrist"), self.show_from_tray)
        menu.addSeparator()
        menu.addAction(tr("Выйти"), self.quit_app)
        tray.setContextMenu(menu)
        tray.activated.connect(self._tray_clicked)
        self._tray_menu = menu
        tray.setVisible(bool(self.panel.cfg.get("tray", True)))
        return tray

    def tray_on(self):
        return self.tray is not None and bool(self.panel.cfg.get("tray", True))

    def _apply_tray(self):
        if self.tray is not None:
            self.tray.setVisible(self.tray_on())

    def _tray_clicked(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_from_tray()

    def hide_to_tray(self):
        if not self.isVisible():
            return
        self._was_maximized = self.isMaximized()
        self.save_place()
        self.hide()
        cfg = self.panel.cfg
        if not self._tray_told and not cfg.get("tray_told", False) and self.tray is not None:
            self._tray_told = True  # once ever: where the window went (kept in config.json)
            try:
                cfg.data["tray_told"] = True
                cfg.save()
            except (AttributeError, OSError):
                pass
            self.tray.showMessage(
                tr("SlimeWrist работает в трее"),
                tr("VR-панель продолжает работать. Окно открывается по значку, выход — в его меню."),
                self.windowIcon(),
                4000,
            )

    def show_from_tray(self):
        if not self.isVisible() or self.isMinimized():
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        self.raise_()
        self.activateWindow()

    def restart_app(self):
        """Start a new SlimeWrist that waits for this one to close, then quit (a new language)."""
        import subprocess

        if getattr(sys, "frozen", False):
            args = [sys.executable, *sys.argv[1:]]
        else:
            args = [sys.executable, os.path.abspath(sys.argv[0]), *sys.argv[1:]]
        if "--wait-pid" in args:  # a restart of a restart: drop the old pid
            i = args.index("--wait-pid")
            del args[i : i + 2]
        args = [a for a in args if a != "--autostart"] + ["--wait-pid", str(os.getpid())]
        try:
            subprocess.Popen(args, cwd=os.getcwd(), creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        except OSError as exc:
            self.overview.say(tr("Не удалось перезапустить: {e}", e=exc), "bad", 5)
            return
        self.quit_app()

    def quit_app(self):
        self._quitting = True
        self.close()
        QApplication.quit()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange and self.isMinimized() and self.tray_on():
            QTimer.singleShot(0, self.hide_to_tray)  # «Свернуть» goes to the tray, as in SlimeVR
        if e.type() == QEvent.Type.WindowStateChange and hasattr(self, "btn_max"):
            self.btn_max.setToolTip(tr("Восстановить окно") if self.isMaximized() else tr("Развернуть окно"))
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

    # data
    def refresh(self, data=True):
        if data and self.cfg_reload():
            self.panel.apply_config()
            if self.on_config:
                self.on_config()
        if data:
            self.refresh_backdrop()
        now = time.time()
        if data or not self._last[0]:
            trackers, connected, paused, reset = self.panel.client.snapshot()
            rows, _warns = self.panel.model.build(trackers, now, connected=connected)
            self._last = (rows, connected, paused, reset)
        rows, connected, paused, reset = self._last
        if not connected:
            self.link = "connecting" if time.monotonic() < self.connecting_until else "noserver"
        else:
            self.link = "ok" if rows else "notrackers"
        s = self.size_info()
        self.overview.update_view(rows, paused, reset, now, s, self.link)
        title, detail, dot = {
            "ok": (tr("SlimeVR подключён"), tr("обновлено только что"), theme.ACCENT),
            "notrackers": (tr("SlimeVR подключён"), tr("трекеров пока нет"), theme.ACCENT),
            "connecting": (tr("Подключение…"), tr("ищу SlimeVR Server"), theme.ACCENT),
            "noserver": (tr("Нет связи с SlimeVR"), tr("нажмите, чтобы повторить"), theme.RED),
        }[self.link]
        self.sidebar.status.set_state(title, detail, dot, self.link == "noserver")
        if hasattr(self, "updater"):
            self._show_update()
        self.settings.update_state()
        # the VR loop owns the wrist panel image; draw it here only when there is no VR loop
        if data and self.on_image and not self.on_vr_tick:
            self.on_image(self.panel.draw(compose=False))

    def refresh_backdrop(self):
        """Soft background: sample the colour behind the window."""
        dynamic = self.panel.cfg.get("desktop_background", "soft") == "soft"
        chrome = getattr(self, "_chrome", None)
        if (
            dynamic
            and chrome
            and chrome.enabled
            and self.isVisible()
            and not self.isMinimized()
            and not self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        ):
            import ctypes
            from ctypes import wintypes

            bounds = wintypes.RECT()
            if chrome.api.GetWindowRect(chrome.hwnd, ctypes.byref(bounds)):
                rect = (bounds.left, bounds.top, bounds.right, bounds.bottom)
                if self._backdrop_sampler is None:
                    self._backdrop_sampler = BackdropSampler(
                        notify=lambda: chrome.api.PostMessageW(chrome.hwnd, 0x8427, 0, 0)
                    )
                result = self._backdrop_sampler.take(rect)
                if result is not None:
                    self._backdrop_rgb = result[1]
                self._backdrop_sampler.request(
                    chrome.hwnd, rect, self.panel.cfg.get("desktop_sampling", "balanced")
                )
                if not self.backdrop_timer.isActive():
                    self.backdrop_timer.start()
        else:
            if hasattr(self, "backdrop_timer"):
                self.backdrop_timer.stop()
            if self._backdrop_sampler is not None:
                self._backdrop_sampler.pause()
        self.background_surface.set_tint(self._backdrop_rgb if dynamic else None)

    # updates: check quietly, install only after «Обновить»
    def _setup_updates(self):
        from ..updater import Updater, can_install

        self.updater = Updater(log=print)
        self._update_later = False
        self._can_install = can_install()
        # the rail is too narrow for it: the notice floats in the window's bottom-right corner
        card = UpdateCard(self._update_clicked, self._update_later_clicked)
        card.setParent(self.centralWidget())
        card.setFixedWidth(380)
        card.hide()
        self.sidebar.update_card = card
        # the notice slides in from below the window's edge and back out (0 = out, 1 = in);
        # its place is worked out from the window's size on every frame, so moving, resizing
        # or maximising the window mid-slide keeps it in the corner
        self._card_in = 0.0
        self._card_anim = QVariantAnimation(self, duration=280)
        self._card_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._card_anim.valueChanged.connect(self._card_step)
        self._card_anim.finished.connect(self._card_done)
        self.sidebar.update_item.clicked.connect(self._update_again)
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self._check_updates)
        self.update_timer.start(6 * 3600 * 1000)
        QTimer.singleShot(8000, self._check_updates)

    def _check_updates(self):
        if self.panel.cfg.get("check_updates", True):
            self.updater.check()

    def _update_clicked(self):
        if self._can_install:
            self.updater.install()
        else:  # running from source: show the release page
            QDesktopServices.openUrl(QUrl(self.updater.release.page if self.updater.release else ""))
        self._show_update()

    def _update_again(self):
        """The rail's «Обновить»: a click there is the decision, so the update starts at once
        (as in Discord); the notice slides in with the download progress."""
        self._update_later = False
        self._update_clicked()

    def _update_later_clicked(self):
        self._update_later = True
        self._show_update()

    def _show_update(self):
        u, card = self.updater, self.sidebar.update_card
        version = u.release.version if u.release else ""
        show = self.panel.cfg.get("check_updates", True)
        # the rail keeps the update in sight once the notice was put off with «Позже»
        self.sidebar.update_item.setVisible(u.state == "available" and self._update_later and show)
        if u.state == "available" and not self._update_later and show:
            detail = (
                tr("Что нового — на странице релиза")
                if not self._can_install
                else tr("Ставится по кнопке, настройки сохранятся")
            )
            if u.error:
                detail = tr("Не удалось скачать. Попробуйте ещё раз")
            card.set_state(tr("Доступна версия {v}", v=version), detail, True)
            card.update_btn.set_content(tr("Обновить") if self._can_install else tr("Открыть"))
            self._place_update_card()
        elif u.state == "downloading" and show:
            card.set_state(
                tr("Скачиваю версию {v}", v=version), f"{round(u.progress * 100)} %", False, u.progress
            )
            self._place_update_card()
        elif u.state == "ready":
            card.set_state(
                tr("Устанавливаю версию {v}", v=version), tr("SlimeWrist перезапустится сам"), False, 1.0
            )
            self._place_update_card()
            u.state = "installing"
            u.restart_into_update()
            self._quitting = True
            QTimer.singleShot(300, self.quit_app)
        else:
            self._slide_update_card(False)

    def _place_update_card(self):
        """Show the notice (sliding in if it was not there) and keep it in the corner."""
        card = getattr(self.sidebar, "update_card", None)
        if card is None:
            return
        root = self.centralWidget()
        card.setFixedWidth(min(380, root.width() - 2 * S))  # a small window: no wider than it
        card.adjustSize()
        self._slide_update_card(True)
        self._move_update_card()

    def _slide_update_card(self, show):
        card = getattr(self.sidebar, "update_card", None)
        if card is None:
            return
        target = 1.0 if show else 0.0
        anim = self._card_anim
        going = anim.state() == QVariantAnimation.State.Running
        if (going and anim.endValue() == target) or (not going and self._card_in == target):
            return  # already there or on its way: called on every refresh, so no restart
        if not show and not card.isVisible():
            return
        if show:
            card.show()
            card.raise_()
        else:
            drop_focus(card)  # a hidden button must not hand a keyboard ring to the next one
        anim.stop()
        anim.setStartValue(self._card_in)
        anim.setEndValue(target)
        anim.start()

    def _card_step(self, v):
        self._card_in = float(v)
        self._move_update_card()

    def _card_done(self):
        if self._card_in <= 0.0:
            self.sidebar.update_card.hide()

    def _move_update_card(self):
        card = self.sidebar.update_card
        root = self.centralWidget()
        if card.width() != min(380, root.width() - 2 * S):
            card.setFixedWidth(min(380, root.width() - 2 * S))
            card.adjustSize()
        rest = root.height() - card.height() - S  # its place in the corner
        out = root.height() + 8  # just below the window's edge, clipped away
        card.move(root.width() - card.width() - S, round(out + (rest - out) * self._card_in))

    # window lifetime
    def save_place(self):
        """Remember the monitor, place, size and maximized state for the next start."""
        cfg = self.panel.cfg
        state = window_state.snapshot(self, int(cfg.get("pc_scale", 100)))
        if cfg.data.get("pc_window") != state:
            cfg.data["pc_window"] = state
            try:
                cfg.save()
            except OSError as e:
                print(f"Не удалось запомнить положение окна: {e}")

    def show_in_last_place(self):
        cfg = self.panel.cfg
        if window_state.place(self, cfg.get("pc_window"), int(cfg.get("pc_scale", 100))):
            self.showMaximized()
        else:
            self.show()

    def closeEvent(self, e):
        if self.tray_on() and not self._quitting:
            e.ignore()  # the cross hides to the tray; «Выйти» in the tray menu quits
            self.hide_to_tray()
            return
        if self.tray is not None:
            self.tray.hide()
        self.save_place()
        self.backdrop_timer.stop()
        self.background_surface.close_renderer()
        if self._backdrop_sampler is not None:
            self._backdrop_sampler.close()
        self.data_timer.stop()
        self.vr_timer.stop()
        super().closeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self._chrome.install()
        self.apply_size()
        self.refresh_backdrop()

    def hideEvent(self, e):
        self.backdrop_timer.stop()
        if self._backdrop_sampler is not None:
            self._backdrop_sampler.pause()
        super().hideEvent(e)

    def moveEvent(self, e):
        super().moveEvent(e)
        if hasattr(self, "_chrome"):
            self.refresh_backdrop()


def apply_scale(cfg) -> None:
    """Scale the whole PC window by the «Масштаб окна» setting.

    Qt reads QT_SCALE_FACTOR only when the application starts, so a change takes
    effect after a restart. A value the user set in the environment wins.
    """
    scale = cfg.get("pc_scale", 100)
    if scale in (80, 90, 110) and "QT_SCALE_FACTOR" not in os.environ:
        os.environ["QT_SCALE_FACTOR"] = str(scale / 100)
        common.SCALED_TEXT = True


def run(panel, cfg_reload, on_image=None, on_vr_tick=None, on_config=None):
    if QApplication.instance() is None:
        apply_scale(panel.cfg)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("SlimeWrist")
    base = text_font(ui_qfont())
    base.setPixelSize(14)
    app.setFont(base)
    app.setQuitOnLastWindowClosed(True)
    window = Window(panel, cfg_reload, on_image, on_vr_tick, on_config)
    window.tray = window._make_tray()
    app.aboutToQuit.connect(window.save_place)  # also when the app quits without closing the window
    window.show_in_last_place()
    app.exec()
