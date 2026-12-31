import ctypes
import os
import sys

import customtkinter as ctk

from core.config import get_zapret_dir
from core.single_instance import SingleInstance
from ui.icon import ICON_ICO
from ui.main_window import MainWindow


def main():
    instance = SingleInstance()
    if not instance.acquire():
        return

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ZapretGUI")
    except Exception:
        pass

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    app = ctk.CTk()
    app.title("Zapret GUI")
    app.geometry("600x400")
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
    finally:
        instance.close()


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--launch-hidden":
        # Вспомогательный режим для frozen-exe: скрытый запуск winws2.exe с повышением прав
        from core.launch_hidden import launch_hidden

        if len(sys.argv) < 3:
            sys.exit(1)
        launch_hidden(sys.argv[2], sys.argv[3:])
    else:
        main()
