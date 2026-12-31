"""Универсальный контроллер проверки и установки обновлений компонента."""

import threading

from core.app_log import get_logger
from core.models import UpdateInfo, UpdateSnapshot, UpdateState

log = get_logger(__name__)


class UpdateController:
    """Проверка версии и обновление компонента в фоновом потоке.

    Компонент должен реализовывать:
      key, title, ok_text, update_text, initial_update_text,
      is_installed(), is_running(), check_update() -> UpdateInfo,
      update(text_cb), consume_restart_token(), restart_after_update(token).
    """

    def __init__(
        self,
        component,
        dispatch=None,
        on_change=None,
        on_error=None,
        on_updated=None,
        thread_factory=None,
    ):
        self.component = component
        self.key = component.key
        self._dispatch = dispatch or (lambda fn, *a: fn(*a))
        self._on_change = on_change
        self._on_error = on_error
        self._on_updated = on_updated
        self._thread_factory = thread_factory or threading.Thread
        self._state = UpdateState.IDLE
        self._installed = self._safe_installed()
        self._info = UpdateInfo()
        self._text = None
        self._error = None
        self._closing = False

    # ---------- состояние ----------
    @staticmethod
    def _safe(func):
        try:
            return bool(func())
        except Exception:
            log.exception("Ошибка опроса компонента обновления")
            return False

    def _safe_installed(self):
        return self._safe(self.component.is_installed)

    @property
    def state(self):
        return self._state

    @property
    def is_updating(self):
        return self._state == UpdateState.UPDATING

    @property
    def is_checking(self):
        return self._state == UpdateState.CHECKING

    @property
    def is_busy(self):
        return self._state in (UpdateState.CHECKING, UpdateState.UPDATING)

    def snapshot(self):
        return UpdateSnapshot(
            key=self.key,
            state=self._state,
            installed=self._installed,
            available=self._info.available,
            latest=self._info.latest,
            local=self._info.local,
            text=self._text,
            error=self._error,
        )

    def _emit(self):
        if self._on_change is None:
            return
        try:
            self._on_change(self.snapshot())
        except Exception:
            log.exception("Ошибка обработчика состояния обновления")

    def refresh_installed(self):
        installed = self._safe_installed()
        if installed == self._installed:
            return
        self._installed = installed
        if not self.is_busy:
            if not installed:
                self._state = UpdateState.IDLE
                self._info = UpdateInfo()
            elif self._state == UpdateState.IDLE:
                self._state = UpdateState.UP_TO_DATE
        self._emit()

    # ---------- проверка ----------
    def check_async(self):
        if self._closing or self.is_busy:
            return False
        self._installed = self._safe_installed()
        if not self._installed:
            self._info = UpdateInfo()
            self._state = UpdateState.IDLE
            self._emit()
            return False
        self._state = UpdateState.CHECKING
        self._error = None
        self._emit()

        def worker():
            try:
                info = self.component.check_update()
            except Exception as exc:
                log.exception("Ошибка проверки обновления %s", self.key)
                self._dispatch(self._finish_check, None, str(exc))
            else:
                self._dispatch(self._finish_check, info, None)

        self._thread_factory(target=worker, daemon=True).start()
        return True

    def _finish_check(self, info, error):
        if self._closing:
            return
        if error is not None or info is None:
            self._error = error
            self._state = (
                UpdateState.UP_TO_DATE
                if self._installed
                else UpdateState.IDLE
            )
            self._emit()
            return
        self._info = info
        self._state = (
            UpdateState.UPDATE_AVAILABLE
            if info.available
            else UpdateState.UP_TO_DATE
        )
        self._emit()

    # ---------- обновление ----------
    def update_async(self):
        if self._closing or self.is_busy:
            return False
        self._installed = self._safe_installed()
        if self._installed and self._state == UpdateState.UP_TO_DATE:
            return False
        self._state = UpdateState.UPDATING
        self._error = None
        self._text = getattr(
            self.component, "initial_update_text", "Обновление..."
        )
        self._emit()

        def text_cb(text):
            self._dispatch(self._apply_update_text, text)

        def worker():
            try:
                self.component.update(text_cb)
            except Exception as exc:
                log.exception("Ошибка обновления %s", self.key)
                self._dispatch(self._finish_update, str(exc))
            else:
                self._dispatch(self._finish_update, None)

        self._thread_factory(target=worker, daemon=True).start()
        return True

    def _apply_update_text(self, text):
        if self._closing or self._state != UpdateState.UPDATING:
            return
        self._text = text
        self._emit()

    def _finish_update(self, error):
        if self._closing:
            return
        token = None
        try:
            token = self.component.consume_restart_token()
        except Exception:
            log.exception("Ошибка получения токена перезапуска")
        self._text = None
        self._installed = self._safe_installed()
        if error is not None:
            self._error = error
            if self._installed and not self._info.available:
                self._state = UpdateState.UP_TO_DATE
            elif self._info.available:
                self._state = UpdateState.UPDATE_AVAILABLE
            else:
                self._state = UpdateState.IDLE
            self._emit()
            self._notify_error(error)
        else:
            self._error = None
            local = self._info.latest
            self._info = UpdateInfo(False, self._info.latest, local)
            self._state = UpdateState.UP_TO_DATE
            self._emit()
            if self._on_updated is not None:
                try:
                    self._on_updated()
                except Exception:
                    log.exception("Ошибка обработчика завершения обновления")
        if token is not None:
            try:
                self.component.restart_after_update(token)
            except Exception as exc:
                log.exception("Ошибка перезапуска %s после обновления", self.key)
                self._notify_error(
                    f"Не удалось перезапустить {self.component.title}: {exc}"
                )

    def _notify_error(self, message):
        log.error("Обновление %s: %s", self.key, message)
        if self._on_error is not None:
            self._on_error(message)

    def shutdown(self):
        self._closing = True
