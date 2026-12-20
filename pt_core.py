import os
import sys
import json
import time
import shutil
import threading
import base64
import ctypes
from pathlib import Path
from datetime import datetime, timedelta

# --- single instance (Windows mutex) ---
_MUTEX_HANDLE = None


def acquire_single_instance(name="ProvTool_SingleInstance_Mutex_v1"):
    global _MUTEX_HANDLE
    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, name)
    last_error = kernel32.GetLastError()
    # ERROR_ALREADY_EXISTS = 183
    if last_error == 183:
        # try to show existing window by title
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.FindWindowW(None, "ProvTool")
            if hwnd:
                SW_RESTORE = 9
                SW_SHOW = 5
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.ShowWindow(hwnd, SW_SHOW)
                user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return False
    _MUTEX_HANDLE = mutex
    return True


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = get_app_dir()
CONFIGS_DIR = APP_DIR / "configs"
SETTINGS_FILE = APP_DIR / "settings.enc"
ICON_FILE = APP_DIR / "icon.ico"
APP_NAME = "ProvTool"
APP_VERSION = "1.1.0"
MAX_CONFIGS = 5
GITHUB_REPO = "makaroval178-netizen/ProvTool"
GITHUB_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
LAUNCHER_PROCESS_NAMES = ["Province Launcher.exe", "ProvinceLauncher.exe", "Province Launcher"]


def ensure_dirs():
    CONFIGS_DIR.mkdir(parents=True, exist_ok=True)


# --- settings encryption ---
def _get_fernet():
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    # Machine-bound-ish key material. Not unbreakable, but prevents casual reading.
    machine = os.environ.get("COMPUTERNAME", "") + "|" + os.environ.get("USERNAME", "") + "|ProvTool-v1"
    salt = b"ProvTool.settings.salt.v1"
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=200_000)
    key = base64.urlsafe_b64encode(kdf.derive(machine.encode("utf-8")))
    return Fernet(key)


DEFAULT_SETTINGS = {
    "theme": "dark",  # dark | light
    "autostart": True,
    "cleanup_enabled": False,
    "cleanup_folder": "",
    "cleanup_days": 30,
    "game_config_path": "",  # path to target coreconfig.xml file
    "last_selected_config": "",
    "geometry": "",
    "launcher_path": "",  # optional path to Province Launcher executable
    "sounds_enabled": True,
    "skip_update_version": "",  # version user chose to postpone
}


def load_settings() -> dict:
    data = DEFAULT_SETTINGS.copy()
    if SETTINGS_FILE.exists():
        try:
            f = _get_fernet()
            raw = SETTINGS_FILE.read_bytes()
            decrypted = f.decrypt(raw)
            loaded = json.loads(decrypted.decode("utf-8"))
            if isinstance(loaded, dict):
                data.update({k: v for k, v in loaded.items() if k in DEFAULT_SETTINGS})
        except Exception:
            # fallback: try plain json (migration) then ignore
            try:
                loaded = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data.update({k: v for k, v in loaded.items() if k in DEFAULT_SETTINGS})
            except Exception:
                pass
    return data


def save_settings(settings: dict):
    ensure_dirs()
    f = _get_fernet()
    payload = json.dumps(settings, ensure_ascii=False, indent=2).encode("utf-8")
    encrypted = f.encrypt(payload)
    tmp = SETTINGS_FILE.with_suffix(".tmp")
    tmp.write_bytes(encrypted)
    tmp.replace(SETTINGS_FILE)


# --- autostart (Windows registry) ---
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(enabled: bool):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                exe = get_launch_command()
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, exe)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def get_launch_command() -> str:
    # Autostart runs silently in the background; the desktop shortcut (no flag) opens the window.
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --autostart-hidden'
    # dev mode: run pythonw with script
    py = sys.executable
    pyw = str(Path(py).with_name("pythonw.exe"))
    script = str(Path(__file__).resolve())
    if Path(pyw).exists():
        return f'"{pyw}" "{script}" --autostart-hidden'
    return f'"{py}" "{script}" --autostart-hidden'


def is_autostart_enabled() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_NAME)
            return bool(val)
    except Exception:
        return False


