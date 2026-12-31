"""Логирование приложения в файл в папке данных (%APPDATA%\\ZapretGUI\\data)."""

import logging
import os
from logging.handlers import RotatingFileHandler

from core.config import get_data_dir

LOG_FILE_NAME = "zapretgui.log"
LOG_MAX_BYTES = 1_000_000
LOG_BACKUP_COUNT = 3

_configured = False


def get_log_path():
    return os.path.join(get_data_dir(), LOG_FILE_NAME)


def setup_logging(level=logging.INFO, path=None):
    """Настраивает корневой логгер на запись в файл с ротацией."""
    global _configured
    path = path or get_log_path()
    if _configured:
        return path
    root = logging.getLogger()
    root.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%d.%m.%Y %H:%M:%S",
    )
    try:
        handler = RotatingFileHandler(
            path,
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        handler.setFormatter(formatter)
        root.addHandler(handler)
    except OSError:
        pass
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
    _configured = True
    return path


def get_logger(name):
    return logging.getLogger(name)
