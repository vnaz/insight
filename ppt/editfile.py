"""
Small full screen editor for the prompt, used by the "e:" command.
It needs only what ptpython needs (prompt_toolkit and pygments).
"""
import os

from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.widgets import TextArea
from pygments.lexers.python import PythonLexer

HINT = " Ctrl+S save and finish    Ctrl+Q cancel "


def edit_file(path, line=1):
    """
    Edits a file. The cursor starts on the given line. Returns True when the
    file was saved, False when the editing was cancelled.
    """
    text, newline = "", "\n"
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
        if "\r\n" in text:
            newline = "\r\n"
        text = text.replace("\r\n", "\n")

    lexer = PygmentsLexer(PythonLexer) if path.lower().endswith((".py", ".pyw")) or not os.path.splitext(path)[1] else None
    editor = TextArea(text=text, lexer=lexer, line_numbers=True, scrollbar=True)
    editor.buffer.cursor_position = sum(len(l) + 1 for l in text.split("\n")[: line - 1])

    keys = KeyBindings()

    @keys.add("c-s")
    def save(event):
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(editor.text.replace("\n", newline))
        event.app.exit(result=True)

    @keys.add("c-q")
    def cancel(event):
        event.app.exit(result=False)

    @keys.add("tab")
    def indent(event):
        event.current_buffer.insert_text("    ")

    status = Window(height=1, content=FormattedTextControl(HINT), style="reverse")
    layout = Layout(HSplit([editor, status]), focused_element=editor)
    return Application(layout=layout, key_bindings=keys, full_screen=True, mouse_support=True).run()
