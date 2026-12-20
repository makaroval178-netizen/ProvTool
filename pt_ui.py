from pt_core import *

# --- GUI ---
import subprocess
import customtkinter as ctk
from tkinter import filedialog, messagebox, StringVar, BooleanVar, IntVar

def _log(message: str):
    """Append a line to provtool.log next to the program (for diagnostics)."""
    try:
        with open(APP_DIR / "provtool.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except Exception:
        pass


# Theme palettes
THEMES = {
    "dark": {
        "bg": "#0f1117",
        "surface": "#181b24",
        "surface2": "#1f2330",
        "surface_hover": "#262b3a",
        "border": "#2d3345",
        "text": "#eef1f6",
        "muted": "#9aa3b2",
        "accent": "#7c5cff",
        "accent_hover": "#947aff",
        "accent_soft": "#2a2345",
        "danger": "#ff5c7a",
        "success": "#3dd68c",
        "warn": "#ffcc66",
        "on_accent": "#ffffff",
        "switch_button": "#ffffff",
    },
    "light": {
        "bg": "#f5f6fa",
        "surface": "#ffffff",
        "surface2": "#f0f2f7",
        "surface_hover": "#e8eaf2",
        "border": "#d9deea",
        "text": "#1c2230",
        "muted": "#6b7485",
        "accent": "#6a54e6",
        "accent_hover": "#5a45d4",
        "accent_soft": "#ece9ff",
        "danger": "#e0465f",
        "success": "#1ea86a",
        "warn": "#d89a2b",
        "on_accent": "#ffffff",
        "switch_button": "#ffffff",
    }
}


def hex_to_rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def build_color_map(old: dict, new: dict) -> dict:
    """Directional map: every color of the old palette -> same slot in the new one."""
    remap = {}
    for key, value in old.items():
        if key in ("on_accent", "switch_button"):
            continue  # white on accent stays white
        remap[str(value).lower()] = new[key]
    return remap


# Properties to remap per widget class
_RECOLOR_PROPS = {
    "CTkFrame": ("fg_color", "bg_color", "border_color"),
    "CTkLabel": ("text_color", "fg_color", "bg_color"),
    "CTkButton": ("fg_color", "bg_color", "hover_color", "text_color", "border_color", "text_color.disabled"),
    "CTkEntry": ("fg_color", "bg_color", "border_color", "text_color", "placeholder_text_color", "border_color.disabled"),
    "CTkSwitch": ("fg_color", "bg_color", "progress_color", "button_color", "text_color", "border_color"),
    "CTkScrollableFrame": ("fg_color", "bg_color", "border_color"),
    "CTkOptionMenu": ("fg_color", "bg_color", "button_color", "text_color"),
    "CTkProgressBar": ("fg_color", "bg_color", "progress_color", "border_color"),
}


def _remap_color(value, prop="", color_map=None):
    if not isinstance(value, str) or not color_map:
        return None
    v = value.strip().lower()
    if v in ("transparent", ""):
        return None
    # White text/knobs sit on the accent color and must stay white in both themes.
    # (In the light theme "surface" is also #ffffff, so we must not remap white here.)
    if v == "#ffffff" and prop in ("text_color", "button_color", "button_hover_color", "text_color.disabled"):
        return None
    return color_map.get(v)


def blend(c1, c2, t):
    # t=0 -> c1, t=1 -> c2
    r1,g1,b1 = hex_to_rgb(c1)
    r2,g2,b2 = hex_to_rgb(c2)
    r = int(r1 + (r2-r1)*t)
    g = int(g1 + (g2-g1)*t)
    b = int(b1 + (b2-b1)*t)
    return f"#{r:02x}{g:02x}{b:02x}"


class Toast(ctk.CTkFrame):
    def __init__(self, master, text, kind="info", theme=None, duration=2600):
        self.theme = theme or THEMES["dark"]
        colors = {
            "info": self.theme["accent"],
            "success": self.theme["success"],
            "error": self.theme["danger"],
            "warn": self.theme["warn"],
        }
        border = colors.get(kind, self.theme["accent"])
        super().__init__(master, fg_color=self.theme["surface2"], corner_radius=12,
                         border_width=1, border_color=border)
        self.label = ctk.CTkLabel(self, text=text, text_color=self.theme["text"],
                                  font=ctk.CTkFont(size=13), wraplength=360, justify="left")
        self.label.pack(padx=14, pady=10)
        self.duration = duration
        self._alpha = 0.0
        self.after(10, self._show)

    def _show(self):
        # simple slide-in by padding simulation handled by parent; just auto-hide
        self.after(self.duration, self._hide)

    def _hide(self):
        try:
            self.destroy()
        except Exception:
            pass


class LauncherOverlay(ctk.CTkToplevel):
    """Transparent-ish overlay shown when Province Launcher is detected."""
    def __init__(self, app, configs, on_apply, on_close):
        super().__init__(app)
        self.app = app
        self.on_apply = on_apply
        self.on_close = on_close
        self.theme = app.theme
        self.title("ProvTool Overlay")
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.lift()
        self.focus_force()
        # transparency color trick for Windows
        self.transparent_color = "#010203"
        self.configure(fg_color=self.transparent_color)
        try:
            self.wm_attributes("-transparentcolor", self.transparent_color)
        except Exception:
            pass

        # card
        self.card = ctk.CTkFrame(self, fg_color=self.theme["surface"], corner_radius=18,
                                 border_width=1, border_color=self.theme["border"])
        self.card.pack(padx=10, pady=10)

        header = ctk.CTkFrame(self.card, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 6))
        title = ctk.CTkLabel(header, text="Кто сегодня играет?",
                             font=ctk.CTkFont(size=17, weight="bold"),
                             text_color=self.theme["text"])
        title.pack(side="left")
        close_btn = ctk.CTkButton(header, text="X", width=32, height=28,
                                  fg_color=self.theme["surface2"], hover_color=self.theme["danger"],
                                  text_color=self.theme["text"], corner_radius=8,
                                  command=self._close)
        close_btn.pack(side="right")

        sub = ctk.CTkLabel(self.card, text="Лаунчер приостановлен. Выберите конфиг для запуска:",
                           font=ctk.CTkFont(size=12), text_color=self.theme["muted"])
        sub.pack(anchor="w", padx=16, pady=(0, 8))

        self.btns_frame = ctk.CTkScrollableFrame(self.card, fg_color=self.theme["surface"],
                                                  width=360, height=220, corner_radius=0)
        self.btns_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.status = ctk.CTkLabel(self.card, text="", font=ctk.CTkFont(size=12),
                                   text_color=self.theme["muted"])
        self.status.pack(anchor="w", padx=16, pady=(0, 12))

        self.render_configs(configs)

        # position centered on screen (re-center once real size is known)
        self.after(250, self._center_self)
        self._center_self()

        # drag support
        self.card.bind("<Button-1>", self._start_drag)
        self.card.bind("<B1-Motion>", self._do_drag)
        self._dragx = 0
        self._dragy = 0

        # fade-in
        self.attributes("-alpha", 0.0)
        self._fade(0.0, 1.0)

    def render_configs(self, configs):
        for w in self.btns_frame.winfo_children():
            w.destroy()
        if not configs:
            empty = ctk.CTkLabel(self.btns_frame, text="Нет сохранённых конфигов.\nДобавьте их в ProvTool.",
                                 font=ctk.CTkFont(size=13), text_color=self.theme["muted"],
                                 justify="center")
            empty.pack(pady=24)
            return
        for name in configs:
            row = ctk.CTkFrame(self.btns_frame, fg_color=self.theme["surface2"], corner_radius=12)
            row.pack(fill="x", padx=4, pady=4)
            lbl = ctk.CTkLabel(row, text=name, font=ctk.CTkFont(size=13, weight="bold"),
                               text_color=self.theme["text"], anchor="w")
            lbl.pack(side="left", padx=12, pady=10, fill="x", expand=True)
            btn = ctk.CTkButton(row, text="Применить", width=100, height=30,
                                fg_color=self.theme["accent"], hover_color=self.theme["accent_hover"],
                                text_color="#ffffff", corner_radius=9,
                                command=lambda n=name: self._apply(n))
            btn.pack(side="right", padx=10, pady=8)

    def set_status(self, text, ok=True):
        self.status.configure(text=text, text_color=self.theme["success"] if ok else self.theme["danger"])

    def _center_self(self):
        try:
            self.update_idletasks()
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            w = max(self.winfo_width(), 380)
            h = max(self.winfo_height(), 300)
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 2)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _apply(self, name):
        self.on_apply(name, self)

    def _start_drag(self, e):
        self._dragx = e.x
        self._dragy = e.y

    def _do_drag(self, e):
        x = self.winfo_x() + (e.x - self._dragx)
        y = self.winfo_y() + (e.y - self._dragy)
        self.geometry(f"+{x}+{y}")

    def _fade(self, a, target, step=0.08):
        a = a + step if target > a else a - step
        done = (a >= target) if target > 0 else (a <= target)
        if done:
            a = target
        try:
            self.attributes("-alpha", a)
        except Exception:
            return
        if not done:
            self.after(16, lambda: self._fade(a, target, step))

    def _close(self):
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
        self.on_close()


