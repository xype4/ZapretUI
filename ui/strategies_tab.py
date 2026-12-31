"""Содержимое главной вкладки: Zapret и TgWsProxy с единой кнопкой запуска."""

import tkinter as tk

import customtkinter as ctk

from ui import theme
from ui.widgets.stateful_button import StatefulButton

INFO_TITLE = "Типы стратегий"
INFO_TEXT = (
    "General — базовые стратегии: сочетание разных методов обхода DPI "
    "(split, disorder, fake и др.). С них обычно начинают подбор.\n\n"
    "General Fake — усиленное использование fake-пакетов (имитация TLS/QUIC). "
    "Вариант, если базовые General не срабатывают.\n\n"
    "General Simple — упрощённые стратегии с минимальным набором параметров "
    "(простой fake). Лёгкий запасной вариант."
)

_NEUTRAL = dict(
    fg_color=theme.COLOR_NEUTRAL_BG,
    hover_color=theme.COLOR_NEUTRAL_BG,
    text_color=theme.COLOR_NEUTRAL_TEXT,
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
        self._switch_state_key = None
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
        self._update_ctrl = StatefulButton(self.update_btn)

        self.tgws_update_btn = ctk.CTkButton(
            self.columns,
            text="Обновить TgWsProxy",
            command=self._tgws_update_clicked,
            width=theme.COLUMN_BUTTON_WIDTH,
            height=theme.UPDATE_BUTTON_HEIGHT,
            fg_color=theme.COLOR_DANGER,
            hover_color=theme.COLOR_DANGER_HOVER,
            text_color=theme.COLOR_WHITE,
        )
        self.tgws_update_btn.grid(row=0, column=2, sticky="w")
        self._tgws_update_ctrl = StatefulButton(self.tgws_update_btn)

        # ----- строка 1: выбор стратегии Zapret / открыть Telegram -----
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
        self._menu_ctrl = StatefulButton(self.menu_btn)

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
        self._open_tg_ctrl = StatefulButton(self.open_tg_btn)
        self.set_open_tg_enabled(False)

        # ----- строка 2: переключатели -----
        self.zapret_var = tk.BooleanVar(
            value=bool(run_toggles.get("zapret", True))
        )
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

        self.tgws_var = tk.BooleanVar(
            value=bool(run_toggles.get("tgws", True))
        )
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
        self._run_ctrl = StatefulButton(self.run_btn)

    # ---------- колбэки ----------
    def _tgws_update_clicked(self):
        if self._on_tgws_update is not None:
            self._on_tgws_update()

    def _open_tg_clicked(self):
        if self._on_open_telegram is not None:
            self._on_open_telegram()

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
        self.zapret_var.set(
            bool(zapret_checked) if zapret_available else False
        )
        self.tgws_switch.configure(
            state="normal" if tgws_available else "disabled"
        )
        self.tgws_var.set(bool(tgws_checked) if tgws_available else False)

    # ---------- выбранная стратегия ----------
    def set_strategy_enabled(self, enabled):
        if enabled:
            self._menu_ctrl.apply(
                "normal", self.menu_btn.cget("text"),
                enabled=True,
                fg_color=self._menu_fg,
                hover_color=self._menu_hover,
                text_color=self._menu_text,
            )
        else:
            self._menu_ctrl.apply(
                "disabled", self.menu_btn.cget("text"),
                enabled=False, **_NEUTRAL,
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
        self._menu_ctrl.invalidate()

    # ---------- единая кнопка запуска ----------
    def set_run_state(self, running, can_start, busy_text=None):
        if busy_text:
            self._run_ctrl.apply(
                "busy", busy_text, enabled=False, **_NEUTRAL
            )
        elif running:
            self._run_ctrl.apply(
                "running", "Остановить", enabled=True,
                fg_color=theme.COLOR_DANGER,
                hover_color=theme.COLOR_DANGER_HOVER,
                text_color=theme.COLOR_WHITE,
            )
        elif can_start:
            self._run_ctrl.apply(
                "idle", "Запустить", enabled=True,
                fg_color=theme.COLOR_GREEN_BUTTON,
                hover_color=theme.COLOR_GREEN_BUTTON_HOVER,
                text_color=theme.COLOR_WHITE,
            )
        else:
            self._run_ctrl.apply(
                "disabled", "Запустить", enabled=False, **_NEUTRAL
            )

    # ---------- кнопка обновления Zapret ----------
    @staticmethod
    def update_label(latest, local):
        return "Обновить Zapret"

    def _style_zapret_update(self, style, text):
        if style == "ok":
            self._update_ctrl.apply(
                "ok", text, enabled=False,
                fg_color=theme.COLOR_GREEN_BUTTON,
                hover_color=theme.COLOR_GREEN_BUTTON,
                text_color=theme.COLOR_WHITE,
            )
        else:
            self._update_ctrl.apply(
                "update", text, enabled=True,
                fg_color=theme.COLOR_DANGER,
                hover_color=theme.COLOR_DANGER_HOVER,
                text_color=theme.COLOR_WHITE,
            )

    def show_update_button(self, latest=None, local=None):
        self._style_zapret_update("update", "Обновить Zapret")

    def hide_update_button(self):
        self._style_zapret_update("ok", "Zapret актуален")

    def set_update_text(self, text):
        self._style_zapret_update("update", text)

    def restore_update_button(self, label=None):
        self._style_zapret_update("update", "Обновить Zapret")

    # ---------- кнопка обновления TgWsProxy ----------
    def _style_tgws_update(self, style, text):
        if style == "ok":
            self._tgws_update_ctrl.apply(
                "ok", text, enabled=False,
                fg_color=theme.COLOR_GREEN_BUTTON,
                hover_color=theme.COLOR_GREEN_BUTTON,
                text_color=theme.COLOR_WHITE,
            )
        else:
            self._tgws_update_ctrl.apply(
                "update", text, enabled=True,
                fg_color=theme.COLOR_DANGER,
                hover_color=theme.COLOR_DANGER_HOVER,
                text_color=theme.COLOR_WHITE,
            )

    def show_tgws_update_button(self, text="Обновить TgWsProxy"):
        self._style_tgws_update("update", text)

    def set_tgws_update_text(self, text):
        self._style_tgws_update("update", text)

    def hide_tgws_update_button(self):
        self._style_tgws_update("ok", "TgWsProxy актуален")

    def set_open_tg_enabled(self, enabled):
        if enabled:
            self._open_tg_ctrl.apply(
                "normal", "Открыть в Telegram", enabled=True,
                fg_color=self._open_tg_fg,
                hover_color=self._open_tg_hover,
                text_color=self._open_tg_text,
            )
        else:
            self._open_tg_ctrl.apply(
                "disabled", "Открыть в Telegram", enabled=False, **_NEUTRAL
            )
