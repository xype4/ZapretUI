"""Контроллер фоновой проверки стратегий."""

import threading

from core.app_log import get_logger

log = get_logger(__name__)


class StrategyCheckController:
    """Запускает StrategyChecker в фоне и доставляет события в UI-поток."""

    def __init__(
        self,
        checker,
        dispatch=None,
        on_log=None,
        on_progress=None,
        on_finished=None,
        thread_factory=None,
    ):
        self.checker = checker
        self._dispatch = dispatch or (lambda fn, *a: fn(*a))
        self._on_log = on_log
        self._on_progress = on_progress
        self._on_finished = on_finished
        self._thread_factory = thread_factory or threading.Thread
        self._cancel_event = None
        self._running = False
        self._stopping = False

    @property
    def is_running(self):
        return self._running

    @property
    def is_stopping(self):
        return self._stopping

    def start(self, services):
        if self._running:
            return False
        event = threading.Event()
        self._cancel_event = event
        self._running = True
        self._stopping = False

        def worker():
            error = None
            try:
                self.checker.run(
                    cancel_event=event,
                    services=services,
                    on_log=self._handle_log,
                    on_progress=self._handle_progress,
                )
            except Exception as exc:
                error = str(exc)
                log.exception("Ошибка проверки стратегий")
            found = getattr(self.checker, "found_strategy", None)
            cancelled = bool(getattr(self.checker, "cancelled", False))
            self._dispatch(self._finish, found, cancelled, error)

        self._thread_factory(target=worker, daemon=True).start()
        return True

    def cancel(self):
        if self._running and self._cancel_event is not None:
            self._stopping = True
            self._cancel_event.set()

    def _handle_log(self, text):
        if self._on_log is not None:
            self._dispatch(self._on_log, text)

    def _handle_progress(self, strategy, target, result, done, total):
        if self._on_progress is not None:
            self._dispatch(
                self._on_progress, strategy, target, result, done, total
            )

    def _finish(self, found, cancelled, error):
        self._running = False
        self._stopping = False
        self._cancel_event = None
        if self._on_finished is not None:
            self._on_finished(
                found if not error else None,
                cancelled,
                error,
            )

    def shutdown(self):
        self.cancel()
