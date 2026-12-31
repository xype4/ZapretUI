import os
import threading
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
        self._run_button_running = None
        self._closing = False
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build(self):
        # Контейнер по центру окна (без рамки и фона — только выравнивание)
        self.content = ctk.CTkFrame(self.root, fg_color="transparent")
        self.content.pack(expand=True)

        ctk.CTkLabel(
            self.content, text="Выберите стратегию:"
        ).pack(pady=(0, 8))

        # Строка выбора стратегии: список и справа кнопка-иконка папки
        self.strategy_row = ctk.CTkFrame(self.content, fg_color="transparent")
        self.strategy_row.pack(pady=(0, 20))

        self.menu_btn = ctk.CTkButton(
            self.strategy_row, text="Выбрать стратегию ▾", width=240
        )
        self.menu_btn.pack(side="left")

        self.dropdown = NestedDropdown(
            self.root,
            self.menu_btn,
            self.grouped,
            on_select=self._select,
        )
        self.menu_btn.configure(command=self.dropdown.open)

        # Кнопка открытия папки Zapret — только иконка папки (Segoe MDL2 Assets)
        self.folder_btn = ctk.CTkButton(
            self.strategy_row,
            text="\uED25",
            font=("Segoe MDL2 Assets", 18),
            command=self._open_zapret_folder,
            width=38,
            height=28,
        )
        self.folder_btn.pack(side="left", padx=(8, 0))

        # Одна большая кнопка по центру: «Запустить» (зелёная) / «Остановить» (красная)
        # Ширина равна строке выбора стратегии: 240 + 8 + 38 = 286
        self.btn = ctk.CTkButton(
            self.content,
            text="Запустить",
            command=self._toggle_run,
            width=286,
            height=42,
            fg_color="#2ecc71",
            hover_color="#27ae60",
        )
        self.btn.pack(pady=(0, 14))
        self._btn_fg = self.btn.cget("fg_color")
        self._btn_hover = self.btn.cget("hover_color")

        self.update_btn = ctk.CTkButton(
            self.content, text="Обновить", command=self._check_update, width=200
        )

        last = get_last_choice()
        if last and last in self.bat_files:
            self._select(last)

        if not self.bat_files:
            self._show_update_btn()
        else:
            self._auto_check_update()

        self._poll_running()

    def _select(self, name):
        self.selected_name = name
        self.menu_btn.configure(text=f"{name} ▾")

    def _toggle_run(self):
        if self.runner.is_running():
            self._stop_zapret()
        else:
            self._run_selected()

    def _run_selected(self):
        name = self.selected_name
        if not name:
            messagebox.showwarning("Внимание", "Стратегия не выбрана")
            return
        try:
            self.runner.launch(name)
        except FileNotFoundError:
            messagebox.showwarning("Ошибка", "Файл не найден")
            return
        except ValueError:
            messagebox.showwarning("Внимание", "Стратегия не выбрана")
            return
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            return

        set_last_choice(name)
        self.root.after(500, self._refresh_running)

    def _open_zapret_folder(self):
        try:
            os.makedirs(self.zapret_dir, exist_ok=True)
            os.startfile(self.zapret_dir)
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось открыть папку Zapret: {e}")

    def _stop_zapret(self):
        try:
            self.runner.stop()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
        self._refresh_running()

    def _refresh_running(self):
        running, _ = self.runner.status()
        self._update_running_ui(running)

    def _poll_running(self):
        self._refresh_running()
        try:
            if not self._closing and self.root.winfo_exists():
                self.root.after(1000, self._poll_running)
        except Exception:
            pass

    def _on_close(self):
        self._closing = True
        try:
            if self.runner.is_running() or self.runner.last_started is not None:
                self.runner.stop()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
        try:
            self.root.destroy()
        except Exception:
            pass

    def _update_running_ui(self, running):
        if running == self._run_button_running:
            return
        self._run_button_running = running
        if running:
            self.btn.configure(
                text="Остановить",
                fg_color="#e74c3c",
                hover_color="#c0392b",
            )
        else:
            self.btn.configure(
                text="Запустить",
                fg_color=self._btn_fg,
                hover_color=self._btn_hover,
            )

    def _check_update(self):
        def worker():
            try:
                available, latest, local = self.updater.check()
                if not available:
                    self._hide_update_btn()
                    return

                self.updater.download_and_extract(
                    progress_cb=None,
                )
                self.bat_files = self.strategies.find_bats()
                self.grouped = self.strategies.group_bats(self.bat_files)
                self.dropdown.groups = self.grouped
                self._hide_update_btn()
            except Exception as e:
                self._in_ui(messagebox.showerror, "Ошибка", f"Ошибка: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _auto_check_update(self):
        def worker():
            try:
                available, latest, local = self.updater.check()
                if available:
                    self._show_update_btn()
                else:
                    self._hide_update_btn()
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _in_ui(self, func, *args):
        try:
            self.root.after(0, lambda: func(*args))
        except Exception:
            pass

    def _show_update_btn(self):
        def show():
            if not self.update_btn.winfo_ismapped():
                self.update_btn.pack(pady=(4, 0))

        self._in_ui(show)

    def _hide_update_btn(self):
        def hide():
            if self.update_btn.winfo_ismapped():
                self.update_btn.pack_forget()

        self._in_ui(hide)
