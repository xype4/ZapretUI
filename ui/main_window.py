"""Главное окно Zapret GUI: тулбар, вкладки и связка контроллеров с интерфейсом."""

import os
import tempfile
from tkinter import messagebox

import customtkinter as ctk

from core.app_log import get_logger
from core.components import (
    TgwsRunComponent,
    TgwsUpdateComponent,
    ZapretRunComponent,
    ZapretUpdateComponent,
)
from core.config import (
    get_appdata_dir,
    get_check_services,
    get_last_choice,
    get_run_toggles,
    set_check_services,
    set_last_choice,
    set_run_toggles,
)
from core.models import RunState, UpdateState
from core.run_controller import RunController
from core.runner import ZapretRunner
from core.strategies import StrategyRepository
from core.strategy_check import SERVICES, StrategyChecker
from core.strategy_check_controller import StrategyCheckController
from core.telegram_launcher import TelegramLauncher
from core.telegram_proxy import TgWsProxyManager
from core.update_controller import UpdateController
from core.updater import Updater
from ui import theme
from ui.logs_tab import LogsTab
from ui.search_tab import SearchTab
from ui.strategies_tab import INFO_TEXT, INFO_TITLE, StrategiesTab
from ui.widgets.info_tooltip import InfoTooltip
from ui.widgets.strategy_dropdown import NestedDropdown
from ui.widgets.tray_icon import TrayIcon
from ui.widgets.tray_menu import TrayMenu

