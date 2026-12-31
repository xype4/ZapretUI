"""Содержимое вкладки логов."""

import customtkinter as ctk

from ui import theme


class LogsTab:
    """Read-only текстовое поле с логами winws2 и проверки стратегий."""

    def __init__(self, parent, max_lines=theme.LOG_MAX_LINES):
        self.max_lines = max_lines
        self.log_box = ctk.CTkTextbox(
            parent,
            fg_color=theme.COLOR_LOG_BG,
            text_color=theme.COLOR_LOG_TEXT,
            corner_radius=theme.LOG_CORNER_RADIUS,
            font=theme.FONT_LOG,
            wrap="none",
            state="disabled",
        )
        self.log_box.pack(
            fill="both", expand=True,
            padx=theme.PAGE_PAD_X, pady=theme.PAGE_PAD_Y,
        )

    def append(self, text):
        if not text:
            return
        try:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", text)
            end_index = str(self.log_box.index("end-1c"))
            line_no, col = (int(part) for part in end_index.split("."))
            content_lines = line_no - 1 if (col == 0 and line_no > 1) else line_no
            if content_lines > self.max_lines:
                excess = content_lines - self.max_lines
                self.log_box.delete("1.0", f"{excess + 1}.0")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        except Exception:
            pass