class App(ctk.CTk):
    def __init__(self, hidden=False):
        super().__init__()
        self.hidden_start = hidden
        self.tray_icon = None
        if hidden:
            # Hide immediately before any window can appear on the taskbar.
            try:
                self.withdraw()
            except Exception:
                pass
        self.settings = load_settings()
        # Older versions stored the config file itself; now we store its folder.
        stored = str(self.settings.get("game_config_path", "")).strip()
        if stored:
            p = Path(stored)
            if p.is_file() or p.name.lower() == "coreconfig.xml":
                self.settings["game_config_path"] = str(p.parent)
        self.theme_name = self.settings.get("theme", "dark")
        if self.theme_name not in THEMES:
            self.theme_name = "dark"  # тема по умолчанию — тёмная
        self.theme = THEMES[self.theme_name]
        ctk.set_appearance_mode("Dark" if self.theme_name == "dark" else "Light")

        self.title(APP_NAME)
        self.minsize(640, 480)
        self.configure(fg_color=self.theme["bg"])
        if ICON_FILE.exists():
            try:
                self.iconbitmap(str(ICON_FILE))
            except Exception:
                pass

        self.overlay = None
        self._launcher_seen = False
        self._frozen_procs = None
        self._stop_event = threading.Event()
        self._wrap_labels = []
        self._updating = False
        try:
            _sw0 = self.winfo_screenwidth()
        except Exception:
            _sw0 = 1280
        self._wrap = max(200, min(320, int(_sw0 * 0.22)))
        self._wrap_wide = max(360, min(900, int(_sw0 * 0.56)))

        self._build_ui()
        self._apply_theme(initial=True)
        self._center_window()

        # Hotkeys, sounds, resize handling
        self.bind("<Control-F1>", lambda e: self._open_dev_menu())
        self.bind("<Button-1>", self._on_global_click, add="+")
        self._geom_job = None
        self.bind("<Configure>", self._on_resize)

        # startup tasks
        self.after(200, self._startup_tasks)
        self.after(1200, self._start_watchers)
        self.after(3000, self._check_updates_async)  # first update check
        self.after(30 * 60 * 1000, self._update_watch_loop)  # every 30 minutes

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Tray icon lives always: closing the window only hides it,
        # the program keeps working in the tray (autostart mode too).
        self.after(150, self._setup_tray)
        if hidden:
            # Stay in background: only the tray icon is visible.
            self.after(250, lambda: self._hide_to_tray(set_status=False))

    # ---------- Taskbar / tray hiding (Win32) ----------
    def _win32_hwnd(self):
        """Return the stable top-level HWND of this Tk window.

        Tk re-creates the native window when toggling overrideredirect, so the
        handle must be re-read on every call and cached only once per window.
        """
        for getter in (lambda: self.wm_frame(), lambda: self.winfo_id()):
            try:
                value = getter()
                if value:
                    return int(str(value), 16)
            except Exception:
                pass
        return None

    def _win32_show(self, hwnd, cmd):
        try:
            ctypes.windll.user32.ShowWindow(hwnd, cmd)
        except Exception:
            pass

    def _hide_to_tray(self, set_status=True):
        """Fully remove the window (and its taskbar button) while staying alive."""
        hwnd = self._win32_hwnd()
        _log("hide_to_tray: hwnd=%r" % (hwnd,))
        try:
            self.withdraw()
        except Exception:
            pass
        hwnd2 = self._win32_hwnd()
        _log("hide_to_tray: after withdraw hwnd=%r state=%s" % (hwnd2, self.state()))
        if hwnd2:
            self._win32_show(hwnd2, 0)  # SW_HIDE
        if set_status:
            try:
                self.status_dot.configure(text="Свёрнуто в трей")
            except Exception:
                pass

    # ---------- Window placement ----------
    def _center_window(self):
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        # keep the window comfortably inside any monitor resolution
        w = min(980, max(640, sw - 80))
        h = min(640, max(480, sh - 120))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        # text wrap length adapted to the screen
        # narrow card wrap (configs page) and wide wrap (full-width cards)
        self._wrap = max(200, min(320, int(sw * 0.22)))
        self._wrap_wide = max(360, min(900, int(sw * 0.56)))

    def _on_resize(self, event=None):
        # Debounced geometry saving: no heavy work during resize -> no lag.
        if event is not None and (event.widget is not self):
            return
        if self._geom_job:
            try:
                self.after_cancel(self._geom_job)
            except Exception:
                pass
        self._geom_job = self.after(600, self._save_geometry)

    def _save_geometry(self):
        self._geom_job = None
        try:
            if self.state() != "withdrawn":
                self.settings["geometry"] = self.geometry()
                save_settings(self.settings)
        except Exception:
            pass

    def _on_global_click(self, event=None):
        play_sound("click", bool(self.settings.get("sounds_enabled", True)))

    # ---------- Tray (background autostart) ----------
    def _icon_candidates(self):
        cands = [ICON_FILE, APP_DIR / "icon.ico"]
        try:
            base = getattr(sys, "_MEIPASS", None)
            if base:
                cands.append(Path(base) / "icon.ico")
        except Exception:
            pass
        try:
            cands.append(Path(sys.executable).resolve().parent / "icon.ico")
        except Exception:
            pass
        return cands

    def _make_tray_image(self):
        try:
            from PIL import Image, ImageDraw
            for p in self._icon_candidates():
                try:
                    if p.exists():
                        img = Image.open(str(p)).convert("RGBA")
                        img = img.resize((64, 64), Image.LANCZOS)
                        return img
                except Exception:
                    continue
            img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle([4, 4, 60, 60], radius=14, fill=(124, 92, 255, 255))
            d.text((22, 17), 'P', fill=(255, 255, 255, 255))
            return img
        except Exception as e:
            _log("make_tray_image failed: %r" % (e,))
            return None

    def _setup_tray(self):
        if getattr(self, "tray_icon", None) is not None:
            return
        try:
            import pystray
            img = self._make_tray_image()
            if img is None:
                _log("setup_tray: no image -> win32 fallback")
                self._setup_tray_win32()
                return
            menu = pystray.Menu(
                pystray.MenuItem('Показать ProvTool', self._tray_show, default=True),
                pystray.MenuItem('Выход', self._tray_exit)
            )
            self.tray_icon = pystray.Icon('ProvTool', img, 'ProvTool', menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
            _log("setup_tray: pystray started")
        except Exception as e:
            _log("setup_tray: pystray failed: %r" % (e,))
            self.tray_icon = None
            # Fallback: Windows Shell_NotifyIcon (works without pystray/PIL)
            self._setup_tray_win32()

    # ---------- Tray fallback via Win32 Shell_NotifyIcon ----------
    _TRAY_WM_TASKBARCREATED = 0x0400 + 0x1B  # WM_USER + 27

    def _setup_tray_win32(self):
        """Minimal tray icon via Shell_NotifyIconW (no external deps).

        The icon shows in the tray; double-click the app window or restore it
        from the tray menu to bring the window back. Exit is available from
        the window itself.
        """
        try:
            import ctypes
            from ctypes import wintypes

            class NOTIFYICONDATAW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("hWnd", wintypes.HWND),
                    ("uID", wintypes.UINT),
                    ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT),
                    ("hIcon", wintypes.HANDLE),
                    ("szTip", wintypes.WCHAR * 128),
                    ("dwState", wintypes.DWORD),
                    ("dwStateMask", wintypes.DWORD),
                    ("szInfo", wintypes.WCHAR * 256),
                    ("uVersion", wintypes.UINT),
                    ("szInfoTitle", wintypes.WCHAR * 64),
                    ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", wintypes.BYTE * 16),
                    ("hBalloonIcon", wintypes.HANDLE),
                ]

            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = int(self.wm_frame(), 16)
            nid.uID = 1
            nid.uFlags = 0x01 | 0x02 | 0x04  # NIF_MESSAGE | NIF_ICON | NIF_TIP
            nid.uCallbackMessage = 0x8000     # WM_APP
            icon = None
            for p in self._icon_candidates():
                try:
                    if p.exists():
                        icon = ctypes.windll.user32.LoadImageW(
                            None, str(p), 1, 0, 0, 0x00000010 | 0x00000040)
                        if icon:
                            break
                except Exception:
                    continue
            nid.hIcon = icon or ctypes.windll.user32.LoadIconW(None, 32512)
            nid.szTip = "ProvTool — правый клик по окну, чтобы скрыть/показать"
            ok = bool(ctypes.windll.shell32.Shell_NotifyIconW(0, ctypes.byref(nid)))
            _log("win32 tray add: ok=%s hwnd=%s" % (ok, nid.hWnd))
            self._tray_win32 = ok
            self._nid = nid
            if ok:
                self.bind("<Double-Button-3>", lambda e: self._tray_show())
        except Exception as e:
            _log("win32 tray failed: %r" % (e,))
            self._tray_win32 = False

    def _remove_tray_win32(self):
        try:
            if getattr(self, "_tray_win32", False):
                import ctypes
                ctypes.windll.shell32.Shell_NotifyIconW(0x01, ctypes.byref(self._nid))
                self._tray_win32 = False
        except Exception:
            pass

    def _tray_show(self, icon=None, item=None):
        self.after(0, self._show_window)

    def _show_window(self):
        geom = str(self.settings.get("geometry", "")).strip()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        if geom and "x" in geom:
            try:
                wh = geom.split("+")[0]
                w, h = (int(x) for x in wh.split("x"))
                w = max(640, min(1600, w))
                h = max(480, min(1200, h))
                x = max(0, min((sw - w) // 2, (sw - w)))
                y = max(0, min((sh - h) // 2, (sh - h)))
                self.geometry(f"{w}x{h}+{x}+{y}")
            except Exception:
                self._center_window()
        else:
            self._center_window()
        # restore normal frame so the taskbar button comes back
        try:
            self.overrideredirect(False)
        except Exception:
            pass
        self.deiconify()
        try:
            self.update_idletasks()
        except Exception:
            pass
        hwnd = self._win32_hwnd()
        if hwnd:
            self._win32_show(hwnd, 9)  # SW_RESTORE
        self.lift()
        try:
            self.status_dot.configure(text="Работает")
        except Exception:
            pass
        try:
            self.attributes('-topmost', True)
            self.after(400, lambda: self.attributes('-topmost', False))
        except Exception:
            pass

    def _tray_exit(self, icon=None, item=None):
        self.after(0, lambda: self._on_close(exit_app=True))

    # ---------- UI ----------
    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar = ctk.CTkFrame(self, width=240, corner_radius=0, fg_color=self.theme["surface"])
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(28, 18))
        self.logo_badge = ctk.CTkFrame(brand, width=44, height=44, corner_radius=14, fg_color=self.theme["accent"])
        self.logo_badge.pack(side="left")
        self.logo_badge.pack_propagate(False)
        logo_img = None
        try:
            if ICON_FILE.exists():
                from PIL import Image
                pil = Image.open(str(ICON_FILE)).convert("RGBA").resize((34, 34), Image.LANCZOS)
                logo_img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(34, 34))
        except Exception:
            logo_img = None
        if logo_img is not None:
            logo_t = ctk.CTkLabel(self.logo_badge, image=logo_img, text="")
        else:
            logo_t = ctk.CTkLabel(self.logo_badge, text="P", font=ctk.CTkFont(size=20, weight="bold"), text_color="#ffffff")
        logo_t.place(relx=0.5, rely=0.5, anchor="center")
        name_box = ctk.CTkFrame(brand, fg_color="transparent")
        name_box.pack(side="left", padx=12)
        self.app_name_lbl = ctk.CTkLabel(name_box, text="ProvTool", font=ctk.CTkFont(size=20, weight="bold"),
                                          text_color=self.theme["text"])
        self.app_name_lbl.pack(anchor="w")
        self.app_sub_lbl = ctk.CTkLabel(name_box, text="для MTA Province", font=ctk.CTkFont(size=11),
                                         text_color=self.theme["muted"])
        self.app_sub_lbl.pack(anchor="w")

        self.nav_items = {}
        nav = [
            ("configs", "Конфиги"),
            ("cleanup", "Очистка видео"),
            ("settings", "Настройки"),
        ]
        self.nav_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.nav_frame.pack(fill="x", padx=12, pady=10)
        for key, label in nav:
            btn = ctk.CTkButton(self.nav_frame, text=label, height=42, corner_radius=12,
                                anchor="w", fg_color="transparent", hover_color=self.theme["surface_hover"],
                                text_color=self.theme["text"], font=ctk.CTkFont(size=14),
                                command=lambda k=key: self.show_page(k))
            btn.pack(fill="x", pady=4)
            self.nav_items[key] = btn

        # bottom sidebar
        bottom = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=16, pady=18)
        self.version_lbl = ctk.CTkLabel(bottom, text=f"v{APP_VERSION}", font=ctk.CTkFont(size=11),
                                        text_color=self.theme["muted"])
        self.version_lbl.pack(anchor="w")
        self.status_dot = ctk.CTkLabel(bottom, text="Работает", font=ctk.CTkFont(size=11),
                                       text_color=self.theme["success"])
        self.status_dot.pack(anchor="w", pady=(4, 0))

        # Main content
        self.main = ctk.CTkFrame(self, corner_radius=0, fg_color=self.theme["bg"])
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.grid_rowconfigure(1, weight=1)
        self.main.grid_columnconfigure(0, weight=1)

        # Header
        self.header = ctk.CTkFrame(self.main, fg_color="transparent")
        self.header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 0))
        self.header.grid_columnconfigure(0, weight=1)
        self.page_title = ctk.CTkLabel(self.header, text="Конфиги", font=ctk.CTkFont(size=28, weight="bold"),
                                       text_color=self.theme["text"])
        self.page_title.grid(row=0, column=0, sticky="w")
        self.page_sub = ctk.CTkLabel(self.header, text="Управление конфигами MTA Province",
                                     font=ctk.CTkFont(size=13), text_color=self.theme["muted"])
        self.page_sub.grid(row=1, column=0, sticky="w", pady=(4, 0))

        # Theme toggle in header
        self.theme_btn = ctk.CTkButton(self.header, text="Светлая", width=120, height=36,
                                       corner_radius=10, fg_color=self.theme["surface2"],
                                       hover_color=self.theme["surface_hover"],
                                       text_color=self.theme["text"], command=self.toggle_theme)
        self.theme_btn.grid(row=0, column=1, rowspan=2, sticky="e")

        # Pages container
        self.pages = {}
        self.page_container = ctk.CTkFrame(self.main, fg_color="transparent")
        self.page_container.grid(row=1, column=0, sticky="nsew", padx=28, pady=20)
        self.page_container.grid_rowconfigure(0, weight=1)
        self.page_container.grid_columnconfigure(0, weight=1)

        self._build_configs_page()
        self._build_cleanup_page()
        self._build_settings_page()

        self.show_page("configs")

    def _card(self, parent, **kwargs):
        return ctk.CTkFrame(parent, fg_color=self.theme["surface"], corner_radius=16,
                            border_width=1, border_color=self.theme["border"], **kwargs)

    def _build_configs_page(self):
        page = ctk.CTkFrame(self.page_container, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_columnconfigure(1, weight=1)
        page.grid_rowconfigure(1, weight=1)
        self.pages["configs"] = page

        # Left: target path + apply
        left = self._card(page)
        left.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 10), pady=0)
        left.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(left, text="Папка с конфигом игры", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 4))
        ctk.CTkLabel(left, text="Выберите папку, в которой лежит coreconfig.xml. Именно он будет заменяться.",
                     font=ctk.CTkFont(size=12), text_color=self.theme["muted"], wraplength=self._wrap,
                     justify="left", anchor="w").grid(
            row=1, column=0, sticky="w", padx=20, pady=(0, 12))

        path_row = ctk.CTkFrame(left, fg_color="transparent")
        path_row.grid(row=2, column=0, sticky="ew", padx=20)
        path_row.grid_columnconfigure(0, weight=1)
        self.game_path_var = StringVar(value=self.settings.get("game_config_path", ""))
        self.game_path_entry = ctk.CTkEntry(path_row, textvariable=self.game_path_var, height=40,
                                            corner_radius=10, fg_color=self.theme["surface2"],
                                            border_color=self.theme["border"], text_color=self.theme["text"],
                                            placeholder_text="C:/.../MTA San Andreas 1.6/MTA/config")
        self.game_path_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        pick_btn = ctk.CTkButton(path_row, text="Обзор", width=90, height=40, corner_radius=10,
                                 fg_color=self.theme["surface2"], hover_color=self.theme["surface_hover"],
                                 text_color=self.theme["text"], command=self._pick_game_config)
        pick_btn.grid(row=0, column=1)

        # configs list
        self.configs_count_lbl = ctk.CTkLabel(left, text="Сохранённые конфиги", font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=self.theme["text"])
        self.configs_count_lbl.grid(row=3, column=0, sticky="w", padx=20, pady=(20, 6))
        self.configs_scroll = ctk.CTkScrollableFrame(left, fg_color=self.theme["surface"],
                                                     corner_radius=0)
        self.configs_scroll.grid(row=4, column=0, sticky="nsew", padx=10, pady=(0, 10))
        left.grid_rowconfigure(4, weight=1)

        apply_row = ctk.CTkFrame(left, fg_color="transparent")
        apply_row.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 18))
        apply_row.grid_columnconfigure(0, weight=1)
        self.apply_btn = ctk.CTkButton(apply_row, text="Применить выбранный", height=42, corner_radius=12,
                                       fg_color=self.theme["accent"], hover_color=self.theme["accent_hover"],
                                       text_color="#ffffff", font=ctk.CTkFont(size=14, weight="bold"),
                                       command=self._apply_selected_config)
        self.apply_btn.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.delete_cfg_btn = ctk.CTkButton(apply_row, text="Удалить", width=100, height=42, corner_radius=12,
                                            fg_color=self.theme["surface2"], hover_color=self.theme["danger"],
                                            text_color=self.theme["text"], command=self._delete_selected_config)
        self.delete_cfg_btn.grid(row=0, column=1)

        # Right: add config
        right = self._card(page)
        right.grid(row=0, column=1, sticky="new", padx=(10, 0), pady=0)
        right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(right, text="Добавить конфиг", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 4))
        ctk.CTkLabel(right, text="Загрузите файл coreconfig и дайте ему понятное имя (например, аккаунт).",
                     font=ctk.CTkFont(size=12), text_color=self.theme["muted"], wraplength=self._wrap,
                     justify="left", anchor="w").grid(
            row=1, column=0, sticky="w", padx=20, pady=(0, 12))

        self.new_config_name = StringVar()
        self.name_entry = ctk.CTkEntry(right, textvariable=self.new_config_name, height=40,
                                       corner_radius=10, fg_color=self.theme["surface2"],
                                       border_color=self.theme["border"], text_color=self.theme["text"],
                                       placeholder_text="Название (например: Основной аккаунт)")
        self.name_entry.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))

        self.src_config_path = StringVar()
        src_row = ctk.CTkFrame(right, fg_color="transparent")
        src_row.grid(row=3, column=0, sticky="ew", padx=20)
        src_row.grid_columnconfigure(0, weight=1)
        self.src_entry = ctk.CTkEntry(src_row, textvariable=self.src_config_path, height=40,
                                      corner_radius=10, fg_color=self.theme["surface2"],
                                      border_color=self.theme["border"], text_color=self.theme["text"],
                                      placeholder_text="Файл coreconfig для импорта")
        self.src_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(src_row, text="Выбрать", width=90, height=40, corner_radius=10,
                      fg_color=self.theme["surface2"], hover_color=self.theme["surface_hover"],
                      text_color=self.theme["text"], command=self._pick_src_config).grid(row=0, column=1)

        ctk.CTkButton(right, text="Сохранить конфиг", height=42, corner_radius=12,
                      fg_color=self.theme["accent"], hover_color=self.theme["accent_hover"],
                      text_color="#ffffff", font=ctk.CTkFont(size=14, weight="bold"),
                      command=self._save_config).grid(row=4, column=0, sticky="ew", padx=20, pady=16)

        hint = ctk.CTkLabel(right, text=f"Совет: можно сохранить до {MAX_CONFIGS} конфигов и переключать их при запуске лаунчера.",
                            font=ctk.CTkFont(size=11), text_color=self.theme["muted"], wraplength=self._wrap,
                            justify="left", anchor="w")
        hint.grid(row=5, column=0, sticky="w", padx=20, pady=(0, 18))

        # Right bottom: quick info
        info = self._card(page)
        info.grid(row=1, column=1, sticky="sew", padx=(10, 0), pady=(16, 0))
        info.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(info, text="Как это работает", font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 8))
        info_text = ("- Сохраните нужные coreconfig под понятными именами.\n"
                     "- Выберите папку, в которой лежит coreconfig.xml (обычно MTA/config).\n"
                     "- При обнаружении 'Province Launcher' появится окно выбора конфига.\n"
                     "- Нажмите 'Применить' - файл будет заменён перед запуском игры.")
        ctk.CTkLabel(info, text=info_text, font=ctk.CTkFont(size=12), text_color=self.theme["muted"],
                     justify="left", anchor="w", wraplength=self._wrap).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 16))

        self.selected_config = StringVar(value=self.settings.get("last_selected_config", ""))
        self._refresh_configs_list()


    def _build_cleanup_page(self):
        page = ctk.CTkFrame(self.page_container, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        self.pages["cleanup"] = page

        card = self._card(page)
        card.grid(row=0, column=0, sticky="new")
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(card, text="Автоочистка старых видео", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 4))
        ctk.CTkLabel(card, text="ProvTool будет автоматически удалять старые видео из выбранной папки.",
                     font=ctk.CTkFont(size=12), text_color=self.theme["muted"], wraplength=self._wrap_wide,
                     justify="left", anchor="w").grid(row=1, column=0, sticky="w", padx=20, pady=(0, 12))

        self.cleanup_enabled_var = BooleanVar(value=bool(self.settings.get("cleanup_enabled", False)))
        toggle_row = ctk.CTkFrame(card, fg_color="transparent")
        toggle_row.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))
        ctk.CTkLabel(toggle_row, text="Включить автоудаление", font=ctk.CTkFont(size=14),
                     text_color=self.theme["text"]).pack(side="left")
        self.cleanup_switch = ctk.CTkSwitch(toggle_row, text="", variable=self.cleanup_enabled_var,
                                            command=self._on_cleanup_toggle,
                                            fg_color=self.theme["border"], progress_color=self.theme["accent"],
                                            button_color="#ffffff", button_hover_color="#f0f0f0")
        self.cleanup_switch.pack(side="right")

        # folder
        ctk.CTkLabel(card, text="Папка с видео", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=self.theme["text"]).grid(row=3, column=0, sticky="w", padx=20, pady=(8, 6))
        folder_row = ctk.CTkFrame(card, fg_color="transparent")
        folder_row.grid(row=4, column=0, sticky="ew", padx=20)
        folder_row.grid_columnconfigure(0, weight=1)
        self.cleanup_folder_var = StringVar(value=self.settings.get("cleanup_folder", ""))
        self.cleanup_folder_entry = ctk.CTkEntry(folder_row, textvariable=self.cleanup_folder_var, height=40,
                                                 corner_radius=10, fg_color=self.theme["surface2"],
                                                 border_color=self.theme["border"], text_color=self.theme["text"],
                                                 placeholder_text="Выберите папку с видео")
        self.cleanup_folder_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(folder_row, text="Обзор", width=90, height=40, corner_radius=10,
                      fg_color=self.theme["surface2"], hover_color=self.theme["surface_hover"],
                      text_color=self.theme["text"], command=self._pick_cleanup_folder).grid(row=0, column=1)

        # days
        days_row = ctk.CTkFrame(card, fg_color="transparent")
        days_row.grid(row=5, column=0, sticky="ew", padx=20, pady=(16, 6))
        ctk.CTkLabel(days_row, text="Удалять видео старше (дней):", font=ctk.CTkFont(size=13),
                     text_color=self.theme["text"]).pack(side="left")
        self.cleanup_days_var = StringVar(value=str(self.settings.get("cleanup_days", 30)))
        self.days_entry = ctk.CTkEntry(days_row, textvariable=self.cleanup_days_var, width=90, height=38,
                                       corner_radius=10, fg_color=self.theme["surface2"],
                                       border_color=self.theme["border"], text_color=self.theme["text"],
                                       justify="center")
        self.days_entry.pack(side="left", padx=12)

        self.days_hint = ctk.CTkLabel(days_row, text="(например: 7, 14, 30)", font=ctk.CTkFont(size=12),
                                      text_color=self.theme["muted"])
        self.days_hint.pack(side="left")

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=6, column=0, sticky="ew", padx=20, pady=(18, 20))
        actions.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(actions, text="Сохранить настройки очистки", height=42, corner_radius=12,
                      fg_color=self.theme["accent"], hover_color=self.theme["accent_hover"],
                      text_color="#ffffff", font=ctk.CTkFont(size=14, weight="bold"),
                      command=self._save_cleanup_settings).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(actions, text="Очистить сейчас", width=160, height=42, corner_radius=12,
                      fg_color=self.theme["surface2"], hover_color=self.theme["surface_hover"],
                      text_color=self.theme["text"], command=self._run_cleanup_now).grid(row=0, column=1)

        # status card
        status_card = self._card(page)
        status_card.grid(row=1, column=0, sticky="new", pady=(16, 0))
        status_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(status_card, text="Статус", font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 6))
        self.cleanup_status = ctk.CTkLabel(status_card, text="Автоочистка проверяется при запуске и затем каждые 30 минут.",
                                           font=ctk.CTkFont(size=12), text_color=self.theme["muted"],
                                           justify="left", anchor="w", wraplength=self._wrap_wide)
        self.cleanup_status.grid(row=1, column=0, sticky="w", padx=20, pady=(0, 16))

    def _build_settings_page(self):
        page = ctk.CTkFrame(self.page_container, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        self.pages["settings"] = page

        card = self._card(page)
        card.grid(row=0, column=0, sticky="new")
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(card, text="Настройки приложения", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 4))
        ctk.CTkLabel(card, text="Персонализация и поведение ProvTool.",
                     font=ctk.CTkFont(size=12), text_color=self.theme["muted"]).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 12))

        # Theme
        theme_row = ctk.CTkFrame(card, fg_color="transparent")
        theme_row.grid(row=2, column=0, sticky="ew", padx=20, pady=8)
        theme_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(theme_row, text="Тема оформления", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(theme_row, text="Тёмная или светлая тема интерфейса", font=ctk.CTkFont(size=12),
                     text_color=self.theme["muted"]).grid(row=1, column=0, sticky="w")
        self.theme_switch_var = BooleanVar(value=(self.theme_name == "light"))
        self.theme_switch = ctk.CTkSwitch(theme_row, text="Светлая", variable=self.theme_switch_var,
                                          command=self._on_theme_switch,
                                          fg_color=self.theme["border"], progress_color=self.theme["accent"],
                                          button_color="#ffffff", button_hover_color="#f0f0f0",
                                          text_color=self.theme["text"])
        self.theme_switch.grid(row=0, column=1, rowspan=2, sticky="e")

        # Autostart
        auto_row = ctk.CTkFrame(card, fg_color="transparent")
        auto_row.grid(row=3, column=0, sticky="ew", padx=20, pady=8)
        auto_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(auto_row, text="Запускать вместе с Windows", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(auto_row, text="ProvTool будет автоматически запускаться при входе в систему", font=ctk.CTkFont(size=12),
                     text_color=self.theme["muted"], wraplength=self._wrap_wide, justify="left",
                     anchor="w").grid(row=1, column=0, sticky="w")
        self.autostart_var = BooleanVar(value=bool(self.settings.get("autostart", True)))
        self.autostart_switch = ctk.CTkSwitch(auto_row, text="Вкл", variable=self.autostart_var,
                                              command=self._on_autostart_toggle,
                                              fg_color=self.theme["border"], progress_color=self.theme["accent"],
                                              button_color="#ffffff", button_hover_color="#f0f0f0",
                                              text_color=self.theme["text"])
        self.autostart_switch.grid(row=0, column=1, rowspan=2, sticky="e")

        # Launcher path (optional)
        launch_row = ctk.CTkFrame(card, fg_color="transparent")
        launch_row.grid(row=4, column=0, sticky="ew", padx=20, pady=8)
        launch_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(launch_row, text="Путь к Province Launcher (необязательно)", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(launch_row, text="Если выбрать файл лаунчера, его запуск будет отслеживаться точнее", font=ctk.CTkFont(size=12),
                     text_color=self.theme["muted"], wraplength=self._wrap_wide, justify="left",
                     anchor="w").grid(row=1, column=0, sticky="w")
        lrow = ctk.CTkFrame(launch_row, fg_color="transparent")
        lrow.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        lrow.grid_columnconfigure(0, weight=1)
        self.launcher_path_var = StringVar(value=self.settings.get("launcher_path", ""))
        ctk.CTkEntry(lrow, textvariable=self.launcher_path_var, height=38, corner_radius=10,
                     fg_color=self.theme["surface2"], border_color=self.theme["border"],
                     text_color=self.theme["text"],
                     placeholder_text="C:/.../Province Launcher.exe").grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(lrow, text="Обзор", width=90, height=38, corner_radius=10,
                      fg_color=self.theme["surface2"], hover_color=self.theme["surface_hover"],
                      text_color=self.theme["text"], command=self._pick_launcher_path).grid(row=0, column=1)

        # Sounds
        snd_row = ctk.CTkFrame(card, fg_color="transparent")
        snd_row.grid(row=5, column=0, sticky="ew", padx=20, pady=8)
        snd_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(snd_row, text="Звуки интерфейса", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(snd_row, text="Тихие звуки нажатий, ошибок и успешных действий", font=ctk.CTkFont(size=12),
                     text_color=self.theme["muted"]).grid(row=1, column=0, sticky="w")
        self.sounds_var = BooleanVar(value=bool(self.settings.get("sounds_enabled", True)))
        self.sounds_switch = ctk.CTkSwitch(snd_row, text="Вкл", variable=self.sounds_var,
                                           command=self._on_sounds_toggle,
                                           fg_color=self.theme["border"], progress_color=self.theme["accent"],
                                           button_color="#ffffff", button_hover_color="#f0f0f0",
                                           text_color=self.theme["text"])
        self.sounds_switch.grid(row=0, column=1, rowspan=2, sticky="e")

        # Save settings button
        save_row = ctk.CTkFrame(card, fg_color="transparent")
        save_row.grid(row=6, column=0, sticky="ew", padx=20, pady=(12, 18))
        ctk.CTkButton(save_row, text="Сохранить настройки", height=40, corner_radius=12,
                      fg_color=self.theme["accent"], hover_color=self.theme["accent_hover"],
                      text_color="#ffffff", font=ctk.CTkFont(size=14, weight="bold"),
                      command=self._save_settings_page).grid(row=0, column=0, sticky="w")

        # Folder info
        info = self._card(page)
        info.grid(row=1, column=0, sticky="new", pady=(16, 0))
        info.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(info, text="Данные программы", font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=self.theme["text"]).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 8))
        ctk.CTkLabel(info, text=f"Папка программы: {APP_DIR}", font=ctk.CTkFont(size=12),
                     text_color=self.theme["muted"], wraplength=self._wrap_wide, justify="left", anchor="w").grid(row=1, column=0, sticky="w", padx=20, pady=2)
        ctk.CTkLabel(info, text=f"Настройки: {SETTINGS_FILE.name} (зашифровано)", font=ctk.CTkFont(size=12),
                     text_color=self.theme["muted"]).grid(row=2, column=0, sticky="w", padx=20, pady=2)
        ctk.CTkLabel(info, text=f"Конфиги: папка configs/", font=ctk.CTkFont(size=12),
                     text_color=self.theme["muted"]).grid(row=3, column=0, sticky="w", padx=20, pady=(2, 16))


    # ---------- Navigation / Theme ----------
    def show_page(self, key):
        self._current_page = key
        for k, frame in self.pages.items():
            if k == key:
                frame.grid(row=0, column=0, sticky="nsew")
            else:
                frame.grid_remove()
        # nav highlight
        for k, btn in self.nav_items.items():
            if k == key:
                btn.configure(fg_color=self.theme["accent_soft"], text_color=self.theme["accent"])
            else:
                btn.configure(fg_color="transparent", text_color=self.theme["text"])
        titles = {
            "configs": ("Конфиги", "Управление конфигами MTA Province"),
            "cleanup": ("Очистка видео", "Автоматическое удаление старых видео"),
            "settings": ("Настройки", "Персонализация и поведение ProvTool"),
        }
        t, s = titles.get(key, ("ProvTool", ""))
        self.page_title.configure(text=t)
        self.page_sub.configure(text=s)

    def toggle_theme(self):
        # Called from the header button: flip to the other theme.
        new = "light" if self.theme_name == "dark" else "dark"
        self._set_theme(new)

    def _on_theme_switch(self):
        # Called from the settings switch: follow the switch state.
        self._set_theme("light" if self.theme_switch_var.get() else "dark")

    def _set_theme(self, new):
        if new not in THEMES:
            return
        if new == self.theme_name:
            return
        old = getattr(self, "_applied_theme", self.theme_name)
        self.theme_name = new
        self.settings["theme"] = new
        self.theme = THEMES[new]
        ctk.set_appearance_mode("Dark" if new == "dark" else "Light")
        self._apply_theme(old_name=old)
        save_settings(self.settings)
        self._toast("Тема переключена", "info")

    def _apply_theme(self, initial=False, old_name=None):
        t = self.theme
        # remember the visible page BEFORE recolor (hidden frames may lose winfo_manager)
        current = getattr(self, "_current_page", None)
        if current not in self.pages:
            current = "configs"

        # Directional recolor ONLY when actually switching themes: old palette -> new palette.
        # (A symmetric map would flip colors back on every call — that broke light/dark.)
        if old_name and old_name in THEMES and old_name != self.theme_name:
            self._recolor_tree(self, build_color_map(THEMES[old_name], t))
        self._applied_theme = self.theme_name

        self.configure(fg_color=t["bg"])
        self.theme_btn.configure(fg_color=t["surface2"], hover_color=t["surface_hover"], text_color=t["text"],
                                 text=("Тёмная" if self.theme_name == "light" else "Светлая"))
        # sync switch without re-triggering the command
        if hasattr(self, "theme_switch_var"):
            self.theme_switch_var.set(self.theme_name == "light")
        self._fix_scrollables(self)
        # restore nav highlight + page title
        self.show_page(current)

    def _recolor_tree(self, widget, color_map):
        """Remap old-theme colors to the new palette across all widgets."""
        for child in widget.winfo_children():
            try:
                cls = type(child).__name__
                props = _RECOLOR_PROPS.get(cls)
                if props:
                    updates = {}
                    for prop in props:
                        try:
                            cur = child.cget(prop)
                        except Exception:
                            continue
                        mapped = _remap_color(cur, prop, color_map)
                        if mapped:
                            updates[prop] = mapped
                    if updates:
                        child.configure(**updates)
            except Exception:
                pass
            try:
                self._recolor_tree(child, color_map)
            except Exception:
                pass

    def _fix_scrollables(self, widget):
        """CTkScrollableFrame is a raw tk.Frame with its own canvas:
        neither follows the CTk theme, so recolor them manually."""
        import tkinter as tk
        t = self.theme
        for child in widget.winfo_children():
            try:
                if isinstance(child, ctk.CTkScrollableFrame):
                    bg = t["surface"]
                    try:
                        tk.Frame.configure(child, bg=bg)
                    except Exception:
                        pass
                    try:
                        child._parent_frame.configure(fg_color=bg, border_color=t["border"])
                    except Exception:
                        pass
                    try:
                        child._parent_canvas.configure(bg=bg)
                    except Exception:
                        pass
                    try:
                        child._scrollbar.configure(fg_color=t["surface2"], button_color=t["border"],
                                                   button_hover_color=t["accent"])
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                self._fix_scrollables(child)
            except Exception:
                pass


    # ---------- Actions ----------
    def _toast(self, text, kind="info"):
        # sounds for manual actions: success / error
        if kind == "success":
            play_sound("success", bool(self.settings.get("sounds_enabled", True)))
        elif kind == "error":
            play_sound("error", bool(self.settings.get("sounds_enabled", True)))
        try:
            toast = Toast(self, text, kind=kind, theme=self.theme)
            toast.place(relx=1.0, rely=1.0, x=-24, y=-24, anchor="se")
            self.after(2800, lambda: toast.destroy() if toast.winfo_exists() else None)
        except Exception:
            pass

    def _pick_game_config(self):
        path = filedialog.askdirectory(title="Выберите папку с coreconfig.xml")
        if not path:
            return
        path = str(Path(path))
        self.game_path_var.set(path)
        self.settings["game_config_path"] = path
        save_settings(self.settings)
        self._toast("Папка с конфигом сохранена", "success")

    def _pick_src_config(self):
        path = filedialog.askopenfilename(title="Выберите конфиг для импорта",
                                          filetypes=[("XML/Config", "*.xml;*.*"), ("All files", "*.*")])
        if path:
            self.src_config_path.set(path)
            # auto fill name
            if not self.new_config_name.get().strip():
                base = Path(path).stem
                if base.lower() == "coreconfig":
                    base = "config_" + datetime.now().strftime("%Y%m%d_%H%M")
                self.new_config_name.set(base)

    def _save_config(self):
        src = self.src_config_path.get().strip()
        name = self.new_config_name.get().strip()
        ok, msg = save_config_from_path(src, name)
        if ok:
            self._toast(msg, "success")
            self.src_config_path.set("")
            self.new_config_name.set("")
            self._refresh_configs_list()
        else:
            self._toast(msg, "error")

    def _refresh_configs_list(self):
        for w in self.configs_scroll.winfo_children():
            w.destroy()
        configs = list_configs()
        try:
            self.configs_count_lbl.configure(text=f"Сохранённые конфиги ({len(configs)}/{MAX_CONFIGS})")
        except Exception:
            pass
        if not configs:
            lbl = ctk.CTkLabel(self.configs_scroll, text="Пока нет сохранённых конфигов.",
                               font=ctk.CTkFont(size=13), text_color=self.theme["muted"])
            lbl.pack(pady=30)
            return
        current = self.selected_config.get()
        for name in configs:
            row = ctk.CTkFrame(self.configs_scroll, fg_color=self.theme["surface2"], corner_radius=12,
                               border_width=1, border_color=(self.theme["accent"] if name == current else self.theme["border"]))
            row.pack(fill="x", padx=4, pady=4)
            row.bind("<Button-1>", lambda e, n=name: self._select_config(n))
            lbl = ctk.CTkLabel(row, text=name, font=ctk.CTkFont(size=13),
                               text_color=self.theme["text"], anchor="w")
            lbl.pack(side="left", padx=12, pady=10, fill="x", expand=True)
            lbl.bind("<Button-1>", lambda e, n=name: self._select_config(n))
            btn = ctk.CTkButton(row, text="Выбрать", width=84, height=28, corner_radius=8,
                                fg_color=(self.theme["accent"] if name == current else self.theme["surface"]),
                                hover_color=self.theme["accent_hover"],
                                text_color=("#ffffff" if name == current else self.theme["text"]),
                                command=lambda n=name: self._select_config(n))
            btn.pack(side="right", padx=10)

    def _select_config(self, name):
        self.selected_config.set(name)
        self.settings["last_selected_config"] = name
        save_settings(self.settings)
        self._refresh_configs_list()

    def _apply_selected_config(self):
        name = self.selected_config.get().strip()
        if not name:
            self._toast("Выберите конфиг из списка.", "warn")
            return
        target = self.game_path_var.get().strip()
        if not target:
            self._toast("Укажите путь к coreconfig игры.", "warn")
            return
        self.settings["game_config_path"] = target
        save_settings(self.settings)
        ok, msg = apply_config(name, target)
        self._toast(msg, "success" if ok else "error")

    def _delete_selected_config(self):
        name = self.selected_config.get().strip()
        if not name:
            self._toast("Выберите конфиг для удаления.", "warn")
            return
        if not messagebox.askyesno("Удаление", f"Удалить конфиг '{name}'?", parent=self):
            return
        ok, msg = delete_config(name)
        if ok:
            if self.settings.get("last_selected_config") == name:
                self.settings["last_selected_config"] = ""
                self.selected_config.set("")
                save_settings(self.settings)
            self._refresh_configs_list()
        self._toast(msg, "success" if ok else "error")

    def _pick_cleanup_folder(self):
        path = filedialog.askdirectory(title="Выберите папку с видео")
        if path:
            self.cleanup_folder_var.set(path)

    def _on_cleanup_toggle(self):
        self.settings["cleanup_enabled"] = bool(self.cleanup_enabled_var.get())
        save_settings(self.settings)
        self._toast("Настройка автоочистки сохранена", "info")

    def _save_cleanup_settings(self):
        folder = self.cleanup_folder_var.get().strip()
        days_raw = self.cleanup_days_var.get().strip()
        try:
            days = int(days_raw)
            if days < 1 or days > 3650:
                raise ValueError()
        except Exception:
            self._toast("Укажите срок в днях (число от 1 до 3650).", "error")
            return
        self.settings["cleanup_folder"] = folder
        self.settings["cleanup_days"] = days
        self.settings["cleanup_enabled"] = bool(self.cleanup_enabled_var.get())
        save_settings(self.settings)
        self._toast("Настройки очистки сохранены", "success")

    def _run_cleanup_now(self):
        folder = self.cleanup_folder_var.get().strip()
        try:
            days = int(self.cleanup_days_var.get().strip())
        except Exception:
            days = 30
        if not folder:
            self._toast("Сначала выберите папку.", "warn")
            return
        def work():
            deleted, freed = cleanup_old_videos(folder, days)
            mb = freed / (1024 * 1024)
            msg = f"Удалено файлов: {deleted}, освобождено: {mb:.1f} МБ"
            self.after(0, lambda: self.cleanup_status.configure(text=msg))
            self.after(0, lambda: self._toast(msg, "success" if deleted > 0 else "info"))
        threading.Thread(target=work, daemon=True).start()

    def _on_autostart_toggle(self):
        enabled = bool(self.autostart_var.get())
        ok = set_autostart(enabled)
        if ok:
            self.settings["autostart"] = enabled
            save_settings(self.settings)
            self._toast("Автозагрузка " + ("включена" if enabled else "выключена"), "success")
        else:
            # revert
            self.autostart_var.set(not enabled)
            self._toast("Не удалось изменить автозагрузку.", "error")

    def _pick_launcher_path(self):
        path = filedialog.askopenfilename(
            title="Выберите Province Launcher",
            filetypes=[("Исполняемый файл", "*.exe"), ("Все файлы", "*.*")])
        if path:
            self.launcher_path_var.set(path)

    def _on_sounds_toggle(self):
        enabled = bool(self.sounds_var.get())
        self.settings["sounds_enabled"] = enabled
        save_settings(self.settings)
        if enabled:
            play_sound("success", True)
            self._toast("Звуки включены", "success")
        else:
            self._toast("Звуки выключены", "info")

    def _save_settings_page(self):
        self.settings["launcher_path"] = self.launcher_path_var.get().strip()
        self.settings["sounds_enabled"] = bool(self.sounds_var.get())
        save_settings(self.settings)
        self._toast("Настройки сохранены", "success")


    # ---------- Background / startup ----------
    def _startup_tasks(self):
        ensure_dirs()
        # sync autostart with setting
        desired = bool(self.settings.get("autostart", True))
        actual = is_autostart_enabled()
        if desired != actual:
            set_autostart(desired)
        # desktop shortcut
        ensure_desktop_shortcut()
        # run cleanup once on startup if enabled
        if self.settings.get("cleanup_enabled") and self.settings.get("cleanup_folder"):
            self._run_cleanup_now()

    def _start_watchers(self):
        t = threading.Thread(target=self._launcher_watch_loop, daemon=True)
        t.start()
        t2 = threading.Thread(target=self._cleanup_loop, daemon=True)
        t2.start()

    def _launcher_watch_loop(self):
        # Poll for "Province Launcher" process; suspend it until a config is chosen.
        while not self._stop_event.is_set():
            try:
                names = list(LAUNCHER_PROCESS_NAMES)
                custom = str(self.settings.get("launcher_path", "")).strip()
                if custom:
                    cname = Path(custom).name.lower()
                    if cname and cname not in names:
                        names.append(cname)
                names_low = {n.lower() for n in names}
                procs = []
                try:
                    import psutil
                    for proc in psutil.process_iter(['name', 'pid']):
                        try:
                            if (proc.info.get('name') or '').lower() in names_low:
                                procs.append(proc)
                        except Exception:
                            continue
                except Exception:
                    pass
                if procs and not self._launcher_seen:
                    configs = list_configs()
                    if len(configs) >= 2:
                        # Freeze the launcher, ask who plays today.
                        self._launcher_seen = True
                        self._frozen_procs = procs
                        suspend_processes(procs)
                        self.after(0, self._show_overlay)
                    # else: fewer than 2 configs - let the launcher run freely
                elif not procs and self._launcher_seen:
                    self._launcher_seen = False
                    self.after(0, self._hide_overlay)
            except Exception:
                pass
            time.sleep(2.0)

    def _cleanup_loop(self):
        # periodic cleanup every 30 minutes
        while not self._stop_event.is_set():
            for _ in range(30 * 60):
                if self._stop_event.is_set():
                    return
                time.sleep(1)
            if self.settings.get("cleanup_enabled") and self.settings.get("cleanup_folder"):
                try:
                    days = int(self.settings.get("cleanup_days", 30))
                except Exception:
                    days = 30
                deleted, freed = cleanup_old_videos(self.settings.get("cleanup_folder", ""), days)
                if deleted > 0:
                    mb = freed / (1024 * 1024)
                    msg = f"Автоочистка: удалено {deleted} видео ({mb:.1f} МБ)"
                    self.after(0, lambda m=msg: self.cleanup_status.configure(text=m))

    def _show_overlay(self):
        if self.overlay and self.overlay.winfo_exists():
            return
        configs = list_configs()
        if len(configs) < 2:
            # Nothing to choose - release the launcher.
            self._release_launcher()
            return
        self.overlay = LauncherOverlay(self, configs, self._apply_from_overlay, self._on_overlay_closed)

    def _release_launcher(self):
        procs = getattr(self, "_frozen_procs", None)
        if procs:
            resume_processes(procs)
        self._frozen_procs = None

    def _hide_overlay(self):
        self._release_launcher()
        if self.overlay and self.overlay.winfo_exists():
            try:
                self.overlay.destroy()
            except Exception:
                pass
        self.overlay = None

    def _on_overlay_closed(self):
        # User closed the picker: let the launcher continue.
        self._release_launcher()
        self.overlay = None

    def _apply_from_overlay(self, name, overlay):
        target = self.settings.get("game_config_path", "").strip()
        if not target:
            overlay.set_status("Не указан путь к coreconfig в ProvTool.", ok=False)
            self._toast("Укажите путь к coreconfig в настройках ProvTool.", "error")
            return
        ok, msg = apply_config(name, target)
        overlay.set_status(msg, ok=ok)
        if ok:
            self.settings["last_selected_config"] = name
            self.selected_config.set(name)
            save_settings(self.settings)
            self._refresh_configs_list()
            self._toast(msg, "success")
            # Config chosen - resume the launcher and close the picker.
            self.after(600, self._hide_overlay)
        else:
            self._toast(msg, "error")

    # ---------- Updates (GitHub) ----------
    def _check_updates_async(self):
        def work():
            info = check_for_updates()
            if info.get("available") and info.get("version") != self.settings.get("skip_update_version", ""):
                try:
                    self.after(0, lambda: self._prompt_update(info))
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()

    def _update_watch_loop(self):
        try:
            self._check_updates_async()
        except Exception:
            pass
        self.after(30 * 60 * 1000, self._update_watch_loop)

    def _prompt_update(self, info):
        if self._updating:
            return
        dlg = ctk.CTkToplevel(self)
        dlg.title("Обновление")
        dlg.geometry("420x220")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.attributes("-topmost", True)
        dlg.configure(fg_color=self.theme["bg"])
        ctk.CTkLabel(dlg, text=f"Доступно обновление {info['version']}",
                     font=ctk.CTkFont(size=17, weight="bold"),
                     text_color=self.theme["text"]).pack(pady=(24, 6))
        notes = (info.get("notes") or "").strip().splitlines()
        if notes:
            ctk.CTkLabel(dlg, text=notes[0][:120], font=ctk.CTkFont(size=12),
                         text_color=self.theme["muted"], wraplength=360).pack(pady=(0, 10))
        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=14)
        ctk.CTkButton(row, text="Обновить", width=130, height=38, corner_radius=10,
                      fg_color=self.theme["accent"], hover_color=self.theme["accent_hover"],
                      text_color="#ffffff", command=lambda: self._start_update(info, dlg)).pack(side="left", padx=6)

        def later():
            self.settings["skip_update_version"] = info.get("version", "")
            save_settings(self.settings)
            dlg.destroy()
        ctk.CTkButton(row, text="Позже", width=130, height=38, corner_radius=10,
                      fg_color=self.theme["surface2"], hover_color=self.theme["surface_hover"],
                      text_color=self.theme["text"], command=later).pack(side="left", padx=6)
        dlg.protocol("WM_DELETE_WINDOW", later)
        dlg.after(300, dlg.lift)

    def _start_update(self, info, dlg):
        if not info.get("url"):
            messagebox.showwarning("Обновление",
                                   "В новом выпуске нет файла .exe.\nСкачайте установщик вручную с GitHub.",
                                   parent=dlg)
            return
        dlg.destroy()
        self._updating = True
        # Block all main-window interaction during the update.
        try:
            self.grab_set()
        except Exception:
            pass

        win = ctk.CTkToplevel(self)
        win.title("Обновление ProvTool")
        win.geometry("440x200")
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.configure(fg_color=self.theme["bg"])
        win.protocol("WM_DELETE_WINDOW", lambda: None)

        ctk.CTkLabel(win, text=f"Загрузка обновления {info['version']}...",
                     font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=self.theme["text"]).pack(pady=(28, 4))
        self._upd_status = ctk.CTkLabel(win, text="Подключение к GitHub...",
                                        font=ctk.CTkFont(size=12), text_color=self.theme["muted"])
        self._upd_status.pack(pady=(0, 10))
        self._upd_bar = ctk.CTkProgressBar(win, width=360, height=12, corner_radius=6,
                                           fg_color=self.theme["surface2"], progress_color=self.theme["accent"])
        self._upd_bar.set(0)
        self._upd_bar.pack(pady=4)
        # animated shimmer while indeterminate
        self._upd_anim = 0

        def animate():
            if not self._updating:
                return
            self._upd_anim = (self._upd_anim + 1) % 100
            try:
                self._upd_bar.set(self._upd_anim / 100.0)
            except Exception:
                return
            win.after(30, animate)
        animate()

        def work():
            dest = APP_DIR / "ProvTool_update.exe"
            state = {"pct": -1}

            def cb(pct):
                state["pct"] = pct

            ok = download_file(info["url"], str(dest), progress_cb=cb)

            def finalize():
                self._updating = False
                try:
                    self.grab_release()
                except Exception:
                    pass
                try:
                    win.destroy()
                except Exception:
                    pass
                if ok:
                    started, msg = install_update_and_restart(str(APP_DIR / "ProvTool_update.exe"))
                    if started:
                        self._toast("Обновление установлено, перезапуск...", "success")
                        self.after(800, lambda: self._on_close(exit_app=True))
                        return
                    self._toast(msg or "Ошибка установки обновления.", "error")
                else:
                    self._toast("Не удалось скачать обновление. Проверьте интернет.", "error")
            self.after(0, finalize)

        def poll():
            if state["pct"] >= 0:
                try:
                    self._upd_status.configure(text=f"Скачивание... {state['pct']}%")
                    self._upd_bar.set(state["pct"] / 100.0)
                except Exception:
                    pass
            win.after(100, poll)
        poll()

        threading.Thread(target=work, daemon=True).start()

    # ---------- Dev menu (Ctrl+F1) ----------
    def _open_dev_menu(self):
        if getattr(self, "_dev_win", None):
            try:
                if self._dev_win.winfo_exists():
                    self._dev_win.lift()
                    return
            except Exception:
                pass
        # password gate
        dlg = ctk.CTkToplevel(self)
        dlg.title("ProvTool — доступ разработчика")
        dlg.geometry("380x190")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.attributes("-topmost", True)
        dlg.configure(fg_color=self.theme["bg"])
        ctk.CTkLabel(dlg, text="Меню разработчика", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.theme["text"]).pack(pady=(22, 4))
        ctk.CTkLabel(dlg, text="Введите пароль", font=ctk.CTkFont(size=12),
                     text_color=self.theme["muted"]).pack(pady=(0, 10))
        pwd_var = StringVar()
        entry = ctk.CTkEntry(dlg, textvariable=pwd_var, show="•", width=260, height=38,
                             corner_radius=10, fg_color=self.theme["surface2"],
                             border_color=self.theme["border"], text_color=self.theme["text"])
        entry.pack(pady=4)
        entry.focus_set()

        # allow Ctrl+V paste even when the field has no direct focus
        raw = entry._entry
        raw.bind("<<Paste>>", lambda e: None, add="+")
        dlg.bind("<Control-v>", lambda e: entry.event_generate("<<Paste>>"), add="+")
        dlg.bind("<Control-V>", lambda e: entry.event_generate("<<Paste>>"), add="+")
        raw.bind("<Control-v>", lambda e: None, add="+")
        raw.bind("<Control-V>", lambda e: None, add="+")

        def submit(event=None):
            if check_dev_password(pwd_var.get()):
                dlg.destroy()
                self._show_dev_panel()
            else:
                self._toast("Неверный пароль", "error")
                entry.delete(0, "end")

        ctk.CTkButton(dlg, text="Войти", width=120, height=36, corner_radius=10,
                      fg_color=self.theme["accent"], hover_color=self.theme["accent_hover"],
                      text_color="#ffffff", command=submit).pack(pady=12)
        entry.bind("<Return>", submit)
        dlg.after(300, dlg.lift)

    def _show_dev_panel(self):
        win = ctk.CTkToplevel(self)
        self._dev_win = win
        win.title("ProvTool — панель разработчика")
        win.geometry("460x420")
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.configure(fg_color=self.theme["bg"])

        ctk.CTkLabel(win, text="Панель разработчика", font=ctk.CTkFont(size=17, weight="bold"),
                     text_color=self.theme["text"]).pack(pady=(18, 2))
        ctk.CTkLabel(win, text=f"ProvTool v{APP_VERSION}  •  скрытый режим",
                     font=ctk.CTkFont(size=11), text_color=self.theme["muted"]).pack(pady=(0, 10))

        def row_btn(text, cmd):
            ctk.CTkButton(win, text=text, height=38, corner_radius=10,
                          fg_color=self.theme["surface2"], hover_color=self.theme["surface_hover"],
                          text_color=self.theme["text"], anchor="w",
                          font=ctk.CTkFont(size=13),
                          command=cmd).pack(fill="x", padx=24, pady=4)

        # 1. Online users counter
        counter_lbl = ctk.CTkLabel(win, text="Запущенных пользователей: —",
                                   font=ctk.CTkFont(size=13, weight="bold"),
                                   text_color=self.theme["accent"])
        counter_lbl.pack(pady=(6, 0))

        def count_users():
            counter_lbl.configure(text="Запущенных пользователей: ...")

            def work():
                count, msg = report_and_count_users()
                def show():
                    if count is not None:
                        counter_lbl.configure(text=f"Запущенных пользователей: {count}")
                    else:
                        counter_lbl.configure(text=f"Счётчик: {msg}")
                self.after(0, show)
            threading.Thread(target=work, daemon=True).start()
        row_btn("👥  Посчитать пользователей онлайн", count_users)

        # 2. Check updates manually
        def check_now():
            counter_lbl.configure(text="Проверка обновлений...")

            def work():
                info = check_for_updates()
                def show():
                    if info.get("available"):
                        counter_lbl.configure(text=f"Есть обновление: {info['version']}")
                        self._prompt_update(info)
                    else:
                        counter_lbl.configure(text=f"Обновлений нет (v{APP_VERSION})")
                self.after(0, show)
            threading.Thread(target=work, daemon=True).start()
        row_btn("🔄  Проверить обновления сейчас", check_now)

        # 3. Open app folder
        def open_folder():
            try:
                os.startfile(str(APP_DIR))
            except Exception as e:
                counter_lbl.configure(text=f"Ошибка: {e}")
        row_btn("📁  Открыть папку программы", open_folder)

        # 4. Config statistics
        def stats():
            configs = list_configs()
            counter_lbl.configure(text=f"Конфигов сохранено: {len(configs)}/{MAX_CONFIGS}"
                                      + (f" — {', '.join(configs[:5])}" if configs else ""))
        row_btn("📊  Статистика конфигов", stats)

        # 5. Sound test
        row_btn("🔔  Тест звука", lambda: play_sound("success", True))

        # 6. Reset postponed update
        def reset_skip():
            self.settings["skip_update_version"] = ""
            save_settings(self.settings)
            counter_lbl.configure(text="Отложено снова не будет")
        row_btn("⏭  Забыть «Позже» для обновления", reset_skip)

        # 7. Open log
        def open_log():
            log = APP_DIR / "provtool.log"
            if not log.exists():
                _log("log opened (created)")
            try:
                os.startfile(str(log))
            except Exception as e:
                counter_lbl.configure(text=f"Лога пока нет: {e}")
        row_btn("📄  Открыть файл лога", open_log)

        # 8. Restart program
        def restart():
            try:
                exe = str(Path(sys.executable).resolve()) if getattr(sys, "frozen", False) else sys.executable
                subprocess.Popen([exe])
                self._on_close(exit_app=True)
            except Exception as e:
                counter_lbl.configure(text=f"Не удалось перезапустить: {e}")
        row_btn("♻️  Перезапустить программу", restart)

        ctk.CTkButton(win, text="Закрыть", height=36, corner_radius=10,
                      fg_color=self.theme["accent"], hover_color=self.theme["accent_hover"],
                      text_color="#ffffff", command=win.destroy).pack(pady=14)

    def _on_close(self, exit_app=False):
        try:
            self.settings["geometry"] = self.geometry()
            self.settings["game_config_path"] = self.game_path_var.get().strip()
            self.settings["cleanup_folder"] = self.cleanup_folder_var.get().strip()
            try:
                self.settings["cleanup_days"] = int(self.cleanup_days_var.get().strip())
            except Exception:
                pass
            self.settings["cleanup_enabled"] = bool(self.cleanup_enabled_var.get())
            save_settings(self.settings)
        except Exception:
            pass

        # Closing the window hides it to tray; the program keeps running.
        if not exit_app:
            _log("on_close: hiding to tray")
            self._hide_overlay()
            if not getattr(self, 'tray_icon', None) and not getattr(self, "_tray_win32", False):
                self._setup_tray()
            has_tray = bool(getattr(self, 'tray_icon', None) or getattr(self, "_tray_win32", False))
            if has_tray:
                # Remove the window and its taskbar button completely.
                self._hide_to_tray()
            else:
                # No tray available: minimize instead of hiding completely.
                self.iconify()
                try:
                    self.status_dot.configure(text="Свёрнуто в трей")
                except Exception:
                    pass
            _log("on_close: done has_tray=%s state=%s" % (has_tray, self.state()))
            return

        self._stop_event.set()
        self._release_launcher()
        try:
            if getattr(self, 'tray_icon', None):
                self.tray_icon.stop()
        except Exception:
            pass
        try:
            if self.overlay and self.overlay.winfo_exists():
                self.overlay.destroy()
        except Exception:
            pass
        self.destroy()


def main():
    ensure_dirs()
    hidden = "--autostart-hidden" in sys.argv
    if not acquire_single_instance():
        return
    # Internet gate: refuse to start without connectivity.
    if not has_internet():
        try:
            import tkinter as tk
            from tkinter import messagebox as mb
            root = tk.Tk()
            root.withdraw()
            mb.showerror(
                "Нет подключения к интернету",
                "ProvTool не может запуститься без интернета.\n\n"
                "Подключитесь к сети и запустите программу снова.")
            root.destroy()
        except Exception:
            pass
        return
    # Ensure settings exist (and create encrypted file)
    settings = load_settings()
    if not SETTINGS_FILE.exists():
        save_settings(settings)
    # Apply autostart/shortcut early as well (in case GUI fails later)
    try:
        if settings.get("autostart", True):
            set_autostart(True)
    except Exception:
        pass
    try:
        ensure_desktop_shortcut()
    except Exception:
        pass

    # Manual start (exe / desktop shortcut): open the window.
    # Autostart (--autostart-hidden): stay in the background, tray only.
    app = App(hidden=hidden)
    app.mainloop()


if __name__ == "__main__":
    main()
