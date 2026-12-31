"""Контроллер единого запуска/остановки компонентов (Zapret и TgWsProxy)."""

import threading
import time

from core.app_log import get_logger
from core.models import RunSnapshot, RunState

log = get_logger(__name__)


class RunController:
    """Явная машина состояний запуска/остановки управляемых компонентов."""

    def __init__(
        self,
        components,
        toggles=None,
        dispatch=None,
        schedule=None,
        cancel_schedule=None,
        on_change=None,
        on_error=None,
        on_warning=None,
        save_toggles=None,
        animation_ms=350,
        timeout_ms=20000,
        clock=None,
        thread_factory=None,
    ):
        self.components = dict(components)
        toggles = toggles or {}
        self._prefs = {
            key: bool(toggles.get(key, True)) for key in self.components
        }
        self._dispatch = dispatch or (lambda fn, *a: fn(*a))
        self._schedule = schedule
        self._cancel_schedule = cancel_schedule
        self._on_change = on_change
        self._on_error = on_error
        self._on_warning = on_warning
        self._save_toggles_cb = save_toggles
        self._animation_ms = animation_ms
        self._timeout_ms = timeout_ms
        self._clock = clock or time.monotonic
        self._thread_factory = thread_factory or threading.Thread

        self._state = RunState.STOPPED
        self._running = {key: False for key in self.components}
        self._launch_targets = {}
        self._launch_done = {}
        self._launch_job = None
        self._launch_dots = 0
        self._launch_started = 0.0
        self._closing = False

    # ---------- состояние ----------
    @staticmethod
    def _safe(func):
        try:
            return bool(func())
        except Exception:
            log.exception("Ошибка опроса компонента")
            return False

    @property
    def state(self):
        return self._state

    @property
    def is_busy(self):
        return self._state in (RunState.STARTING, RunState.STOPPING)

    @property
    def busy_text(self):
        if self._state == RunState.STARTING:
            return "Запуск" + "." * self._launch_dots
        if self._state == RunState.STOPPING:
            return "Остановка..."
        return None

    def snapshot(self):
        switches = {}
        startable = {}
        for key, comp in self.components.items():
            installed = self._safe(comp.is_installed)
            switches[key] = (
                installed,
                bool(self._prefs[key]) if installed else False,
            )
            startable[key] = bool(
                installed
                and self._prefs[key]
                and self._safe(comp.can_start)
            )
        return RunSnapshot(
            state=self._state,
            running=dict(self._running),
            can_start=any(startable.values()),
            busy_text=self.busy_text,
            switches=switches,
            startable=startable,
        )

    def _emit(self):
        if self._on_change is None:
            return
        try:
            self._on_change(self.snapshot())
        except Exception:
            log.exception("Ошибка обработчика изменения состояния запуска")

    def _notify_error(self, text):
        log.error(text)
        if self._on_error is not None:
            self._on_error(text)

    def _notify_warning(self, text):
        log.warning(text)
        if self._on_warning is not None:
            self._on_warning(text)

    # ---------- переключатели ----------
    def apply_toggles(self, values):
        for key, comp in self.components.items():
            if key in values and self._safe(comp.is_installed):
                self._prefs[key] = bool(values.get(key, True))
        if self._save_toggles_cb is not None:
            try:
                self._save_toggles_cb(dict(self._prefs))
            except Exception:
                log.exception("Не удалось сохранить переключатели запуска")
        self._emit()

    def can_start_key(self, key):
        comp = self.components.get(key)
        if comp is None:
            return False
        return bool(
            self._safe(comp.is_installed)
            and self._prefs.get(key, True)
            and self._safe(comp.can_start)
        )

    # ---------- опрос ----------
    def refresh_running(self):
        for key, comp in self.components.items():
            self._running[key] = self._safe(comp.is_running)
        if self._state in (RunState.STOPPED, RunState.RUNNING):
            self._state = (
                RunState.RUNNING
                if any(self._running.values())
                else RunState.STOPPED
            )
        self._emit()

    # ---------- запуск ----------
    def toggle(self):
        if self._closing:
            return
        if self._state == RunState.STOPPED:
            targets = [
                key for key in self.components if self.can_start_key(key)
            ]
            if targets:
                self.start_components(targets)
        elif self._state == RunState.RUNNING:
            self.stop_all()

    def start_components(self, keys):
        """Запустить указанные компоненты (в обход переключателей)."""
        if self._closing or self._state in (
            RunState.STARTING, RunState.STOPPING
        ):
            return False
        targets = [
            key for key in keys
            if key in self.components
        ]
        if not targets:
            return False
        started = []
        for key in targets:
            comp = self.components[key]
            if self._safe(comp.is_running):
                continue
            try:
                comp.start()
            except Exception as exc:
                log.exception("Ошибка запуска компонента %s", key)
                self._notify_error(
                    f"Не удалось запустить {comp.title}: {exc}"
                )
            else:
                started.append(key)
        for key, comp in self.components.items():
            self._running[key] = self._safe(comp.is_running)
        if not started:
            self._state = (
                RunState.RUNNING
                if any(self._running.values())
                else RunState.STOPPED
            )
            self._emit()
            return bool(any(self._running.values()))
        self._state = RunState.STARTING
        self._launch_targets = {key: True for key in started}
        self._launch_done = {key: False for key in started}
        self._launch_started = self._clock()
        self._launch_dots = 1
        self._emit()
        self._schedule_tick()
        return True

    def _schedule_tick(self):
        if self._schedule is None:
            self._launch_job = None
            return
        try:
            self._launch_job = self._schedule(
                self._animation_ms, self._launch_tick
            )
        except Exception:
            log.exception("Не удалось запланировать тик анимации запуска")
            self._launch_job = None

    def _cancel_tick(self):
        if self._launch_job is not None and self._cancel_schedule is not None:
            try:
                self._cancel_schedule(self._launch_job)
            except Exception:
                log.debug("Не удалось отменить тик анимации", exc_info=True)
        self._launch_job = None

    def _launch_tick(self):
        self._launch_job = None
        if self._closing or self._state != RunState.STARTING:
            return
        for key in list(self._launch_targets):
            if self._launch_done.get(key):
                continue
            comp = self.components[key]
            if self._safe(comp.is_running):
                self._launch_done[key] = True
                self._running[key] = True
        pending = [
            key for key in self._launch_targets
            if self._launch_targets[key] and not self._launch_done.get(key)
        ]
        if not pending:
            self._finish_start()
            return
        elapsed_ms = (self._clock() - self._launch_started) * 1000.0
        if elapsed_ms >= self._timeout_ms:
            self._finish_start(failed=pending)
            return
        self._launch_dots = self._launch_dots % 3 + 1
        self._emit()
        self._schedule_tick()

    def _finish_start(self, failed=None):
        self._cancel_tick()
        for key, comp in self.components.items():
            self._running[key] = self._safe(comp.is_running)
        failed = list(failed or [])
        self._launch_targets = {}
        self._launch_done = {}
        self._state = (
            RunState.RUNNING
            if any(self._running.values())
            else RunState.STOPPED
        )
        self._emit()
        if failed:
            names = [
                self.components[key].timeout_label
                for key in failed if key in self.components
            ]
            self._notify_warning(
                "Не удалось запустить: " + ", ".join(names)
            )

    # ---------- остановка ----------
    def stop_all(self):
        if self._closing or self._state in (
            RunState.STARTING, RunState.STOPPING
        ):
            return
        if self._state == RunState.STOPPED:
            return
        self._state = RunState.STOPPING
        self._emit()
        self._thread_factory(target=self._stop_worker, daemon=True).start()

    def _stop_worker(self):
        errors = []
        for key, comp in self.components.items():
            if not self._safe(comp.is_running):
                continue
            try:
                comp.stop()
            except Exception as exc:
                log.exception("Ошибка остановки компонента %s", key)
                errors.append(f"{comp.title}: {exc}")
        self._dispatch(self._finish_stop, errors)

    def _finish_stop(self, errors):
        if self._closing:
            return
        for key, comp in self.components.items():
            self._running[key] = self._safe(comp.is_running)
        self._state = (
            RunState.RUNNING
            if any(self._running.values())
            else RunState.STOPPED
        )
        self._emit()
        if errors:
            self._notify_error("; ".join(errors))

    def shutdown(self):
        self._closing = True
        self._cancel_tick()
