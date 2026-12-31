import os
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from core.config import (
    get_check_services,
    get_last_choice,
    set_check_services,
    set_last_choice,
)
from core.runner import ZapretRunner
from core.strategies import StrategyRepository
from core.strategy_check import SERVICES, StrategyChecker
from core.updater import Updater
from ui.dropdown import NestedDropdown
from ui.icon import make_info_symbol_image
from ui.tabs import TabManager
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
    MAX_LOG_LINES = 5000

    def __init__(self, root, zapret_dir):
        self.root = root
        self.zapret_dir = zapret_dir
        self.strategies = StrategyRepository(zapret_dir)
        self._winws_log_path = os.path.join(
            tempfile.gettempdir(), f"zapret_gui_winws_{os.getpid()}.log"
        )
        self._winws_log_offset = 0
        self._winws_log_serial = 0
        self.runner = ZapretRunner(
            zapret_dir, self.strategies, debug_log_path=self._winws_log_path
        )
        self.strategy_checker = StrategyChecker(zapret_dir, runner=self.runner)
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
        self._checking = False
        self._check_cancel = None
        self._found_strategy = None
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
        # Единый менеджер вкладок: панель значков слева, страницы справа
        self.tabs = TabManager(self.root, on_change=self._on_tab_change)
        self.page_main = self.tabs.add_tab("strategies", "\uEA18")
        self.page_empty = self.tabs.add_tab("empty", "\uE721")
        self.page_log = self.tabs.add_tab("logs", "\uE8FD")

        # Вкладка логов: winws2 (--debug=@временный_файл) + лог проверки стратегий
        self.log_box = ctk.CTkTextbox(
            self.page_log,
            fg_color="#1b1b1b",
            text_color="#d8d8d8",
            corner_radius=8,
            font=("Consolas", 11),
            wrap="none",
            state="disabled",
        )
        self.log_box.pack(fill="both", expand=True, padx=12, pady=12)

        # Вторая вкладка: выбор сервисов и запуск/остановка проверки стратегий
        self.check_content = ctk.CTkFrame(self.page_empty, fg_color="transparent")
        self.check_content.pack(expand=True)

        self.services_frame = ctk.CTkFrame(
            self.check_content, fg_color="transparent"
        )
        self.services_frame.pack(pady=(0, 16))
        self.service_vars = {}
        self.service_switches = {}
        saved_services = get_check_services()
        for idx, name in enumerate(SERVICES):
            var = tk.BooleanVar(value=bool(saved_services.get(name, True)))
            self.service_vars[name] = var
            sw = ctk.CTkSwitch(
                self.services_frame,
                text=name,
                variable=var,
                onvalue=True,
                offvalue=False,
                command=self._save_service_states,
            )
            sw.grid(row=idx // 2, column=idx % 2, padx=18, pady=4, sticky="w")
            self.service_switches[name] = sw

        self.check_btn = ctk.CTkButton(
            self.check_content,
            text="Проверить стратегии",
            command=self._check_strategies,
            width=286,
            height=42,
        )
        self.check_btn.pack()
        self._check_btn_fg = self.check_btn.cget("fg_color")
        self._check_btn_hover = self.check_btn.cget("hover_color")
        self._check_btn_text = self.check_btn.cget("text_color")

        self.check_result = ctk.CTkLabel(
            self.check_content, text="", text_color="#2ecc71"
        )
        self.apply_strategy_btn = ctk.CTkButton(
            self.check_content,
            text="Стратегия найдена",
            command=self._apply_found_strategy,
            width=400,
            height=42,
            fg_color="#2ecc71",
            hover_color="#27ae60",
            text_color="#ffffff",
        )

        # Контейнер по центру страницы стратегий
        self.content = ctk.CTkFrame(self.page_main, fg_color="transparent")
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

        # Значок информации (перевёрнутый «!») внизу левой панели вкладок
        self.info_symbol = ctk.CTkImage(
            light_image=make_info_symbol_image(20, 30, "#8a8a8a", font_size=30),
            dark_image=make_info_symbol_image(20, 30, "#8a8a8a", font_size=30),
            size=(20, 30),
        )
        self.info_btn = ctk.CTkButton(
            self.tabs.sidebar,
            text="",
            image=self.info_symbol,
            width=44,
            height=38,
            corner_radius=10,
            fg_color="transparent",
            hover_color="#303030",
            text_color="#8a8a8a",
            command=self._show_info,
        )
        self.info_btn.place(relx=0.5, rely=1.0, y=-14, anchor="s")
        self.info_btn.bind("<Enter>", self._on_info_enter)
        self.info_btn.bind("<Leave>", self._on_info_leave)
        self.root.bind(
            "<Configure>",
            lambda e: self._hide_info() if e.widget is self.root else None,
            add="+",
        )

        self._auto_check_update()
        self._poll_running()
        self._poll_winws_log()

    def _select(self, name):
        self.selected_name = name
        self.menu_btn.configure(text=f"{name} ▾")
        self._update_run_button_state()

    def _on_tab_change(self, _key):
        self._hide_info()
        dropdown = getattr(self, "dropdown", None)
        if dropdown is not None:
            dropdown.close()

    def _check_strategies(self):
        if self._checking:
            if self._check_cancel is not None:
                self._check_cancel.set()
                self.check_btn.configure(text="Остановка...", state="disabled")
            return
        services = [
            name for name, var in self.service_vars.items() if var.get()
        ]
        if not services:
            messagebox.showwarning("Внимание", "Выберите хотя бы один сервис")
            return
        self._checking = True
        self._check_cancel = threading.Event()
        self._found_strategy = None
        self._show_check_message("")
        for sw in self.service_switches.values():
            sw.configure(state="disabled")
        self.check_btn.configure(
            text="Остановить проверку",
            state="normal",
            fg_color="#e74c3c",
            hover_color="#c0392b",
        )
        event = self._check_cancel
        threading.Thread(
            target=self._strategy_check_worker,
            args=(event, services),
            daemon=True,
        ).start()

    def _strategy_check_worker(self, event, services):
        error = None
        try:
            self.strategy_checker.run(
                cancel_event=event,
                services=services,
                on_log=self._on_strategy_log,
            )
        except Exception as e:
            error = str(e)
            self._in_ui(
                messagebox.showerror, "Ошибка", f"Ошибка проверки стратегий: {e}"
            )
        finally:
            self._in_ui(self._finish_strategy_check, error)

    def _save_service_states(self):
        try:
            set_check_services(
                {name: bool(var.get()) for name, var in self.service_vars.items()}
            )
        except Exception:
            pass

    def _hide_check_widgets(self):
        if self.check_result.winfo_ismapped():
            self.check_result.pack_forget()
        if self.apply_strategy_btn.winfo_ismapped():
            self.apply_strategy_btn.pack_forget()

    def _show_check_message(self, text, color="#e74c3c"):
        self._hide_check_widgets()
        if text:
            self.check_result.configure(text=text, text_color=color)
            self.check_result.pack(pady=(12, 0))

    def _show_found_button(self, name):
        self._hide_check_widgets()
        self._found_strategy = name
        self.apply_strategy_btn.configure(
            text=f"Стратегия найдена: {name}", state="normal"
        )
        self.apply_strategy_btn.pack(pady=(12, 0))

    def _apply_found_strategy(self):
        name = getattr(self, "_found_strategy", None)
        if not name:
            name = getattr(self.strategy_checker, "found_strategy", None)
        if not name:
            return
        self._select(name)
        try:
            set_last_choice(name)
        except Exception:
            pass
        self.tabs.select("strategies")

    def _on_strategy_log(self, text):
        self._in_ui(self._append_log, text)

    def _append_log(self, text):
        if not text:
            return
        try:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", text)
            end_index = str(self.log_box.index("end-1c"))
            line_no, col = (int(part) for part in end_index.split("."))
            content_lines = line_no - 1 if (col == 0 and line_no > 1) else line_no
            if content_lines > self.MAX_LOG_LINES:
                excess = content_lines - self.MAX_LOG_LINES
                self.log_box.delete("1.0", f"{excess + 1}.0")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        except Exception:
            pass

    def _poll_winws_log(self):
        self._read_winws_log()
        try:
            if not self._closing and self.root.winfo_exists():
                self.root.after(200, self._poll_winws_log)
        except Exception:
            pass

    def _read_winws_log(self):
        path = self._winws_log_path
        serial = getattr(self.runner, "debug_log_serial", 0)
        if serial != self._winws_log_serial:
            self._winws_log_serial = serial
            self._winws_log_offset = 0
        try:
            size = os.path.getsize(path)
        except OSError:
            return
        if size < self._winws_log_offset:
            self._winws_log_offset = 0
        if size == self._winws_log_offset:
            return
        try:
            with open(path, "rb") as f:
                f.seek(self._winws_log_offset)
                data = f.read()
        except OSError:
            return
        if not data:
            return
        self._winws_log_offset += len(data)
        self._append_log(data.decode("utf-8", errors="ignore"))

    def _finish_strategy_check(self, error=None):
        self._checking = False
        self._check_cancel = None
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
        found = getattr(self.strategy_checker, "found_strategy", None)
        cancelled = getattr(self.strategy_checker, "cancelled", False)
        if error:
            self._show_check_message("Ошибка проверки", "#e74c3c")
        elif found:
            self._show_found_button(found)
        elif cancelled:
            self._show_check_message("Проверка прервана", "gray50")
        else:
            self._show_check_message(
                "Подходящая стратегия не найдена", "#e74c3c"
            )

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
        if self._check_cancel is not None:
            self._check_cancel.set()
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
            if os.path.exists(self._winws_log_path):
                os.remove(self._winws_log_path)
        except OSError:
            pass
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
        height = win.winfo_reqheight()
        screen_w = win.winfo_screenwidth()
        x = self.info_btn.winfo_rootx() + self.info_btn.winfo_width() + 8
        x = min(x, screen_w - width - 8)
        y = self.info_btn.winfo_rooty() + self.info_btn.winfo_height() - height
        y = max(8, y)
        win.geometry(f"{width}x{height}+{x}+{y}")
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
