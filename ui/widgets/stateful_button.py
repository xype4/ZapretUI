"""Кэшируемая обёртка над CTkButton для стилей-состояний."""

from core.app_log import get_logger

log = get_logger(__name__)


class StatefulButton:
    """Применяет набор свойств кнопки только если он изменился."""

    def __init__(self, button):
        self.button = button
        self._state = None

    def apply(
        self,
        style,
        text,
        *,
        enabled=True,
        fg_color=None,
        hover_color=None,
        text_color=None,
        state=None,
    ):
        if state is None:
            state = "normal" if enabled else "disabled"
        key = (style, text, state, fg_color, hover_color, text_color)
        if key == self._state:
            return
        self._state = key
        kwargs = {"state": state, "text": text}
        if fg_color is not None:
            kwargs["fg_color"] = fg_color
        if hover_color is not None:
            kwargs["hover_color"] = hover_color
        if text_color is not None:
            kwargs["text_color"] = text_color
        try:
            self.button.configure(**kwargs)
        except Exception:
            log.exception("Не удалось применить стиль кнопки")
            self._state = None

    def invalidate(self):
        self._state = None

    @property
    def style(self):
        return self._state
