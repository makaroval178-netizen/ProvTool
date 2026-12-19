"""ProvTool Installer.

Downloads all program files from the GitHub repository, extracts them to the
selected folder and creates a desktop shortcut. Packaged as a single .exe.
"""
import ctypes
import os
import shutil
import sys
import tempfile
import threading
import tkinter as tk
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_NAME = "ProvTool"
REPO_ZIP_URL = "https://github.com/makaroval178-netizen/ProvTool/archive/refs/heads/main.zip"

BG = "#0f1117"
SURFACE = "#181b24"
SURFACE2 = "#1f2330"
BORDER = "#2d3345"
TEXT = "#eef1f6"
MUTED = "#9aa3b2"
ACCENT = "#7c5cff"
ACCENT_HOVER = "#947aff"
DANGER = "#ff5c7a"
SUCCESS = "#3dd68c"


def get_icon_path() -> Path:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    p = Path(base) / "icon.ico"
    if not p.exists():
        p = Path(os.path.dirname(os.path.abspath(__file__))) / "icon.ico"
    return p if p.exists() else None


def get_desktop_path() -> Path:
    try:
        buf = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)
        p = Path(buf.value)
        if p.exists():
            return p
    except Exception:
        pass
    return Path(os.path.join(os.environ.get("USERPROFILE", ""), "Desktop"))


def has_internet(timeout=4.0) -> bool:
    import socket
    try:
        socket.create_connection(("github.com", 443), timeout=timeout).close()
        return True
    except Exception:
        pass
    try:
        import urllib.request
        req = urllib.request.Request("https://github.com", method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout + 2):
            return True
    except Exception:
        return False


def download(url: str, dest: Path, progress_cb=None) -> bool:
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ProvTool-Installer"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            with open(dest, "wb") as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    if progress_cb and total > 0:
                        progress_cb(min(99, int(done * 100 / total)))
        if progress_cb:
            progress_cb(100)
        return True
    except Exception:
        return False


