import os

from prompt_toolkit.data_structures import Point
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.mouse_events import MouseEventType


class OpenFiles:
    """List of the open files. Calls on_open(file) and on_close(file)."""

    def __init__(self, editor, on_open, on_close):
        self.editor = editor
        self.on_open = on_open
        self.on_close = on_close
        self.index = 0

        keys = KeyBindings()
        keys.add("up")(lambda event: self._move(-1))
        keys.add("down")(lambda event: self._move(1))
        keys.add("enter")(lambda event: self.on_open(self._selected()))
        keys.add("delete")(lambda event: self.on_close(self._selected()))

        control = FormattedTextControl(
            self._fragments,
            focusable=True,
            key_bindings=keys,
            show_cursor=False,
            get_cursor_position=lambda: Point(0, self._clamped()),
        )
        self.window = Window(control, always_hide_cursor=True)
        header = Window(FormattedTextControl(" OPEN FILES"), height=1, style="bold")
        self.container = HSplit([header, self.window], width=32)

    def _clamped(self):
        self.index = max(0, min(self.index, len(self.editor.files) - 1))
        return self.index

    def _selected(self):
        return self.editor.files[self._clamped()]

    def _move(self, step):
        self.index += step
        self._clamped()

    def show_current(self):
        self.index = self.editor.files.index(self.editor.current)

    def _click(self, event, file):
        if event.event_type != MouseEventType.MOUSE_UP:
            return NotImplemented
        self.on_open(file)

    def _fragments(self):
        result = []
        selected = self._clamped()
        for i, file in enumerate(self.editor.files):
            folder = os.path.basename(os.path.dirname(file.path)) if file.path else ""
            text = " %s %s  %s" % ("*" if file.modified else " ", file.name, folder)
            style = "reverse" if i == selected else ""
            result.append((style, text.ljust(80), lambda event, file=file: self._click(event, file)))
            result.append(("", "\n"))
        return result[:-1]