log = get_logger(__name__)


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
        self.updater = Updater(zapret_dir)
        self.tgws = tgws_manager or TgWsProxyManager()
        self.strategy_checker = StrategyChecker(zapret_dir, runner=self.runner)

        self.bat_files = self.strategies.find_bats()
        self.grouped = self.strategies.group_bats(self.bat_files)
        self.selected_name = None
        self._closing = False
        self._run_snapshot = None
        self._tabs = {}
        self._current_tab = None
        self._first_tab_row = True
        self.tray = None
        self.tray_menu = None
        self.single_instance = None

        self._init_controllers()

        self._build()
        self.tray_menu = TrayMenu(
            self.root,
            self._tray_menu_open,
            self._tray_menu_toggle,
            self._tray_menu_close,
            self._tray_menu_state,
        )
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

        self.run_controller.refresh_running()
        self.zapret_update.check_async()
        self.tgws_update.check_async()
        self._poll_running()
        self._poll_winws_log()
        log.info("Zapret GUI запущен, папка: %s", zapret_dir)

    def _init_controllers(self):
        toggles = get_run_toggles()
        run_components = {
            "zapret": ZapretRunComponent(
                self.runner,
                get_selected=lambda: self.selected_name,
                is_installed=lambda: bool(self.bat_files),
                on_launched=self._on_strategy_launched,
            ),
            "tgws": TgwsRunComponent(self.tgws),
        }
        self.run_controller = RunController(
            run_components,
            toggles=toggles,
            dispatch=self._in_ui,
            schedule=lambda ms, fn: self.root.after(ms, fn),
            cancel_schedule=lambda job: self.root.after_cancel(job),
            on_change=self._on_run_change,
            on_error=self._show_error,
            on_warning=self._show_warning,
            save_toggles=self._save_toggles,
            animation_ms=theme.LAUNCH_ANIMATION_MS,
            timeout_ms=theme.LAUNCH_TIMEOUT_MS,
        )
        self.zapret_update = UpdateController(
            ZapretUpdateComponent(
                self.strategies,
                self.runner,
                self.updater,
                is_installed=lambda: bool(self.bat_files),
                on_library_changed=self._reload_strategy_library,
                on_restart=self._restart_zapret_after_update,
            ),
            dispatch=self._in_ui,
            on_change=lambda snap: self._on_update_change("zapret", snap),
            on_error=lambda msg: self._on_update_error("zapret", msg),
            on_updated=self._on_zapret_library_updated,
        )
        self.tgws_update = UpdateController(
            TgwsUpdateComponent(
                self.tgws,
                on_restart=self._restart_tgws_after_update,
            ),
            dispatch=self._in_ui,
            on_change=lambda snap: self._on_update_change("tgws", snap),
            on_error=lambda msg: self._on_update_error("tgws", msg),
            on_updated=self._on_tgws_updated,
        )
        self.check_controller = StrategyCheckController(
            self.strategy_checker,
            dispatch=self._in_ui,
            on_log=self._on_strategy_log,
            on_progress=self._on_strategy_progress,
            on_finished=self._on_strategy_check_finished,
        )
        self.telegram_launcher = TelegramLauncher(
            dispatch=self._in_ui,
            on_fallback=self._show_telegram_open_fallback,
        )

    # ---------- тулбар и контейнер вкладок ----------
    def _build(self):
        self._build_toolbar()

        page_strategies = self._add_tab("strategies", theme.ICON_TAB_STRATEGIES)
        page_search = self._add_tab("search", theme.ICON_TAB_SEARCH)
        page_logs = self._add_tab("logs", theme.ICON_TAB_LOGS)

        switches = self.run_controller.snapshot().switches
        self.strategies_tab = StrategiesTab(
            page_strategies,
            on_toggle_run=self._toggle_run,
            on_update=self._start_zapret_update,
            on_tgws_update=self._start_tgws_update,
            on_open_telegram=self._open_in_telegram,
            on_run_toggles_change=self._on_run_toggles_change,
            run_toggles={
                "zapret": switches["zapret"][1],
                "tgws": switches["tgws"][1],
            },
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
            on_toggle_check=self._toggle_strategy_check,
            on_apply_strategy=self._apply_found_strategy,
        )
        self.logs_tab = LogsTab(page_logs)

        last = get_last_choice()
        if last and last in self.bat_files:
            self._select(last)

        self.info_tooltip = InfoTooltip(
            self.root, self.sidebar, INFO_TITLE, INFO_TEXT
        )
        self.info_btn = self.info_tooltip.button
        self._build_folder_button()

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
        tooltip = getattr(self, "info_tooltip", None)
        if tooltip is not None:
            tooltip.hide()
        dropdown = getattr(self, "dropdown", None)
        if dropdown is not None:
            dropdown.close()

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

    def _open_appdata_folder(self):
        try:
            path = get_appdata_dir()
            os.makedirs(path, exist_ok=True)
            os.startfile(path)
        except Exception as exc:
            log.exception("Не удалось открыть папку ZapretGUI")
            self._show_error(f"Не удалось открыть папку ZapretGUI: {exc}")

    # ---------- уведомления ----------
    def _show_error(self, text):
        log.error(text)
        messagebox.showerror("Ошибка", text)

    def _show_warning(self, text):
        log.warning(text)
        messagebox.showwarning("Внимание", text)

    # ---------- выбор стратегии ----------
    def _select(self, name):
        self.selected_name = name
        self.strategies_tab.set_selected(name)
        self.run_controller.refresh_running()

    def _on_strategy_launched(self, name):
        try:
            set_last_choice(name)
        except Exception:
            log.exception("Не удалось сохранить last_bat")

    def _reload_strategy_library(self):
        self.bat_files = self.strategies.find_bats()
        self.grouped = self.strategies.group_bats(self.bat_files)

    def _apply_found_strategy(self, name):
        if not name:
            return
        self._select(name)
        try:
            set_last_choice(name)
        except Exception:
            log.exception("Не удалось сохранить last_bat")
        self.select_tab("strategies")

    # ---------- единый запуск/остановка ----------
    def _on_run_toggles_change(self, values):
        self.run_controller.apply_toggles(values)

    def _save_toggles(self, values):
        try:
            set_run_toggles(values)
        except Exception:
            log.exception("Не удалось сохранить переключатели запуска")

    def _toggle_run(self):
        if self._closing or self.run_controller.is_busy:
            return
        if self.zapret_update.is_updating or self.tgws_update.is_updating:
            return
        self.run_controller.toggle()

    def _on_run_change(self, snapshot):
        self._run_snapshot = snapshot
        if not hasattr(self, "strategies_tab"):
            return
        sw = snapshot.switches
        self.strategies_tab.apply_switch_availability(
            sw["zapret"][0], sw["zapret"][1],
            sw["tgws"][0], sw["tgws"][1],
        )
        self.strategies_tab.set_open_tg_enabled(
            bool(snapshot.running.get("tgws"))
            and self.tgws.get_proxy_url() is not None
        )
        self._render_run_button()
        if self.tray is not None:
            self.tray.set_running(snapshot.any_running)

    def _render_run_button(self):
        snapshot = self._run_snapshot
        if snapshot is None:
            return
        tab = self.strategies_tab
        if snapshot.state == RunState.STARTING:
            tab.set_run_state(False, False, busy_text=snapshot.busy_text)
            return
        if snapshot.state == RunState.STOPPING:
            tab.set_run_state(False, False, busy_text="Остановка...")
            return
        if snapshot.state == RunState.RUNNING or snapshot.any_running:
            tab.set_run_state(True, False)
            return
        can_start = snapshot.can_start and not (
            self.zapret_update.is_updating or self.tgws_update.is_updating
        )
        tab.set_run_state(False, can_start)

    # ---------- обновления ----------
    def _start_zapret_update(self):
        if self.run_controller.is_busy:
            return
        if self.zapret_update.is_updating:
            return
        if not self.zapret_update.update_async():
            log.debug("Обновление Zapret не требуется или уже идёт")

    def _start_tgws_update(self):
        if self.run_controller.is_busy:
            return
        if self.tgws_update.is_updating:
            return
        if not self.tgws_update.update_async():
            log.debug("Обновление TgWsProxy не требуется или уже идёт")

    def _on_update_change(self, key, snapshot):
        if not hasattr(self, "strategies_tab"):
            return
        self._render_update_button(key, snapshot)
        self._render_run_button()

    def _render_update_button(self, key, snapshot):
        tab = self.strategies_tab
        if key == "zapret":
            if snapshot.state == UpdateState.UPDATING:
                tab.show_update_button()
                tab.set_update_text(snapshot.text or "Обновление...")
            elif snapshot.needs_update:
                tab.show_update_button()
            else:
                tab.hide_update_button()
            return
        if snapshot.state == UpdateState.UPDATING:
            tab.show_tgws_update_button(
                snapshot.text or "Скачивание... 0%"
            )
        elif snapshot.needs_update:
            tab.show_tgws_update_button("Обновить TgWsProxy")
        else:
            tab.hide_tgws_update_button()

    def _on_update_error(self, key, message):
        if key == "zapret":
            text = f"Ошибка обновления: {message}"
        else:
            text = f"Не удалось скачать TgWsProxy: {message}"
        self._show_error(text)

    def _on_zapret_library_updated(self):
        if self._closing:
            return
        self.dropdown.groups = self.grouped
        self.zapret_update.refresh_installed()
        self.run_controller.refresh_running()

    def _on_tgws_updated(self):
        if self._closing:
            return
        self.tgws_update.refresh_installed()
        self.run_controller.refresh_running()

    def _restart_zapret_after_update(self, name):
        if self._closing:
            return
        if name not in self.bat_files:
            self._show_warning(
                f"Стратегия «{name}» не найдена после обновления. "
                "Выберите стратегию вручную."
            )
            return
        self._select(name)
        self.run_controller.start_components(["zapret"])

    def _restart_tgws_after_update(self):
        if self._closing:
            return
        self.run_controller.start_components(["tgws"])

    # ---------- Telegram ----------
    def _open_in_telegram(self):
        url = self.tgws.get_proxy_url()
        if not url:
            self._show_warning(
                "TgWsProxy ещё не запущен или прокси не настроен"
            )
            return
        self.telegram_launcher.open(url)

    def _show_telegram_open_fallback(self, url):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
            self.root.update()
        except Exception:
            log.exception("Не удалось скопировать ссылку в буфер обмена")
        messagebox.showinfo(
            "Telegram",
            "Не удалось открыть Telegram автоматически. "
            f"Ссылка скопирована в буфер обмена:\n{url}",
        )

    # ---------- проверка стратегий ----------
    def _save_service_states(self, values):
        try:
            set_check_services(values)
        except Exception:
            log.exception("Не удалось сохранить check_services")

    def _toggle_strategy_check(self):
        if self.check_controller.is_running:
            self.check_controller.cancel()
            self.search_tab.set_stopping()
            return
        services = self.search_tab.get_services()
        if not services:
            self._show_warning("Выберите хотя бы один сервис")
            return
        self.search_tab.begin_check()
        self.check_controller.start(services)

    def _on_strategy_log(self, text):
        self.logs_tab.append(text)

    def _on_strategy_progress(
        self, strategy, target, result, done, total
    ):
        if not self.check_controller.is_running:
            return
        if target:
            detail = f"{target} — {result} ({done}/{total})"
        elif result:
            detail = f"{result}"
        else:
            detail = "запуск стратегии..."
        self.search_tab.show_progress(f"Проверка: {strategy}\n{detail}")

    def _on_strategy_check_finished(self, found, cancelled, error):
        if self._closing:
            return
        if error:
            self._show_error(f"Ошибка проверки стратегий: {error}")
        self.search_tab.finish_check(
            found=found, cancelled=cancelled, error=error
        )

    # ---------- опрос состояния и логов ----------
    def _refresh_telegram_state(self):
        if self._closing:
            return
        snapshot = self.run_controller.snapshot()
        self.strategies_tab.set_open_tg_enabled(
            bool(snapshot.running.get("tgws"))
            and self.tgws.get_proxy_url() is not None
        )
        self.zapret_update.refresh_installed()
        self.tgws_update.refresh_installed()

    def _poll_running(self):
        self.run_controller.refresh_running()
        self._refresh_telegram_state()
        try:
            if not self._closing and self.root.winfo_exists():
                self.root.after(1000, self._poll_running)
        except Exception:
            log.debug("Не удалось запланировать опрос состояния", exc_info=True)

    def _poll_winws_log(self):
        self._read_winws_log()
        try:
            if not self._closing and self.root.winfo_exists():
                self.root.after(200, self._poll_winws_log)
        except Exception:
            log.debug("Не удалось запланировать опрос лога winws2", exc_info=True)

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
            log.debug("Не удалось прочитать лог winws2", exc_info=True)
            return
        if not data:
            return
        self._winws_log_offset += len(data)
        self.logs_tab.append(data.decode("utf-8", errors="ignore"))

    # ---------- трей ----------
    def start_tray(self):
        if self.tray is not None:
            return
        try:
            tray = TrayIcon(
                theme.TRAY_TOOLTIP,
                self._tray_open,
                self._tray_menu_request,
                running=self.run_controller.snapshot().any_running,
            )
            tray.start()
            self.tray = tray
        except Exception:
            log.exception("Не удалось запустить иконку в трее")
            self.tray = None

    def _hide_to_tray(self):
        if self.tray is None:
            self._final_close()
            return
        self.info_tooltip.hide()
        self.tray_menu.hide()
        try:
            self.root.withdraw()
        except Exception:
            log.debug("Не удалось скрыть окно", exc_info=True)

    def _show_window(self):
        self.tray_menu.hide()
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception:
            log.debug("Не удалось показать окно", exc_info=True)

    def _tray_open(self):
        self._in_ui(self._show_window)

    def show_from_instance(self):
        self._in_ui(self._show_window)

    def _tray_menu_request(self):
        self._in_ui(self._show_tray_menu)

    def _show_tray_menu(self):
        if self._closing:
            return
        self.run_controller.refresh_running()
        x, y = self.root.winfo_pointerxy()
        self.tray_menu.toggle(x, y)

    def _tray_menu_state(self):
        snapshot = self.run_controller.snapshot()
        zapret_running = bool(snapshot.running.get("zapret"))
        tg_running = bool(snapshot.running.get("tgws"))
        name = None
        if zapret_running:
            _, name = self.runner.status()
        if zapret_running or tg_running:
            if zapret_running and name:
                header = f"Запущено: {name}"
            elif zapret_running:
                header = "Запущено"
            else:
                header = "Запущено: Telegram"
        elif self.selected_name:
            header = f"Выбрано: {self.selected_name}"
        else:
            header = "Не выбрано"
        toggle = (
            "Остановить" if (zapret_running or tg_running) else "Запустить"
        )
        return header, toggle, zapret_running or tg_running

    def _tray_menu_open(self):
        self._show_window()

    def _tray_menu_toggle(self):
        self._toggle_from_tray()

    def _tray_menu_close(self):
        self._final_close()

    def _toggle_from_tray(self):
        if self._closing:
            return
        snapshot = self.run_controller.snapshot()
        if snapshot.state == RunState.STOPPED and not snapshot.can_start:
            self._show_window()
            return
        self._toggle_run()

    def _final_close(self):
        if self._closing:
            return
        self._closing = True
        log.info("Закрытие приложения")
        self.run_controller.shutdown()
        self.check_controller.shutdown()
        self.zapret_update.shutdown()
        self.tgws_update.shutdown()
        self.info_tooltip.hide()
        if self.tray_menu is not None:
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
        except Exception as exc:
            log.exception("Ошибка остановки Zapret при закрытии")
            messagebox.showerror("Ошибка", str(exc))
        try:
            if self.tgws.owns_process():
                self.tgws.stop()
        except Exception:
            log.exception("Ошибка остановки TgWsProxy при закрытии")
        try:
            if os.path.exists(self._winws_log_path):
                os.remove(self._winws_log_path)
        except OSError:
            log.debug("Не удалось удалить временный лог", exc_info=True)
        try:
            self.root.destroy()
        except Exception:
            log.debug("Не удалось закрыть окно", exc_info=True)

    def _in_ui(self, func, *args):
        try:
            self.root.after(0, lambda: func(*args))
        except Exception:
            log.debug("Не удалось запланировать вызов UI", exc_info=True)
