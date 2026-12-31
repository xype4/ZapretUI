"""Скрытый запуск winws2.exe с повышением прав (вызывается из временной копии bat)."""

import ctypes
import os
import subprocess
import sys
from ctypes import wintypes


def launch_hidden(exe, args):
    shell32 = ctypes.windll.shell32
    shell32.ShellExecuteW.argtypes = [
        wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int,
    ]
    shell32.ShellExecuteW.restype = ctypes.c_void_p
    debug_log = os.environ.get("ZAPRET_DEBUG_LOG")
    args = list(args)
    if debug_log:
        args.append(f"--debug=@{debug_log}")
    params = subprocess.list2cmdline(args) if args else None
    result = shell32.ShellExecuteW(
        None, "runas", exe, params, os.path.dirname(exe) or None, 0
    )
    if not result or result <= 32:
        raise OSError(f"Не удалось запустить {exe} (код {result})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(1)
    launch_hidden(sys.argv[1], sys.argv[2:])
