"""Всплывающее меню в трее: тёмное, со скруглёнными углами, как в Dropdown."""

import ctypes
import tkinter as tk

import customtkinter as ctk

from ui import theme
from ui.widgets.icon import make_status_icon


def _apply_round_corners(window):
    try:
        window.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref)
        )
    except Exception:
        pass


class TrayMenu:
    """Кастомное меню трея: заголовок со статусом, разделитель и три пункта."""

    def __init__(self, root, on_open, on_toggle, on_close, get_state):
        self.root = root
        self._on_open = on_open
        self._on_toggle = on_toggle
        self._on_close = on_close
        self._get_state = get_state
        self._win = None
        self._hide_job = None
        self._icon_image = ctk.CTkImage(
            light_image=make_status_icon(False, theme.TRAY_MENU_ICON_SOURCE_SIZE),
            dark_image=make_status_icon(False, theme.TRAY_MENU_ICON_SOURCE_SIZE),
            size=theme.TRAY_MENU_ICON_SIZE,
        )
        self._header_icons = {
            False: self._icon_image,
            True: ctk.CTkImage(
                light_image=make_status_icon(True, theme.TRAY_MENU_ICON_SOURCE_SIZE),
                dark_image=make_status_icon(True, theme.TRAY_MENU_ICON_SOURCE_SIZE),
                size=theme.TRAY_MENU_ICON_SIZE,
            ),
        }

    def visible(self):
        return self._win is not None

    def toggle(self, x, y):
        if self._win is not None:
            self.hide()
        else:
            self.show(x, y)

    def show(self, x, y):
        self.hide()
        state = self._get_state()
        if len(state) >= 3:
            header_text, toggle_text, running = state[0], state[1], state[2]
        else:
            header_text, toggle_text = state[0], state[1]
            running = toggle_text == "Остановить"

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=theme.COLOR_TRAY_MENU_BG)
        self._win = win

        container = ctk.CTkFrame(win, fg_color=theme.COLOR_TRAY_MENU_BG, corner_radius=0)
        container.pack(fill="both", expand=True, padx=theme.TRAY_MENU_PAD, pady=theme.TRAY_MENU_PAD)

        header = ctk.CTkLabel(
            container,
            text=header_text,
            image=self._header_icons[bool(running)],
            compound="left",
            fg_color=theme.COLOR_TRAY_MENU_BG,
            text_color=theme.COLOR_TRAY_MENU_HEADER,
            font=theme.FONT_TRAY_MENU,
            anchor="w",
            height=theme.TRAY_MENU_HEADER_HEIGHT,
        )
        header.pack(fill="x", padx=4, pady=(0, 4))

        separator = tk.Frame(container, height=1, bg=theme.COLOR_TRAY_MENU_SEPARATOR)
        separator.pack(fill="x", padx=4, pady=(0, 4))

        items = (
            ("Открыть окно", self._open),
            (toggle_text, self._toggle),
            ("Закрыть", self._close),
        )
        for text, handler in items:
            btn = ctk.CTkButton(
                container,
                text=text,
                command=handler,
                anchor="w",
                height=theme.TRAY_MENU_ITEM_HEIGHT,
                width=theme.TRAY_MENU_BUTTON_WIDTH,
                corner_radius=theme.TRAY_MENU_CORNER_RADIUS,
                fg_color=theme.COLOR_TRAY_MENU_BG,
                hover_color=theme.COLOR_TRAY_MENU_HOVER,
                text_color=theme.COLOR_TRAY_MENU_TEXT,
                font=theme.FONT_TRAY_MENU,
            )
            btn.pack(fill="x", padx=0, pady=1)

        win.update_idletasks()
        width = max(win.winfo_reqwidth(), theme.TRAY_MENU_MIN_WIDTH)
        height = win.winfo_reqheight()
        screen_w = win.winfo_screenwidth()
        screen_h = win.winfo_screenheight()
        pos_x = min(max(8, x - width // 2), screen_w - width - 8)
        pos_y = y - height - theme.TRAY_MENU_OFFSET
        if pos_y < 8:
            pos_y = min(y + theme.TRAY_MENU_OFFSET, screen_h - height - 8)
        win.geometry(f"{width}x{height}+{pos_x}+{pos_y}")
        _apply_round_corners(win)

        win.bind("<Escape>", lambda e: self.hide())
        win.bind("<FocusOut>", self._on_focus_out)
        win.after(50, self._focus)

    def _focus(self):
        try:
            if self._win is not None:
                self._win.focus_force()
        except Exception:
            pass

    def _on_focus_out(self, _event=None):
        if self._hide_job is not None:
            try:
                self.root.after_cancel(self._hide_job)
            except Exception:
                pass
        self._hide_job = self.root.after(150, self._check_focus)

    def _check_focus(self):
        self._hide_job = None
        if self._win is None:
            return
        try:
            if self._win.focus_get() is not None:
                return
        except Exception:
            pass
        try:
            px, py = self.root.winfo_pointerxy()
            wx, wy = self._win.winfo_rootx(), self._win.winfo_rooty()
            if (
                wx <= px < wx + self._win.winfo_width()
                and wy <= py < wy + self._win.winfo_height()
            ):
                self._hide_job = self.root.after(200, self._check_focus)
                return
        except Exception:
            pass
        self.hide()

    def hide(self):
        if self._hide_job is not None:
            try:
                self.root.after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None
        if self._win is not None:
            try:
                self._win.destroy()
            except Exception:
                pass
            self._win = None

    def _invoke(self, callback):
        self.hide()
        callback()

    def _open(self):
        self._invoke(self._on_open)

    def _toggle(self):
        self._invoke(self._on_toggle)

    def _close(self):
        self._invoke(self._on_close)
