import ctypes
import os
import re
import subprocess
import sys
import threading
import uuid
from ctypes import wintypes

PROCESS_NAME = "winws2.exe"
TH32CS_SNAPPROCESS = 0x00000002
PROCESS_TERMINATE = 0x0001

# В general*.bat winws2 запускается через `start "zapret: %~n0" /min ...`,
# что открывает отдельное окно консоли. Во временной копии bat заменяем это
# на вызов core/launch_hidden.py, который поднимает winws2.exe скрыто
# (ShellExecuteW("runas", ..., SW_HIDE)).
_START_MIN_RE = re.compile(r'(?im)^([ \t]*)start\s+"[^"]*"\s+/min\s+')
_HIDDEN_BAT_PREFIX = "_zapret_hidden_"
_HIDDEN_LAUNCHER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "launch_hidden.py")

_kernel32 = None
_shell32 = None


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def _get_kernel32():
    global _kernel32
    if _kernel32 is not None:
        return _kernel32
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W),
    ]
    k32.Process32FirstW.restype = wintypes.BOOL
    k32.Process32NextW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W),
    ]
    k32.Process32NextW.restype = wintypes.BOOL
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k32.TerminateProcess.restype = wintypes.BOOL
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    _kernel32 = k32
    return k32


def _get_shell32():
    global _shell32
    if _shell32 is not None:
        return _shell32
    shell32 = ctypes.windll.shell32
    shell32.ShellExecuteW.argtypes = [
        wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int,
    ]
    shell32.ShellExecuteW.restype = ctypes.c_void_p
    _shell32 = shell32
    return shell32


def find_process_ids(exe_name=PROCESS_NAME):
    """Возвращает PID всех процессов с указанным именем exe-файла."""
    k32 = _get_kernel32()
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return []
    pids = []
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        if not k32.Process32FirstW(snap, ctypes.byref(entry)):
            return []
        while True:
            if entry.szExeFile.lower() == exe_name.lower():
                pids.append(int(entry.th32ProcessID))
            if not k32.Process32NextW(snap, ctypes.byref(entry)):
                break
    finally:
        k32.CloseHandle(snap)
    return pids


def terminate_process(pid):
    """Пытается завершить процесс обычным способом. False — нет прав/не вышло."""
    k32 = _get_kernel32()
    handle = k32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not handle:
        return False
    try:
        return bool(k32.TerminateProcess(handle, 1))
    finally:
        k32.CloseHandle(handle)


class ZapretRunner:
    """Запуск, остановка и проверка состояния Zapret (процесс winws2.exe)."""

    def __init__(self, zapret_dir, strategies):
        self.zapret_dir = zapret_dir
        self.strategies = strategies
        self.last_started = None
        self._was_running = False

    def running_pids(self):
        try:
            return find_process_ids()
        except Exception:
            return []

    def is_running(self):
        return bool(self.running_pids())

    def status(self):
        """Возвращает (запущен ли, имя последней запущенной из GUI стратегии)."""
        running = self.is_running()
        if running:
            self._was_running = True
        elif self._was_running:
            self.last_started = None
            self._was_running = False
        return running, (self.last_started if running else None)

    def launch(self, name):
        """Запускает выбранный general*.bat без окна консоли."""
        if not name:
            raise ValueError("Стратегия не выбрана")
        path = self.strategies.path(name)
        if not os.path.isfile(path):
            raise FileNotFoundError("Файл не найден")

        hidden_bat = self._make_hidden_bat(path)
        bat_to_run = hidden_bat or path
        try:
            proc = subprocess.Popen(
                ["cmd.exe", "/c", bat_to_run],
                cwd=self.zapret_dir,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except Exception:
            if hidden_bat:
                self._remove_file(hidden_bat)
            raise
        self.last_started = name
        self._was_running = False
        if hidden_bat:
            self._cleanup_hidden_bat(hidden_bat, proc)

    def _make_hidden_bat(self, path):
        """Делает временную копию bat с запуском winws2 без отдельного окна.

        Возвращает путь к копии или None, если заменить строку запуска не удалось
        (тогда запускается оригинальный bat).
        """
        try:
            with open(path, "r", encoding="utf-8", errors="ignore", newline="") as f:
                content = f.read()
            prefix = f'"{sys.executable}" "{_HIDDEN_LAUNCHER}" '
            patched, count = _START_MIN_RE.subn(lambda m: m.group(1) + prefix, content)
            if not count:
                return None
            self._remove_stale_hidden_bats()
            hidden = os.path.join(
                self.zapret_dir, f"{_HIDDEN_BAT_PREFIX}{uuid.uuid4().hex[:8]}.bat"
            )
            with open(hidden, "w", encoding="utf-8", newline="") as f:
                f.write(patched)
            return hidden
        except OSError:
            return None

    def _cleanup_hidden_bat(self, hidden_path, proc):
        def waiter():
            try:
                proc.wait()
            except Exception:
                pass
            finally:
                self._remove_file(hidden_path)

        threading.Thread(target=waiter, daemon=True).start()

    def _remove_stale_hidden_bats(self):
        try:
            for name in os.listdir(self.zapret_dir):
                if name.startswith(_HIDDEN_BAT_PREFIX) and name.lower().endswith(".bat"):
                    self._remove_file(os.path.join(self.zapret_dir, name))
        except OSError:
            pass

    @staticmethod
    def _remove_file(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def stop(self):
        """Завершает winws2.exe. Возвращает True, если процесс был запущен.

        winws2.exe имеет манифест requireAdministrator, поэтому из обычного
        процесса его можно закрыть только с повышением прав: сначала пробуем
        TerminateProcess напрямую, а при отказе доступа используем taskkill
        через ShellExecuteW("runas").
        """
        pids = self.running_pids()
        if not pids:
            self.last_started = None
            self._was_running = False
            return False

        remaining = [pid for pid in pids if not terminate_process(pid)]
        if remaining:
            self._elevated_taskkill()
        self.last_started = None
        self._was_running = False
        return True

    def _elevated_taskkill(self):
        shell32 = _get_shell32()
        result = shell32.ShellExecuteW(
            None, "runas", "taskkill.exe", f"/F /IM {PROCESS_NAME}", None, 0
        )
        if not result or result <= 32:
            raise OSError(f"Не удалось запустить завершение процесса (код {result})")
