"""Кнопка информации внизу тулбара и всплывающая подсказка."""

import tkinter as tk

import customtkinter as ctk

from ui import theme
from ui.widgets.icon import make_info_symbol_image


class InfoTooltip:
    """Кнопка «!» в сайдбаре с всплывающей подсказкой о типах стратегий."""

    def __init__(self, root, sidebar, title, text):
        self._root = root
        self._title = title
        self._text = text
        self._win = None
        self._hide_job = None

        symbol = make_info_symbol_image(
            theme.INFO_IMAGE_SIZE[0],
            theme.INFO_IMAGE_SIZE[1],
            theme.COLOR_TAB_ICON_INACTIVE,
            font_size=theme.INFO_IMAGE_FONT_SIZE,
        )
        self.symbol = ctk.CTkImage(
            light_image=symbol, dark_image=symbol, size=theme.INFO_IMAGE_SIZE
        )
        self.button = ctk.CTkButton(
            sidebar,
            text="",
            image=self.symbol,
            width=theme.INFO_BUTTON_WIDTH,
            height=theme.INFO_BUTTON_HEIGHT,
            corner_radius=theme.TAB_CORNER_RADIUS,
            fg_color=theme.COLOR_TRANSPARENT,
            hover_color=theme.COLOR_TAB_HOVER_BG,
            text_color=theme.COLOR_TAB_ICON_INACTIVE,
            command=self.show,
        )
        self.button.place(
            relx=0.5, rely=1.0,
            y=-theme.INFO_BUTTON_BOTTOM_MARGIN, anchor="s",
        )
        self.button.bind("<Enter>", self._on_enter)
        self.button.bind("<Leave>", self._on_leave)
        self._root.bind("<Configure>", self._on_root_configure, add="+")

    def _on_root_configure(self, event):
        if event.widget is self._root:
            self.hide()

    def _on_enter(self, _event=None):
        if self._hide_job is not None:
            try:
                self._root.after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None
        self.show()

    def _on_leave(self, _event=None):
        if self._hide_job is not None:
            try:
                self._root.after_cancel(self._hide_job)
            except Exception:
                pass
        self._hide_job = self._root.after(
            theme.INFO_TOOLTIP_HIDE_DELAY_MS, self.hide
        )

    def show(self):
        if self._win is not None:
            return
        win = tk.Toplevel(self._root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=theme.COLOR_MENU_BG)

        title = tk.Label(
            win,
            text=self._title,
            bg=theme.COLOR_MENU_BG,
            fg=theme.COLOR_TITLE_TEXT,
            font=theme.FONT_TOOLTIP_TITLE,
            anchor="w",
            padx=theme.INFO_TOOLTIP_PAD_X,
            pady=0,
        )
        title.pack(fill="x", pady=(10, 4))
        text = tk.Label(
            win,
            text=self._text,
            bg=theme.COLOR_MENU_BG,
            fg=theme.COLOR_MENU_TEXT,
            font=theme.FONT_TOOLTIP_TEXT,
            justify="left",
            anchor="w",
            padx=theme.INFO_TOOLTIP_PAD_X,
            pady=0,
            wraplength=theme.INFO_TOOLTIP_WRAP,
        )
        text.pack(fill="x", pady=(0, 10))

        win.update_idletasks()
        width = max(win.winfo_reqwidth(), theme.INFO_TOOLTIP_MIN_WIDTH)
        height = win.winfo_reqheight()
        screen_w = win.winfo_screenwidth()
        gap = theme.INFO_TOOLTIP_GAP
        x = self.button.winfo_rootx() + self.button.winfo_width() + gap
        x = min(x, screen_w - width - gap)
        y = (
            self.button.winfo_rooty()
            + self.button.winfo_height()
            - height
        )
        y = max(gap, y)
        win.geometry(f"{width}x{height}+{x}+{y}")
        self._win = win

    def hide(self):
        if self._hide_job is not None:
            try:
                self._root.after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None
        if self._win is not None:
            try:
                self._win.destroy()
            except Exception:
                pass
            self._win = None