# --- desktop shortcut ---
def get_desktop_path() -> Path:
    """Return the REAL visible Desktop (handles OneDrive redirection)."""
    # Windows Shell API - the most reliable way
    try:
        import pythoncom
        from win32com.shell import shell, shellcon
        pythoncom.CoInitialize()
        try:
            p = shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, None, 0)
            if p and Path(p).exists():
                return Path(p)
        finally:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass
    except Exception:
        pass
    # Registry User Shell Folders
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
                            0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, "Desktop")
            p = Path(os.path.expandvars(value))
            if p.exists():
                return p
    except Exception:
        pass
    # winshell fallback
    try:
        import winshell
        p = Path(winshell.desktop())
        if p.exists():
            return p
    except Exception:
        pass
    return Path(os.path.join(os.environ.get("USERPROFILE", ""), "Desktop"))


def ensure_desktop_shortcut():
    try:
        desktop = get_desktop_path()
        if not desktop.exists():
            return False
        shortcut_path = desktop / f"{APP_NAME}.lnk"
        if shortcut_path.exists():
            # Recreate if it points to an old/missing location
            try:
                from win32com.client import Dispatch
                sc = Dispatch('WScript.Shell').CreateShortCut(str(shortcut_path))
                expected = str(Path(sys.executable).resolve()) if getattr(sys, "frozen", False) else str(Path(__file__).resolve())
                if sc.Targetpath and os.path.normcase(sc.Targetpath) == os.path.normcase(expected):
                    return True
            except Exception:
                return True
        # create via COM
        from win32com.client import Dispatch
        shell_obj = Dispatch('WScript.Shell')
        shortcut = shell_obj.CreateShortCut(str(shortcut_path))
        if getattr(sys, "frozen", False):
            shortcut.Targetpath = str(Path(sys.executable).resolve())
            shortcut.WorkingDirectory = str(APP_DIR)
            shortcut.Arguments = ''
        else:
            pyw = str(Path(sys.executable).with_name("pythonw.exe"))
            shortcut.Targetpath = pyw if Path(pyw).exists() else sys.executable
            shortcut.Arguments = f'"{Path(__file__).resolve()}"'
            shortcut.WorkingDirectory = str(APP_DIR)
        icon = str(ICON_FILE) if ICON_FILE.exists() else (str(Path(sys.executable).resolve()) if getattr(sys, "frozen", False) else '')
        if icon:
            shortcut.IconLocation = icon
        shortcut.Description = "ProvTool - помощник для MTA Province"
        shortcut.save()
        return True
    except Exception:
        try:
            import winshell
            desktop = Path(winshell.desktop())
            shortcut_path = desktop / f"{APP_NAME}.lnk"
            if shortcut_path.exists():
                return True
            with winshell.shortcut(str(shortcut_path)) as link:
                if getattr(sys, "frozen", False):
                    link.path = str(Path(sys.executable).resolve())
                    link.working_directory = str(APP_DIR)
                else:
                    pyw = str(Path(sys.executable).with_name("pythonw.exe"))
                    link.path = pyw if Path(pyw).exists() else sys.executable
                    link.arguments = f'"{Path(__file__).resolve()}"'
                    link.working_directory = str(APP_DIR)
                if ICON_FILE.exists():
                    link.icon_location = (str(ICON_FILE), 0)
                link.description = "ProvTool - помощник для MTA Province"
            return True
        except Exception:
            return False


# --- video cleanup ---
VIDEO_EXTS = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v"}


def cleanup_old_videos(folder: str, days: int) -> tuple[int, int]:
    """Returns (deleted_count, freed_bytes)."""
    if not folder:
        return (0, 0)
    p = Path(folder)
    if not p.exists() or not p.is_dir():
        return (0, 0)
    cutoff = time.time() - max(1, int(days)) * 86400
    deleted = 0
    freed = 0
    for item in p.iterdir():
        if not item.is_file():
            continue
        if item.suffix.lower() not in VIDEO_EXTS:
            continue
        try:
            st = item.stat()
            mtime = st.st_mtime
            if mtime < cutoff:
                size = st.st_size
                item.unlink()
                deleted += 1
                freed += size
        except Exception:
            continue
    return (deleted, freed)


