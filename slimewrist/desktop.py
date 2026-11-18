"""Окно на рабочем столе в стиле SlimeVR: своя тёмная шапка, перетаскивание, масштаб под размер окна."""
import os
import sys
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

BG = "#0f0e14"
BAR = "#17161d"
LINE = "#2a2833"
INK = "#f1eef8"
MUTED = "#a39fb2"
HOVER = "#2a2737"
CLOSE = "#e5484d"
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
            w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            self.root.geometry(f"{w}x{h - 48}+0+0")          # не заходим под панель задач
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
    """Адаптивное окно панели для рабочего стола.

    В VR остаётся исходный Pillow-рендер из panel.draw(); окно ПК использует
    отдельные Tk-карточки, поэтому его размеры не оставляют пустых полей.
    """
    win = Window("SlimeWrist — панель на запястье")
    root = win.root
    root.minsize(640, 520)
    root.geometry("980x720")

    body = win.body
    body.configure(bg=BG)
    header = tk.Frame(body, bg=BG)
    header.pack(fill="x", padx=22, pady=(18, 8))
    clock = tk.Label(header, bg=BG, fg=INK, font=("Segoe UI", 28, "normal"))
    clock.pack(side="left")
    date = tk.Label(header, bg=BG, fg=MUTED, font=("Segoe UI", 10))
    date.pack(side="left", padx=(12, 0), pady=(14, 0))
    status = tk.Label(header, bg=BG, fg=INK, font=("Segoe UI", 11, "bold"), padx=12, pady=6)
    status.pack(side="right")
    runtime = tk.Label(body, bg=BG, fg=MUTED, font=("Segoe UI", 9))
    runtime.pack(anchor="e", padx=28)

    alerts = tk.Frame(body, bg=BG)
    alerts.pack(fill="x", padx=22, pady=(8, 4))
    cards = tk.Frame(body, bg=BG)
    cards.pack(fill="both", expand=True, padx=22, pady=(4, 10))

    controls = tk.Frame(body, bg=BG)
    controls.pack(fill="x", padx=22, pady=(0, 18))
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
            bg="#302a47" if accent else "#202027", fg=INK,
            activebackground="#4a3b70", activeforeground=INK,
            relief="flat", bd=0, font=("Segoe UI", 10, "bold"),
            padx=12, pady=9, cursor="hand2",
        )
        btn.grid(row=i // 3, column=i % 3, sticky="ew", padx=(0 if i % 3 == 0 else 6, 6), pady=4)
    for col in range(3):
        controls.grid_columnconfigure(col, weight=1)
    settings_btn = tk.Button(
        controls, text="⚙  Открыть config.json", command=lambda: open_config(),
        bg="#202027", fg=MUTED, activebackground="#2a2737",
        activeforeground=INK, relief="flat", bd=0, font=("Segoe UI", 9),
        padx=12, pady=7, cursor="hand2",
    )
    settings_btn.grid(row=1, column=2, sticky="e", padx=(6, 0), pady=4)

    card_colors = {"green": "#4ade80", "amber": "#f5b041", "red": "#f87171",
                   "blue": "#60a5fa", "muted": "#9893a8"}
    last_card_key = [None]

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

    def card(parent, row, col, r):
        color = card_colors.get(r.color, card_colors["muted"])
        tile = tk.Frame(parent, bg="#1c1b24", highlightthickness=1, highlightbackground="#302d3c")
        tile.grid(row=row, column=col, sticky="nsew", padx=5, pady=5)
        top = tk.Frame(tile, bg="#1c1b24")
        top.pack(fill="x", padx=12, pady=(10, 2))
        tk.Label(top, text="●", fg=color, bg="#1c1b24", font=("Segoe UI", 10)).pack(side="left")
        tk.Label(top, text=r.temp_txt or "—", fg=MUTED, bg="#1c1b24", font=("Segoe UI", 9)).pack(side="right")
        tk.Label(tile, text=r.name, anchor="w", bg="#1c1b24", fg=INK,
                 font=("Segoe UI", 11, "bold")).pack(fill="x", padx=12)
        tk.Label(tile, text=r.state or "—", anchor="w", bg="#1c1b24", fg=color,
                 font=("Segoe UI", 9)).pack(fill="x", padx=12, pady=(2, 7))
        b = r.t.battery
        bar = tk.Frame(tile, bg="#302e3a", height=6)
        bar.pack(fill="x", padx=12, pady=(0, 11))
        if b is not None:
            fill = tk.Frame(bar, bg=("#f87171" if b <= 20 else "#f5b041" if b <= 40 else "#4ade80"), height=6)
            fill.place(relwidth=max(0.02, min(1.0, b / 100)), relheight=1)
            tk.Label(tile, text=f"заряд {b} %", anchor="e", bg="#1c1b24", fg=MUTED,
                     font=("Segoe UI", 8)).pack(fill="x", padx=12, pady=(0, 9))

    def refresh(force=False):
        now = time.time()
        trackers, connected, paused, _reset = panel.client.snapshot()
        rows, warns = panel.model.build(trackers, now)
        for child in alerts.winfo_children():
            child.destroy()
        if not connected:
            alerts.configure(bg="#3a2028")
            tk.Label(alerts, text="Нет связи со SlimeVR", bg="#3a2028", fg="#fca5a5",
                     font=("Segoe UI", 9, "bold"), padx=12, pady=7).pack(fill="x")
        elif warns:
            alerts.configure(bg="#33232a")
            tk.Label(alerts, text=warns[0][1], bg="#33232a", fg=INK,
                     anchor="w", justify="left", wraplength=max(300, root.winfo_width() - 80),
                     font=("Segoe UI", 9), padx=12, pady=7).pack(fill="x")
        else:
            alerts.configure(bg=BG)

        for child in cards.winfo_children():
            child.destroy()
        width = max(640, root.winfo_width())
        cols = max(1, min(4, width // 235))
        for col in range(cols):
            cards.grid_columnconfigure(col, weight=1, uniform="cards")
        for i, r in enumerate(rows):
            card(cards, i // cols, i % cols, r)
        if not rows:
            tk.Label(cards, text="Включите трекеры — здесь появится их состояние",
                     bg="#1c1b24", fg=MUTED, font=("Segoe UI", 11), pady=26).grid(
                         row=0, column=0, sticky="ew", padx=5, pady=5, columnspan=cols)

        online = sum(r.state != "нет связи" for r in rows)
        ready = sum(getattr(r, "ready", False) for r in rows)
        mins = min((r.online_min for r in rows if r.state != "нет связи"), default=0)
        status.configure(text=f"онлайн {online}/{len(rows)} · готовы {ready}/{len(rows)}",
                         bg="#173b2a" if rows and ready == len(rows) else "#3b3020",
                         fg="#86efac" if rows and ready == len(rows) else "#f5b041")
        runtime.configure(text=f"в сети {mins} мин" if rows else "")
        now_local = time.localtime(now)
        clock.configure(text=time.strftime("%H:%M", now_local))
        date.configure(text=time.strftime("%d.%m.%Y", now_local))

        # VR получает исходный дизайн, ПК его не отображает.
        if on_image:
            on_image(panel.draw(force=force, compose=False))

    def on_resize(_event):
        root.after(40, lambda: refresh(force=True))

    def vr_tick():
        try:
            if root.winfo_exists() and on_vr_tick:
                on_vr_tick(root)
            root.after(11, vr_tick)
        except tk.TclError:
            pass

    def tick():
        if cfg_reload():
            panel.last_key = None
            if on_config:
                on_config()
        refresh()
        root.after(500, tick)

    body.bind("<Configure>", on_resize)
    refresh(force=True)
    tick()
    if on_vr_tick:
        root.after(0, vr_tick)
    root.mainloop()
