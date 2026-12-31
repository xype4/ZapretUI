"""Адаптеры компонентов (Zapret, TgWsProxy) для контроллеров запуска и обновлений."""

from core.models import UpdateInfo


class RunError(Exception):
    """Ошибка запуска компонента с пользовательским текстом."""


class ZapretRunComponent:
    key = "zapret"
    title = "Zapret"
    timeout_label = "Zapret (winws2.exe не появился)"

    def __init__(self, runner, get_selected, is_installed, on_launched=None):
        self._runner = runner
        self._get_selected = get_selected
        self._is_installed = is_installed
        self._on_launched = on_launched

    def is_installed(self):
        return bool(self._is_installed())

    def is_running(self):
        return bool(self._runner.is_running())

    def can_start(self):
        return self.is_installed() and bool(self._get_selected())

    def start(self):
        name = self._get_selected()
        if not name:
            raise RunError("Стратегия не выбрана")
        try:
            self._runner.launch(name)
        except FileNotFoundError as exc:
            raise RunError("Файл не найден") from exc
        except ValueError as exc:
            raise RunError("Стратегия не выбрана") from exc
        except Exception as exc:
            raise RunError(str(exc)) from exc
        if self._on_launched is not None:
            self._on_launched(name)

    def stop(self):
        self._runner.stop()


class TgwsRunComponent:
    key = "tgws"
    title = "TgWsProxy"
    timeout_label = "TgWsProxy"

    def __init__(self, manager):
        self._manager = manager

    def is_installed(self):
        return bool(self._manager.is_downloaded())

    def is_running(self):
        return bool(self._manager.is_running())

    def can_start(self):
        return self.is_installed()

    def start(self):
        self._manager.start()

    def stop(self):
        self._manager.stop()


class ZapretUpdateComponent:
    key = "zapret"
    title = "Zapret"
    ok_text = "Zapret актуален"
    update_text = "Обновить Zapret"
    initial_update_text = "Загрузка... 0%"
    stage_names = {
        "download": "Загрузка...",
        "extract": "Распаковка...",
        "copy": "Установка...",
    }

    def __init__(
        self, strategies, runner, updater, is_installed,
        on_library_changed=None, on_restart=None,
    ):
        self._strategies = strategies
        self._runner = runner
        self._updater = updater
        self._is_installed = is_installed
        self._on_library_changed = on_library_changed
        self._on_restart = on_restart
        self._restart_token = None

    def is_installed(self):
        return bool(self._is_installed())

    def is_running(self):
        return bool(self._runner.is_running())

    def check_update(self):
        available, latest, local = self._updater.check()
        return UpdateInfo(bool(available), latest, local)

    def update(self, text_cb):
        current = {"stage": "download", "text": None}
        stopped = {"done": False}

        def set_text(text):
            if text != current["text"]:
                current["text"] = text
                text_cb(text)

        def stop_running_for_update():
            if stopped["done"]:
                return
            stopped["done"] = True
            running, name = self._runner.status()
            if not running:
                return
            name_to_restart = name or self._runner.last_started
            set_text("Остановка стратегии...")
            try:
                self._runner.stop()
            except Exception as exc:
                raise RuntimeError(
                    "не удалось остановить стратегию перед обновлением: "
                    f"{exc}"
                ) from exc
            if self._runner.is_running():
                raise RuntimeError(
                    "не удалось остановить стратегию перед обновлением"
                )
            if name_to_restart:
                self._restart_token = name_to_restart

        def stage_cb(stage):
            current["stage"] = stage
            if stage == "copy":
                stop_running_for_update()
                set_text(self.stage_names.get(stage, "Установка..."))
            elif not stopped["done"]:
                set_text(
                    f"{self.stage_names.get(stage, 'Обновление...')} 0%"
                )

        def progress_cb(fraction):
            stage = current["stage"]
            if stage in ("download", "extract") and not stopped["done"]:
                try:
                    pct = int(max(0.0, min(1.0, fraction)) * 100)
                except Exception:
                    pct = 0
                set_text(f"{self.stage_names[stage]} {pct}%")

        self._updater.download_and_extract(
            progress_cb=progress_cb,
            stage_cb=stage_cb,
        )
        if self._on_library_changed is not None:
            self._on_library_changed()

    def consume_restart_token(self):
        token = self._restart_token
        self._restart_token = None
        return token

    def restart_after_update(self, token):
        if token and self._on_restart is not None:
            self._on_restart(token)


class TgwsUpdateComponent:
    key = "tgws"
    title = "TgWsProxy"
    ok_text = "TgWsProxy актуален"
    update_text = "Обновить TgWsProxy"
    initial_update_text = "Скачивание... 0%"

    def __init__(self, manager, on_restart=None):
        self._manager = manager
        self._on_restart = on_restart
        self._restart_token = None

    def is_installed(self):
        return bool(self._manager.is_downloaded())

    def is_running(self):
        return bool(self._manager.is_running())

    def check_update(self):
        available, latest, local = self._manager.check_update()
        return UpdateInfo(bool(available), latest, local)

    def update(self, text_cb):
        was_running = self._manager.is_running()
        if was_running:
            try:
                self._manager.stop()
            except Exception as exc:
                raise RuntimeError(
                    "не удалось остановить TgWsProxy перед обновлением: "
                    f"{exc}"
                ) from exc
            self._restart_token = True

        def progress_cb(fraction):
            try:
                pct = int(max(0.0, min(1.0, fraction)) * 100)
            except Exception:
                pct = 0
            text_cb(f"Скачивание... {pct}%")

        self._manager.download(progress_cb=progress_cb)

    def consume_restart_token(self):
        token = self._restart_token
        self._restart_token = None
        return token

    def restart_after_update(self, token):
        if token and self._on_restart is not None:
            self._on_restart()
