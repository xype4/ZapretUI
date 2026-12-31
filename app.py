import customtkinter as ctk

from core.config import get_zapret_dir
from ui.main_window import MainWindow


def main():
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    app = ctk.CTk()
    app.title("Zapret GUI")
    app.geometry("600x400")
    MainWindow(app, get_zapret_dir())
    app.mainloop()


if __name__ == "__main__":
    main()
