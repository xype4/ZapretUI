"""UI smoke-тест главного окна с фейковыми компонентами и контроллерами."""

import threading
import time
import webbrowser

import customtkinter as ctk
import pytest

import core.telegram_launcher as tl
import ui.main_window as mw
from ui import theme

pytestmark = [pytest.mark.ui]


class ImmediateThread:
    def __init__(self, target=None, name=None, args=(), kwargs=None, daemon=None, **kw):
        self.target = target
        self.args = args
        self.kwargs = kwargs or {}

    def start(self):
        if self.target:
            self.target(*self.args, **self.kwargs)


class FakeTgws:
    def __init__(self):
        self.downloaded = False
        self.running = False
        self.download_calls = 0
        self.start_calls = 0
        self.stop_calls = 0
        self.latest = "1.12.0"
        self.local_version = None
        self.events = []

    def is_downloaded(self):
        return self.downloaded

    def get_local_version(self):
        return self.local_version if self.downloaded else None

    def check_update(self):
        if not self.downloaded:
            return False, None, None
        local = self.local_version
        available = local is None or local != self.latest
        return available, self.latest, local

    def download(self, progress_cb=None):
        self.download_calls += 1
        self.events.append("download")
        if progress_cb:
            progress_cb(0.5)
            progress_cb(1.0)
        self.downloaded = True
        self.local_version = self.latest

    def is_running(self):
        return self.running

    def start(self):
        self.start_calls += 1
        self.events.append("start")
        self.running = True
        return True

    def stop(self):
        self.stop_calls += 1
        self.events.append("stop")
        self.running = False
        return True

    def owns_process(self):
        return self.running

    def get_proxy_config(self):
        return (1443, "0" * 32)

    def get_proxy_url(self):
        if not self.running:
            return None
        return "tg://proxy?server=127.0.0.1&port=1443&secret=dd" + "0" * 32


