from prompt_toolkit.layout import VSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.containers import WindowAlign


class StatusBar:
    """Line at the bottom: the file and the last message on the left, the position and the keys on the right"""

    def __init__(self, ide):
        self.ide = ide
        self.message = ""
        left = Window(FormattedTextControl(self._left), height=1)
        right = Window(
            FormattedTextControl(self._right), height=1, dont_extend_width=True, align=WindowAlign.RIGHT
        )
        self.container = VSplit([left, right], style="class:status")

    def say(self, message):
        self.message = message

    def _left(self):
        editor = self.ide.editor
        text = " %s%s " % (editor.name, " *" if editor.modified else "")
        return text + (" " + self.message if self.message else "")

    def _right(self):
        editor = self.ide.editor
        line, column = editor.position
        newline = "CRLF" if editor.newline == "\r\n" else "LF"
        return " Ln %s, Col %s   %s   %s " % (line, column, editor.language, newline)
