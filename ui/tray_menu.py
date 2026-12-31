"""Всплывающее меню в трее: тёмное, со скруглёнными углами, как в Dropdown."""

import ctypes
import tkinter as tk

import customtkinter as ctk

from ui.icon import load_icon_image

MENU_BG = "#2b2b2b"
MENU_HOVER = "#3f3f3f"
MENU_TEXT = "#f0f0f0"
HEADER_TEXT = "#d8d8d8"
SEPARATOR_COLOR = "#4a4a4a"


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
            light_image=load_icon_image(40),
            dark_image=load_icon_image(40),
            size=(22, 22),
        )

    def visible(self):
        return self._win is not None

    def toggle(self, x, y):
        if self._win is not None:
            self.hide()
        else:
            self.show(x, y)

    def show(self, x, y):
        self.hide()
        header_text, toggle_text = self._get_state()

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=MENU_BG)
        self._win = win

        container = ctk.CTkFrame(win, fg_color=MENU_BG, corner_radius=0)
        container.pack(fill="both", expand=True, padx=8, pady=8)

        header = ctk.CTkLabel(
            container,
            text=header_text,
            image=self._icon_image,
            compound="left",
            fg_color=MENU_BG,
            text_color=HEADER_TEXT,
            font=("Segoe UI", 12),
            anchor="w",
            height=32,
        )
        header.pack(fill="x", padx=4, pady=(0, 4))

        separator = tk.Frame(container, height=1, bg=SEPARATOR_COLOR)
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
                height=32,
                width=250,
                corner_radius=6,
                fg_color=MENU_BG,
                hover_color=MENU_HOVER,
                text_color=MENU_TEXT,
                font=("Segoe UI", 12),
            )
            btn.pack(fill="x", padx=0, pady=1)

        win.update_idletasks()
        width = max(win.winfo_reqwidth(), 270)
        height = win.winfo_reqheight()
        screen_w = win.winfo_screenwidth()
        screen_h = win.winfo_screenheight()
        pos_x = min(max(8, x - width // 2), screen_w - width - 8)
        pos_y = y - height - 10
        if pos_y < 8:
            pos_y = min(y + 10, screen_h - height - 8)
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
