import re

from prompt_toolkit.application import get_app
from prompt_toolkit.filters import Condition
from prompt_toolkit.layout import ConditionalContainer, HSplit, VSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.processors import Processor, Transformation
from prompt_toolkit.layout.utils import explode_text_fragments
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.widgets import Frame, TextArea


class Highlight(Processor):
    """Marks the matches in the editor while the find box is shown"""

    def __init__(self, find):
        self.find = find

    def apply_transformation(self, ti):
        pattern = self.find.pattern() if self.find.visible else None
        if pattern is None:
            return Transformation(ti.fragments)
        fragments = explode_text_fragments(ti.fragments)
        for match in pattern.finditer(ti.document.lines[ti.lineno]):
            for i in range(match.start(), min(match.end(), len(fragments))):
                style, text, *rest = fragments[i]
                fragments[i] = (style + " class:find.match", text, *rest)
        return Transformation(fragments)


class Find:
    """Search in the shown file, like the Ctrl+F box of VSCode"""

    def __init__(self, editor, options):
        self.editor = editor
        self.options = options
        self.visible = False
        self.anchor = 0  # where the search as you type starts from
        self._cache = (None, [])

        self.input = TextArea(height=1, multiline=False, prompt="> ", accept_handler=self._accept,
                              focus_on_click=True)
        self.input.buffer.on_text_changed += lambda buffer: self.update()
        self.container = ConditionalContainer(
            Frame(
                HSplit([
                    VSplit([
                        self.input,
                        Window(FormattedTextControl(self._count), width=11),
                    ]),
                    Window(FormattedTextControl(self._options), height=1),
                ]),
                title="Find",
                width=52,
            ),
            filter=Condition(lambda: self.visible),
        )

    @property
    def text(self):
        return self.input.text

    def pattern(self):
        """Returns the compiled pattern, None for no text or a wrong regex"""
        if not self.text:
            return None
        try:
            return self.options.pattern(self.text)
        except re.error:
            return None

    def matches(self):
        pattern = self.pattern()
        if pattern is None:
            return []
        key = (self.editor.buffer.text, pattern)
        if self._cache[0] != key:
            found = [m.span() for m in pattern.finditer(key[0]) if m.end() > m.start()]
            self._cache = (key, found)
        return self._cache[1]

    def _start(self):
        buffer = self.editor.buffer
        if buffer.selection_state is None:
            return buffer.cursor_position
        return min(buffer.cursor_position, buffer.selection_state.original_cursor_position)

    def show(self):
        buffer = self.editor.buffer
        selected = ""
        if buffer.selection_state is not None:
            start, end = buffer.document.selection_range()
            selected = buffer.text[start:end + 1]
        self.anchor = self._start()
        self.visible = True
        if selected and "\n" not in selected and not self.options.regex:
            self.input.text = selected
        self.input.buffer.cursor_position = len(self.text)
        get_app().layout.focus(self.input)
        self.update()

    def close(self):
        self.visible = False
        get_app().layout.focus(self.editor.window)

    def update(self):
        """Selects the first match from the anchor, after the text or the options change"""
        if not self.visible:
            return
        matches = self.matches()
        if matches:
            self.editor.select(*next((m for m in matches if m[0] >= self.anchor), matches[0]))
        else:
            self.editor.buffer.exit_selection()

    def move(self, step):
        """Selects the next match, or the previous one for -1"""
        matches = self.matches()
        if not matches:
            return
        start = self._start()
        selected = self.editor.buffer.selection_state is not None
        if step > 0:
            found = next((m for m in matches if m[0] >= start + selected), matches[0])
        else:
            found = next((m for m in reversed(matches) if m[0] < start), matches[-1])
        self.editor.select(*found)
        self.anchor = found[0]

    def _accept(self, buffer):
        self.move(1)
        return True  # the text stays in the input

    def _count(self):
        if not self.text:
            return ""
        if self.pattern() is None:
            return " bad regex"
        matches = self.matches()
        if not matches:
            return " no results"
        start = self._start()
        index = next((i for i, m in enumerate(matches) if m[0] == start), None)
        return " %s/%s" % ("?" if index is None else index + 1, len(matches))

    def _options(self):
        result = []
        for name, label, key in LABELS:
            def click(event, name=name):
                if event.event_type != MouseEventType.MOUSE_UP:
                    return NotImplemented
                self.options.toggle(name)
                self.update()
            mark = "x" if getattr(self.options, name) else " "
            result.append(("", " [%s] %s Alt+%s" % (mark, label, key), click))
        return result


LABELS = (("case", "Aa", "C"), ("word", "Word", "W"), ("regex", ".*", "R"))