class Installer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} — Установка")
        self.geometry("520x400")
        self.resizable(False, False)
        self.configure(bg=BG)
        icon = get_icon_path()
        if icon:
            try:
                self.iconbitmap(str(icon))
            except Exception:
                pass

        self.target_var = tk.StringVar(value=str(get_desktop_path() / APP_NAME))

        tk.Label(self, text=f"Установка {APP_NAME}", font=("Segoe UI", 20, "bold"),
                 bg=BG, fg=TEXT).pack(pady=(24, 2))
        tk.Label(self, text="Файлы будут скачаны с GitHub и установлены в выбранную папку",
                 font=("Segoe UI", 10), bg=BG, fg=MUTED).pack(pady=(0, 14))

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=30)
        tk.Label(row, text="Папка установки:", font=("Segoe UI", 10), bg=BG, fg=TEXT)\
            .pack(anchor="w")
        row2 = tk.Frame(self, bg=BG)
        row2.pack(fill="x", padx=30, pady=(4, 0))
        self.entry = tk.Entry(row2, textvariable=self.target_var, font=("Segoe UI", 10),
                              bg=SURFACE2, fg=TEXT, insertbackground=TEXT,
                              relief="flat", height=2)
        self.entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        tk.Button(row2, text="Обзор", command=self.pick_folder,
                  bg=SURFACE2, fg=TEXT, relief="flat", activebackground=BORDER,
                  cursor="hand2", padx=14).pack(side="right")

        self.status = tk.Label(self, text="Готов к установке", font=("Segoe UI", 10),
                               bg=BG, fg=MUTED, wraplength=460, justify="left")
        self.status.pack(pady=(16, 4))

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Horizontal.TProgressbar", troughcolor=SURFACE2, background=ACCENT, bordercolor=BORDER)
        self.bar = ttk.Progressbar(self, style="Horizontal.TProgressbar", length=460, maximum=100)
        self.bar.pack(pady=6)

        self.btn = tk.Button(self, text="Установить", command=self.start_install,
                             font=("Segoe UI", 12, "bold"), bg=ACCENT, fg="white",
                             activebackground=ACCENT_HOVER, activeforeground="white",
                             relief="flat", cursor="hand2", padx=24, pady=8)
        self.btn.pack(pady=14)

        tk.Label(self, text=f"Источник: {REPO_ZIP_URL}", font=("Segoe UI", 8),
                 bg=BG, fg=MUTED).pack(side="bottom", pady=8)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def pick_folder(self):
        path = filedialog.askdirectory(title="Выберите папку установки",
                                       initialdir=self.target_var.get() or str(get_desktop_path()))
        if path:
            self.target_var.set(path)

    def set_status(self, text, color=MUTED):
        def apply():
            try:
                self.status.configure(text=text, fg=color)
            except Exception:
                pass
        self.after(0, apply)

    def set_progress(self, value):
        def apply():
            try:
                self.bar["value"] = value
            except Exception:
                pass
        self.after(0, apply)

    def start_install(self):
        target = Path(self.target_var.get().strip())
        if not str(target):
            messagebox.showwarning("Установка", "Укажите папку установки.", parent=self)
            return
        self.btn.configure(state="disabled", text="Установка...")
        threading.Thread(target=self._install, args=(target,), daemon=True).start()

    def _install(self, target: Path):
        try:
            self.set_status("Проверяю подключение к интернету...")
            if not has_internet():
                self.set_status("Нет интернета. Подключитесь к сети и попробуйте снова.", DANGER)
                self.after(0, lambda: self.btn.configure(state="normal", text="Установить"))
                return

            self.set_status("Скачиваю файлы с GitHub...")
            self.set_progress(0)
            tmpdir = Path(tempfile.mkdtemp(prefix="provtool_install_"))
            zip_path = tmpdir / "repo.zip"
            ok = download(REPO_ZIP_URL, zip_path,
                          progress_cb=lambda p: self.set_progress(p * 0.7))
            if not ok:
                self.set_status("Не удалось скачать файлы. Проверьте интернет.", DANGER)
                return

            self.set_status("Распаковываю...")
            self.set_progress(75)
            with zipfile.ZipFile(zip_path) as zf:
                zf.extractall(tmpdir / "extracted")

            # find the single root folder inside the archive
            roots = [p for p in (tmpdir / "extracted").iterdir() if p.is_dir()]
            src = roots[0] if roots else (tmpdir / "extracted")

            self.set_status(f"Копирую файлы в {target}...")
            target.mkdir(parents=True, exist_ok=True)
            for item in src.iterdir():
                if item.name in (".git", ".gitignore", "installer", "dist", "build",
                                 "__pycache__", "obf", "_restore_src.py"):
                    continue
                dest = target / item.name
                if item.is_dir():
                    if dest.exists():
                        shutil.rmtree(dest, ignore_errors=True)
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)
            self.set_progress(90)

            # desktop shortcut
            self._make_shortcut(target)
            self.set_progress(100)
            self.set_status(f"{APP_NAME} успешно установлен! Ярлык на рабочем столе создан.", SUCCESS)
            self.after(0, lambda: self.btn.configure(state="normal", text="Готово"))
            self.after(1200, lambda: messagebox.showinfo(
                "Установка завершена",
                f"{APP_NAME} установлен в:\n{target}\n\nЯрлык создан на рабочем столе.",
                parent=self))
        except Exception as e:
            self.set_status(f"Ошибка установки: {e}", DANGER)
            self.after(0, lambda: self.btn.configure(state="normal", text="Установить"))

    def _make_shortcut(self, target: Path):
        try:
            desktop = get_desktop_path()
            lnk = desktop / f"{APP_NAME}.lnk"
            exe = target / f"{APP_NAME}.exe"
            if not exe.exists():
                return
            from win32com.client import Dispatch
            shell = Dispatch("WScript.Shell")
            sc = shell.CreateShortCut(str(lnk))
            sc.TargetPath = str(exe)
            sc.WorkingDirectory = str(target)
            icon = target / "icon.ico"
            if icon.exists():
                sc.IconLocation = str(icon)
            sc.Description = f"{APP_NAME} - помощник для MTA Province"
            sc.save()
        except Exception:
            pass

    def _on_close(self):
        if self.btn["state"] == "disabled":
            return
        self.destroy()


def main():
    app = Installer()
    app.mainloop()


if __name__ == "__main__":
    main()