# --- config management ---
def list_configs() -> list[str]:
    ensure_dirs()
    items = []
    for p in CONFIGS_DIR.iterdir():
        if p.is_file():
            items.append(p.name)
    # natural-ish sort: casefold
    items.sort(key=lambda s: s.casefold())
    return items


def _sanitize_config_name(name: str) -> str:
    return "".join(c for c in (name or "").strip() if c.isalnum() or c in (" ", "-", "_", ".", "(", ")")).strip()


def _check_config_limit(name: str) -> tuple[bool, str]:
    """Allow max MAX_CONFIGS configs; overwriting an existing name is fine."""
    ensure_dirs()
    existing = list_configs()
    if name not in existing and len(existing) >= MAX_CONFIGS:
        return False, f"Максимум {MAX_CONFIGS} конфигов. Удалите лишний или замените существующий."
    return True, ""


def save_config_from_path(src_path: str, name: str) -> tuple[bool, str]:
    ensure_dirs()
    name = (name or "").strip()
    if not name:
        return False, "Укажите название конфига."
    safe = _sanitize_config_name(name)
    if not safe:
        return False, "Недопустимое название."
    ok, err = _check_config_limit(safe)
    if not ok:
        return False, err
    src = Path(src_path)
    if not src.exists() or not src.is_file():
        return False, "Исходный файл не найден."
    dest = CONFIGS_DIR / safe
    try:
        shutil.copy2(str(src), str(dest))
        return True, f"Конфиг сохранён как '{safe}'."
    except Exception as e:
        return False, f"Ошибка сохранения: {e}"


def import_config_bytes(data: bytes, name: str) -> tuple[bool, str]:
    ensure_dirs()
    safe = _sanitize_config_name(name)
    if not safe:
        return False, "Недопустимое название."
    ok, err = _check_config_limit(safe)
    if not ok:
        return False, err
    dest = CONFIGS_DIR / safe
    try:
        dest.write_bytes(data)
        return True, f"Конфиг '{safe}' сохранён."
    except Exception as e:
        return False, f"Ошибка: {e}"


def delete_config(name: str) -> tuple[bool, str]:
    p = CONFIGS_DIR / name
    if not p.exists():
        return False, "Конфиг не найден."
    try:
        p.unlink()
        return True, "Конфиг удалён."
    except Exception as e:
        return False, f"Ошибка удаления: {e}"


def apply_config(config_name: str, target_path: str) -> tuple[bool, str]:
    """Replace the game config with the selected one.

    The result is ALWAYS written as <folder>/coreconfig.xml.
    No .bak files are created in the game folder.
    """
    src = CONFIGS_DIR / config_name
    if not src.exists():
        return False, "Выбранный конфиг не найден."
    if not target_path:
        return False, "Не указан путь к coreconfig игры."
    target = Path(target_path)
    # If user selected a folder, place coreconfig.xml inside it
    if target.is_dir() or not target.suffix:
        target = target / "coreconfig.xml"
    if not target.parent.exists():
        return False, "Папка назначения не существует."
    try:
        shutil.copy2(str(src), str(target))
        return True, f"Конфиг '{config_name}' применён (coreconfig.xml)."
    except Exception as e:
        return False, f"Ошибка применения: {e}"


# --- launcher watcher ---
def is_process_running(process_name: str) -> bool:
    name = process_name.lower()
    try:
        import psutil
        for proc in psutil.process_iter(['name']):
            try:
                n = (proc.info.get('name') or '').lower()
                if n == name:
                    return True
            except Exception:
                continue
    except Exception:
        # fallback: tasklist
        try:
            import subprocess
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            out = subprocess.check_output(['tasklist', '/NH', '/FI', f'IMAGENAME eq {process_name}'],
                                          startupinfo=si, creationflags=0x08000000, text=True, errors='ignore')
            if process_name.lower() in out.lower() and "no tasks" not in out.lower():
                return True
        except Exception:
            pass
    return False


