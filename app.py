import customtkinter as ctk
from ui import MainWindow
from config import get_zapret_dir

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

ZAPRET_DIR = get_zapret_dir()

app = ctk.CTk()
app.title("Zapret GUI")
app.geometry("600x400")

MainWindow(app, ZAPRET_DIR)

app.mainloop()