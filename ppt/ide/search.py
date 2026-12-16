import os
import re
import threading

from prompt_toolkit.application import get_app
from prompt_toolkit.data_structures import Point
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.widgets import TextArea

from .editor import read

SKIP = {".git", "__pycache__", "node_modules", ".venv", "venv"}
FILE_LIMIT = 1024 * 1024
MATCH_LIMIT = 1000


class Options:
    """How to search, shared by Find and by the search in files"""

    NAMES = (("regex", "Regex", "R"), ("case", "Match case", "C"), ("word", "Whole word", "W"))

    def __init__(self):
        self.regex = self.case = self.word = False

    def toggle(self, name):
        setattr(self, name, not getattr(self, name))

    def pattern(self, text):
        """Returns the compiled pattern, raises re.error for a wrong regex"""
        source = text if self.regex else re.escape(text)
        if self.word:
            source = r"\b(?:%s)\b" % source
        return re.compile(source, re.MULTILINE | (0 if self.case else re.IGNORECASE))

    def short(self):
        return "  ".join("[%s] %s Alt+%s" % ("x" if getattr(self, name) else " ", label, key)
                         for name, label, key in self.NAMES)


def search_folder(folder, pattern, stopped):
    """Returns [(path, [(line number, line, start, end)])] of the text files in the folder"""
    found, total = [], 0
    for root, folders, files in os.walk(folder):
        folders[:] = sorted(name for name in folders if name not in SKIP)
        for name in sorted(files, key=str.lower):
            if stopped() or total >= MATCH_LIMIT:
                return found
            path = os.path.join(root, name)
            try:
                if os.path.getsize(path) > FILE_LIMIT:
                    continue
                text = read(path)[0]
            except (OSError, ValueError):
                continue
            matches = []
            for number, line in enumerate(text.split("\n"), 1):
                match = next((m for m in pattern.finditer(line) if m.end() > m.start()), None)
                if match:
                    matches.append((number, line, match.start(), match.end()))
                    total += 1
                    if total >= MATCH_LIMIT:
                        break
            if matches:
                found.append((path, matches))
    return found


class Search:
    """Search in the files of a folder, like the search view of VSCode. Calls on_open(path, line, start, end)."""

    def __init__(self, folder, options, on_open):
        self.folder = folder
        self.options = options
        self.on_open = on_open
        self.app = None  # set by the application, threads cannot use get_app()
        self.rows = []  # (path, None) for a file, (path, match) for a line
        self.index = 0
        self.message = "Enter searches"
        self._generation = 0

        self.input = TextArea(height=1, multiline=False, prompt="> ", accept_handler=self._accept,
                              focus_on_click=True)

        keys = KeyBindings()

        @keys.add("up")
        def up(event):
            if self.index == 0:
                event.app.layout.focus(self.input)
            self.index = max(self.index - 1, 0)

        @keys.add("down")
        def down(event):
            self.index = max(0, min(self.index + 1, len(self.rows) - 1))

        @keys.add("pageup")
        def page_up(event):
            self.index = max(self.index - 10, 0)

        @keys.add("pagedown")
        def page_down(event):
            self.index = max(0, min(self.index + 10, len(self.rows) - 1))

        @keys.add("enter")
        def enter(event):
            self._open(self.index)

        control = FormattedTextControl(
            self._fragments,
            focusable=True,
            key_bindings=keys,
            show_cursor=False,
            get_cursor_position=lambda: Point(0, self.index),
        )
        self.results = Window(control, always_hide_cursor=True)
        self.container = HSplit([
            Window(FormattedTextControl(" SEARCH"), height=1, style="bold"),
            self.input,
            Window(FormattedTextControl(self._options), height=3),
            Window(FormattedTextControl(lambda: " " + self.message), height=1, style="class:line"),
            self.results,
        ], width=44)

    def _options(self):
        result = []
        for name, label, key in Options.NAMES:
            def click(event, name=name):
                if event.event_type != MouseEventType.MOUSE_UP:
                    return NotImplemented
                self.options.toggle(name)
            mark = "x" if getattr(self.options, name) else " "
            result.append(("", " [%s] %-11s Alt+%s" % (mark, label, key), click))
            result.append(("", "\n"))
        return result[:-1]

    def _accept(self, buffer):
        self.run()
        return True  # the text stays in the input

    def run(self):
        self._generation += 1
        generation = self._generation
        text = self.input.text
        self.rows, self.index = [], 0
        if not text:
            self.message = "Enter searches"
            return
        try:
            pattern = self.options.pattern(text)
        except re.error as e:
            self.message = "Wrong regex: %s" % e
            return
        self.message = "Searching..."

        def work():
            found = search_folder(self.folder, pattern, lambda: generation != self._generation)
            self.app.loop.call_soon_threadsafe(self._done, generation, found)

        threading.Thread(target=work, daemon=True).start()

    def _done(self, generation, found):
        if generation != self._generation:
            return
        self.rows = []
        for path, matches in found:
            self.rows.append((path, None))
            self.rows += [(path, match) for match in matches]
        total = sum(len(matches) for path, matches in found)
        if not total:
            self.message = "No results"
        elif total >= MATCH_LIMIT:
            self.message = "First %s results" % total
        else:
            self.message = "%s results in %s files" % (total, len(found))
        self.app.invalidate()

    def _open(self, index):
        if index < len(self.rows):
            path, match = self.rows[index]
            if match is None:
                self.on_open(path, 1, 0, 0)
            else:
                number, line, start, end = match
                self.on_open(path, number, start, end)

    def _click(self, event, index):
        if event.event_type != MouseEventType.MOUSE_UP:
            return NotImplemented
        self.index = index
        get_app().layout.focus(self.results)
        self._open(index)

    def _fragments(self):
        result = []
        for i, (path, match) in enumerate(self.rows):
            if match is None:
                text, style = os.path.relpath(path, self.folder), "bold"
            else:
                text, style = "  %4s: %s" % (match[0], match[1].strip()[:200]), ""
            if i == self.index:
                style += " reverse"
            result.append((style, text.ljust(80), lambda event, i=i: self._click(event, i)))
            result.append(("", "\n"))
        return result[:-1]
