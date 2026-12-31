import json
import logging
import os

APP_NAME = "ZapretGUI"
log = logging.getLogger(__name__)


def get_appdata_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def get_zapret_dir():
    path = os.path.join(get_appdata_dir(), "zapret")
    os.makedirs(path, exist_ok=True)
    return path


def get_data_dir():
    path = os.path.join(get_appdata_dir(), "data")
    os.makedirs(path, exist_ok=True)
    return path


def get_settings_path():
    return os.path.join(get_data_dir(), "settings.json")


def load_settings():
    path = get_settings_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            log.exception("Не удалось прочитать settings.json: %s", path)
    return {}


def save_settings(data):
    with open(get_settings_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_last_choice():
    return load_settings().get("last_bat")


def set_last_choice(name):
    settings = load_settings()
    settings["last_bat"] = name
    save_settings(settings)


def get_check_services():
    """Сохранённые состояния переключателей сервисов (словарь имя -> bool)."""
    value = load_settings().get("check_services")
    return value if isinstance(value, dict) else {}


def set_check_services(values):
    settings = load_settings()
    settings["check_services"] = {str(k): bool(v) for k, v in values.items()}
    save_settings(settings)


def get_run_toggles():
    """Сохранённые переключатели «Запускать Zapret/TgWsProxy»."""
    value = load_settings().get("run_toggles")
    return value if isinstance(value, dict) else {}


def set_run_toggles(values):
    settings = load_settings()
    settings["run_toggles"] = {str(k): bool(v) for k, v in values.items()}
    save_settings(settings)
