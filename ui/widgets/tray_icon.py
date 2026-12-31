"""Иконка приложения в системном трее (pystray + Pillow)."""

import threading

import pystray

from ui import theme
from ui.widgets.icon import load_icon_image

WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205


class _TrayIcon(pystray.Icon):
    """pystray-иконка с собственными обработчиками левого и правого клика."""

    def __init__(self, *args, on_left_click=None, on_right_click=None, **kwargs):
        self._on_left_click = on_left_click
        self._on_right_click = on_right_click
        super().__init__(*args, **kwargs)

    def _on_notify(self, wparam, lparam):
        if lparam == WM_LBUTTONUP:
            if self._on_left_click:
                self._on_left_click()
        elif lparam == WM_RBUTTONUP:
            if self._on_right_click:
                self._on_right_click()


class TrayIcon:
    """Иконка в трее: левый клик — открыть окно, правый — показать меню."""

    def __init__(self, tooltip, on_left_click, on_right_click):
        self._icon = _TrayIcon(
            "ZapretGUI",
            load_icon_image(theme.TRAY_ICON_SIZE),
            tooltip,
            menu=pystray.Menu(),
            on_left_click=on_left_click,
            on_right_click=on_right_click,
        )
        self._thread = None
        self._started = False

    def start(self):
        if self._started:
            return
        self._started = True
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def stop(self):
        if not self._started:
            return
        self._started = False
        try:
            self._icon.stop()
        except Exception:
            pass
