"""Менеджер вкладок: вертикальная панель значков слева и страницы контента."""

import customtkinter as ctk

SIDEBAR_WIDTH = 64
SIDEBAR_BG = "#181818"
TAB_ACTIVE_BG = "#2b2b2b"
TAB_HOVER_BG = "#303030"
TAB_ICON_ACTIVE = "#ffffff"
TAB_ICON_INACTIVE = "#8a8a8a"
TAB_INDICATOR = "#8b7cf6"


class TabManager:
    """Единый менеджер вкладок: добавить/переключить/получить страницу."""

    def __init__(self, parent, sidebar_width=SIDEBAR_WIDTH, on_change=None):
        self.parent = parent
        self.on_change = on_change
        self._pages = {}
        self._buttons = {}
        self._indicators = {}
        self._current = None
        self._first_row = True

        self.sidebar = ctk.CTkFrame(
            parent, width=sidebar_width, fg_color=SIDEBAR_BG, corner_radius=0
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.content = ctk.CTkFrame(
            parent, fg_color="transparent", corner_radius=0
        )
        self.content.pack(side="left", fill="both", expand=True)

    def add_tab(self, key, icon):
        """Добавляет вкладку с иконкой Segoe MDL2 Assets и возвращает её страницу."""
        if key in self._pages:
            raise ValueError(f"Вкладка {key!r} уже существует")
        page = ctk.CTkFrame(self.content, fg_color="transparent", corner_radius=0)
        self._pages[key] = page

        row = ctk.CTkFrame(
            self.sidebar, width=SIDEBAR_WIDTH, height=46,
            fg_color="transparent", corner_radius=0,
        )
        if self._first_row:
            row.pack(fill="x", pady=(14, 0))
            self._first_row = False
        else:
            row.pack(fill="x", pady=(4, 0))
        row.pack_propagate(False)

        indicator = ctk.CTkFrame(
            row, width=4, height=22, fg_color="transparent", corner_radius=2
        )
        indicator.place(x=0, rely=0.5, anchor="w")

        btn = ctk.CTkButton(
            row,
            text=icon,
            font=("Segoe MDL2 Assets", 19),
            width=44,
            height=38,
            corner_radius=10,
            fg_color="transparent",
            hover_color=TAB_HOVER_BG,
            text_color=TAB_ICON_INACTIVE,
            command=lambda k=key: self.select(k),
        )
        btn.place(relx=0.5, rely=0.5, anchor="center")

        self._buttons[key] = btn
        self._indicators[key] = indicator
        if self._current is None:
            self.select(key)
        return page

    def select(self, key):
        if key not in self._pages or key == self._current:
            return
        if self._current is not None:
            self._pages[self._current].pack_forget()
            self._set_active(self._current, False)
        self._current = key
        self._pages[key].pack(fill="both", expand=True)
        self._set_active(key, True)
        if self.on_change is not None:
            self.on_change(key)

    def current(self):
        return self._current

    def page(self, key):
        return self._pages[key]

    def _set_active(self, key, active):
        btn = self._buttons[key]
        indicator = self._indicators[key]
        if active:
            btn.configure(fg_color=TAB_ACTIVE_BG, text_color=TAB_ICON_ACTIVE)
            indicator.configure(fg_color=TAB_INDICATOR)
        else:
            btn.configure(fg_color="transparent", text_color=TAB_ICON_INACTIVE)
            indicator.configure(fg_color="transparent")
