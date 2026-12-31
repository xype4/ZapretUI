"""Содержимое вкладки выбора стратегии."""

import customtkinter as ctk

from ui import theme

INFO_TITLE = "Типы стратегий"
INFO_TEXT = (
    "General — базовые стратегии: сочетание разных методов обхода DPI "
    "(split, disorder, fake и др.). С них обычно начинают подбор.\n\n"
    "General Fake — усиленное использование fake-пакетов (имитация TLS/QUIC). "
    "Вариант, если базовые General не срабатывают.\n\n"
    "General Simple — упрощённые стратегии с минимальным набором параметров "
    "(простой fake). Лёгкий запасной вариант."
)


class StrategiesTab:
    """Вёрстка первой вкладки; логика запуска/обновления — в MainWindow."""

    def __init__(self, parent, on_toggle_run, on_open_folder, on_update):
        self._run_button_style = None

        self.container = ctk.CTkFrame(
            parent, fg_color=theme.COLOR_TRANSPARENT, corner_radius=0
        )
        self.container.pack(
            fill="both", expand=True,
            padx=theme.PAGE_PAD_X, pady=theme.PAGE_PAD_Y,
        )

        ctk.CTkLabel(
            self.container, text="Выберите стратегию:"
        ).pack(anchor="w", pady=theme.PAGE_TITLE_PAD)

        self.strategy_row = ctk.CTkFrame(
            self.container, fg_color=theme.COLOR_TRANSPARENT
        )
        self.strategy_row.pack(anchor="w", pady=(0, theme.STRATEGY_ROW_BOTTOM_PAD))

        self.menu_btn = ctk.CTkButton(
            self.strategy_row,
            text="Выбрать стратегию ▾",
            width=theme.STRATEGY_MENU_WIDTH,
        )
        self.menu_btn.pack(side="left")

        self.folder_btn = ctk.CTkButton(
            self.strategy_row,
            text=theme.ICON_FOLDER,
            font=theme.FONT_ICON_FOLDER,
            command=on_open_folder,
            width=theme.FOLDER_BUTTON_WIDTH,
            height=theme.FOLDER_BUTTON_HEIGHT,
        )
        self.folder_btn.pack(side="left", padx=(theme.FOLDER_BUTTON_GAP, 0))

        # Одна большая кнопка по центру: «Запустить» / «Остановить»
        self.run_btn = ctk.CTkButton(
            self.container,
            text="Запустить",
            command=on_toggle_run,
            width=theme.ACTION_BUTTON_WIDTH,
            height=theme.ACTION_BUTTON_HEIGHT,
            fg_color=theme.COLOR_GREEN_BUTTON,
            hover_color=theme.COLOR_GREEN_BUTTON_HOVER,
            state="disabled",
        )
        self.run_btn.pack(anchor="w", pady=(0, theme.RUN_BUTTON_BOTTOM_PAD))
        self._run_btn_fg = self.run_btn.cget("fg_color")
        self._run_btn_hover = self.run_btn.cget("hover_color")
        self._run_btn_text = self.run_btn.cget("text_color")

        # Кнопка обновления (красная, над кнопкой запуска; видна только при апдейте)
        self.update_btn = ctk.CTkButton(
            self.container,
            text="Обновить",
            command=on_update,
            width=theme.ACTION_BUTTON_WIDTH,
            height=theme.UPDATE_BUTTON_HEIGHT,
            fg_color=theme.COLOR_DANGER,
            hover_color=theme.COLOR_DANGER_HOVER,
        )

    # ---------- выбранная стратегия и кнопка запуска ----------
    def set_selected(self, name):
        self.menu_btn.configure(text=f"{name} ▾")

    def set_launching(self, text="Запуск..."):
        """Состояние запуска: кнопка неактивна, серым, с анимированными точками."""
        self._run_button_style = "launching"
        self.run_btn.configure(
            state="disabled",
            text=text,
            fg_color=theme.COLOR_NEUTRAL_BG,
            hover_color=theme.COLOR_NEUTRAL_BG,
            text_color=theme.COLOR_NEUTRAL_TEXT,
        )

    def set_launch_text(self, text):
        if self._run_button_style == "launching":
            try:
                self.run_btn.configure(text=text)
            except Exception:
                pass

    def set_run_state(self, running, has_selection):
        enabled = running or has_selection
        if not enabled:
            self.run_btn.configure(
                state="disabled",
                text="Запустить",
                fg_color=theme.COLOR_NEUTRAL_BG,
                hover_color=theme.COLOR_NEUTRAL_BG,
                text_color=theme.COLOR_NEUTRAL_TEXT,
            )
            self._run_button_style = "disabled"
            return

        self.run_btn.configure(state="normal")
        if running:
            if self._run_button_style != "running":
                self.run_btn.configure(
                    text="Остановить",
                    fg_color=theme.COLOR_DANGER,
                    hover_color=theme.COLOR_DANGER_HOVER,
                    text_color=theme.COLOR_WHITE,
                )
            self._run_button_style = "running"
        else:
            if self._run_button_style != "idle":
                self.run_btn.configure(
                    text="Запустить",
                    fg_color=self._run_btn_fg,
                    hover_color=self._run_btn_hover,
                    text_color=self._run_btn_text,
                )
            self._run_button_style = "idle"

    # ---------- кнопка обновления ----------
    @staticmethod
    def update_label(latest, local):
        return f"Обновить: {local or 'неизвестна'} → {latest}"

    def show_update_button(self, latest, local):
        self.update_btn.configure(
            text=self.update_label(latest, local), state="normal"
        )
        if not self.update_btn.winfo_ismapped():
            self.update_btn.pack(
                anchor="w",
                pady=theme.UPDATE_BUTTON_PAD,
                before=self.run_btn,
            )

    def hide_update_button(self):
        if self.update_btn.winfo_ismapped():
            self.update_btn.pack_forget()

    def set_update_text(self, text):
        try:
            self.update_btn.configure(text=text)
        except Exception:
            pass

    def restore_update_button(self, label):
        try:
            self.update_btn.configure(text=label, state="normal")
        except Exception:
            pass