def find_launcher_processes() -> list:
    """Return psutil.Process objects for running Province Launcher processes."""
    names = {n.lower() for n in LAUNCHER_PROCESS_NAMES}
    result = []
    try:
        import psutil
        for proc in psutil.process_iter(['name', 'pid']):
            try:
                n = (proc.info.get('name') or '').lower()
                if n in names:
                    result.append(proc)
            except Exception:
                continue
    except Exception:
        pass
    return result


def suspend_processes(procs) -> None:
    """Pause launcher processes so the game cannot start until a config is chosen."""
    try:
        import psutil
        for p in procs or []:
            try:
                p.suspend()
            except Exception:
                continue
    except Exception:
        pass


def resume_processes(procs) -> None:
    try:
        import psutil
        for p in procs or []:
            try:
                p.resume()
            except Exception:
                continue
    except Exception:
        pass


# --- dev menu gate ---
_DEV_TOKEN = "gAAAAABrJvPpQ8pgBqBJ2LAS163q39lf9jPJwtQ4ZI4qevTp6bz2lLhLxLkaOLSqkZQ9YUCUf37XvKJRUYaiKL3gFGchW2rQpw=="


def check_dev_password(password: str) -> bool:
    try:
        import hashlib
        import base64 as _b64
        from cryptography.fernet import Fernet
        secret = b"ProvTool-DevGate-2026-v1"
        key = _b64.urlsafe_b64encode(hashlib.sha256(secret).digest())
        f = Fernet(key)
        expected = f.decrypt(_DEV_TOKEN.encode("utf-8")).decode("utf-8")
        return (password or "") == expected
    except Exception:
        return False


# --- internet availability ---
def has_internet(timeout: float = 3.0) -> bool:
    """Quick connectivity check: raw TCP first, HTTP HEAD as fallback."""
    import socket
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=timeout).close()
        return True
    except Exception:
        pass
    try:
        import urllib.request
        req = urllib.request.Request("https://clients3.google.com/generate_204", method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout + 2):
            return True
    except Exception:
        return False


