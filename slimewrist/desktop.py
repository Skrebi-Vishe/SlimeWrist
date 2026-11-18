"""Окно на рабочем столе в стиле SlimeVR: своя тёмная шапка, перетаскивание, масштаб под размер окна."""
import os
import sys
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

BG = "#0b0e16"
BAR = "#111622"
LINE = "#293247"
INK = "#f5f7ff"
MUTED = "#8d98b2"
FAINT = "#5d6880"
HOVER = "#242d42"
CLOSE = "#e5484d"
PURPLE = "#a78bfa"
CYAN = "#67e8f9"
GREEN = "#4ade80"
AMBER = "#f5b041"
RED = "#f87171"
BAR_H = 36


def app_icon(size=64):
    """Значок: фиолетовый «слайм» на тёмном круге."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((0, 0, size - 1, size - 1), fill=(33, 31, 42, 255))
    s = size / 64
    d.rounded_rectangle((14 * s, 22 * s, 50 * s, 48 * s), radius=12 * s, fill=(182, 156, 255, 255))
    d.ellipse((24 * s, 30 * s, 29 * s, 35 * s), fill=(23, 22, 29, 255))
    d.ellipse((35 * s, 30 * s, 40 * s, 35 * s), fill=(23, 22, 29, 255))
    return im


class Window:
    """Окно без системной рамки. На Windows остаётся на панели задач и сворачивается как обычно."""

    def __init__(self, title):
        self.win32 = sys.platform == "win32"
        if self.win32:
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Skrebi.SlimeWrist")
            except Exception:
                pass
        self.root = tk.Tk()
        self.root.title(title)
        self.root.iconname("SlimeWrist")
        self.root.configure(bg=LINE)
        self._icon = ImageTk.PhotoImage(app_icon(64))
        self.root.iconphoto(True, self._icon)
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "slimewrist.ico")
        if self.win32 and os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except Exception:
                pass
        self.maximized = False
        self.normal_geom = None
        self._drag = None
        if self.win32:
            self.root.overrideredirect(True)

        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True, padx=1, pady=1)   # тонкая рамка цвета LINE
        bar = tk.Frame(outer, bg=BAR, height=BAR_H)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        self._small_icon = ImageTk.PhotoImage(app_icon(20))
        ic = tk.Label(bar, image=self._small_icon, bg=BAR)
        ic.pack(side="left", padx=(12, 8))
        ttl = tk.Label(bar, text=title, bg=BAR, fg=MUTED, font=("Segoe UI", 10))
        ttl.pack(side="left")
        for w in (bar, ic, ttl):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)
            w.bind("<Double-Button-1>", lambda e: self.toggle_max())
        self._button(bar, "✕", self.root.destroy, CLOSE)
        self._button(bar, "▢", self.toggle_max, HOVER)
        self._button(bar, "—", self.minimize, HOVER)

        self.body = tk.Frame(outer, bg=BG)
        self.body.pack(fill="both", expand=True)
        grip = tk.Label(outer, text="◢", bg=BG, fg=LINE, font=("Segoe UI", 9), cursor="size_nw_se")
        grip.place(relx=1.0, rely=1.0, anchor="se")
        grip.bind("<ButtonPress-1>", self._resize_start)
        grip.bind("<B1-Motion>", self._resize_move)
        self.grip = grip

        if self.win32:
            self.root.after(10, self._to_taskbar)
            self.root.bind("<Map>", self._on_map)
            self.root.after(120, self._bring_to_front)

    def _bring_to_front(self):
        """Показать окно поверх уже открытых Steam/VR окон при запуске."""
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
            self.root.attributes("-topmost", True)
            self.root.after(500, lambda: self.root.attributes("-topmost", False))
        except Exception:
            pass

    # --- кнопки шапки ---
    def _button(self, bar, text, cmd, hover):
        b = tk.Label(bar, text=text, bg=BAR, fg=INK, width=5, font=("Segoe UI", 11))
        b.pack(side="right", fill="y")
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=BAR))
        b.bind("<ButtonRelease-1>", lambda e: cmd())

    # --- Windows: безрамочная фирменная шапка, но отдельное окно на панели задач ---
    def _to_taskbar(self):
        try:
            import ctypes
            GWL_EXSTYLE, WS_EX_APPWINDOW, WS_EX_TOOLWINDOW = -20, 0x00040000, 0x00000080
            hwnd = self.root.winfo_id()
            user32 = ctypes.windll.user32
            get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            style = get_long(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            set_long(hwnd, GWL_EXSTYLE, style)
            self.root.withdraw()
            self.root.after(10, self.root.deiconify)
        except Exception:
            pass

    def minimize(self):
        self.root.iconify()

    def _on_map(self, _e):
        if self.win32 and self.root.state() == "normal" and not self.root.overrideredirect():
            self.root.overrideredirect(True)
            self.root.after(10, self._to_taskbar)

    def toggle_max(self):
        if self.maximized:
            self.root.geometry(self.normal_geom)
        else:
            self.normal_geom = self.root.geometry()
            # Берём рабочую область Windows, чтобы окно точно занимало весь
            # доступный экран при любой высоте/положении панели задач.
            try:
                import ctypes
                from ctypes import wintypes
                rect = wintypes.RECT()
                ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
                self.root.geometry(
                    f"{rect.right - rect.left}x{rect.bottom - rect.top}+{rect.left}+{rect.top}"
                )
            except Exception:
                w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                self.root.geometry(f"{w}x{h - 48}+0+0")
        self.maximized = not self.maximized

    # --- перетаскивание и размер ---
    def _drag_start(self, e):
        self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

    def _drag_move(self, e):
        if self._drag and not self.maximized:
            self.root.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")

    def _resize_start(self, e):
        self._rs = (e.x_root, e.y_root, self.root.winfo_width(), self.root.winfo_height())

    def _resize_move(self, e):
        import time
        now = time.time()
        if now - getattr(self, "_rs_t", 0) < 0.03:     # не чаще ~30 раз в секунду
            return
        self._rs_t = now
        x0, y0, w0, h0 = self._rs
        w, h = max(260, w0 + e.x_root - x0), max(300, h0 + e.y_root - y0)
        self.root.geometry(f"{w}x{h}")
        self.maximized = False


def run(panel, cfg_reload, on_image=None, on_vr_tick=None, on_config=None):
    """Профессиональная адаптивная панель для рабочего стола.

    Этот слой независим от VR-картинки: в SteamVR используется исходный
    panel.draw(), а на ПК — отдельная dashboard-компоновка.
    """
    win = Window("SlimeWrist — панель на запястье")
    root = win.root
    root.minsize(780, 620)
    root.geometry("1120x780")
    body = win.body
    body.configure(bg=BG)

    def open_config():
        try:
            os.startfile(panel.cfg.path)
        except Exception as e:
            print("Не удалось открыть config.json:", e)

    def action(bid):
        try:
            panel._do(bid, hide_cb=lambda: None)
            panel.urgent = True
            refresh(force=True)
        except Exception as e:
            print(f"Не удалось выполнить «{bid}»: {e}")

    # Верхний уровень: фирменная шапка, сводка и карточки.
    hero = tk.Frame(body, bg=BG)
    hero.pack(fill="x", padx=28, pady=(24, 12))
    brand = tk.Frame(hero, bg=BG)
    brand.pack(side="left")
    tk.Label(brand, text="SLIMEWRIST", bg=BG, fg=PURPLE,
             font=("Segoe UI", 10, "bold")).pack(anchor="w")
    tk.Label(brand, text="Панель состояния трекеров", bg=BG, fg=INK,
             font=("Segoe UI", 22, "bold")).pack(anchor="w", pady=(1, 0))
    date_label = tk.Label(brand, text="", bg=BG, fg=MUTED,
                          font=("Segoe UI", 9))
    date_label.pack(anchor="w", pady=(3, 0))
    status_pill = tk.Label(hero, text="", bg="#20283a", fg=INK,
                           font=("Segoe UI", 10, "bold"), padx=14, pady=8)
    status_pill.pack(side="right", pady=8)

    summary = tk.Frame(body, bg=BG)
    summary.pack(fill="x", padx=22, pady=(0, 10))

    def stat_card(title, accent):
        box = tk.Frame(summary, bg="#151a27", highlightthickness=1, highlightbackground="#222b3e")
        box.pack(side="left", fill="both", expand=True, padx=6)
        tk.Frame(box, bg=accent, height=3).pack(fill="x")
        tk.Label(box, text=title.upper(), bg="#151a27", fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        value = tk.Label(box, text="—", bg="#151a27", fg=INK,
                         font=("Segoe UI", 19, "bold"))
        value.pack(anchor="w", padx=16)
        hint = tk.Label(box, text="", bg="#151a27", fg=FAINT,
                        font=("Segoe UI", 8))
        hint.pack(anchor="w", padx=16, pady=(1, 12))
        return value, hint

    total_value, total_hint = stat_card("Трекеры", PURPLE)
    ready_value, ready_hint = stat_card("Готовность", GREEN)
    time_value, time_hint = stat_card("Время в сети", CYAN)

    alerts = tk.Frame(body, bg=BG)
    alerts.pack(fill="x", padx=28, pady=(0, 8))

    section = tk.Frame(body, bg=BG)
    section.pack(fill="both", expand=True, padx=22, pady=(0, 10))
    section_title = tk.Frame(section, bg=BG)
    section_title.pack(fill="x", padx=6, pady=(0, 5))
    tk.Label(section_title, text="ТРЕКЕРЫ", bg=BG, fg=MUTED,
             font=("Segoe UI", 9, "bold")).pack(side="left")
    updated_label = tk.Label(section_title, text="", bg=BG, fg=FAINT,
                             font=("Segoe UI", 8))
    updated_label.pack(side="right")
    cards = tk.Frame(section, bg=BG)
    cards.pack(fill="both", expand=True)

    controls = tk.Frame(body, bg="#111622", highlightthickness=1, highlightbackground="#222b3e")
    controls.pack(fill="x", padx=22, pady=(0, 20))
    tk.Label(controls, text="ДЕЙСТВИЯ", bg="#111622", fg=MUTED,
             font=("Segoe UI", 8, "bold")).grid(row=0, column=0, padx=14, pady=(10, 3), sticky="w")
    control_defs = [
        ("full", "↻  Полный сброс", True),
        ("yaw", "↔  Сброс поворота", True),
        ("mount", "▣  Крепление тела", True),
        ("feet", "◉  Крепление ступней", True),
        ("pause", "Ⅱ  Пауза трекинга", False),
    ]
    for i, (bid, label, accent) in enumerate(control_defs):
        btn = tk.Button(
            controls, text=label, command=lambda b=bid: action(b),
            bg="#302a47" if accent else "#202733", fg=INK,
            activebackground="#4a3b70", activeforeground=INK,
            relief="flat", bd=0, font=("Segoe UI", 9, "bold"),
            padx=11, pady=8, cursor="hand2",
        )
        btn.grid(row=1, column=i, sticky="ew", padx=(10 if i == 0 else 3, 3), pady=(0, 10))
        controls.grid_columnconfigure(i, weight=1)
    settings_btn = tk.Button(
        controls, text="⚙  config.json", command=lambda: open_config(),
        bg="#202733", fg=MUTED, activebackground=HOVER,
        activeforeground=INK, relief="flat", bd=0, font=("Segoe UI", 9),
        padx=11, pady=8, cursor="hand2",
    )
    settings_btn.grid(row=1, column=5, sticky="ew", padx=(3, 10), pady=(0, 10))
    controls.grid_columnconfigure(5, weight=1)

    card_colors = {"green": GREEN, "amber": AMBER, "red": RED, "blue": CYAN, "muted": MUTED}
    last_refresh = [0.0]
    cards_key = [None]
    alert_key = [None]
    card_refs = {}

    def badge(parent, text, color):
        return tk.Label(parent, text=text, bg="#263047", fg=color,
                        font=("Segoe UI", 8, "bold"), padx=8, pady=3)

    def draw_card(parent, r, row, col):
        color = card_colors.get(r.color, MUTED)
        card_key = getattr(r.t, "key", r.name)
        tile = tk.Frame(parent, bg="#151a27", highlightthickness=1,
                        highlightbackground="#253047")
        tile.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)
        top = tk.Frame(tile, bg="#151a27")
        top.pack(fill="x", padx=14, pady=(13, 5))
        dot = tk.Label(top, text="●", bg="#151a27", fg=color, font=("Segoe UI", 12))
        dot.pack(side="left")
        tk.Label(top, text=r.name, bg="#151a27", fg=INK,
                 font=("Segoe UI", 11, "bold")).pack(side="left", padx=(7, 0))
        state_label = badge(top, r.state or "нет данных", color)
        state_label.pack(side="right")
        detail = tk.Frame(tile, bg="#151a27")
        detail.pack(fill="x", padx=14)
        temp = r.temp_txt or "—"
        tk.Label(detail, text="ТЕМПЕРАТУРА", bg="#151a27", fg=FAINT,
                 font=("Segoe UI", 7, "bold")).grid(row=0, column=0, sticky="w")
        temp_label = tk.Label(detail, text=temp, bg="#151a27", fg=INK,
                              font=("Segoe UI", 11, "bold"))
        temp_label.grid(row=1, column=0, sticky="w", pady=(2, 0))
        b = r.t.battery
        tk.Label(detail, text="ЗАРЯД", bg="#151a27", fg=FAINT,
                 font=("Segoe UI", 7, "bold")).grid(row=0, column=1, sticky="w", padx=(28, 0))
        battery_label = tk.Label(detail, text=f"{b} %" if b is not None else "—",
                                 bg="#151a27", fg=INK, font=("Segoe UI", 11, "bold"))
        battery_label.grid(row=1, column=1, sticky="w", padx=(28, 0), pady=(2, 0))
        detail.grid_columnconfigure(2, weight=1)
        bar_bg = tk.Frame(tile, bg="#2b3448", height=6)
        bar_bg.pack(fill="x", padx=14, pady=(13, 5))
        bar = tk.Frame(bar_bg, bg=GREEN, height=6)
        bar.place(relwidth=max(0.0, min(1.0, (b or 0) / 100)), relheight=1)
        uptime = f"в сети {r.online_min} мин" if r.online_min else "только что подключён"
        uptime_label = tk.Label(tile, text=uptime, bg="#151a27", fg=MUTED,
                                font=("Segoe UI", 8))
        uptime_label.pack(anchor="w", padx=14, pady=(0, 12))
        card_refs[card_key] = {
            "dot": dot,
            "state": state_label,
            "temp": temp_label,
            "battery": battery_label,
            "bar": bar,
            "uptime": uptime_label,
        }

    def refresh(force=False):
        now = time.time()
        trackers, connected, paused, _reset = panel.client.snapshot()
        rows, warns = panel.model.build(trackers, now)
        if not connected:
            strip_bg, strip_fg, message = "#321f2a", "#fca5a5", "Нет связи со SlimeVR"
        elif warns:
            strip_bg, strip_fg, message = "#33291f", "#f5b041", warns[0][1]
        else:
            strip_bg, strip_fg, message = "#172b26", "#86efac", "Система готова к работе"
        width = max(780, root.winfo_width())
        cols = max(1, min(4, width // 250))
        new_alert_key = (connected, message, strip_bg, strip_fg)
        if new_alert_key != alert_key[0]:
            for child in alerts.winfo_children():
                child.destroy()
            tk.Label(alerts, text=message, bg=strip_bg, fg=strip_fg, anchor="w",
                     font=("Segoe UI", 9), padx=14, pady=8).pack(fill="x")
            alert_key[0] = new_alert_key

        # Карточки пересоздаются только при изменении состава или раскладки.
        # Температура, заряд и статус обновляются ниже прямо в существующих
        # Label/Frame, поэтому визуальная плитка не мигает.
        new_cards_key = (cols, tuple(
            (getattr(r.t, "key", r.name), r.name) for r in rows
        ))
        if new_cards_key != cards_key[0]:
            for child in cards.winfo_children():
                child.destroy()
            card_refs.clear()
            for col in range(cols):
                cards.grid_columnconfigure(col, weight=1, uniform="tracker")
            for i, r in enumerate(rows):
                draw_card(cards, r, i // cols, i % cols)
            if not rows:
                tk.Label(cards, text="Включите трекеры — состояние появится здесь",
                         bg="#151a27", fg=MUTED, font=("Segoe UI", 11), pady=34).grid(
                             row=0, column=0, sticky="ew", padx=6, pady=6, columnspan=cols)
            cards_key[0] = new_cards_key

        # Обновляем содержимое существующих карточек без их пересоздания: так
        # обратный отсчёт прогрева не мигает каждые 700 мс.
        for r in rows:
            ref = card_refs.get(getattr(r.t, "key", r.name))
            if not ref:
                continue
            color = card_colors.get(r.color, MUTED)
            ref["dot"].configure(fg=color)
            ref["state"].configure(text=r.state or "нет данных", fg=color)
            ref["temp"].configure(text=r.temp_txt or "—")
            b = r.t.battery
            ref["battery"].configure(text=f"{b} %" if b is not None else "—")
            ref["bar"].configure(bg=GREEN if b is None or b > 40 else AMBER if b > 20 else RED)
            ref["bar"].place_configure(relwidth=max(0.0, min(1.0, (b or 0) / 100)))
            ref["uptime"].configure(
                text=f"в сети {r.online_min} мин" if r.online_min else "только что подключён"
            )

        online = sum(r.state != "нет связи" for r in rows)
        ready = sum(getattr(r, "ready", False) for r in rows)
        mins = min((r.online_min for r in rows if r.state != "нет связи"), default=0)
        status_pill.configure(
            text=f"●  онлайн {online}/{len(rows)} · готовы {ready}/{len(rows)}",
            bg="#173b2a" if rows and ready == len(rows) else "#3b3020",
            fg="#86efac" if rows and ready == len(rows) else AMBER,
        )
        total_value.configure(text=str(len(rows)))
        total_hint.configure(text=f"{online} подключены" if rows else "ожидание данных")
        ready_value.configure(text=f"{ready}/{len(rows)}" if rows else "—")
        ready_hint.configure(text="можно пользоваться" if rows and ready == len(rows) else "идёт подготовка")
        time_value.configure(text=f"{mins} мин" if rows else "—")
        time_hint.configure(text="самый новый трекер" if rows else "нет активных трекеров")
        local = time.localtime(now)
        date_label.configure(text=f"{time.strftime('%H:%M', local)}  ·  {time.strftime('%d.%m.%Y', local)}")
        updated_label.configure(text=f"обновлено {time.strftime('%H:%M:%S', local)}")
        last_refresh[0] = now

        # В VR передаём исходную панель без изменений.
        if on_image:
            on_image(panel.draw(force=force, compose=False))

    def on_resize(_event):
        root.after(60, lambda: refresh(force=True))

    def tick():
        if cfg_reload():
            panel.last_key = None
            if on_config:
                on_config()
        refresh()
        root.after(700, tick)

    def vr_tick():
        try:
            if root.winfo_exists() and on_vr_tick:
                on_vr_tick(root)
            root.after(11, vr_tick)
        except tk.TclError:
            pass

    body.bind("<Configure>", on_resize)
    refresh(force=True)
    tick()
    if on_vr_tick:
        root.after(0, vr_tick)
    root.mainloop()
