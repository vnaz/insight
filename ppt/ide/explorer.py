import os

from prompt_toolkit.application import get_app
from prompt_toolkit.data_structures import Point
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.mouse_events import MouseEventType

SKIP = {".git", "__pycache__"}


class Explorer:
    """Tree of a folder, like the explorer of VSCode. Calls on_open(path) for a file."""

    def __init__(self, root, on_open):
        self.root = os.path.abspath(root)
        self.on_open = on_open
        self.expanded = {self.root}
        self.rows = []  # (path, depth, is_dir)
        self.index = 0
        self.refresh()

        keys = KeyBindings()

        @keys.add("up")
        def up(event):
            self.index = max(self.index - 1, 0)

        @keys.add("down")
        def down(event):
            self.index = min(self.index + 1, len(self.rows) - 1)

        @keys.add("pageup")
        def page_up(event):
            self.index = max(self.index - 10, 0)

        @keys.add("pagedown")
        def page_down(event):
            self.index = min(self.index + 10, len(self.rows) - 1)

        @keys.add("home")
        def home(event):
            self.index = 0

        @keys.add("end")
        def end(event):
            self.index = len(self.rows) - 1

        @keys.add("enter")
        def enter(event):
            self.activate()

        @keys.add("right")
        def right(event):
            path, depth, is_dir = self.rows[self.index]
            if is_dir and path not in self.expanded:
                self.expanded.add(path)
                self.refresh()

        @keys.add("left")
        def left(event):
            path, depth, is_dir = self.rows[self.index]
            if is_dir and path in self.expanded and depth > 0:
                self.expanded.discard(path)
                self.refresh()
            else:
                self.select(os.path.dirname(path))

        @keys.add("f5")
        def reload(event):
            self.refresh()

        self.control = FormattedTextControl(
            self._fragments,
            focusable=True,
            key_bindings=keys,
            show_cursor=False,
            get_cursor_position=lambda: Point(0, self.index),
        )
        self.window = Window(self.control, width=32, style="class:explorer", always_hide_cursor=True)

    def refresh(self):
        """Reads the folders again, the selected row stays selected"""
        selected = self.rows[self.index][0] if self.rows else None
        self.rows = []
        self._add(self.root, 0, True)
        self.select(selected)
        self.index = min(self.index, len(self.rows) - 1)

    def _add(self, path, depth, is_dir):
        self.rows.append((path, depth, is_dir))
        if not is_dir or path not in self.expanded:
            return
        try:
            with os.scandir(path) as entries:
                children = sorted(entries, key=lambda e: (not e.is_dir(), e.name.lower()))
        except OSError:
            return
        for entry in children:
            if entry.name not in SKIP:
                self._add(entry.path, depth + 1, entry.is_dir())

    def select(self, path):
        for i, row in enumerate(self.rows):
            if row[0] == path:
                self.index = i
                return

    def activate(self):
        path, depth, is_dir = self.rows[self.index]
        if not is_dir:
            self.on_open(path)
        elif depth > 0:
            if path in self.expanded:
                self.expanded.discard(path)
            else:
                self.expanded.add(path)
            self.refresh()

    def _click(self, event, i):
        if event.event_type != MouseEventType.MOUSE_UP:
            return NotImplemented
        self.index = i
        get_app().layout.focus(self.window)
        self.activate()

    def _fragments(self):
        result = []
        for i, (path, depth, is_dir) in enumerate(self.rows):
            if depth == 0:
                name, mark = (os.path.basename(path) or path).upper(), "v "
            else:
                name = os.path.basename(path)
                mark = ("v " if path in self.expanded else "> ") if is_dir else "  "
            style = "class:explorer.selected" if i == self.index else ""
            text = ("  " * depth + mark + name).ljust(80)
            result.append((style, text, lambda event, i=i: self._click(event, i)))
            result.append(("", "\n"))
        return result[:-1]
