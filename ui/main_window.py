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
from ui.tray import TrayIcon
from ui.tray_menu import TrayMenu

INFO_TITLE = "Типы стратегий"
INFO_TEXT = (
    "General — базовые стратегии: сочетание разных методов обхода DPI "
    "(split, disorder, fake и др.). С них обычно начинают подбор.\n\n"
    "General Fake — усиленное использование fake-пакетов (имитация TLS/QUIC). "
    "Вариант, если базовые General не срабатывают.\n\n"
    "General Simple — упрощённые стратегии с минимальным набором параметров "
    "(простой fake). Лёгкий запасной вариант."
)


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
        self._is_running = False
        self._run_button_style = None
        self._closing = False
        self._updating = False
        self._update_available = False
        self._update_latest = None
        self._update_local = None
        self._info_win = None
        self._info_hide_job = None
        self.tray = None
        self.single_instance = None
        self._build()
        self.tray_menu = TrayMenu(
            self.root,
            self._tray_menu_open,
            self._tray_menu_toggle,
            self._tray_menu_close,
            self._tray_menu_state,
        )
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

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
            state="disabled",
        )
        self.btn.pack(pady=(0, 14))
        self._btn_fg = self.btn.cget("fg_color")
        self._btn_hover = self.btn.cget("hover_color")
        self._btn_text = self.btn.cget("text_color")

        # Кнопка обновления (красная, над кнопкой запуска; видна только при апдейте)
        self.update_btn = ctk.CTkButton(
            self.content,
            text="Обновить",
            command=self._check_update,
            width=286,
            height=36,
            fg_color="#e74c3c",
            hover_color="#c0392b",
        )

        last = get_last_choice()
        if last and last in self.bat_files:
            self._select(last)

        # Значок информации в правом верхнем углу окна (лупа)
        self.info_btn = ctk.CTkButton(
            self.root,
            text="\uE721",
            font=("Segoe MDL2 Assets", 18),
            width=38,
            height=28,
            command=self._show_info,
        )
        self.info_btn.place(relx=1.0, x=-12, y=10, anchor="ne")
        self.info_btn.bind("<Enter>", self._on_info_enter)
        self.info_btn.bind("<Leave>", self._on_info_leave)
        self.root.bind(
            "<Configure>",
            lambda e: self._hide_info() if e.widget is self.root else None,
            add="+",
        )

        self._auto_check_update()
        self._poll_running()

    def _select(self, name):
        self.selected_name = name
        self.menu_btn.configure(text=f"{name} ▾")
        self._update_run_button_state()

    def _update_run_button_state(self):
        enabled = self._is_running or bool(self.selected_name)
        if not enabled:
            self.btn.configure(
                state="disabled",
                text="Запустить",
                fg_color="#555555",
                hover_color="#555555",
                text_color="#9e9e9e",
            )
            self._run_button_style = "disabled"
            return

        self.btn.configure(state="normal")
        if self._is_running:
            if self._run_button_style != "running":
                self.btn.configure(
                    text="Остановить",
                    fg_color="#e74c3c",
                    hover_color="#c0392b",
                    text_color="#ffffff",
                )
            self._run_button_style = "running"
        else:
            if self._run_button_style != "idle":
                self.btn.configure(
                    text="Запустить",
                    fg_color=self._btn_fg,
                    hover_color=self._btn_hover,
                    text_color=self._btn_text,
                )
            self._run_button_style = "idle"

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

    def start_tray(self):
        if self.tray is not None:
            return
        try:
            tray = TrayIcon(
                "Zapret GUI",
                self._tray_open,
                self._tray_menu_request,
            )
            tray.start()
            self.tray = tray
        except Exception:
            self.tray = None

    def _hide_to_tray(self):
        if self.tray is None:
            self._final_close()
            return
        self._hide_info()
        self.tray_menu.hide()
        try:
            self.root.withdraw()
        except Exception:
            pass

    def _show_window(self):
        self.tray_menu.hide()
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass

    def _tray_open(self):
        self._in_ui(self._show_window)

    def show_from_instance(self):
        self._in_ui(self._show_window)

    def _tray_menu_request(self):
        self._in_ui(self._show_tray_menu)

    def _show_tray_menu(self):
        if self._closing:
            return
        self._refresh_running()
        x, y = self.root.winfo_pointerxy()
        self.tray_menu.toggle(x, y)

    def _tray_menu_state(self):
        running, name = self.runner.status()
        if running:
            header = f"Запущено: {name}" if name else "Запущено"
        elif self.selected_name:
            header = f"Выбрано: {self.selected_name}"
        else:
            header = "Не выбрано"
        toggle = "Остановить" if running else "Запустить"
        return header, toggle

    def _tray_menu_open(self):
        self._show_window()

    def _tray_menu_toggle(self):
        self._toggle_from_tray()

    def _tray_menu_close(self):
        self._final_close()

    def _toggle_from_tray(self):
        if self._closing:
            return
        if not self.runner.is_running() and not self.selected_name:
            self._show_window()
        self._toggle_run()

    def _final_close(self):
        if self._closing:
            return
        self._closing = True
        self._hide_info()
        self.tray_menu.hide()
        if self.single_instance is not None:
            self.single_instance.close()
            self.single_instance = None
        if self.tray is not None:
            self.tray.stop()
            self.tray = None
        try:
            if self.runner.is_running() or self.runner.last_started is not None:
                self.runner.stop()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
        try:
            self.root.destroy()
        except Exception:
            pass

    def _on_info_enter(self, _event=None):
        if self._info_hide_job is not None:
            try:
                self.root.after_cancel(self._info_hide_job)
            except Exception:
                pass
            self._info_hide_job = None
        self._show_info()

    def _on_info_leave(self, _event=None):
        if self._info_hide_job is not None:
            try:
                self.root.after_cancel(self._info_hide_job)
            except Exception:
                pass
        self._info_hide_job = self.root.after(120, self._hide_info)

    def _show_info(self):
        if self._info_win is not None:
            return
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg="#1e1e1e")

        title = tk.Label(
            win,
            text=INFO_TITLE,
            bg="#1e1e1e",
            fg="#f4f8fc",
            font=("Segoe UI", 11, "bold"),
            anchor="w",
            padx=12,
            pady=0,
        )
        title.pack(fill="x", pady=(10, 4))
        text = tk.Label(
            win,
            text=INFO_TEXT,
            bg="#1e1e1e",
            fg="#e6e6e6",
            font=("Segoe UI", 11),
            justify="left",
            anchor="w",
            padx=12,
            pady=0,
            wraplength=340,
        )
        text.pack(fill="x", pady=(0, 10))

        win.update_idletasks()
        width = max(win.winfo_reqwidth(), 360)
        x = (
            self.info_btn.winfo_rootx()
            + self.info_btn.winfo_width()
            - width
        )
        y = self.info_btn.winfo_rooty() + self.info_btn.winfo_height() + 6
        win.geometry(f"{width}x{win.winfo_reqheight()}+{x}+{y}")
        self._info_win = win

    def _hide_info(self):
        if self._info_hide_job is not None:
            try:
                self.root.after_cancel(self._info_hide_job)
            except Exception:
                pass
            self._info_hide_job = None
        if self._info_win is not None:
            try:
                self._info_win.destroy()
            except Exception:
                pass
            self._info_win = None

    def _update_running_ui(self, running):
        self._is_running = running
        self._update_run_button_state()

    @staticmethod
    def _update_button_label(latest, local):
        return f"Обновить: {local or 'неизвестна'} → {latest}"

    def _show_update_btn(self, latest, local):
        def show():
            self._update_available = True
            self._update_latest = latest
            self._update_local = local
            self.update_btn.configure(
                text=self._update_button_label(latest, local),
                state="normal",
            )
            if not self.update_btn.winfo_ismapped():
                self.update_btn.pack(pady=(0, 12), before=self.btn)

        self._in_ui(show)

    def _hide_update_btn(self):
        def hide():
            self._update_available = False
            if self.update_btn.winfo_ismapped():
                self.update_btn.pack_forget()

        self._in_ui(hide)

    def _set_update_button_text(self, text):
        def update():
            try:
                self.update_btn.configure(text=text)
            except Exception:
                pass

        self._in_ui(update)

    def _restore_update_button(self, label):
        try:
            self.update_btn.configure(text=label, state="normal")
        except Exception:
            pass

    def _finish_updating(self):
        self._updating = False

    def _check_update(self):
        if self._updating:
            return
        self._updating = True

        def worker():
            latest = self._update_latest
            local = self._update_local
            try:
                if not self._update_available:
                    available, latest, local = self.updater.check()
                    if not available:
                        self._hide_update_btn()
                        return

                stage_names = {
                    "download": "Загрузка...",
                    "extract": "Распаковка...",
                    "copy": "Установка...",
                }
                current = {"stage": "download", "text": None}

                def set_text(text):
                    if text != current["text"]:
                        current["text"] = text
                        self._set_update_button_text(text)

                def stage_cb(stage):
                    current["stage"] = stage
                    if stage == "copy":
                        set_text(stage_names[stage])
                    else:
                        set_text(f"{stage_names.get(stage, 'Обновление...')} 0%")

                def progress_cb(fraction):
                    stage = current["stage"]
                    if stage in ("download", "extract"):
                        set_text(f"{stage_names[stage]} {int(fraction * 100)}%")

                self.updater.download_and_extract(
                    progress_cb=progress_cb,
                    stage_cb=stage_cb,
                )
                self.bat_files = self.strategies.find_bats()
                self.grouped = self.strategies.group_bats(self.bat_files)
                self.dropdown.groups = self.grouped
                self._hide_update_btn()
            except Exception as e:
                if self._update_available:
                    self._in_ui(
                        self._restore_update_button,
                        self._update_button_label(latest, local),
                    )
                else:
                    self._hide_update_btn()
                self._in_ui(
                    messagebox.showerror, "Ошибка", f"Ошибка обновления: {e}"
                )
            finally:
                self._in_ui(self._finish_updating)

        threading.Thread(target=worker, daemon=True).start()

    def _auto_check_update(self):
        def worker():
            try:
                available, latest, local = self.updater.check()
                if available:
                    self._show_update_btn(latest, local)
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
