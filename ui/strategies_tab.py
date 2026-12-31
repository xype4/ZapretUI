"""Содержимое главной вкладки: Zapret и TgWsProxy с единой кнопкой запуска."""

import tkinter as tk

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
    """Главная вкладка: обновления, выбор стратегии Zapret и TgWsProxy."""

    def __init__(
        self,
        parent,
        on_toggle_run,
        on_update,
        on_tgws_update=None,
        on_open_telegram=None,
        on_run_toggles_change=None,
        run_toggles=None,
    ):
        self._on_tgws_update = on_tgws_update
        self._on_open_telegram = on_open_telegram
        self._on_run_toggles_change = on_run_toggles_change
        self._run_button_style = None
        self._zapret_update_style = None
        self._tgws_update_style = None
        self._switch_state_key = None
        self._menu_style = None
        run_toggles = run_toggles or {}

        self.container = ctk.CTkFrame(
            parent, fg_color=theme.COLOR_TRANSPARENT, corner_radius=0
        )
        self.container.pack(
            fill="both", expand=True,
            padx=theme.PAGE_PAD_X, pady=theme.PAGE_PAD_Y,
        )

        # ---------- две колонки: Zapret слева, TgWsProxy справа ----------
        self.columns = ctk.CTkFrame(
            self.container, fg_color=theme.COLOR_TRANSPARENT, corner_radius=0
        )
        self.columns.pack(fill="x", anchor="n")
        self.columns.grid_columnconfigure(0, weight=1, uniform="main_col")
        self.columns.grid_columnconfigure(2, weight=1, uniform="main_col")

        self.vsep = ctk.CTkFrame(
            self.columns,
            width=1,
            fg_color=theme.COLOR_SEPARATOR,
            corner_radius=0,
        )
        self.vsep.grid(
            row=0, column=1, rowspan=3, sticky="ns",
            padx=theme.MAIN_COLUMNS_GAP,
        )

        # ----- строка 0: кнопки обновления сверху -----
        self.update_btn = ctk.CTkButton(
            self.columns,
            text="Zapret актуален",
            command=on_update,
            width=theme.COLUMN_BUTTON_WIDTH,
            height=theme.UPDATE_BUTTON_HEIGHT,
            fg_color=theme.COLOR_GREEN_BUTTON,
            hover_color=theme.COLOR_GREEN_BUTTON,
            text_color=theme.COLOR_WHITE,
            state="disabled",
        )
        self.update_btn.grid(row=0, column=0, sticky="w")

        self.tgws_update_btn = ctk.CTkButton(
            self.columns,
            text="Скачать TgWsProxy",
            command=self._tgws_update_clicked,
            width=theme.COLUMN_BUTTON_WIDTH,
            height=theme.UPDATE_BUTTON_HEIGHT,
            fg_color=theme.COLOR_DANGER,
            hover_color=theme.COLOR_DANGER_HOVER,
            text_color=theme.COLOR_WHITE,
        )
        self.tgws_update_btn.grid(row=0, column=2, sticky="w")

        # ----- строка 1: выбор стратегии Zapret -----
        self.strategy_row = ctk.CTkFrame(
            self.columns, fg_color=theme.COLOR_TRANSPARENT
        )
        self.strategy_row.grid(
            row=1, column=0, sticky="w", pady=theme.COLUMN_ROW_PAD
        )

        self.menu_btn = ctk.CTkButton(
            self.strategy_row,
            text="Выбрать стратегию ▾",
            width=theme.STRATEGY_MENU_WIDTH,
        )
        self._menu_fg = self.menu_btn.cget("fg_color")
        self._menu_hover = self.menu_btn.cget("hover_color")
        self._menu_text = self.menu_btn.cget("text_color")
        self.menu_btn.pack(side="left")

        self.open_tg_btn = ctk.CTkButton(
            self.columns,
            text="Открыть в Telegram",
            command=self._open_tg_clicked,
            width=theme.COLUMN_BUTTON_WIDTH,
        )
        self._open_tg_fg = self.open_tg_btn.cget("fg_color")
        self._open_tg_hover = self.open_tg_btn.cget("hover_color")
        self._open_tg_text = self.open_tg_btn.cget("text_color")
        self.open_tg_btn.grid(
            row=1, column=2, sticky="w", pady=theme.COLUMN_ROW_PAD
        )
        self._open_tg_style = "normal"
        self.set_open_tg_enabled(False)

        # ----- строка 2: переключатели -----
        self.zapret_var = tk.BooleanVar(value=bool(run_toggles.get("zapret", True)))
        self.zapret_switch = ctk.CTkSwitch(
            self.columns,
            text="Запускать Zapret",
            variable=self.zapret_var,
            onvalue=True,
            offvalue=False,
            command=self._toggle_changed,
        )
        self.zapret_switch.grid(
            row=2, column=0, sticky="w", pady=theme.COLUMN_ROW_PAD
        )

        self.tgws_var = tk.BooleanVar(value=bool(run_toggles.get("tgws", True)))
        self.tgws_switch = ctk.CTkSwitch(
            self.columns,
            text="Запускать TgWsProxy",
            variable=self.tgws_var,
            onvalue=True,
            offvalue=False,
            command=self._toggle_changed,
        )
        self.tgws_switch.grid(
            row=2, column=2, sticky="w", pady=theme.COLUMN_ROW_PAD
        )

        # ---------- разделитель и единая кнопка запуска (прижата к низу) ----------
        self.bottom = ctk.CTkFrame(
            self.container, fg_color=theme.COLOR_TRANSPARENT, corner_radius=0
        )
        self.bottom.pack(side="bottom", fill="x")

        self.hsep = ctk.CTkFrame(
            self.bottom,
            height=1,
            fg_color=theme.COLOR_SEPARATOR,
            corner_radius=0,
        )
        self.hsep.pack(fill="x", pady=theme.MAIN_SEPARATOR_PAD)

        self.run_btn = ctk.CTkButton(
            self.bottom,
            text="Запустить",
            command=on_toggle_run,
            width=theme.ACTION_BUTTON_WIDTH,
            height=theme.ACTION_BUTTON_HEIGHT,
            fg_color=theme.COLOR_NEUTRAL_BG,
            hover_color=theme.COLOR_NEUTRAL_BG,
            text_color=theme.COLOR_NEUTRAL_TEXT,
            state="disabled",
        )
        self.run_btn.pack(anchor="center", pady=theme.MAIN_RUN_BOTTOM_PAD)
        self._run_btn_fg = theme.COLOR_GREEN_BUTTON
        self._run_btn_hover = theme.COLOR_GREEN_BUTTON_HOVER
        self._run_btn_text = theme.COLOR_WHITE
        self._run_button_style = "disabled"

    # ---------- колбэки ----------
    def _tgws_update_clicked(self):
        if self._on_tgws_update is not None:
            self._on_tgws_update()

    def _open_tg_clicked(self):
        if self._on_open_telegram is not None:
            self._on_open_telegram()

    def set_open_tg_enabled(self, enabled):
        style = "normal" if enabled else "disabled"
        if self._open_tg_style == style:
            return
        self._open_tg_style = style
        if enabled:
            self.open_tg_btn.configure(
                state="normal",
                fg_color=self._open_tg_fg,
                hover_color=self._open_tg_hover,
                text_color=self._open_tg_text,
            )
        else:
            self.open_tg_btn.configure(
                state="disabled",
                fg_color=theme.COLOR_NEUTRAL_BG,
                hover_color=theme.COLOR_NEUTRAL_BG,
                text_color=theme.COLOR_NEUTRAL_TEXT,
            )

    def _toggle_changed(self):
        if self._on_run_toggles_change is not None:
            self._on_run_toggles_change(self.get_run_toggles())

    # ---------- переключатели ----------
    def get_run_toggles(self):
        return {
            "zapret": bool(self.zapret_var.get()),
            "tgws": bool(self.tgws_var.get()),
        }

    def apply_switch_availability(
        self, zapret_available, zapret_checked, tgws_available, tgws_checked
    ):
        """Недоступный компонент — переключатель неактивен и выключен."""
        key = (
            bool(zapret_available), bool(zapret_checked),
            bool(tgws_available), bool(tgws_checked),
        )
        if self._switch_state_key == key:
            return
        self._switch_state_key = key
        self.set_strategy_enabled(bool(zapret_available))
        self.zapret_switch.configure(
            state="normal" if zapret_available else "disabled"
        )
        self.zapret_var.set(bool(zapret_checked) if zapret_available else False)
        self.tgws_switch.configure(
            state="normal" if tgws_available else "disabled"
        )
        self.tgws_var.set(bool(tgws_checked) if tgws_available else False)

    # ---------- выбранная стратегия ----------
    def set_strategy_enabled(self, enabled):
        style = "normal" if enabled else "disabled"
        if self._menu_style == style:
            return
        self._menu_style = style
        if enabled:
            self.menu_btn.configure(
                state="normal",
                fg_color=self._menu_fg,
                hover_color=self._menu_hover,
                text_color=self._menu_text,
            )
        else:
            self.menu_btn.configure(
                state="disabled",
                fg_color=theme.COLOR_NEUTRAL_BG,
                hover_color=theme.COLOR_NEUTRAL_BG,
                text_color=theme.COLOR_NEUTRAL_TEXT,
            )

    @staticmethod
    def display_name(name):
        short = name
        if short.lower().startswith("general"):
            short = short[len("general"):].strip()
        if short.lower().endswith(".bat"):
            short = short[:-4]
        if short.startswith("(") and short.endswith(")"):
            short = short[1:-1].strip()
        if not short:
            short = name
        if len(short) > 20:
            short = short[:19].rstrip() + "…"
        return short

    def set_selected(self, name):
        self.menu_btn.configure(text=f"{self.display_name(name)} ▾")

    # ---------- единая кнопка запуска ----------
    def set_run_state(self, running, can_start, busy_text=None):
        if busy_text:
            style = ("busy", busy_text)
            if self._run_button_style != style:
                self._run_button_style = style
                self.run_btn.configure(
                    state="disabled",
                    text=busy_text,
                    fg_color=theme.COLOR_NEUTRAL_BG,
                    hover_color=theme.COLOR_NEUTRAL_BG,
                    text_color=theme.COLOR_NEUTRAL_TEXT,
                )
            return

        if running:
            style = "running"
            if self._run_button_style != style:
                self._run_button_style = style
                self.run_btn.configure(
                    state="normal",
                    text="Остановить",
                    fg_color=theme.COLOR_DANGER,
                    hover_color=theme.COLOR_DANGER_HOVER,
                    text_color=theme.COLOR_WHITE,
                )
            return

        if can_start:
            style = "idle"
            if self._run_button_style != style:
                self._run_button_style = style
                self.run_btn.configure(
                    state="normal",
                    text="Запустить",
                    fg_color=self._run_btn_fg,
                    hover_color=self._run_btn_hover,
                    text_color=self._run_btn_text,
                )
            return

        style = "disabled"
        if self._run_button_style != style:
            self._run_button_style = style
            self.run_btn.configure(
                state="disabled",
                text="Запустить",
                fg_color=theme.COLOR_NEUTRAL_BG,
                hover_color=theme.COLOR_NEUTRAL_BG,
                text_color=theme.COLOR_NEUTRAL_TEXT,
            )

    # ---------- кнопка обновления Zapret ----------
    @staticmethod
    def update_label(latest, local):
        return "Обновить Zapret"

    def _style_zapret_update(self, style, text):
        if self._zapret_update_style == (style, text):
            return
        self._zapret_update_style = (style, text)
        if style == "ok":
            self.update_btn.configure(
                state="disabled",
                text=text,
                fg_color=theme.COLOR_GREEN_BUTTON,
                hover_color=theme.COLOR_GREEN_BUTTON,
                text_color=theme.COLOR_WHITE,
            )
        else:
            self.update_btn.configure(
                state="normal",
                text=text,
                fg_color=theme.COLOR_DANGER,
                hover_color=theme.COLOR_DANGER_HOVER,
                text_color=theme.COLOR_WHITE,
            )

    def show_update_button(self, latest, local):
        self._style_zapret_update(
            "update", self.update_label(latest, local)
        )

    def hide_update_button(self):
        self._style_zapret_update("ok", "Zapret актуален")

    def set_update_text(self, text):
        if self._zapret_update_style and self._zapret_update_style[0] == "update":
            self._style_zapret_update("update", text)

    def restore_update_button(self, label):
        self._style_zapret_update("update", label)

    # ---------- кнопка скачивания/обновления TgWsProxy ----------
    def _style_tgws_update(self, style, text):
        if self._tgws_update_style == (style, text):
            return
        self._tgws_update_style = (style, text)
        if style == "ok":
            self.tgws_update_btn.configure(
                state="disabled",
                text=text,
                fg_color=theme.COLOR_GREEN_BUTTON,
                hover_color=theme.COLOR_GREEN_BUTTON,
                text_color=theme.COLOR_WHITE,
            )
        else:
            self.tgws_update_btn.configure(
                state="normal",
                text=text,
                fg_color=theme.COLOR_DANGER,
                hover_color=theme.COLOR_DANGER_HOVER,
                text_color=theme.COLOR_WHITE,
            )

    def show_tgws_update_button(self, text):
        self._style_tgws_update("update", text)

    def set_tgws_update_text(self, text):
        self._style_tgws_update("update", text)

    def hide_tgws_update_button(self):
        self._style_tgws_update("ok", "TgWsProxy актуален")
