import os

from prompt_toolkit.application import get_app
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.clipboard import ClipboardData
from prompt_toolkit.document import Document
from prompt_toolkit.key_binding import DynamicKeyBindings, KeyBindings
from prompt_toolkit.layout import BufferControl, DynamicContainer, NumberedMargin, ScrollbarMargin, Window
from prompt_toolkit.lexers import DynamicLexer, PygmentsLexer
from pygments.lexers import find_lexer_class, get_lexer_for_filename
from pygments.util import ClassNotFound

LIMIT = 5 * 1024 * 1024
TAB = 4


def read(path):
    """Returns (text, bom, newline), raises OSError or ValueError (with a readable message) for what cannot be edited"""
    if os.path.getsize(path) > LIMIT:
        raise ValueError("the file is larger than %s MB" % (LIMIT // 1024 // 1024))
    with open(path, "rb") as f:
        data = f.read()
    if b"\0" in data[:8192]:
        raise ValueError("binary file")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("not a UTF-8 text file")
    newline = "\r\n" if "\r\n" in text else "\n"
    return text.replace("\r\n", "\n"), data.startswith(b"\xef\xbb\xbf"), newline


class OpenFile:
    """One file of the editor, with its own text, cursor and undo history"""

    def __init__(self, keys, processors, path=None):
        text, self.bom, self.newline = read(path) if path else ("", False, "\n")
        self.path = os.path.abspath(path) if path else None
        self.modified = False
        self.lexer = None
        self.language = "Plain text"
        self.detect_language()

        self.buffer = Buffer(multiline=True, document=Document(text, 0))
        self.buffer.on_text_changed += self._changed
        control = BufferControl(
            buffer=self.buffer,
            lexer=DynamicLexer(lambda: self.lexer),
            input_processors=processors,
            key_bindings=keys,
            focus_on_click=True,
        )
        self.window = Window(
            control,
            left_margins=[NumberedMargin()],
            right_margins=[ScrollbarMargin()],
            wrap_lines=False,
        )

    def _changed(self, buffer):
        self.modified = True

    @property
    def name(self):
        return os.path.basename(self.path) if self.path else "untitled"

    def detect_language(self):
        self.lexer, self.language = None, "Plain text"
        if self.path:
            try:
                lexer = get_lexer_for_filename(self.path)
            except ClassNotFound:
                return
            self.lexer, self.language = PygmentsLexer(type(lexer)), lexer.name

    def save(self, path=None):
        """Writes the file, a new path makes it the path of the file"""
        path = os.path.abspath(path) if path else self.path
        text = self.buffer.text.replace("\n", self.newline)
        with open(path, "w", encoding="utf-8-sig" if self.bom else "utf-8", newline="") as f:
            f.write(text)
        if path != self.path:
            self.path = path
            self.detect_language()
        self.modified = False
        return path


class Editor:
    """The open files and the one which is shown. The editing commands work on the shown one."""

    def __init__(self, keymap):
        self.keymap = keymap
        self.processors = []  # applied to the text of every file, filled by the application
        self._keys = self._build_keys()
        self._old = []
        self._bindings = DynamicKeyBindings(lambda: self._keys)
        self.files = [OpenFile(self._bindings, self.processors)]
        self.current = self.files[0]
        self.container = DynamicContainer(lambda: self.current.window)

    def _build_keys(self):
        keys = KeyBindings()

        @keys.add("tab")
        def indent(event):
            column = self.buffer.document.cursor_position_col
            self.buffer.insert_text(" " * (TAB - column % TAB))

        @keys.add("s-tab")
        def unindent(event):
            buffer = self.buffer
            start = buffer.cursor_position + buffer.document.get_start_of_line_position()
            line = buffer.document.current_line
            count = min(TAB, len(line) - len(line.lstrip(" ")))
            if count:
                cursor = buffer.cursor_position
                buffer.text = buffer.text[:start] + buffer.text[start + count:]
                buffer.cursor_position = max(start, cursor - count)

        # movement clears the selection, Shift with the arrows makes it
        for name, move in (("left", "cursor_left"), ("right", "cursor_right"),
                           ("up", "cursor_up"), ("down", "cursor_down")):
            keys.add(name)(lambda event, move=move: self._move(move, False))
            keys.add("s-" + name)(lambda event, move=move: self._move(move, True))

        keys.add("escape")(lambda event: self.buffer.exit_selection())
        for action in ("select_all", "copy", "cut", "paste", "undo", "redo"):
            keys.add(self.keymap.key(action))(lambda event, action=action: getattr(self, action)())
        return keys

    def rebuild_keys(self):
        self._old.append(self._keys)  # keeps the old one alive, the cache compares ids
        self._keys = self._build_keys()

    # the shown file

    @property
    def window(self):
        return self.current.window

    @property
    def buffer(self):
        return self.current.buffer

    @property
    def path(self):
        return self.current.path

    @property
    def name(self):
        return self.current.name

    @property
    def modified(self):
        return self.current.modified

    @property
    def newline(self):
        return self.current.newline

    @property
    def language(self):
        return self.current.language

    @property
    def position(self):
        document = self.buffer.document
        return document.cursor_position_row + 1, document.cursor_position_col + 1

    def set_language(self, name):
        """Highlights as the named pygments lexer, "" is plain text, None picks it from the file name"""
        file = self.current
        if name is None:
            file.detect_language()
        elif not name:
            file.lexer, file.language = None, "Plain text"
        else:
            file.lexer, file.language = PygmentsLexer(find_lexer_class(name)), name

    # the list of files

    def open(self, path):
        """Shows the file, reads it first when it is not open yet. Raises OSError or ValueError."""
        wanted = os.path.normcase(os.path.abspath(path))
        for file in self.files:
            if file.path and os.path.normcase(file.path) == wanted:
                self.current = file
                return
        file = OpenFile(self._bindings, self.processors, path)
        first = self.files[0]
        if len(self.files) == 1 and first.path is None and not first.modified and not first.buffer.text:
            self.files = []
        self.files.append(file)
        self.current = file

    def new(self):
        self.current = OpenFile(self._bindings, self.processors)
        self.files.append(self.current)

    def close(self, file):
        index = self.files.index(file)
        self.files.remove(file)
        if not self.files:
            self.files.append(OpenFile(self._bindings, self.processors))
        if self.current is file:
            self.current = self.files[min(index, len(self.files) - 1)]

    def save(self, path=None):
        return self.current.save(path)

    # editing

    def _move(self, move, select):
        if select and self.buffer.selection_state is None:
            self.buffer.start_selection()
        elif not select:
            self.buffer.exit_selection()
        getattr(self.buffer, move)()

    def select_all(self):
        self.buffer.cursor_position = 0
        self.buffer.start_selection()
        self.buffer.cursor_position = max(len(self.buffer.text) - 1, 0)

    def copy(self):
        """Copies the selection, or the line when nothing is selected"""
        if self.buffer.selection_state is not None:
            data = self.buffer.copy_selection()
            self.buffer.exit_selection()
        else:
            data = ClipboardData(self.buffer.document.current_line + "\n")
        get_app().clipboard.set_data(data)

    def cut(self):
        if self.buffer.selection_state is not None:
            get_app().clipboard.set_data(self.buffer.cut_selection())
        else:
            self.copy()
            document = self.buffer.document
            start = self.buffer.cursor_position + document.get_start_of_line_position()
            end = start + len(document.current_line) + 1
            self.buffer.text = self.buffer.text[:start] + self.buffer.text[end:]
            self.buffer.cursor_position = start

    def paste(self):
        self.buffer.paste_clipboard_data(get_app().clipboard.get_data())

    def undo(self):
        self.buffer.undo()

    def redo(self):
        self.buffer.redo()

    def select(self, start, end):
        self.buffer.exit_selection()
        self.buffer.cursor_position = start
        self.buffer.start_selection()
        self.buffer.cursor_position = max(end - 1, start)

    def goto(self, line):
        lines = self.buffer.document.line_count
        self.buffer.exit_selection()
        self.buffer.cursor_position = self.buffer.document.translate_row_col_to_index(
            min(max(line, 1), lines) - 1, 0)
