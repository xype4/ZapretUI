import time
import tkinter as tk

import customtkinter as ctk


MENU_BG = "#1e1e1e"
MENU_HOVER = "#2d5a88"
MENU_TEXT = "#e6e6e6"
SCROLL_COLOR = "#3a3a3a"
SCROLL_HOVER = "#555555"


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
        win.configure(bg=MENU_BG)
        return win

    def _make_scrollable(self, parent, items, height_per_item, max_height, builder):
        """Создаёт CTkScrollableFrame или обычный CTkFrame в зависимости от количества элементов."""
        needed = len(items) * height_per_item + 12
        if needed <= max_height:
            # всё помещается — обычный фрейм без скроллбара
            frame = ctk.CTkFrame(parent, fg_color=MENU_BG, corner_radius=0)
            for it in items:
                builder(frame, it)
            return frame, needed

        # нужен скролл
        frame = ctk.CTkScrollableFrame(
            parent,
            fg_color=MENU_BG,
            corner_radius=0,
            scrollbar_button_color=SCROLL_COLOR,
            scrollbar_button_hover_color=SCROLL_HOVER,
        )
        for it in items:
            builder(frame, it)
        return frame, max_height

    def _open_menu(self):
        x = self.button.winfo_rootx()
        y = self.button.winfo_rooty() + self.button.winfo_height()

        visible = [(c, items) for c, items in self.groups.items() if items]
        height = min(len(visible) * 34 + 12, 400)

        self.menu_win = self._make_popup(260, height, x, y)

        def build_category(parent, cat):
            btn = ctk.CTkButton(
                parent,
                text=f"{cat}  ▸",
                anchor="w",
                height=30,
                corner_radius=0,
                fg_color=MENU_BG,
                hover_color=MENU_HOVER,
                text_color=MENU_TEXT,
                font=("Segoe UI", 12),
            )
            btn.pack(fill="x", padx=2, pady=1)
            btn.bind("<Enter>", lambda e, c=cat: self._open_submenu(c))
            btn.bind("<Button-1>", lambda e, c=cat: self._open_submenu(c))

        container, _ = self._make_scrollable(
            self.menu_win,
            [c for c, _ in visible],
            height_per_item=34,
            max_height=400,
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

        x = self.menu_win.winfo_rootx() + self.menu_win.winfo_width() + 2
        y = self.menu_win.winfo_rooty()

        height = min(len(items) * 30 + 12, 420)

        self.sub_win = self._make_popup(300, height, x, y)

        def build_item(parent, name):
            b = ctk.CTkButton(
                parent,
                text=name,
                anchor="w",
                height=28,
                corner_radius=0,
                fg_color=MENU_BG,
                hover_color=MENU_HOVER,
                text_color=MENU_TEXT,
                font=("Segoe UI", 11),
                command=lambda n=name: self._choose(n),
            )
            b.pack(fill="x", padx=2, pady=1)

        container, _ = self._make_scrollable(
            self.sub_win,
            items,
            height_per_item=30,
            max_height=420,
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
