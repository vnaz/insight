import ast
import code
import io
import re
import rlcompleter
import sys
from contextlib import redirect_stderr, redirect_stdout

from prompt_toolkit.buffer import Buffer
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.layout import BufferControl, Dimension, HSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.widgets import TextArea
from pygments.lexers.python import PythonLexer

LIMIT = 200000  # characters of output which are kept


def finished(text):
    """False while the code needs more lines: an open bracket or string, or a block without an empty line after it"""
    try:
        if code.compile_command(text, "<input>", "exec") is None:
            return False
    except (SyntaxError, ValueError, OverflowError):
        return True  # running it shows the error
    last = text.split("\n")[-1]
    return not ("\n" in text and last.strip() and last[0] in " \t")


class NameCompleter(Completer):
    """The completion of the interactive Python: names, keywords and attributes"""

    def __init__(self, namespace):
        self.namespace = namespace

    def get_completions(self, document, complete_event):
        word = re.search(r"[\w.]*$", document.text_before_cursor).group()
        if not word:
            return
        completer = rlcompleter.Completer(self.namespace)
        seen = set()
        for state in range(1000):
            try:
                match = completer.complete(word, state)
            except Exception:
                return  # completing evaluates the object before the dot
            if match is None:
                return
            match = match.rstrip()
            if match not in seen:
                seen.add(match)
                yield Completion(match, start_position=-len(word), display=match.rsplit(".", 1)[-1])


class Repl:
    """
    Python prompt of the ide. The code runs in the ide itself, so `ide` is available
    to work with the editor. A long running code stops the screen, input() is not possible.
    """

    def __init__(self, namespace):
        self.console = code.InteractiveConsole(namespace)
        self.output = Buffer(read_only=True)
        self.input = TextArea(
            height=self._height,
            dont_extend_height=True,
            multiline=True,
            prompt=">>> ",
            get_line_prefix=lambda line, wrap: "... " if line else "",
            lexer=PygmentsLexer(PythonLexer),
            completer=NameCompleter(namespace),
            complete_while_typing=False,
            history=InMemoryHistory(),
            focus_on_click=True,
            style="class:terminal.input",
        )
        header = Window(
            FormattedTextControl(" PYTHON REPL  (Alt+Enter new line, Ctrl+C drops the input, Ctrl+L clears)"),
            height=1,
            style="class:terminal.header",
        )
        screen = Window(BufferControl(self.output, focusable=False), wrap_lines=True)
        self.container = HSplit([header, screen, self.input])

    def _height(self):
        lines = self.input.buffer.document.line_count
        return Dimension(min=1, preferred=min(lines, 8), max=8)

    def _write(self, text):
        text = (self.output.text + text)[-LIMIT:]
        self.output.set_document(Document(text, len(text)), bypass_readonly=True)

    def clear(self):
        self.output.set_document(Document("", 0), bypass_readonly=True)

    def complete(self, step=1):
        """Tab: indents at the start of the line, completes a name otherwise, goes through the list when it is open"""
        buffer = self.input.buffer
        if buffer.complete_state:
            buffer.complete_next() if step > 0 else buffer.complete_previous()
        elif not buffer.document.text_before_cursor.strip():
            buffer.insert_text("    ")
        else:
            buffer.start_completion(insert_common_part=True)

    def cancel(self):
        self.input.buffer.reset()

    def new_line(self):
        """A new line with the indent of the current one, one step more after a colon"""
        buffer = self.input.buffer
        line = buffer.document.current_line_before_cursor
        indent = line[:len(line) - len(line.lstrip(" "))]
        if line.rstrip().endswith(":"):
            indent += "    "
        buffer.insert_text("\n" + indent)

    def enter(self):
        """Runs the code when it is finished, starts a new line otherwise"""
        buffer = self.input.buffer
        if buffer.complete_state and buffer.complete_state.current_completion:
            buffer.complete_state = None  # Enter takes the selected completion
        elif not finished(buffer.text):
            self.new_line()
        else:
            source = buffer.text.rstrip()
            buffer.append_to_history()
            buffer.reset()
            self._run(source)

    def _execute(self, source):
        try:
            statements = ast.parse(source).body
        except (SyntaxError, ValueError, OverflowError):
            self.console.showsyntaxerror("<input>")
            return
        for i, statement in enumerate(statements):
            if i < len(statements) - 1:
                unit = compile(ast.Module([statement], []), "<input>", "exec")
            else:  # the last one prints its value, like in the interactive Python
                unit = compile(ast.Interactive([statement]), "<input>", "single")
            self.console.runcode(unit)

    def _run(self, source):
        shown = io.StringIO()
        stdin, sys.stdin = sys.stdin, io.StringIO()  # input() fails instead of waiting
        try:
            with redirect_stdout(shown), redirect_stderr(shown):
                try:
                    self._execute(source)
                except SyntaxError:  # found by compile, such as return outside of a function
                    self.console.showsyntaxerror("<input>")
        finally:
            sys.stdin = stdin
        echo = ">>> " + source.replace("\n", "\n... ") + "\n" if source else ">>> \n"
        self._write(echo + shown.getvalue())
