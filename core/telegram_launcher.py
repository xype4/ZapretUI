"""Открытие Telegram Desktop с локальным прокси через tg://-ссылку."""

import threading
import time
import webbrowser

from core.app_log import get_logger
from core.runner import find_process_ids

log = get_logger(__name__)


class TelegramLauncher:
    """Запускает Telegram и отправляет ему tg://-ссылку.

    При холодном старте Telegram может проигнорировать ссылку, поэтому после
    появления процесса Telegram.exe ссылка отправляется повторно.
    """

    def __init__(
        self,
        dispatch,
        on_fallback=None,
        process_finder=None,
        opener=None,
        sleep=None,
        startup_wait=12.0,
        resend_delay=1.5,
    ):
        self._dispatch = dispatch
        self._on_fallback = on_fallback
        self._process_finder = process_finder or (
            lambda: find_process_ids("Telegram.exe")
        )
        self._opener = opener or webbrowser.open
        self._sleep = sleep or time.sleep
        self._startup_wait = startup_wait
        self._resend_delay = resend_delay

    def open(self, url):
        if not url:
            return False
        if self._has_telegram():
            if not self._browser_open(url):
                self._fallback(url)
            return True
        threading.Thread(
            target=self._launch_and_open, args=(url,), daemon=True
        ).start()
        return True

    def _has_telegram(self):
        try:
            return bool(self._process_finder())
        except Exception:
            log.exception("Ошибка проверки процесса Telegram.exe")
            return False

    def _browser_open(self, url):
        try:
            return bool(self._opener(url))
        except Exception:
            log.exception("Не удалось открыть ссылку через webbrowser: %s", url)
            return False

    def _launch_and_open(self, url):
        ok = self._browser_open(url)
        deadline = time.monotonic() + self._startup_wait
        appeared = False
        while time.monotonic() < deadline:
            if self._has_telegram():
                appeared = True
                break
            self._sleep(0.2)
        if appeared:
            self._sleep(self._resend_delay)
            self._browser_open(url)
            log.info("Telegram запущен, ссылка прокси отправлена: %s", url)
        elif not ok:
            self._fallback(url)

    def _fallback(self, url):
        if self._on_fallback is not None:
            self._dispatch(self._on_fallback, url)
