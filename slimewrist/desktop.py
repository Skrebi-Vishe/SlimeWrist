"""Окно на рабочем столе в стиле SlimeVR: своя тёмная шапка, перетаскивание, масштаб под размер окна."""
import os
import sys
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

BG = "#0e0c17"
BAR = "#161321"
LINE = "#3b3452"
INK = "#f7f3ff"
MUTED = "#aaa0c2"
FAINT = "#786e91"
HOVER = "#332b49"
CLOSE = "#e5484d"
PURPLE = "#b18cff"
CYAN = "#75e6f4"
GREEN = "#50e08b"
AMBER = "#f4b44d"
RED = "#f87171"
SURFACE = "#1a1728"
SURFACE_ALT = "#211d32"
SURFACE_LINE = "#3a3155"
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
            # Нативный caption убираем через Win32-стили ниже. Так окно
            # остаётся полноценным приложением на панели задач.
            self.root.withdraw()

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
            # Убираем нативную рамку Tk, затем возвращаем стиль обычного
            # приложения, чтобы окно осталось отдельным пунктом на панели задач.
            self.root.overrideredirect(True)
            GWL_STYLE, GWL_EXSTYLE = -16, -20
            WS_CAPTION = 0x00C00000
            WS_EX_APPWINDOW, WS_EX_TOOLWINDOW = 0x00040000, 0x00000080
            hwnd = self.root.winfo_id()
            user32 = ctypes.windll.user32
            get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            style = get_long(hwnd, GWL_STYLE)
            set_long(hwnd, GWL_STYLE, style & ~WS_CAPTION)
            style = get_long(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            set_long(hwnd, GWL_EXSTYLE, style)
            SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_FRAMECHANGED = 0x0001, 0x0002, 0x0004, 0x0020
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED)
            self.root.after(10, self.root.deiconify)
        except Exception:
            try:
                self.root.deiconify()
            except Exception:
                pass

    def minimize(self):
        self.root.iconify()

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

    def rounded_surface(parent, fill=SURFACE, outline=SURFACE_LINE, height=100, inset=10):
        """Скруглённая поверхность без сторонних UI-зависимостей."""
        outer = tk.Frame(parent, bg=BG)
        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, height=height)
        canvas.pack(fill="both", expand=True)
        content = tk.Frame(outer, bg=fill)
        content.place(x=inset, y=inset, relwidth=1.0, width=-2 * inset,
                      relheight=1.0, height=-2 * inset)

        paint_job = [None]
        painted_size = [None]

        def paint_now():
            paint_job[0] = None
            w, h = max(2, canvas.winfo_width()), max(2, canvas.winfo_height())
            if painted_size[0] == (w, h):
                return
            painted_size[0] = (w, h)
            scale = 4
            radius = min(22, max(10, min(w, h) // 5)) * scale
            image = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((scale, scale, w * scale - scale, h * scale - scale),
                                   radius=radius, fill=outline)
            draw.rounded_rectangle((2 * scale, 2 * scale, w * scale - 2 * scale,
                                    h * scale - 2 * scale), radius=max(8, radius - scale),
                                   fill=fill)
            photo = ImageTk.PhotoImage(image.resize((w, h), Image.Resampling.LANCZOS))
            canvas.delete("surface")
            canvas.create_image(0, 0, image=photo, anchor="nw", tags="surface")
            canvas._surface_image = photo
            content.lift()

        def paint(_event=None):
            # Во время resize Configure приходит десятки раз в секунду.
            # Рисуем максимум один раз за 50 мс и только при новом размере.
            if paint_job[0] is None:
                paint_job[0] = canvas.after(50, paint_now)

        canvas.bind("<Configure>", paint)
        return outer, content

    def rounded_button(parent, text, command, fill, fg=INK):
        outer, content = rounded_surface(parent, fill=fill, outline=SURFACE_LINE,
                                         height=40, inset=3)
        label = tk.Label(content, text=text, bg=fill, fg=fg,
                         font=("Segoe UI", 9, "bold"), cursor="hand2")
        label.pack(fill="both", expand=True)
        def set_bg(color):
            content.configure(bg=color)
            label.configure(bg=color)
        for widget in (outer, content, label):
            widget.bind("<Enter>", lambda _e: set_bg(HOVER))
            widget.bind("<Leave>", lambda _e: set_bg(fill))
            widget.bind("<ButtonRelease-1>", lambda _e: command())
        return outer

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
    status_outer, status_box = rounded_surface(hero, fill="#2a2438", outline=SURFACE_LINE,
                                               height=42, inset=3)
    status_outer.pack(side="right", pady=8)
    status_pill = tk.Label(status_box, text="", bg="#2a2438", fg=INK,
                           font=("Segoe UI", 10, "bold"), padx=14)
    status_pill.pack(fill="both", expand=True)

    summary = tk.Frame(body, bg=BG)
    summary.pack(fill="x", padx=22, pady=(0, 10))
    summary_surfaces = []
    summary_layout = [None]

    def stat_card(title, accent):
        _surface, box = rounded_surface(summary, fill=SURFACE, outline=SURFACE_LINE,
                                         height=112, inset=8)
        summary_surfaces.append(_surface)
        tk.Frame(box, bg=accent, height=3).pack(fill="x", padx=4, pady=(1, 0))
        tk.Label(box, text=title.upper(), bg=SURFACE, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        value = tk.Label(box, text="—", bg=SURFACE, fg=INK,
                         font=("Segoe UI", 19, "bold"))
        value.pack(anchor="w", padx=16)
        hint = tk.Label(box, text="", bg=SURFACE, fg=FAINT,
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

    controls_outer, controls = rounded_surface(body, fill=SURFACE_ALT, outline=SURFACE_LINE,
                                               height=145, inset=7)
    controls_outer.pack(fill="x", padx=22, pady=(0, 20))
    tk.Label(controls, text="ДЕЙСТВИЯ", bg=SURFACE_ALT, fg=MUTED,
             font=("Segoe UI", 8, "bold")).grid(row=0, column=0, padx=14, pady=(10, 3), sticky="w")
    control_defs = [
        ("full", "↻  Полный сброс", True),
        ("yaw", "↔  Сброс поворота", True),
        ("mount", "▣  Крепление тела", True),
        ("feet", "◉  Крепление ступней", True),
        ("pause", "Ⅱ  Пауза трекинга", False),
    ]
    for i, (bid, label, accent) in enumerate(control_defs):
        btn = rounded_button(controls, label, lambda b=bid: action(b),
                             "#302647" if accent else "#242536")
        row, col = 1 + i // 3, i % 3
        btn.grid(row=row, column=col, sticky="ew",
                 padx=(10 if col == 0 else 3, 3), pady=(0, 6))
    for col in range(3):
        controls.grid_columnconfigure(col, weight=1)
    settings_btn = rounded_button(controls, "⚙  config.json", open_config, "#242536", MUTED)
    settings_btn.grid(row=2, column=2, sticky="ew", padx=(3, 10), pady=(0, 6))

    card_colors = {"green": GREEN, "amber": AMBER, "red": RED, "blue": CYAN, "muted": MUTED}
    last_refresh = [0.0]
    cards_key = [None]
    alert_key = [None]
    card_refs = {}

    def badge(parent, text, color):
        return tk.Label(parent, text=text, bg="#2b2540", fg=color,
                        font=("Segoe UI", 8, "bold"), padx=8, pady=3)

    def draw_card(parent, r, row, col):
        color = card_colors.get(r.color, MUTED)
        card_key = getattr(r.t, "key", r.name)
        tile, content = rounded_surface(parent, fill=SURFACE, outline=SURFACE_LINE,
                                        height=176, inset=8)
        tile.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)
        top = tk.Frame(content, bg=SURFACE)
        top.pack(fill="x", padx=10, pady=(8, 5))
        dot = tk.Label(top, text="●", bg=SURFACE, fg=color, font=("Segoe UI", 12))
        dot.pack(side="left")
        tk.Label(top, text=r.name, bg=SURFACE, fg=INK,
                 font=("Segoe UI", 11, "bold")).pack(side="left", padx=(7, 0))
        status_row = tk.Frame(content, bg=SURFACE)
        status_row.pack(fill="x", padx=10, pady=(0, 4))
        state_label = badge(status_row, r.state or "нет данных", color)
        state_label.pack(side="left")
        detail = tk.Frame(content, bg=SURFACE)
        detail.pack(fill="x", padx=10)
        temp = r.temp_txt or "—"
        tk.Label(detail, text="ТЕМПЕРАТУРА", bg=SURFACE, fg=FAINT,
                 font=("Segoe UI", 7, "bold")).grid(row=0, column=0, sticky="w")
        temp_label = tk.Label(detail, text=temp, bg=SURFACE, fg=INK,
                              font=("Segoe UI", 11, "bold"))
        temp_label.grid(row=1, column=0, sticky="w", pady=(2, 0))
        b = r.t.battery
        tk.Label(detail, text="ЗАРЯД", bg=SURFACE, fg=FAINT,
                 font=("Segoe UI", 7, "bold")).grid(row=0, column=1, sticky="w", padx=(28, 0))
        battery_label = tk.Label(detail, text=f"{b} %" if b is not None else "—",
                                 bg=SURFACE, fg=INK, font=("Segoe UI", 11, "bold"))
        battery_label.grid(row=1, column=1, sticky="w", padx=(28, 0), pady=(2, 0))
        detail.grid_columnconfigure(2, weight=1)
        bar_bg = tk.Frame(content, bg="#302b45", height=6)
        bar_bg.pack(fill="x", padx=10, pady=(13, 5))
        bar = tk.Frame(bar_bg, bg=GREEN, height=6)
        bar.place(relwidth=max(0.0, min(1.0, (b or 0) / 100)), relheight=1)
        uptime = f"в сети {r.online_min} мин" if r.online_min else "только что подключён"
        uptime_label = tk.Label(content, text=uptime, bg=SURFACE, fg=MUTED,
                                font=("Segoe UI", 8))
        uptime_label.pack(anchor="w", padx=10, pady=(0, 7))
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
            strip_bg, strip_fg, message = "#33291f", AMBER, warns[0][1]
        else:
            strip_bg, strip_fg, message = "#172b26", "#86efac", "Система готова к работе"
        width = max(780, root.winfo_width())
        summary_cols = 2 if width < 960 else 3
        if summary_layout[0] != summary_cols:
            for child in summary_surfaces:
                child.grid_forget()
            for col in range(summary_cols):
                summary.grid_columnconfigure(col, weight=1, uniform="summary")
            for i, child in enumerate(summary_surfaces):
                child.grid(row=i // summary_cols, column=i % summary_cols,
                           sticky="nsew", padx=6, pady=4)
            summary_layout[0] = summary_cols
        if width < 900:
            cols = 2
        elif width < 1250:
            cols = 3
        else:
            cols = 4
        new_alert_key = (connected, message, strip_bg, strip_fg)
        if new_alert_key != alert_key[0]:
            for child in alerts.winfo_children():
                child.destroy()
            alert_outer, alert_box = rounded_surface(alerts, fill=strip_bg,
                                                     outline=strip_fg, height=42, inset=2)
            alert_outer.pack(fill="x")
            tk.Label(alert_box, text=message, bg=strip_bg, fg=strip_fg, anchor="w",
                     font=("Segoe UI", 9), padx=14).pack(fill="both", expand=True)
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
                         bg=SURFACE, fg=MUTED, font=("Segoe UI", 11), pady=34).grid(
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
        status_box.configure(
            bg="#173b2a" if rows and ready == len(rows) else "#3b3020"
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

    def on_resize(event):
        if event.widget is not root:
            return
        current = (root.winfo_width(), root.winfo_height())
        if getattr(on_resize, "size", None) == current:
            return
        on_resize.size = current
        # Configure приходит много раз за один drag. Один отложенный redraw
        # не даёт создавать очередь refresh и сохраняет плавность окна.
        if getattr(on_resize, "job", None) is not None:
            try:
                root.after_cancel(on_resize.job)
            except tk.TclError:
                pass
        def redraw():
            on_resize.job = None
            refresh(force=False)
        on_resize.job = root.after(100, redraw)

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

    root.bind("<Configure>", on_resize)
    refresh(force=True)
    tick()
    if on_vr_tick:
        root.after(0, vr_tick)
    root.mainloop()
