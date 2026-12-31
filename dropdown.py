import customtkinter as ctk


class NestedDropdown:
    def __init__(self, master, button_widget, groups, on_select):
        self.master = master
        self.button = button_widget
        self.groups = groups
        self.on_select = on_select

        self.menu_win = None
        self.sub_win = None

        self.master.bind("<Configure>", self._on_master_move, add="+")

    def _on_master_move(self, event):
        if event.widget is self.master:
            self.close()

    def open(self):
        if self.menu_win is not None:
            self.close()
            return
        self._open_menu()

    def _make_scrollable(self, parent, items, height_per_item, max_height, builder):
        """Создаёт CTkScrollableFrame или обычный CTkFrame в зависимости от количества элементов."""
        needed = len(items) * height_per_item + 12
        if needed <= max_height:
            # всё помещается — обычный фрейм без скроллбара
            frame = ctk.CTkFrame(parent, fg_color="#1e1e1e", corner_radius=0)
            for it in items:
                builder(frame, it)
            return frame, needed

        # нужен скролл
        frame = ctk.CTkScrollableFrame(
            parent,
            fg_color="#1e1e1e",
            corner_radius=0,
            scrollbar_button_color="#3a3a3a",
            scrollbar_button_hover_color="#555555",
        )
        for it in items:
            builder(frame, it)
        return frame, max_height

    def _open_menu(self):
        x = self.button.winfo_rootx()
        y = self.button.winfo_rooty() + self.button.winfo_height()

        visible = [(c, items) for c, items in self.groups.items() if items]
        height = min(len(visible) * 34 + 12, 400)

        self.menu_win = ctk.CTkToplevel(self.master)
        self.menu_win.overrideredirect(True)
        self.menu_win.attributes("-topmost", True)
        self.menu_win.geometry(f"260x{height}+{x}+{y}")
        self.menu_win.configure(fg_color="#1e1e1e")

        def build_category(parent, cat):
            btn = ctk.CTkButton(
                parent,
                text=f"{cat}  ▸",
                anchor="w",
                height=30,
                corner_radius=0,
                fg_color="#1e1e1e",
                hover_color="#2d5a88",
                text_color="#e6e6e6",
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
        self.menu_win.after(50, self._grab_focus)

    def _grab_focus(self):
        try:
            if self.menu_win:
                self.menu_win.focus_force()
        except Exception:
            pass

    def _open_submenu(self, category):
        self._close_submenu()
        items = self.groups.get(category) or []
        if not items:
            return

        x = self.menu_win.winfo_rootx() + self.menu_win.winfo_width() + 2
        y = self.menu_win.winfo_rooty()

        height = min(len(items) * 30 + 12, 420)

        self.sub_win = ctk.CTkToplevel(self.master)
        self.sub_win.overrideredirect(True)
        self.sub_win.attributes("-topmost", True)
        self.sub_win.geometry(f"300x{height}+{x}+{y}")
        self.sub_win.configure(fg_color="#1e1e1e")

        def build_item(parent, name):
            b = ctk.CTkButton(
                parent,
                text=name,
                anchor="w",
                height=28,
                corner_radius=0,
                fg_color="#1e1e1e",
                hover_color="#2d5a88",
                text_color="#e6e6e6",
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
        self.sub_win.after(50, self._grab_focus)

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
        self._close_submenu()
        if self.menu_win is not None:
            try:
                self.menu_win.destroy()
            except Exception:
                pass
            self.menu_win = None

    def _on_focus_out(self, event):
        try:
            w = self.master.focus_get()
        except Exception:
            w = None
        if w is None:
            self.close()