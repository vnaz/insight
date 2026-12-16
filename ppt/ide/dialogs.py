from prompt_toolkit.application import get_app
from prompt_toolkit.data_structures import Point
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.layout import ConditionalContainer, Dimension, HSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.widgets import Frame, TextArea

HEIGHT = 0.8  # part of the terminal which a big popup takes


def width(part):
    """Width of a popup as a part of the terminal width"""
    def dimension():
        size = int(get_app().output.get_size().columns * part)
        return Dimension(min=min(size, 20), preferred=size, max=size)
    return dimension


def height():
    size = int(get_app().output.get_size().rows * HEIGHT)
    return Dimension(min=min(size, 5), preferred=size, max=size)


def _refocus(window):
    try:
        get_app().layout.focus(window)
    except ValueError:
        pass  # the window is not in the layout anymore


class Prompt:
    """
    One input line in a frame. It either lists commands to search in (like the F1 of VSCode)
    or asks for a text, such as a file name.
    """

    def __init__(self):
        self.visible = False
        self.title = ""
        self.prefix = ""
        self.items = []  # (label, hint, function) of the commands
        self.matches = []
        self.index = 0
        self.callback = None
        self.previous = None

        self.input = TextArea(
            height=1,
            multiline=False,
            prompt=lambda: self.prefix,
            accept_handler=self._accept,
            style="class:prompt.input",
        )
        self.input.buffer.on_text_changed += lambda buffer: self._filter()
        rows = Window(
            FormattedTextControl(self._fragments, get_cursor_position=lambda: Point(0, self.index)),
            always_hide_cursor=True,
        )
        self.container = ConditionalContainer(
            Frame(
                HSplit([self.input, ConditionalContainer(rows, filter=Condition(lambda: bool(self.items)))]),
                title=lambda: self.title,
                width=lambda: width(0.6 if self.items else 0.8 if callable(self.title) else 0.5)(),
                height=lambda: height() if self.items else None,
            ),
            filter=Condition(lambda: self.visible),
        )

    def _show(self):
        self.previous = get_app().layout.current_window
        self.visible = True
        get_app().layout.focus(self.input)

    def commands(self, title, items):
        """Lists commands, items are (label, hint, function)"""
        self.title, self.prefix, self.items, self.callback = title, "> ", items, None
        self.input.text = ""
        self._filter()
        self._show()

    def ask(self, title, text, callback):
        """Asks for a text, callback(text) gets it"""
        self.title, self.prefix, self.items, self.callback = title, "", [], callback
        self.input.text = text
        self.input.buffer.cursor_position = len(text)
        self._show()

    def close(self):
        if self.visible:
            self.visible = False
            _refocus(self.previous)

    def move(self, step):
        if self.matches:
            self.index = (self.index + step) % len(self.matches)

    def _filter(self):
        words = self.input.text.lower().split()
        self.matches = [item for item in self.items if all(word in item[0].lower() for word in words)]
        self.index = 0

    def _accept(self, buffer):
        if self.items:
            if self.matches:
                function = self.matches[self.index][2]
                self.close()
                function()
        else:
            callback, text = self.callback, self.input.text
            self.close()
            callback(text)
        return False

    def _click(self, event, i):
        if event.event_type != MouseEventType.MOUSE_UP:
            return NotImplemented
        self.index = i
        self._accept(self.input.buffer)

    def _fragments(self):
        result = []
        for i, (label, hint, function) in enumerate(self.matches):
            style = "class:prompt.selected" if i == self.index else "class:prompt.item"
            text = " %s%s " % (label.ljust(44), hint.rjust(12))
            result.append((style, text, lambda event, i=i: self._click(event, i)))
            result.append(("", "\n"))
        return result[:-1]


class Info:
    """Text in a popup, Esc or Enter closes it"""

    def __init__(self):
        self.visible = False
        self.title = ""
        self.previous = None
        self.text = TextArea(read_only=True, scrollbar=True, focusable=True)
        self.container = ConditionalContainer(
            Frame(self.text, title=lambda: self.title, width=width(0.6), height=height),
            filter=Condition(lambda: self.visible),
        )

    def show(self, title, text):
        self.title, self.visible = title, True
        self.text.buffer.set_document(Document(text, 0), bypass_readonly=True)
        self.previous = get_app().layout.current_window
        get_app().layout.focus(self.text)

    def close(self):
        if self.visible:
            self.visible = False
            _refocus(self.previous)


class Confirm:
    """Question which is answered with Y or N"""

    def __init__(self):
        self.visible = False
        self.message = ""
        self.on_yes = None
        self.container = ConditionalContainer(
            Frame(
                Window(
                    FormattedTextControl(lambda: "%s\n\n  [Y] Yes    [N] No" % self.message),
                    dont_extend_height=True,
                    wrap_lines=True,
                ),
                title="Confirm",
                width=width(0.5),
            ),
            filter=Condition(lambda: self.visible),
        )

    def ask(self, message, on_yes):
        self.message, self.on_yes, self.visible = message, on_yes, True

    def answer(self, yes):
        self.visible = False
        if yes:
            self.on_yes()
