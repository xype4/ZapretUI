import os
import threading
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from core.config import get_last_choice, set_last_choice
from core.runner import ZapretRunner
from core.strategies import StrategyRepository
from core.updater import Updater
from ui.dropdown import NestedDropdown


class MainWindow:
    def __init__(self, root, zapret_dir):
        self.root = root
        self.zapret_dir = zapret_dir
        self.strategies = StrategyRepository(zapret_dir)
        self.runner = ZapretRunner(zapret_dir, self.strategies)
        self.updater = Updater(zapret_dir)

        self.bat_files = self.strategies.find_bats()
        self.grouped = self.strategies.group_bats(self.bat_files)
        self.selected_name = None
        self._indicator_text = None
        self._stop_state = None
        self._build()

    def _build(self):
        # Контейнер по центру окна (без рамки и фона — только выравнивание)
        self.content = ctk.CTkFrame(self.root, fg_color="transparent")
        self.content.pack(expand=True)

        ctk.CTkLabel(
            self.content, text="Выберите стратегию:"
        ).pack(pady=(0, 8))

        self.menu_btn = ctk.CTkButton(
            self.content, text="Выбрать стратегию ▾", width=240
        )
        self.menu_btn.pack(pady=(0, 26))

        self.dropdown = NestedDropdown(
            self.root,
            self.menu_btn,
            self.grouped,
            on_select=self._select,
        )
        self.menu_btn.configure(command=self.dropdown.open)

        # Кнопки «Запустить» и «Открыть папку Zapret» в один ряд
        self.buttons_row = ctk.CTkFrame(self.content, fg_color="transparent")
        self.buttons_row.pack(pady=(0, 14))

        self.btn = ctk.CTkButton(
            self.buttons_row,
            text="Запустить",
            command=self._run_selected,
            width=170,
        )
        self.btn.pack(side="left")

        self.folder_btn = ctk.CTkButton(
            self.buttons_row,
            text="Открыть папку Zapret",
            command=self._open_zapret_folder,
            width=210,
        )
        self.folder_btn.pack(side="left", padx=(15, 0))

        # Индикатор запущенного Zapret и кнопка его закрытия
        self.run_row = ctk.CTkFrame(self.content, fg_color="transparent")
        self.run_row.pack(pady=(0, 14))

        self.run_indicator = ctk.CTkLabel(
            self.run_row, text="Не запущено", text_color="gray50"
        )
        self.run_indicator.pack(side="left")

        self.stop_btn = ctk.CTkButton(
            self.run_row,
            text="Закрыть батник",
            command=self._stop_zapret,
            width=160,
            state="disabled",
        )
        self.stop_btn.pack(side="left", padx=(12, 0))

        self.update_btn = ctk.CTkButton(
            self.content, text="Обновить", command=self._check_update, width=200
        )

        self.status = ctk.CTkLabel(self.content, text="")
        self.status.pack(pady=(0, 16))

        last = get_last_choice()
        if last and last in self.bat_files:
            self._select(last)

        if not self.bat_files:
            self._set_status(
                "Zapret не найден. Нажмите «Обновить», чтобы скачать.",
                color="#e74c3c",
            )
            self._show_update_btn()
        else:
            self._auto_check_update()

        self._poll_running()

    def _select(self, name):
        self.selected_name = name
        self.menu_btn.configure(text=f"{name} ▾")

    def _run_selected(self):
        name = self.selected_name
        if not name:
            self._set_status_now("Стратегия не выбрана")
            return
        try:
            self.runner.launch(name)
        except FileNotFoundError:
            self._set_status_now("Файл не найден")
            return
        except ValueError:
            self._set_status_now("Стратегия не выбрана")
            return
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self._set_status_now("Ошибка запуска")
            return

        set_last_choice(name)
        if self.status.cget("text") in (
            "Стратегия не выбрана",
            "Файл не найден",
            "Ошибка запуска",
        ):
            self._set_status_now("")
        self.root.after(500, self._refresh_running)

    def _open_zapret_folder(self):
        try:
            os.makedirs(self.zapret_dir, exist_ok=True)
            os.startfile(self.zapret_dir)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self._set_status(
                "Не удалось открыть папку Zapret", color="#e74c3c"
            )

    def _stop_zapret(self):
        try:
            stopped = self.runner.stop()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self._set_status("Не удалось закрыть Zapret", color="#e74c3c")
            return
        self._update_running_ui(False, None)
        if stopped:
            self._set_status("Zapret остановлен", color="#2ecc71")

    def _refresh_running(self):
        running, name = self.runner.status()
        self._update_running_ui(running, name)

    def _poll_running(self):
        self._refresh_running()
        try:
            if self.root.winfo_exists():
                self.root.after(1000, self._poll_running)
        except Exception:
            pass

    def _update_running_ui(self, running, name):
        if running:
            text = f"Запущено: {name}" if name else "Запущено"
            color = "#2ecc71"
        else:
            text = "Не запущено"
            color = "gray50"
        if text != self._indicator_text:
            self._indicator_text = text
            self.run_indicator.configure(text=text, text_color=color)
        state = "normal" if running else "disabled"
        if state != self._stop_state:
            self._stop_state = state
            self.stop_btn.configure(state=state)

    def _check_update(self):
        def worker():
            try:
                available, latest, local = self.updater.check()
                if not available:
                    self._set_status(
                        f"Обновление не требуется ({local})", color="#2ecc71"
                    )
                    self._hide_update_btn()
                    return

                self._set_status(
                    f"Требуется обновление: текущая {local or 'неизвестна'}, "
                    f"новая {latest}",
                    color="#e74c3c",
                )
                self.updater.download_and_extract(
                    progress_cb=lambda p: self._set_status(
                        f"Загрузка... {int(p * 100)}%"
                    ),
                )
                self.bat_files = self.strategies.find_bats()
                self.grouped = self.strategies.group_bats(self.bat_files)
                self.dropdown.groups = self.grouped
                self._set_status(f"Обновлено до {latest}", color="#2ecc71")
                self._hide_update_btn()
            except Exception as e:
                self._set_status(f"Ошибка: {e}", color="#e74c3c")

        threading.Thread(target=worker, daemon=True).start()

    def _auto_check_update(self):
        def worker():
            try:
                available, latest, local = self.updater.check()
                if available:
                    self._set_status(
                        f"Требуется обновление: текущая {local or 'неизвестна'}, "
                        f"новая {latest}",
                        color="#e74c3c",
                    )
                    self._show_update_btn()
                else:
                    self._set_status("Обновление не требуется", color="#2ecc71")
                    self._hide_update_btn()
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _show_update_btn(self):
        def show():
            if not self.update_btn.winfo_ismapped():
                self.update_btn.pack(pady=(4, 0))

        try:
            self.root.after(0, show)
        except Exception:
            pass

    def _hide_update_btn(self):
        def hide():
            if self.update_btn.winfo_ismapped():
                self.update_btn.pack_forget()

        try:
            self.root.after(0, hide)
        except Exception:
            pass

    def _set_status_now(self, text, color=None):
        self.status.configure(text=text)
        self.status.configure(
            text_color=color if color else ("gray10", "gray90")
        )

    def _set_status(self, text, color=None):
        def update():
            self._set_status_now(text, color)

        try:
            self.root.after(0, update)
        except Exception:
            pass
