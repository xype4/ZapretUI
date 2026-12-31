import os
import subprocess
import threading
import customtkinter as ctk
from tkinter import messagebox

from updater import is_update_available, download_and_extract
from config import get_last_choice, set_last_choice
from dropdown import NestedDropdown


CATEGORIES = ("General", "General Fake", "General Simple")


def categorize(name):
    n = name.lower()
    if "simple fake" in n:
        return "General Simple"
    if "fake" in n:
        return "General Fake"
    return "General"


class MainWindow:
    def __init__(self, root, zapret_dir):
        self.root = root
        self.zapret_dir = zapret_dir
        self.bat_files = self._find_bats()
        self.grouped = self._group_bats()
        self.selected_name = None
        self._build()

    def _find_bats(self):
        if not os.path.isdir(self.zapret_dir):
            return []
        return sorted(
            f for f in os.listdir(self.zapret_dir)
            if f.lower().startswith("general") and f.lower().endswith(".bat")
        )

    def _group_bats(self):
        groups = {c: [] for c in CATEGORIES}
        for f in self.bat_files:
            groups[categorize(f)].append(f)
        return groups

    def _build(self):
        ctk.CTkLabel(
            self.root, text="Выберите стратегию:"
        ).pack(pady=(20, 5))

        self.menu_btn = ctk.CTkButton(
            self.root, text="Выбрать стратегию ▾"
        )
        self.menu_btn.pack(pady=5)

        self.selected = ctk.CTkLabel(self.root, text="не выбрано")
        self.selected.pack(pady=5)

        self.dropdown = NestedDropdown(
            self.root,
            self.menu_btn,
            self.grouped,
            on_select=self._select,
        )
        self.menu_btn.configure(command=self.dropdown.open)

        self.btn = ctk.CTkButton(
            self.root, text="Запустить", command=self._run_selected
        )
        self.btn.pack(pady=20)

        self.folder_btn = ctk.CTkButton(
            self.root,
            text="Открыть папку Zapret",
            command=self._open_zapret_folder,
        )
        self.folder_btn.pack(pady=(0, 10))

        self.update_btn = ctk.CTkButton(
            self.root, text="Обновить", command=self._check_update
        )

        self.status = ctk.CTkLabel(self.root, text="")
        self.status.pack(pady=10)

        last = get_last_choice()
        if last and last in self.bat_files:
            self._select(last)

        if not self.bat_files:
            self._set_status(
                "Zapret не найден. Нажмите «Обновить», чтобы скачать.",
                color="#e74c3c",
            )
            self._show_update_btn()
        else:
            self._auto_check_update()

    def _select(self, name):
        self.selected_name = name
        self.selected.configure(text=name)

    def _run_selected(self):
        name = self.selected_name
        if not name:
            self.status.configure(text="Стратегия не выбрана")
            return

        path = os.path.join(self.zapret_dir, name)
        if not os.path.isfile(path):
            self.status.configure(text="Файл не найден")
            return

        try:
            subprocess.Popen(
                ["cmd.exe", "/c", path],
                cwd=self.zapret_dir,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            set_last_choice(name)
            self.status.configure(text=f"Запущено: {name}")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self.status.configure(text="Ошибка запуска")

    def _open_zapret_folder(self):
        try:
            os.makedirs(self.zapret_dir, exist_ok=True)
            os.startfile(self.zapret_dir)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            self._set_status(
                "Не удалось открыть папку Zapret", color="#e74c3c"
            )

    def _check_update(self):
        def worker():
            try:
                available, latest, local = is_update_available(self.zapret_dir)
                if not available:
                    self._set_status(
                        f"Обновление не требуется ({local})", color="#2ecc71"
                    )
                    self._hide_update_btn()
                    return

                self._set_status(
                    f"Требуется обновление: текущая {local or 'неизвестна'}, "
                    f"новая {latest}",
                    color="#e74c3c",
                )
                download_and_extract(
                    self.zapret_dir,
                    progress_cb=lambda p: self._set_status(
                        f"Загрузка... {int(p * 100)}%"
                    ),
                )
                self.bat_files = self._find_bats()
                self.grouped = self._group_bats()
                self.dropdown.groups = self.grouped
                self._set_status(f"Обновлено до {latest}", color="#2ecc71")
                self._hide_update_btn()
            except Exception as e:
                self._set_status(f"Ошибка: {e}", color="#e74c3c")

        threading.Thread(target=worker, daemon=True).start()

    def _auto_check_update(self):
        def worker():
            try:
                available, latest, local = is_update_available(self.zapret_dir)
                if available:
                    self._set_status(
                        f"Требуется обновление: текущая {local or 'неизвестна'}, "
                        f"новая {latest}",
                        color="#e74c3c",
                    )
                    self._show_update_btn()
                else:
                    self._set_status("Обновление не требуется", color="#2ecc71")
                    self._hide_update_btn()
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _show_update_btn(self):
        def show():
            if not self.update_btn.winfo_ismapped():
                self.update_btn.pack(pady=10)
        self.root.after(0, show)

    def _hide_update_btn(self):
        def hide():
            if self.update_btn.winfo_ismapped():
                self.update_btn.pack_forget()
        self.root.after(0, hide)

    def _set_status(self, text, color=None):
        def update():
            self.status.configure(text=text)
            if color:
                self.status.configure(text_color=color)
            else:
                self.status.configure(text_color=("gray10", "gray90"))
        self.root.after(0, update)