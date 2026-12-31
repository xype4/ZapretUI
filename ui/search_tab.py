"""Содержимое вкладки проверки стратегий."""

import tkinter as tk

import customtkinter as ctk

from ui import theme


class SearchTab:
    """Переключатели сервисов, кнопка проверки и результат (кнопка применения)."""

    def __init__(
        self,
        parent,
        services,
        saved_states,
        on_services_change,
        on_toggle_check,
        on_apply_strategy,
    ):
        self.services = tuple(services)
        self._on_services_change = on_services_change
        self._on_toggle_check = on_toggle_check
        self._on_apply_strategy = on_apply_strategy
        self._found_strategy = None

        self.container = ctk.CTkFrame(
            parent, fg_color=theme.COLOR_TRANSPARENT, corner_radius=0
        )
        self.container.pack(
            fill="both", expand=True,
            padx=theme.PAGE_PAD_X, pady=theme.PAGE_PAD_Y,
        )

        self.services_frame = ctk.CTkFrame(
            self.container, fg_color=theme.COLOR_TRANSPARENT
        )
        self.services_frame.pack(anchor="w", pady=(0, theme.SERVICES_BOTTOM_PAD))
        self.service_vars = {}
        self.service_switches = {}
        for idx, name in enumerate(self.services):
            var = tk.BooleanVar(value=bool(saved_states.get(name, True)))
            self.service_vars[name] = var
            sw = ctk.CTkSwitch(
                self.services_frame,
                text=name,
                variable=var,
                onvalue=True,
                offvalue=False,
                command=self._on_service_toggle,
            )
            sw.grid(
                row=idx // 2, column=idx % 2,
                padx=theme.SEARCH_SWITCH_COLUMN_PAD,
                pady=theme.SEARCH_SWITCH_ROW_PAD,
                sticky="w",
            )
            self.service_switches[name] = sw

        self.check_btn = ctk.CTkButton(
            self.container,
            text="Проверить стратегии",
            command=self._check_clicked,
            width=theme.ACTION_BUTTON_WIDTH,
            height=theme.SEARCH_BUTTON_HEIGHT,
        )
        self.check_btn.pack(anchor="w")
        self._check_btn_fg = self.check_btn.cget("fg_color")
        self._check_btn_hover = self.check_btn.cget("hover_color")
        self._check_btn_text = self.check_btn.cget("text_color")

        self.check_result = ctk.CTkLabel(
            self.container, text="", text_color=theme.COLOR_SUCCESS
        )
        self.progress_label = ctk.CTkLabel(
            self.container,
            text="",
            text_color=theme.COLOR_TEXT_MUTED,
            justify="left",
            wraplength=theme.PAGE_CONTENT_WIDTH,
        )
        self.apply_strategy_btn = ctk.CTkButton(
            self.container,
            text="Применить стратегию",
            command=self._apply_clicked,
            width=theme.APPLY_BUTTON_WIDTH,
            height=theme.SEARCH_BUTTON_HEIGHT,
            fg_color=theme.COLOR_GREEN_BUTTON,
            hover_color=theme.COLOR_GREEN_BUTTON_HOVER,
            text_color=theme.COLOR_WHITE,
        )

    # ---------- переключатели ----------
    def _on_service_toggle(self):
        if self._on_services_change is not None:
            self._on_services_change(
                {name: bool(var.get()) for name, var in self.service_vars.items()}
            )

    def get_services(self):
        return [name for name, var in self.service_vars.items() if var.get()]

    # ---------- кнопки ----------
    def _check_clicked(self):
        if self._on_toggle_check is not None:
            self._on_toggle_check()

    def _apply_clicked(self):
        if self._found_strategy and self._on_apply_strategy is not None:
            self._on_apply_strategy(self._found_strategy)

    # ---------- состояние проверки ----------
    def _hide_check_widgets(self):
        for widget in (
            self.check_result,
            self.apply_strategy_btn,
            self.progress_label,
        ):
            if widget.winfo_ismapped():
                widget.pack_forget()

    def show_progress(self, text):
        if self.check_result.winfo_ismapped():
            self.check_result.pack_forget()
        if self.apply_strategy_btn.winfo_ismapped():
            self.apply_strategy_btn.pack_forget()
        self.progress_label.configure(text=text)
        if not self.progress_label.winfo_ismapped():
            self.progress_label.pack(anchor="w", pady=theme.CHECK_RESULT_PAD)

    def _show_check_message(self, text, color=theme.COLOR_DANGER):
        self._hide_check_widgets()
        if text:
            self.check_result.configure(text=text, text_color=color)
            self.check_result.pack(anchor="w", pady=theme.CHECK_RESULT_PAD)

    def _show_found_button(self, name):
        self._hide_check_widgets()
        self._found_strategy = name
        self.apply_strategy_btn.configure(
            text=f"Применить: {name}", state="normal"
        )
        self.apply_strategy_btn.pack(anchor="w", pady=theme.CHECK_RESULT_PAD)

    def begin_check(self):
        self._found_strategy = None
        self._hide_check_widgets()
        self.show_progress("Проверка запускается...")
        for sw in self.service_switches.values():
            sw.configure(state="disabled")
        self.check_btn.configure(
            text="Остановить проверку",
            state="normal",
            fg_color=theme.COLOR_DANGER,
            hover_color=theme.COLOR_DANGER_HOVER,
        )

    def set_stopping(self):
        self.check_btn.configure(text="Остановка...", state="disabled")

    def finish_check(self, found=None, cancelled=False, error=None):
        for sw in self.service_switches.values():
            sw.configure(state="normal")
        try:
            self.check_btn.configure(
                text="Проверить стратегии",
                state="normal",
                fg_color=self._check_btn_fg,
                hover_color=self._check_btn_hover,
                text_color=self._check_btn_text,
            )
        except Exception:
            pass
        if error:
            self._show_check_message("Ошибка проверки", theme.COLOR_DANGER)
        elif found:
            self._show_found_button(found)
        elif cancelled:
            self._show_check_message("Проверка прервана", theme.COLOR_TEXT_MUTED)
        else:
            self._show_check_message(
                "Подходящая стратегия не найдена", theme.COLOR_DANGER
            )