# --- github updates ---
def _parse_version(v: str) -> tuple:
    parts = []
    for chunk in (v or "").strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def check_for_updates(timeout: float = 8.0) -> dict:
    """Returns {'available': bool, 'version': str, 'url': str|None, 'notes': str}.

    Never raises - offline or API errors simply report 'no update'.
    """
    result = {"available": False, "version": APP_VERSION, "url": None, "notes": ""}
    try:
        import urllib.request, json as _json
        req = urllib.request.Request(
            GITHUB_API,
            headers={"User-Agent": "ProvTool-Updater", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
        tag = (data.get("tag_name") or "").strip()
        version = tag.lstrip("vV")
        if version and _parse_version(version) > _parse_version(APP_VERSION):
            url = None
            for asset in data.get("assets") or []:
                name = (asset.get("name") or "").lower()
                if name.endswith(".exe"):
                    url = asset.get("browser_download_url")
                    break
            result.update({"available": True, "version": tag, "url": url,
                           "notes": (data.get("body") or "")[:500]})
    except Exception:
        pass
    return result


def download_file(url: str, dest_path: str, progress_cb=None, timeout: float = 30.0) -> bool:
    """Download url to dest_path. progress_cb(percent:int) optional. Never raises."""
    try:
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": "ProvTool-Updater"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            with open(dest_path, "wb") as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    if progress_cb and total > 0:
                        progress_cb(min(100, int(done * 100 / total)))
        if progress_cb:
            progress_cb(100)
        return True
    except Exception:
        try:
            if os.path.exists(dest_path):
                os.remove(dest_path)
        except Exception:
            pass
        return False


def install_update_and_restart(new_exe_path: str) -> tuple[bool, str]:
    """Replace the running exe with the downloaded one via helper batch, restart app.

    new_exe_path: path to the already-downloaded update file.
    Returns (started, message). The caller should quit right after a successful call.
    """
    try:
        target = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else None
        if target is None:
            return False, "Обновление доступно только для собранной версии."
        src = Path(new_exe_path)
        if not src.exists():
            return False, "Файл обновления не найден."
        bat = APP_DIR / "_provtool_update.bat"
        bat.write_text(
            "@echo off\r\n"
            f":wait\r\n"
            f'tasklist /FI "PID eq {os.getpid()}" | find "{os.getpid()}" >nul\r\n'
            "if not errorlevel 1 (\r\n"
            "  timeout /t 1 /nobreak >nul\r\n"
            "  goto wait\r\n"
            ")\r\n"
            f'move /y "{src}" "{target}" >nul\r\n'
            f'start "" "{target}"\r\n'
            'del "%~f0"\r\n',
            encoding="utf-8")
        import subprocess
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        subprocess.Popen(["cmd.exe", "/c", str(bat)], cwd=str(APP_DIR),
                         startupinfo=si, creationflags=0x08000000)
        return True, "Обновление загружено, программа перезапустится."
    except Exception as e:
        return False, f"Ошибка обновления: {e}"


# --- online users counter (best effort, public abacus counter) ---
_COUNTER_BASE = "https://abacus.jasoncameron.dev"
_COUNTER_NS = "provtool-app"
_COUNTER_KEY = "opens"


def report_and_count_users(timeout: float = 6.0) -> tuple[int | None, str]:
    """Register a launch and read the total counter value.

    Returns (count_or_None, message). Offline -> (None, ...) without crashing.
    """
    try:
        import urllib.request, json as _json
        url = f"{_COUNTER_BASE}/hit/{_COUNTER_NS}/{_COUNTER_KEY}"
        req = urllib.request.Request(url, headers={"User-Agent": "ProvTool"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
        value = data.get("value")
        if isinstance(value, int):
            return value, "Счётчик доступен."
        return None, "Счётчик вернул неожиданный ответ."
    except Exception:
        # try read-only get as a second chance
        try:
            import urllib.request, json as _json
            url = f"{_COUNTER_BASE}/get/{_COUNTER_NS}/{_COUNTER_KEY}"
            req = urllib.request.Request(url, headers={"User-Agent": "ProvTool"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = _json.loads(resp.read().decode("utf-8"))
            value = data.get("value")
            if isinstance(value, int):
                return value, "Счётчик доступен (без инкремента)."
        except Exception:
            pass
        return None, "Нет связи со счётчиком (программа работает корректно)."


# --- sounds (synthesized, no external files) ---
_SOUNDS_DIR = None
_sounds_ready = False


def _ensure_sound_files() -> bool:
    """Create small WAV files (click / success / error) once, in a temp folder."""
    global _SOUNDS_DIR, _sounds_ready
    if _sounds_ready:
        return True
    try:
        import wave
        import math
        import struct
        import tempfile
        _SOUNDS_DIR = Path(tempfile.gettempdir()) / "provtool_sounds"
        _SOUNDS_DIR.mkdir(parents=True, exist_ok=True)

        def make_wav(path: Path, notes, volume=0.25, rate=22050):
            # notes: list of (freq_hz, duration_s)
            frames = bytearray()
            for freq, dur in notes:
                n = int(rate * dur)
                for i in range(n):
                    # soft attack/decay envelope
                    env = min(1.0, i / (rate * 0.01), (n - i) / (rate * 0.03))
                    env = max(0.0, env)
                    val = int(volume * env * 32767 * math.sin(2 * math.pi * freq * i / rate))
                    frames += struct.pack("<h", val)
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(bytes(frames))

        make_wav(_SOUNDS_DIR / "click.wav", [(660, 0.06)], volume=0.12)
        make_wav(_SOUNDS_DIR / "success.wav", [(523, 0.09), (784, 0.14)], volume=0.18)
        make_wav(_SOUNDS_DIR / "error.wav", [(220, 0.12), (174, 0.18)], volume=0.20)
        _sounds_ready = True
        return True
    except Exception:
        return False


def play_sound(kind: str = "click", enabled: bool = True):
    """kind: click | success | error. Non-blocking, silent on any failure."""
    if not enabled:
        return
    try:
        import winsound
        if not _ensure_sound_files():
            return
        path = _SOUNDS_DIR / f"{kind}.wav"
        if path.exists():
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
    except Exception:
        pass
