import time
import tkinter as tk

import customtkinter as ctk

from ui import theme


class NestedDropdown:
    def __init__(self, master, button_widget, groups, on_select):
        self.master = master
        self.button = button_widget
        self.groups = groups
        self.on_select = on_select

        self.menu_win = None
        self.sub_win = None
        self._focus_job = None
        self._pointer_job = None
        self._outside_since = None

        self.master.bind("<Configure>", self._on_master_move, add="+")

    def _on_master_move(self, event):
        if event.widget is self.master:
            self.close()

    def open(self):
        if self.menu_win is not None:
            self.close()
            return
        self._open_menu()

    def _make_popup(self, width, height, x, y):
        win = tk.Toplevel(self.master)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.configure(bg=theme.COLOR_MENU_BG)
        return win

    def _make_scrollable(self, parent, items, height_per_item, max_height, builder):
        """Создаёт CTkScrollableFrame или обычный CTkFrame в зависимости от количества элементов."""
        needed = len(items) * height_per_item + theme.DROPDOWN_MIN_HEIGHT_PAD
        if needed <= max_height:
            # всё помещается — обычный фрейм без скроллбара
            frame = ctk.CTkFrame(
                parent, fg_color=theme.COLOR_MENU_BG, corner_radius=0
            )
            for it in items:
                builder(frame, it)
            return frame, needed

        # нужен скролл
        frame = ctk.CTkScrollableFrame(
            parent,
            fg_color=theme.COLOR_MENU_BG,
            corner_radius=0,
            scrollbar_button_color=theme.COLOR_SCROLL,
            scrollbar_button_hover_color=theme.COLOR_SCROLL_HOVER,
        )
        for it in items:
            builder(frame, it)
        return frame, max_height

    def _open_menu(self):
        x = self.button.winfo_rootx()
        y = self.button.winfo_rooty() + self.button.winfo_height()

        visible = [(c, items) for c, items in self.groups.items() if items]
        height = min(
            len(visible) * theme.DROPDOWN_ROW_STEP + theme.DROPDOWN_MIN_HEIGHT_PAD,
            theme.DROPDOWN_MAX_HEIGHT,
        )

        self.menu_win = self._make_popup(
            theme.DROPDOWN_WIDTH, height, x, y
        )

        def build_category(parent, cat):
            btn = ctk.CTkButton(
                parent,
                text=f"{cat}  ▸",
                anchor="w",
                height=theme.DROPDOWN_ITEM_HEIGHT,
                corner_radius=0,
                fg_color=theme.COLOR_MENU_BG,
                hover_color=theme.COLOR_MENU_HOVER,
                text_color=theme.COLOR_MENU_TEXT,
                font=theme.FONT_MENU_CATEGORY,
            )
            btn.pack(fill="x", padx=2, pady=1)
            btn.bind("<Enter>", lambda e, c=cat: self._open_submenu(c))
            btn.bind("<Button-1>", lambda e, c=cat: self._open_submenu(c))

        container, _ = self._make_scrollable(
            self.menu_win,
            [c for c, _ in visible],
            height_per_item=theme.DROPDOWN_ROW_STEP,
            max_height=theme.DROPDOWN_MAX_HEIGHT,
            builder=build_category,
        )
        container.pack(fill="both", expand=True, padx=1, pady=1)

        self.menu_win.bind("<FocusOut>", self._on_focus_out)
        self.menu_win.after(50, lambda: self._grab_focus(self.menu_win))
        self._start_pointer_watch()

    def _grab_focus(self, win):
        try:
            if win is not None and win.winfo_exists():
                win.focus_force()
        except Exception:
            pass

    def _start_pointer_watch(self):
        if self._pointer_job is not None:
            try:
                self.master.after_cancel(self._pointer_job)
            except Exception:
                pass
            self._pointer_job = None
        self._outside_since = None
        self._pointer_job = self.master.after(120, self._poll_pointer)

    def _pointer_inside_area(self):
        try:
            px, py = self.master.winfo_pointerxy()
        except Exception:
            return True
        for w in (self.menu_win, self.sub_win, self.button):
            if w is None:
                continue
            try:
                if not w.winfo_exists():
                    continue
                x, y = w.winfo_rootx(), w.winfo_rooty()
                width, height = w.winfo_width(), w.winfo_height()
            except Exception:
                continue
            margin = 3
            if (x - margin <= px < x + width + margin
                    and y - margin <= py < y + height + margin):
                return True
        return False

    def _poll_pointer(self):
        self._pointer_job = None
        if self.menu_win is None:
            return
        if self._pointer_inside_area():
            self._outside_since = None
        else:
            now = time.monotonic()
            if self._outside_since is None:
                self._outside_since = now
            elif now - self._outside_since >= 0.35:
                self.close()
                return
        try:
            self._pointer_job = self.master.after(100, self._poll_pointer)
        except Exception:
            self._pointer_job = None

    def _open_submenu(self, category):
        self._close_submenu()
        items = self.groups.get(category) or []
        if not items or self.menu_win is None:
            return

        x = (
            self.menu_win.winfo_rootx()
            + self.menu_win.winfo_width()
            + theme.DROPDOWN_GAP
        )
        y = self.menu_win.winfo_rooty()

        height = min(
            len(items) * theme.SUBMENU_ROW_STEP + theme.DROPDOWN_MIN_HEIGHT_PAD,
            theme.SUBMENU_MAX_HEIGHT,
        )

        self.sub_win = self._make_popup(theme.SUBMENU_WIDTH, height, x, y)

        def build_item(parent, name):
            b = ctk.CTkButton(
                parent,
                text=name,
                anchor="w",
                height=theme.SUBMENU_ITEM_HEIGHT,
                corner_radius=0,
                fg_color=theme.COLOR_MENU_BG,
                hover_color=theme.COLOR_MENU_HOVER,
                text_color=theme.COLOR_MENU_TEXT,
                font=theme.FONT_MENU_ITEM,
                command=lambda n=name: self._choose(n),
            )
            b.pack(fill="x", padx=2, pady=1)

        container, _ = self._make_scrollable(
            self.sub_win,
            items,
            height_per_item=theme.SUBMENU_ROW_STEP,
            max_height=theme.SUBMENU_MAX_HEIGHT,
            builder=build_item,
        )
        container.pack(fill="both", expand=True, padx=1, pady=1)

        self.sub_win.bind("<FocusOut>", self._on_focus_out)
        self.sub_win.after(50, lambda: self._grab_focus(self.sub_win))

    def _choose(self, name):
        self.on_select(name)
        self.close()

    def _close_submenu(self):
        if self.sub_win is not None:
            try:
                self.sub_win.destroy()
            except Exception:
                pass
            self.sub_win = None

    def close(self):
        if self._focus_job is not None:
            try:
                self.master.after_cancel(self._focus_job)
            except Exception:
                pass
            self._focus_job = None
        if self._pointer_job is not None:
            try:
                self.master.after_cancel(self._pointer_job)
            except Exception:
                pass
            self._pointer_job = None
        self._outside_since = None
        self._close_submenu()
        if self.menu_win is not None:
            try:
                self.menu_win.destroy()
            except Exception:
                pass
            self.menu_win = None

    def _on_focus_out(self, event=None):
        # Фокус мог кратковременно уйти при клике по пункту подменю (окно
        # подменю становится активным) — проверяем чуть позже, а не сразу.
        if self._focus_job is not None:
            try:
                self.master.after_cancel(self._focus_job)
            except Exception:
                pass
        self._focus_job = self.master.after(150, self._check_focus)

    def _pointer_inside_popups(self):
        try:
            px, py = self.master.winfo_pointerxy()
        except Exception:
            return False
        for win in (self.menu_win, self.sub_win):
            if win is None:
                continue
            try:
                if not win.winfo_exists():
                    continue
                x, y = win.winfo_rootx(), win.winfo_rooty()
                if x <= px < x + win.winfo_width() and y <= py < y + win.winfo_height():
                    return True
            except Exception:
                pass
        return False

    def _check_focus(self):
        self._focus_job = None
        if self.menu_win is None:
            return
        for win in (self.menu_win, self.sub_win):
            if win is None:
                continue
            try:
                if win.winfo_exists() and win.focus_get() is not None:
                    return
            except Exception:
                pass
        if self._pointer_inside_popups():
            self._focus_job = self.master.after(200, self._check_focus)
            return
        self.close()