def test_main_window_smoke(monkeypatch, tmp_path):
    # все фоновые потоки выполняются синхронно
    monkeypatch.setattr(threading, "Thread", ImmediateThread)
    monkeypatch.setattr(theme, "LAUNCH_ANIMATION_MS", 50)

    warnings = []
    errors = []
    infos = []
    monkeypatch.setattr(
        mw.messagebox, "showwarning", lambda *a, **k: warnings.append(a)
    )
    monkeypatch.setattr(
        mw.messagebox, "showerror", lambda *a, **k: errors.append(a)
    )
    monkeypatch.setattr(
        mw.messagebox, "showinfo", lambda *a, **k: infos.append(a)
    )

    saved_toggles = []
    saved_choice = []
    monkeypatch.setattr(mw, "get_last_choice", lambda: "general.bat")
    monkeypatch.setattr(mw, "get_check_services", lambda: {})
    monkeypatch.setattr(
        mw, "get_run_toggles", lambda: {"zapret": True, "tgws": True}
    )
    monkeypatch.setattr(
        mw, "set_run_toggles", lambda v: saved_toggles.append(dict(v))
    )
    monkeypatch.setattr(
        mw, "set_last_choice", lambda n: saved_choice.append(n)
    )

    runner_state = {"running": False, "launch_calls": [], "stop_calls": 0}
    updater_state = {
        "available": False, "latest": "2.0.0", "local": "2.0.0", "events": [],
    }

    def fake_launch(self, name):
        runner_state["launch_calls"].append(name)
        updater_state["events"].append("launch:" + name)
        runner_state["running"] = True
        self.last_started = name
        self._was_running = False

    def fake_stop(self, timeout=5.0):
        runner_state["stop_calls"] += 1
        updater_state["events"].append("stop")
        runner_state["running"] = False
        self.last_started = None

    def fake_status(self):
        running = runner_state["running"]
        return running, (self.last_started if running else None)

    def fake_check():
        return (
            updater_state["available"],
            updater_state["latest"],
            updater_state["local"],
        )

    def fake_download(self, progress_cb=None, stage_cb=None, **kw):
        updater_state["events"].append("download_start")
        if stage_cb:
            stage_cb("download")
        if progress_cb:
            progress_cb(0.5)
            progress_cb(1.0)
        if stage_cb:
            stage_cb("extract")
            stage_cb("copy")
        updater_state["events"].append("download_done")
        updater_state["available"] = False
        updater_state["local"] = updater_state["latest"]

    monkeypatch.setattr(mw.ZapretRunner, "launch", fake_launch)
    monkeypatch.setattr(mw.ZapretRunner, "stop", fake_stop)
    monkeypatch.setattr(
        mw.ZapretRunner, "is_running", lambda self: runner_state["running"]
    )
    monkeypatch.setattr(mw.ZapretRunner, "status", fake_status)
    monkeypatch.setattr(mw.Updater, "check", lambda self: fake_check())
    monkeypatch.setattr(
        mw.Updater, "download_and_extract", fake_download
    )

    opened_urls = []
    monkeypatch.setattr(tl, "find_process_ids", lambda name=None: [123])
    monkeypatch.setattr(
        webbrowser, "open", lambda url: (opened_urls.append(url) or True)
    )

    (tmp_path / "general.bat").write_text("", encoding="utf-8")
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    root.title("Main Refactored Test")
    root.geometry("600x400+80+80")
    root.configure(fg_color="#242424")
    fake = FakeTgws()
    w = None

    def pump(seconds=0.25):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            root.update()
            time.sleep(0.01)

    def wait_idle(seconds=3.0):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            root.update()
            if not (
                w.run_controller.is_busy
                or w.zapret_update.is_busy
                or w.tgws_update.is_busy
            ):
                break
            time.sleep(0.01)
        pump(0.08)

    try:
        w = mw.MainWindow(root, str(tmp_path), tgws_manager=fake)
        tab = w.strategies_tab
        pump(0.15)

        # 1. Начальное состояние
        assert tab.update_btn.cget("text") == "Zapret актуален"
        assert tab.update_btn.cget("state") == "disabled"
        assert str(tab.update_btn.cget("fg_color")).lower() == "#15803d"
        assert tab.tgws_update_btn.cget("text") == "Обновить TgWsProxy"
        assert tab.tgws_update_btn.cget("state") == "normal"
        assert tab.zapret_switch.cget("state") == "normal"
        assert tab.zapret_var.get() is True
        assert tab.tgws_switch.cget("state") == "disabled"
        assert tab.tgws_var.get() is False
        assert tab.open_tg_btn.cget("state") == "disabled"
        assert tab.run_btn.cget("text") == "Запустить"
        assert tab.run_btn.cget("state") == "normal"

        # 2. Zapret не установлен
        w.bat_files = []
        w.run_controller.refresh_running()
        pump(0.05)
        assert tab.zapret_switch.cget("state") == "disabled"
        assert tab.zapret_var.get() is False
        assert tab.menu_btn.cget("state") == "disabled"
        assert tab.run_btn.cget("state") == "disabled"
        w.bat_files = ["general.bat"]
        w.run_controller.refresh_running()
        pump(0.05)
        assert tab.zapret_switch.cget("state") == "normal"
        assert tab.menu_btn.cget("state") == "normal"
        assert tab.run_btn.cget("state") == "normal"

        # 3. Установка TgWsProxy
        assert w.tgws_update.update_async() is True
        wait_idle()
        assert fake.downloaded and fake.download_calls == 1
        assert w.tgws_update.state.value == "up_to_date"
        assert tab.tgws_update_btn.cget("text") == "TgWsProxy актуален"
        assert tab.tgws_update_btn.cget("state") == "disabled"
        assert tab.tgws_switch.cget("state") == "normal"
        assert tab.tgws_var.get() is True

        # 4. Старая версия TgWsProxy и доступное обновление Zapret
        fake.local_version = "1.11.0"
        w.tgws_update.check_async()
        wait_idle()
        assert w.tgws_update.state.value == "update_available"
        assert tab.tgws_update_btn.cget("text") == "Обновить TgWsProxy"
        assert tab.tgws_update_btn.cget("state") == "normal"
        updater_state.update(
            {"available": True, "latest": "2.1.0", "local": "2.0.0"}
        )
        w.zapret_update.check_async()
        wait_idle()
        assert w.zapret_update.state.value == "update_available"
        assert tab.update_btn.cget("text") == "Обновить Zapret"
        assert tab.update_btn.cget("state") == "normal"

        # 5. Единый запуск обоих компонентов
        tab.run_btn.invoke()
        assert w.run_controller.state.value == "starting"
        assert tab.run_btn.cget("state") == "disabled"
        assert tab.run_btn.cget("text").startswith("Запуск")
        deadline = time.monotonic() + 2
        while w.run_controller.is_busy and time.monotonic() < deadline:
            pump(0.03)
        pump(0.1)
        assert w.run_controller.state.value == "running"
        assert runner_state["running"] and fake.running
        assert runner_state["launch_calls"] == ["general.bat"]
        assert fake.start_calls == 1
        assert tab.run_btn.cget("text") == "Остановить"
        assert tab.open_tg_btn.cget("state") == "normal"
        tab.open_tg_btn.invoke()
        pump(0.05)
        assert opened_urls == [
            "tg://proxy?server=127.0.0.1&port=1443&secret=dd" + "0" * 32
        ]

        # 6. Обновление Zapret при запущенной стратегии
        updater_state["events"].clear()
        assert w.zapret_update.update_async() is True
        wait_idle(3.0)
        assert "stop" in updater_state["events"]
        assert updater_state["events"].index("stop") < updater_state["events"].index(
            "download_done"
        )
        assert runner_state["launch_calls"] == ["general.bat", "general.bat"]
        assert w.zapret_update.state.value == "up_to_date"
        assert tab.update_btn.cget("text") == "Zapret актуален"
        assert w.run_controller.state.value == "running"
        assert fake.running and runner_state["running"]

        # 7. Обновление TgWsProxy при запущенном прокси
        fake.local_version = "1.11.0"
        w.tgws_update.check_async()
        wait_idle()
        fake.events.clear()
        assert w.tgws_update.update_async() is True
        wait_idle(3.0)
        assert fake.events[:2] == ["stop", "download"]
        assert fake.start_calls == 2
        assert fake.running and runner_state["running"]
        assert tab.tgws_update_btn.cget("text") == "TgWsProxy актуален"

        # 8. Единая остановка
        tab.run_btn.invoke()
        wait_idle()
        assert w.run_controller.state.value == "stopped"
        assert not runner_state["running"] and not fake.running
        assert tab.run_btn.cget("text") == "Запустить"
        assert tab.open_tg_btn.cget("state") == "disabled"

        # 9. Только Zapret
        prev_launch = list(runner_state["launch_calls"])
        prev_tg_start = fake.start_calls
        tab.tgws_var.set(False)
        tab._toggle_changed()
        pump(0.05)
        assert saved_toggles[-1] == {"zapret": True, "tgws": False}
        tab.run_btn.invoke()
        deadline = time.monotonic() + 2
        while w.run_controller.is_busy and time.monotonic() < deadline:
            pump(0.03)
        pump(0.08)
        assert len(runner_state["launch_calls"]) == len(prev_launch) + 1
        assert fake.start_calls == prev_tg_start
        assert runner_state["running"] and not fake.running
        tab.run_btn.invoke()
        wait_idle()

        # 10. Только TgWsProxy
        tab.zapret_var.set(False)
        tab.tgws_var.set(True)
        tab._toggle_changed()
        pump(0.05)
        assert saved_toggles[-1] == {"zapret": False, "tgws": True}
        prev_launch = list(runner_state["launch_calls"])
        prev_tg_start = fake.start_calls
        tab.run_btn.invoke()
        deadline = time.monotonic() + 2
        while w.run_controller.is_busy and time.monotonic() < deadline:
            pump(0.03)
        pump(0.08)
        assert runner_state["launch_calls"] == prev_launch
        assert fake.start_calls == prev_tg_start + 1 and fake.running
        state = w._tray_menu_state()
        assert state[1] == "Остановить" and state[2] is True

        # 11. Проверка стратегий через контроллер
        class FakeChecker:
            found_strategy = "general (FAKE).bat"
            cancelled = False

            def run(self, cancel_event=None, services=None, on_log=None,
                    on_progress=None):
                on_log("=== test check ===\n")
                on_progress("general (FAKE).bat", "DiscordMain", "HTTP:OK", 4, 8)
                return []

        w.check_controller.checker = FakeChecker()
        w.search_tab.begin_check()
        w.check_controller.start(["Discord"])
        pump(0.1)
        assert "=== test check ===" in w.logs_tab.log_box.get("1.0", "end")
        assert (
            w.search_tab.apply_strategy_btn.cget("text")
            == "Применить: general (FAKE).bat"
        )
        w.select_tab("search")
        pump(0.05)
        assert w.search_tab.apply_strategy_btn.winfo_ismapped()
        w.search_tab.apply_strategy_btn.invoke()
        pump(0.05)
        assert w.selected_name == "general (FAKE).bat"
        assert w.current_tab() == "strategies"

        # 12. Финальное закрытие останавливает запущенный TgWsProxy
        assert fake.running
        w._final_close()
        w = None
        assert not fake.running
        assert not errors, errors
    finally:
        if w is not None:
            try:
                w._final_close()
            except Exception:
                pass
        try:
            root.destroy()
        except Exception:
            pass
