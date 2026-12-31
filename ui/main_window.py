"""Главное окно Zapret GUI: боковая панель (тулбар), контейнер вкладок и связка с core."""

import os
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox

import customtkinter as ctk

from core.config import (
    get_appdata_dir,
    get_check_services,
    get_last_choice,
    get_run_toggles,
    set_check_services,
    set_last_choice,
    set_run_toggles,
)
from core.runner import ZapretRunner, find_process_ids
from core.strategies import StrategyRepository
from core.strategy_check import SERVICES, StrategyChecker
from core.telegram_proxy import TgWsProxyManager
from core.updater import Updater
from ui import theme
from ui.logs_tab import LogsTab
from ui.search_tab import SearchTab
from ui.strategies_tab import INFO_TEXT, INFO_TITLE, StrategiesTab
from ui.widgets.icon import make_info_symbol_image
from ui.widgets.strategy_dropdown import NestedDropdown
from ui.widgets.tray_icon import TrayIcon
from ui.widgets.tray_menu import TrayMenu


class MainWindow:
    def __init__(self, root, zapret_dir, tgws_manager=None):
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
        self.tgws = tgws_manager or TgWsProxyManager()

        self.bat_files = self.strategies.find_bats()
        self.grouped = self.strategies.group_bats(self.bat_files)
        self.selected_name = None
        self._is_running = False
        self._tg_running = False
        toggles = get_run_toggles()
        self._run_zapret = bool(toggles.get("zapret", True))
        self._run_tgws = bool(toggles.get("tgws", True))
        self._launching = False
        self._stopping = False
        self._launch_job = None
        self._launch_dots = 0
        self._launch_started = 0.0
        self._launch_targets = {"zapret": False, "tgws": False}
        self._launch_done = {"zapret": False, "tgws": False}
        self._closing = False
        self._updating = False
        self._update_available = False
        self._update_latest = None
        self._update_local = None
        self._checking = False
        self._check_cancel = None
        self._found_strategy = None
        self._tg_downloading = False
        self._tg_download_progress = 0.0
        self._tg_update_available = False
        self._tg_update_latest = None
        self._tg_update_local = None
        self._info_win = None
        self._info_hide_job = None
        self.tray = None
        self.single_instance = None

        self._tabs = {}
        self._current_tab = None
        self._first_tab_row = True

        self._build()
        self.tray_menu = TrayMenu(
            self.root,
            self._tray_menu_open,
            self._tray_menu_toggle,
            self._tray_menu_close,
            self._tray_menu_state,
        )
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

    # ---------- тулбар и контейнер вкладок ----------
    def _build(self):
        self._build_toolbar()

        page_strategies = self._add_tab("strategies", theme.ICON_TAB_STRATEGIES)
        page_search = self._add_tab("search", theme.ICON_TAB_SEARCH)
        page_logs = self._add_tab("logs", theme.ICON_TAB_LOGS)

        self.strategies_tab = StrategiesTab(
            page_strategies,
            on_toggle_run=self._toggle_run,
            on_update=self._check_update,
            on_tgws_update=self._update_tgws,
            on_open_telegram=self._open_in_telegram,
            on_run_toggles_change=self._on_run_toggles_change,
            run_toggles={"zapret": self._run_zapret, "tgws": self._run_tgws},
        )
        self.dropdown = NestedDropdown(
            self.root,
            self.strategies_tab.menu_btn,
            self.grouped,
            on_select=self._select,
        )
        self.strategies_tab.menu_btn.configure(command=self.dropdown.open)

        self.search_tab = SearchTab(
            page_search,
            SERVICES,
            get_check_services(),
            on_services_change=self._save_service_states,
            on_toggle_check=self._check_strategies,
            on_apply_strategy=self._apply_found_strategy,
        )
        self.logs_tab = LogsTab(page_logs)

        last = get_last_choice()
        if last and last in self.bat_files:
            self._select(last)

        self._build_info_button()
        self._build_folder_button()
        self._auto_check_update()
        self._auto_check_tgws_update()
        self._poll_running()
        self._poll_winws_log()

    def _build_toolbar(self):
        self.sidebar = ctk.CTkFrame(
            self.root,
            width=theme.SIDEBAR_WIDTH,
            fg_color=theme.COLOR_SIDEBAR_BG,
            corner_radius=0,
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.content = ctk.CTkFrame(
            self.root, fg_color=theme.COLOR_TRANSPARENT, corner_radius=0
        )
        self.content.pack(side="left", fill="both", expand=True)

    def _add_tab(self, key, icon):
        page = ctk.CTkFrame(
            self.content, fg_color=theme.COLOR_TRANSPARENT, corner_radius=0
        )
        row = ctk.CTkFrame(
            self.sidebar,
            width=theme.SIDEBAR_WIDTH,
            height=theme.SIDEBAR_ROW_HEIGHT,
            fg_color=theme.COLOR_TRANSPARENT,
            corner_radius=0,
        )
        if self._first_tab_row:
            row.pack(fill="x", pady=(theme.SIDEBAR_TOP_PAD, 0))
            self._first_tab_row = False
        else:
            row.pack(fill="x", pady=(theme.SIDEBAR_ROW_GAP, 0))
        row.pack_propagate(False)

        indicator = ctk.CTkFrame(
            row,
            width=theme.TAB_INDICATOR_WIDTH,
            height=theme.TAB_INDICATOR_HEIGHT,
            fg_color=theme.COLOR_TRANSPARENT,
            corner_radius=theme.TAB_INDICATOR_RADIUS,
        )
        indicator.place(x=0, rely=0.5, anchor="w")

        btn = ctk.CTkButton(
            row,
            text=icon,
            font=theme.FONT_ICON_TAB,
            width=theme.TAB_BUTTON_WIDTH,
            height=theme.TAB_BUTTON_HEIGHT,
            corner_radius=theme.TAB_CORNER_RADIUS,
            fg_color=theme.COLOR_TRANSPARENT,
            hover_color=theme.COLOR_TAB_HOVER_BG,
            text_color=theme.COLOR_TAB_ICON_INACTIVE,
            command=lambda k=key: self.select_tab(k),
        )
        btn.place(relx=0.5, rely=0.5, anchor="center")

        self._tabs[key] = {
            "page": page,
            "row": row,
            "button": btn,
            "indicator": indicator,
        }
        if self._current_tab is None:
            self.select_tab(key)
        return page

    def select_tab(self, key):
        if key not in self._tabs or key == self._current_tab:
            return
        if self._current_tab is not None:
            self._tabs[self._current_tab]["page"].pack_forget()
            self._set_tab_active(self._current_tab, False)
        self._current_tab = key
        self._tabs[key]["page"].pack(fill="both", expand=True)
        self._set_tab_active(key, True)
        self._on_tab_change(key)

    def current_tab(self):
        return self._current_tab

    def _set_tab_active(self, key, active):
        btn = self._tabs[key]["button"]
        indicator = self._tabs[key]["indicator"]
        if active:
            btn.configure(
                fg_color=theme.COLOR_TAB_ACTIVE_BG,
                text_color=theme.COLOR_TAB_ICON_ACTIVE,
            )
            indicator.configure(fg_color=theme.COLOR_TAB_INDICATOR)
        else:
            btn.configure(
                fg_color=theme.COLOR_TRANSPARENT,
                text_color=theme.COLOR_TAB_ICON_INACTIVE,
            )
            indicator.configure(fg_color=theme.COLOR_TRANSPARENT)

    def _on_tab_change(self, _key):
        self._hide_info()
        dropdown = getattr(self, "dropdown", None)
        if dropdown is not None:
            dropdown.close()

    # ---------- иконка информации внизу тулбара ----------
    def _build_info_button(self):
        symbol = make_info_symbol_image(
            theme.INFO_IMAGE_SIZE[0],
            theme.INFO_IMAGE_SIZE[1],
            theme.COLOR_TAB_ICON_INACTIVE,
            font_size=theme.INFO_IMAGE_FONT_SIZE,
        )
        self.info_symbol = ctk.CTkImage(
            light_image=symbol, dark_image=symbol, size=theme.INFO_IMAGE_SIZE
        )
        self.info_btn = ctk.CTkButton(
            self.sidebar,
            text="",
            image=self.info_symbol,
            width=theme.INFO_BUTTON_WIDTH,
            height=theme.INFO_BUTTON_HEIGHT,
            corner_radius=theme.TAB_CORNER_RADIUS,
            fg_color=theme.COLOR_TRANSPARENT,
            hover_color=theme.COLOR_TAB_HOVER_BG,
            text_color=theme.COLOR_TAB_ICON_INACTIVE,
            command=self._show_info,
        )
        self.info_btn.place(
            relx=0.5, rely=1.0,
            y=-theme.INFO_BUTTON_BOTTOM_MARGIN, anchor="s",
        )
        self.info_btn.bind("<Enter>", self._on_info_enter)
        self.info_btn.bind("<Leave>", self._on_info_leave)
        self.root.bind(
            "<Configure>",
            lambda e: self._hide_info() if e.widget is self.root else None,
            add="+",
        )

    def _build_folder_button(self):
        self.folder_btn = ctk.CTkButton(
            self.sidebar,
            text=theme.ICON_FOLDER,
            font=theme.FONT_ICON_FOLDER,
            width=theme.TAB_BUTTON_WIDTH,
            height=theme.TAB_BUTTON_HEIGHT,
            corner_radius=theme.TAB_CORNER_RADIUS,
            fg_color=theme.COLOR_TRANSPARENT,
            hover_color=theme.COLOR_TAB_HOVER_BG,
            text_color=theme.COLOR_TAB_ICON_INACTIVE,
            command=self._open_appdata_folder,
        )
        offset = (
            theme.INFO_BUTTON_BOTTOM_MARGIN
            + theme.INFO_BUTTON_HEIGHT
            + theme.SIDEBAR_FOLDER_GAP
        )
        self.folder_btn.place(relx=0.5, rely=1.0, y=-offset, anchor="s")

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
        self._info_hide_job = self.root.after(
            theme.INFO_TOOLTIP_HIDE_DELAY_MS, self._hide_info
        )

    def _show_info(self):
        if self._info_win is not None:
            return
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=theme.COLOR_MENU_BG)

        title = tk.Label(
            win,
            text=INFO_TITLE,
            bg=theme.COLOR_MENU_BG,
            fg=theme.COLOR_TITLE_TEXT,
            font=theme.FONT_TOOLTIP_TITLE,
            anchor="w",
            padx=theme.INFO_TOOLTIP_PAD_X,
            pady=0,
        )
        title.pack(fill="x", pady=(10, 4))
        text = tk.Label(
            win,
            text=INFO_TEXT,
            bg=theme.COLOR_MENU_BG,
            fg=theme.COLOR_MENU_TEXT,
            font=theme.FONT_TOOLTIP_TEXT,
            justify="left",
            anchor="w",
            padx=theme.INFO_TOOLTIP_PAD_X,
            pady=0,
            wraplength=theme.INFO_TOOLTIP_WRAP,
        )
        text.pack(fill="x", pady=(0, 10))

        win.update_idletasks()
        width = max(win.winfo_reqwidth(), theme.INFO_TOOLTIP_MIN_WIDTH)
        height = win.winfo_reqheight()
        screen_w = win.winfo_screenwidth()
        gap = theme.INFO_TOOLTIP_GAP
        x = self.info_btn.winfo_rootx() + self.info_btn.winfo_width() + gap
        x = min(x, screen_w - width - gap)
        y = self.info_btn.winfo_rooty() + self.info_btn.winfo_height() - height
        y = max(gap, y)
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

    # ---------- выбор и запуск (Zapret + TgWsProxy) ----------
    def _select(self, name):
        self.selected_name = name
        self.strategies_tab.set_selected(name)
        self._update_run_button_state()

    def _on_run_toggles_change(self, values):
        if self._zapret_installed():
            self._run_zapret = bool(values.get("zapret", True))
        if self.tgws.is_downloaded():
            self._run_tgws = bool(values.get("tgws", True))
        try:
            set_run_toggles({"zapret": self._run_zapret, "tgws": self._run_tgws})
        except Exception:
            pass
        self._refresh_switch_states()
        self._update_run_button_state()

    def _zapret_installed(self):
        return bool(self.bat_files)

    def _refresh_switch_states(self):
        if self._closing:
            return
        self.strategies_tab.apply_switch_availability(
            self._zapret_installed(), self._run_zapret,
            self.tgws.is_downloaded(), self._run_tgws,
        )
        self._update_run_button_state()

    def _can_start_zapret(self):
        return (
            self._zapret_installed()
            and bool(self.selected_name)
            and self._run_zapret
        )

    def _can_start_tgws(self):
        return self._run_tgws and self.tgws.is_downloaded()

    def _can_start_any(self):
        return self._can_start_zapret() or self._can_start_tgws()

    def _update_run_button_state(self):
        if self._launching or self._stopping:
            return
        running = self._is_running or self._tg_running
        if self._tg_downloading:
            self.strategies_tab.set_run_state(running, False)
            return
        self.strategies_tab.set_run_state(running, self._can_start_any())

    def _toggle_run(self):
        if self._launching or self._stopping or self._updating:
            return
        if self._tg_downloading and not self.runner.is_running():
            return
        if self.runner.is_running() or self.tgws.is_running():
            self._stop_all()
        else:
            self._start_all()

    def _start_all(self):
        if self._launching or self._stopping or self._tg_downloading:
            return
        targets = {"zapret": False, "tgws": False}

        if self._zapret_installed() and self._run_zapret and self.selected_name:
            name = self.selected_name
            try:
                self.runner.launch(name)
            except FileNotFoundError:
                messagebox.showwarning("Ошибка", "Файл не найден")
            except ValueError:
                messagebox.showwarning("Внимание", "Стратегия не выбрана")
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))
            else:
                set_last_choice(name)
                targets["zapret"] = True

        if self._run_tgws and self.tgws.is_downloaded():
            try:
                self.tgws.start()
            except Exception as e:
                messagebox.showerror(
                    "Ошибка", f"Не удалось запустить TgWsProxy: {e}"
                )
            else:
                targets["tgws"] = True

        if not targets["zapret"] and not targets["tgws"]:
            self._refresh_running()
            return
        self._begin_launching(targets)

    # ---------- анимация запуска «Запуск...» и ожидание компонентов ----------
    def _begin_launching(self, targets):
        self._launching = True
        self._launch_targets = dict(targets)
        self._launch_done = {"zapret": False, "tgws": False}
        self._launch_started = time.monotonic()
        self._launch_dots = 1
        self.strategies_tab.set_run_state(
            False, False, busy_text=self._launch_text()
        )
        self._schedule_launch_tick()

    def _launch_text(self):
        return "Запуск" + "." * self._launch_dots

    def _schedule_launch_tick(self):
        try:
            self._launch_job = self.root.after(
                theme.LAUNCH_ANIMATION_MS, self._launch_tick
            )
        except Exception:
            self._launch_job = None

    def _launch_tick(self):
        self._launch_job = None
        if not self._launching or self._closing:
            return
        if self._launch_targets.get("zapret") and not self._launch_done["zapret"]:
            if self.runner.is_running():
                self._launch_done["zapret"] = True
        if self._launch_targets.get("tgws") and not self._launch_done["tgws"]:
            if self.tgws.is_running():
                self._launch_done["tgws"] = True
        pending = [
            key for key in ("zapret", "tgws")
            if self._launch_targets.get(key) and not self._launch_done[key]
        ]
        if not pending:
            self._finish_launch()
            return
        elapsed_ms = (time.monotonic() - self._launch_started) * 1000.0
        if elapsed_ms >= theme.LAUNCH_TIMEOUT_MS:
            self._finish_launch(failed=pending)
            return
        self._launch_dots = self._launch_dots % 3 + 1
        self.strategies_tab.set_run_state(
            False, False, busy_text=self._launch_text()
        )
        self._schedule_launch_tick()

    def _finish_launch(self, failed=None):
        self._launching = False
        if self._launch_job is not None:
            try:
                self.root.after_cancel(self._launch_job)
            except Exception:
                pass
            self._launch_job = None
        self._launch_targets = {"zapret": False, "tgws": False}
        self._launch_done = {"zapret": False, "tgws": False}
        self._refresh_running()
        self._refresh_telegram_state()
        if failed:
            names = []
            if "zapret" in failed:
                names.append("Zapret (winws2.exe не появился)")
            if "tgws" in failed:
                names.append("TgWsProxy")
            messagebox.showwarning(
                "Внимание", "Не удалось запустить: " + ", ".join(names)
            )

    def _stop_all(self):
        if self._stopping:
            return
        self._stopping = True
        self.strategies_tab.set_run_state(False, False, busy_text="Остановка...")
        threading.Thread(target=self._stop_all_worker, daemon=True).start()

    def _stop_all_worker(self):
        errors = []
        try:
            if self.runner.is_running():
                try:
                    self.runner.stop()
                except Exception as e:
                    errors.append(f"Zapret: {e}")
        except Exception:
            pass
        try:
            if self.tgws.is_running():
                try:
                    self.tgws.stop()
                except Exception as e:
                    errors.append(f"TgWsProxy: {e}")
        except Exception:
            pass
        self._in_ui(self._finish_stop_all, errors)

    def _finish_stop_all(self, errors):
        self._stopping = False
        if self._closing:
            return
        if errors:
            messagebox.showerror("Ошибка", "; ".join(errors))
        self._refresh_running()
        self._refresh_telegram_state()

    def _open_appdata_folder(self):
        try:
            path = get_appdata_dir()
            os.makedirs(path, exist_ok=True)
            os.startfile(path)
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось открыть папку ZapretGUI: {e}")

    def _refresh_running(self):
        running, _ = self.runner.status()
        tg_running = self.tgws.is_running()
        self._is_running = running
        self._tg_running = tg_running
        self._refresh_switch_states()
        self._update_run_button_state()
        if self.tray is not None:
            self.tray.set_running(running or tg_running)

    def _poll_running(self):
        self._refresh_running()
        self._refresh_telegram_state()
        try:
            if not self._closing and self.root.winfo_exists():
                self.root.after(1000, self._poll_running)
        except Exception:
            pass

    # ---------- TgWsProxy: скачивание/обновление ----------
    def _refresh_telegram_state(self):
        if self._closing:
            return
        self._tg_running = self.tgws.is_running()
        self.strategies_tab.set_open_tg_enabled(
            self._tg_running and self.tgws.get_proxy_url() is not None
        )
        self._refresh_switch_states()
        self._refresh_tgws_update_ui()

    def _open_in_telegram(self):
        url = self.tgws.get_proxy_url()
        if not url:
            messagebox.showwarning(
                "Внимание", "TgWsProxy ещё не запущен или прокси не настроен"
            )
            return
        if find_process_ids("Telegram.exe"):
            if not self._browser_open(url):
                self._show_telegram_open_fallback(url)
            return
        threading.Thread(
            target=self._launch_telegram_and_open,
            args=(url,),
            daemon=True,
        ).start()

    @staticmethod
    def _browser_open(url):
        try:
            return bool(webbrowser.open(url))
        except Exception:
            return False

    def _launch_telegram_and_open(self, url):
        # Первый запуск Telegram может проигнорировать tg://-ссылку,
        # поэтому после старта процесса отправляем её ещё раз.
        ok = self._browser_open(url)
        deadline = time.monotonic() + 12.0
        appeared = False
        while time.monotonic() < deadline:
            if find_process_ids("Telegram.exe"):
                appeared = True
                break
            time.sleep(0.2)
        if appeared:
            time.sleep(1.5)
            self._browser_open(url)
        elif not ok:
            self._in_ui(self._show_telegram_open_fallback, url)

    def _show_telegram_open_fallback(self, url):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
            self.root.update()
        except Exception:
            pass
        messagebox.showinfo(
            "Telegram",
            "Не удалось открыть Telegram автоматически. "
            f"Ссылка скопирована в буфер обмена:\n{url}",
        )

    def _refresh_tgws_update_ui(self):
        if self._closing:
            return
        if self._tg_downloading:
            pct = int(max(0.0, min(1.0, self._tg_download_progress)) * 100)
            self.strategies_tab.show_tgws_update_button(
                f"Скачивание... {pct}%"
            )
            return
        if not self.tgws.is_downloaded() or self._tg_update_available:
            self.strategies_tab.show_tgws_update_button(
                "Обновить TgWsProxy"
            )
            return
        self.strategies_tab.hide_tgws_update_button()

    def _auto_check_tgws_update(self):
        if not self.tgws.is_downloaded():
            self._tg_update_available = False
            self._tg_update_latest = None
            self._tg_update_local = None
            if not self._closing:
                self._refresh_tgws_update_ui()
            return

        def worker():
            try:
                available, latest, local = self.tgws.check_update()
            except Exception:
                return
            self._in_ui(self._apply_tgws_update_info, available, latest, local)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_tgws_update_info(self, available, latest, local):
        self._tg_update_available = bool(available)
        self._tg_update_latest = latest
        self._tg_update_local = local
        self._refresh_tgws_update_ui()

    def _update_tgws(self):
        if self._tg_downloading or self._launching or self._stopping:
            return
        was_running = self.tgws.is_running()
        self._tg_downloading = True
        self._tg_download_progress = 0.0
        self.strategies_tab.show_tgws_update_button("Скачивание... 0%")
        self._update_run_button_state()
        threading.Thread(
            target=self._tgws_download_worker,
            args=(was_running,),
            daemon=True,
        ).start()

    def _tgws_download_worker(self, was_running=False):
        error = None
        try:
            if was_running and self.tgws.is_running():
                try:
                    self.tgws.stop()
                except Exception as e:
                    raise RuntimeError(
                        "не удалось остановить TgWsProxy перед обновлением: "
                        f"{e}"
                    )
            self.tgws.download(progress_cb=self._on_tgws_download_progress)
        except Exception as e:
            error = str(e)
        self._in_ui(self._finish_tgws_download, error, was_running)

    def _on_tgws_download_progress(self, fraction):
        try:
            pct = int(max(0.0, min(1.0, fraction)) * 100)
        except Exception:
            pct = 0
        self._in_ui(self._apply_tgws_download_progress, pct)

    def _apply_tgws_download_progress(self, pct):
        if not self._tg_downloading or self._closing:
            return
        self._tg_download_progress = pct / 100.0
        self.strategies_tab.show_tgws_update_button(
            f"Скачивание... {pct}%"
        )

    def _finish_tgws_download(self, error=None, was_running=False):
        self._tg_downloading = False
        if self._closing:
            return
        if error:
            messagebox.showerror(
                "Ошибка", f"Не удалось скачать TgWsProxy: {error}"
            )
        self._tg_update_local = self.tgws.get_local_version()
        if not error:
            if (
                self._tg_update_latest
                and self._tg_update_local == self._tg_update_latest
            ):
                self._tg_update_available = False
            else:
                self._auto_check_tgws_update()
        restarted = False
        if was_running:
            try:
                self.tgws.start()
            except Exception as e:
                messagebox.showerror(
                    "Ошибка", f"Не удалось запустить TgWsProxy: {e}"
                )
            else:
                restarted = True
        self._refresh_running()
        self._refresh_telegram_state()
        if restarted:
            self._begin_launching({"zapret": False, "tgws": True})

    # ---------- проверка стратегий ----------
    def _save_service_states(self, values):
        try:
            set_check_services(values)
        except Exception:
            pass

    def _check_strategies(self):
        if self._checking:
            if self._check_cancel is not None:
                self._check_cancel.set()
                self.search_tab.set_stopping()
            return
        services = self.search_tab.get_services()
        if not services:
            messagebox.showwarning("Внимание", "Выберите хотя бы один сервис")
            return
        self._checking = True
        self._check_cancel = threading.Event()
        self._found_strategy = None
        self.search_tab.begin_check()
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
                on_progress=self._on_strategy_progress,
            )
        except Exception as e:
            error = str(e)
            self._in_ui(
                messagebox.showerror, "Ошибка", f"Ошибка проверки стратегий: {e}"
            )
        finally:
            self._in_ui(self._finish_strategy_check, error)

    def _finish_strategy_check(self, error=None):
        self._checking = False
        self._check_cancel = None
        found = getattr(self.strategy_checker, "found_strategy", None)
        cancelled = getattr(self.strategy_checker, "cancelled", False)
        if found and not error:
            self._found_strategy = found
        self.search_tab.finish_check(
            found=found if not error else None,
            cancelled=cancelled,
            error=error,
        )

    def _apply_found_strategy(self, name):
        if not name:
            return
        self._select(name)
        try:
            set_last_choice(name)
        except Exception:
            pass
        self.select_tab("strategies")

    # ---------- логи ----------
    def _on_strategy_log(self, text):
        self._in_ui(self.logs_tab.append, text)

    def _on_strategy_progress(self, strategy, target, result, done, total):
        self._in_ui(
            self._update_check_progress, strategy, target, result, done, total
        )

    def _update_check_progress(self, strategy, target, result, done, total):
        if not self._checking:
            return
        if target:
            detail = f"{target} — {result} ({done}/{total})"
        elif result:
            detail = f"{result}"
        else:
            detail = "запуск стратегии..."
        text = f"Проверка: {strategy}\n{detail}"
        self.search_tab.show_progress(text)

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
        self.logs_tab.append(data.decode("utf-8", errors="ignore"))

    # ---------- обновления ----------
    def _show_update_btn(self, latest, local):
        def show():
            self._update_available = True
            self._update_latest = latest
            self._update_local = local
            self.strategies_tab.show_update_button(latest, local)

        self._in_ui(show)

    def _hide_update_btn(self):
        def hide():
            self._update_available = False
            self.strategies_tab.hide_update_button()

        self._in_ui(hide)

    def _set_update_button_text(self, text):
        self._in_ui(self.strategies_tab.set_update_text, text)

    def _restore_update_button(self, label):
        self.strategies_tab.restore_update_button(label)

    def _finish_updating(self):
        self._updating = False
        if not self._closing:
            self._refresh_switch_states()
            self._update_run_button_state()

    def _check_update(self):
        if self._updating or self._stopping:
            return
        if self._launching:
            messagebox.showwarning(
                "Внимание", "Дождитесь завершения запуска стратегии"
            )
            return
        self._updating = True

        def worker():
            latest = self._update_latest
            local = self._update_local
            restart_name = None
            stopped = {"done": False}

            def stop_running_for_update():
                nonlocal restart_name
                if stopped["done"]:
                    return
                stopped["done"] = True
                running, name = self.runner.status()
                if not running:
                    return
                name_to_restart = name or self.runner.last_started
                self._set_update_button_text("Остановка стратегии...")
                try:
                    self.runner.stop()
                except Exception as e:
                    raise RuntimeError(
                        "не удалось остановить стратегию перед обновлением: "
                        f"{e}"
                    )
                self._in_ui(self._refresh_running)
                if self.runner.is_running():
                    raise RuntimeError(
                        "не удалось остановить стратегию перед обновлением"
                    )
                restart_name = name_to_restart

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
                        if stopped["done"]:
                            set_text(stage_names[stage])
                        else:
                            stop_running_for_update()
                            set_text(stage_names[stage])
                    else:
                        if not stopped["done"]:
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
                        StrategiesTab.update_label(latest, local),
                    )
                else:
                    self._hide_update_btn()
                self._in_ui(
                    messagebox.showerror, "Ошибка", f"Ошибка обновления: {e}"
                )
            finally:
                if restart_name:
                    self._in_ui(self._restart_after_update, restart_name)
                self._in_ui(self._finish_updating)

        threading.Thread(target=worker, daemon=True).start()

    def _restart_after_update(self, name):
        if self._closing:
            return
        if name not in self.bat_files:
            messagebox.showwarning(
                "Внимание",
                f"Стратегия «{name}» не найдена после обновления. "
                "Выберите стратегию вручную.",
            )
            return
        self._select(name)
        if self._launching or self._stopping:
            return
        try:
            self.runner.launch(name)
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось запустить стратегию: {e}")
            self._refresh_running()
            return
        set_last_choice(name)
        self._begin_launching({"zapret": True, "tgws": False})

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

    # ---------- трей ----------
    def start_tray(self):
        if self.tray is not None:
            return
        try:
            tray = TrayIcon(
                theme.TRAY_TOOLTIP,
                self._tray_open,
                self._tray_menu_request,
                running=(self._is_running or self._tg_running),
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
        tg_running = self.tgws.is_running()
        if running or tg_running:
            if running and name:
                header = f"Запущено: {name}"
            elif running:
                header = "Запущено"
            else:
                header = "Запущено: Telegram"
        elif self.selected_name:
            header = f"Выбрано: {self.selected_name}"
        else:
            header = "Не выбрано"
        toggle = "Остановить" if (running or tg_running) else "Запустить"
        return header, toggle, running or tg_running

    def _tray_menu_open(self):
        self._show_window()

    def _tray_menu_toggle(self):
        self._toggle_from_tray()

    def _tray_menu_close(self):
        self._final_close()

    def _toggle_from_tray(self):
        if self._closing:
            return
        if not self.runner.is_running() and not self.tgws.is_running():
            if not self.selected_name and not self._can_start_tgws():
                self._show_window()
                return
        self._toggle_run()

    def _final_close(self):
        if self._closing:
            return
        self._closing = True
        self._launching = False
        if self._launch_job is not None:
            try:
                self.root.after_cancel(self._launch_job)
            except Exception:
                pass
            self._launch_job = None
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
            if self.tgws.owns_process():
                self.tgws.stop()
        except Exception:
            pass
        try:
            if os.path.exists(self._winws_log_path):
                os.remove(self._winws_log_path)
        except OSError:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def _in_ui(self, func, *args):
        try:
            self.root.after(0, lambda: func(*args))
        except Exception:
            pass
