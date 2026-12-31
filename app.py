import ctypes
import os
import sys

import customtkinter as ctk

from core.app_log import get_logger, setup_logging
from core.config import get_zapret_dir
from core.single_instance import SingleInstance
from ui import theme
from ui.main_window import MainWindow
from ui.widgets.icon import ICON_ICO

log = get_logger(__name__)


def _report_callback_exception(exc, val, tb):
    log.error("Ошибка в обработчике интерфейса", exc_info=(exc, val, tb))


def main():
    setup_logging()
    instance = SingleInstance()
    if not instance.acquire():
        log.info("Повторный запуск: показано окно первого экземпляра")
        return

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            theme.APP_USER_MODEL_ID
        )
    except Exception:
        pass

    ctk.set_appearance_mode(theme.APPEARANCE_MODE)
    ctk.set_default_color_theme(theme.COLOR_THEME)

    app = ctk.CTk()
    app.title(theme.WINDOW_TITLE)
    app.geometry(f"{theme.WINDOW_WIDTH}x{theme.WINDOW_HEIGHT}")
    app.configure(fg_color=theme.COLOR_WINDOW_BG)
    app.report_callback_exception = _report_callback_exception
    if os.path.isfile(ICON_ICO):
        try:
            app.iconbitmap(ICON_ICO)
        except Exception:
            pass

    window = MainWindow(app, get_zapret_dir())
    window.single_instance = instance
    instance.set_callback(window.show_from_instance)
    instance.start()
    window.start_tray()
    try:
        app.mainloop()
    except Exception:
        log.exception("Необработанная ошибка в главном цикле")
        raise
    finally:
        instance.close()
        log.info("Приложение завершено")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--launch-hidden":
        # Вспомогательный режим для frozen-exe: скрытый запуск winws2.exe с повышением прав
        from core.hidden_launcher import launch_hidden

        if len(sys.argv) < 3:
            sys.exit(1)
        launch_hidden(sys.argv[2], sys.argv[3:])
    else:
        main()
