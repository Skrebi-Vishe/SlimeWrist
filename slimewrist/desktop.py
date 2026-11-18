"""Окно на рабочем столе в стиле SlimeVR: своя тёмная шапка, перетаскивание, масштаб под размер окна."""
import os
import sys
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
    """Показать панель в окне и, при необходимости, обслуживать VR-оверлей.

    Колбэки выполняются в главном потоке Tk: это позволяет держать окно ПК и
    OpenVR в одном процессе без второго подключения к SlimeVR.
    """
    win = Window("SlimeWrist — панель на запястье")
    root = win.root
    view = tk.Label(win.body, bg=BG, bd=0)
    view.pack(expand=True)
    st = {"xy": None, "photo": None, "scale": 1.0, "base": None, "shown": None, "job": None}

    first = panel.draw(force=True)
    iw, ih = first.size
    sh = root.winfo_screenheight() - 90
    scale0 = min(1.0, (sh - BAR_H - 24) / ih)
    root.geometry(f"{int(iw * scale0) + 26}x{int(ih * scale0) + BAR_H + 26}+60+20")

    def compose(img):
        """Панель на фоне окна (без прозрачности) — делаем один раз на кадр."""
        out = Image.new("RGB", img.size, BG)
        out.paste(img, (0, 0), img)
        st["base"] = out

    def fit():
        """Подогнать уже готовую картинку под размер окна. Дёшево: без перерисовки панели."""
        base = st["base"]
        if base is None:
            return
        bw, bh = win.body.winfo_width() - 16, win.body.winfo_height() - 16
        if bw < 50 or bh < 50:
            bw, bh = int(base.width * scale0), int(base.height * scale0)
        sc = min(bw / base.width, bh / base.height, 1.5)
        size = (max(1, int(base.width * sc)), max(1, int(base.height * sc)))
        if st["shown"] == (id(base), size):
            return
        st["scale"] = sc
        out = base if size == base.size else base.resize(size, Image.BILINEAR)
        st["photo"] = ImageTk.PhotoImage(out)
        view.configure(image=st["photo"])
        st["shown"] = (id(base), size)

    def refresh(force=False):
        img = panel.draw(st["xy"], force=force)
        if img is not None:
            compose(img)
            if on_image:
                on_image(img)
            fit()

    def to_panel(e):
        return (e.x / st["scale"], e.y / st["scale"])

    def on_move(e):
        st["xy"] = to_panel(e)
        refresh()                         # подсветка кнопки — сразу, не ждём таймер

    def on_click(e):
        panel.press(to_panel(e), hide_cb=lambda: print("«Скрыть панель» работает только в VR"))
        refresh()

    def on_resize(_e):
        # во время перетаскивания угла не перерисовываем на каждое движение мыши
        if st["job"]:
            root.after_cancel(st["job"])
        st["job"] = root.after(40, fit)

    def tick():
        if cfg_reload():
            panel.last_key = None
            if on_config:
                on_config()
        refresh()
        root.after(250, tick)             # часы, данные трекеров, отсчёт сброса

    def vr_tick():
        try:
            if not root.winfo_exists():
                return
            if on_vr_tick:
                on_vr_tick(root)
            root.after(11, vr_tick)        # примерно частота SteamVR
        except tk.TclError:
            return

    view.bind("<Motion>", on_move)
    view.bind("<Leave>", lambda e: (st.update(xy=None), refresh()))
    view.bind("<Button-1>", on_click)
    win.body.bind("<Configure>", on_resize)
    compose(first)
    fit()
    tick()
    if on_vr_tick:
        root.after(0, vr_tick)
    root.mainloop()
