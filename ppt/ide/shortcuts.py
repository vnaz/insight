from prompt_toolkit.application import get_app
from prompt_toolkit.data_structures import Point
from prompt_toolkit.filters import Condition
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import ConditionalContainer, HSplit, ScrollbarMargin, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.widgets import Frame

from .dialogs import _refocus, height, width
from .keymap import ACTIONS, valid

# The keys which cannot be changed
FIXED = """\
Editor (fixed)
  Arrows         Move, they clear the selection
  Shift+arrows   Select (the mouse selects too)
  Tab, Shift+Tab Indent, unindent
  Esc            Clear the selection

Explorer
  Up, Down       Move (also PageUp, PageDown, Home, End)
  Enter          Open the file, or fold and unfold the folder
  Right, Left    Unfold the folder, fold it or go to the parent
  F5             Read the folders again
  Click          Select and open

Open files
  Up, Down       Move
  Enter, click   Show the file
  Delete         Close the file

Search in files
  Enter          Search, or open the selected result
  Down, Up       From the input to the results and back
  Alt+R, C, W    Regex, match case, whole word (also in Find)
  Esc            Back to the editor

Find in the file
  Enter, Down    Next match
  Up             Previous match
  Esc            Close

Terminal
  Enter          Run the command (cd and cls are built in)
  Up, Down       Earlier commands
  Ctrl+C         Stop the running command
  Esc            Back to the editor

Python REPL
  Enter          Run the code, or a new line while it is unfinished
  Alt+Enter      New line
  Up, Down       Move between the lines, earlier input
  Tab, Shift+Tab Complete a name, go through the list (indents at the start of a line)
  Ctrl+C         Drop the input
  Ctrl+L         Clear the screen
  Esc            Back to the editor
  ide            The ide itself, for example ide.editor.buffer.text

Menu bar
  Left, Right    Another menu
  Up, Down       Another item
  Enter          Run the item
  Esc            Close the menu

Dialogs
  Enter, Esc     Accept, cancel (Y or N for questions)"""

HELP = "Up/Down select, Enter changes the key, R resets it, Esc closes"


class Shortcuts:
    """
    Popup with all keys. The keys of the actions are changed here: select one, press Enter,
    then the new key. Ctrl+letter and the function keys can be used.
    """

    def __init__(self, keymap, on_change):
        self.keymap = keymap
        self.on_change = on_change
        self.visible = False
        self.capturing = False
        self.previous = None
        self.message = ""

        self.rows = []  # ("header", text), ("action", name) or ("text", text)
        group = None
        for name, action, label, default in ACTIONS:
            if name != group:
                group = name
                self.rows += [("text", ""), ("header", name)] if self.rows else [("header", name)]
            self.rows.append(("action", action))
        for line in FIXED.split("\n"):
            self.rows.append(("header" if line and not line.startswith(" ") else "text", line))
        self.index = self._actions()[0]

        capturing = Condition(lambda: self.capturing)
        keys = KeyBindings()
        keys.add("up", filter=~capturing)(lambda event: self._move(-1))
        keys.add("down", filter=~capturing)(lambda event: self._move(1))
        keys.add("pageup", filter=~capturing)(lambda event: self._move(-10))
        keys.add("pagedown", filter=~capturing)(lambda event: self._move(10))
        keys.add("home", filter=~capturing)(lambda event: self._jump(self._actions()[0]))
        keys.add("end", filter=~capturing)(lambda event: self._jump(self._actions()[-1]))
        keys.add("enter", filter=~capturing)(lambda event: self._ask())
        keys.add("r", filter=~capturing)(lambda event: self._reset())
        keys.add("escape", filter=~capturing)(lambda event: self.close())
        keys.add("q", filter=~capturing)(lambda event: self.close())
        keys.add("<any>", filter=capturing, eager=True)(self._capture)

        control = FormattedTextControl(
            self._fragments,
            focusable=True,
            key_bindings=keys,
            show_cursor=False,
            get_cursor_position=lambda: Point(0, self.index),
        )
        self.window = Window(
            control,
            right_margins=[ScrollbarMargin()],
            always_hide_cursor=True,
        )
        message = Window(FormattedTextControl(lambda: self.message), height=1, style="bold")
        self.container = ConditionalContainer(
            Frame(HSplit([self.window, message]), title="Shortcuts", width=width(0.8), height=height),
            filter=Condition(lambda: self.visible),
        )

    def _actions(self):
        return [i for i, row in enumerate(self.rows) if row[0] == "action"]

    def _jump(self, index):
        self.index = index

    def _move(self, step):
        actions = self._actions()
        position = actions.index(self.index) + step
        self.index = actions[max(0, min(position, len(actions) - 1))]

    def show(self):
        self.visible, self.capturing = True, False
        self.message = HELP
        self.previous = get_app().layout.current_window
        get_app().layout.focus(self.window)

    def close(self):
        if self.visible:
            self.visible = self.capturing = False
            _refocus(self.previous)

    def _ask(self):
        self.capturing = True
        action = self.rows[self.index][1]
        self.message = "%s: press the new key (Esc cancels)" % self.keymap.label(action)

    def _reset(self):
        action = self.rows[self.index][1]
        self._set(action, self.keymap.default(action))

    def _set(self, action, key):
        owner = self.keymap.owner(key, action)
        if owner:
            self.message = "Already used for: %s" % self.keymap.label(owner)
            return False
        self.keymap.set(action, key)
        self.on_change()
        self.message = HELP
        return True

    def _capture(self, event):
        key = event.key_sequence[0].key
        key = getattr(key, "value", key)
        if key == "escape":
            self.capturing, self.message = False, HELP
        elif not valid(key):
            self.message = "Use Ctrl with a letter, or a function key (Esc cancels)"
        elif self._set(self.rows[self.index][1], key):
            self.capturing = False

    def _click(self, event, i):
        if event.event_type != MouseEventType.MOUSE_UP:
            return NotImplemented
        if self.index == i and not self.capturing:
            self._ask()
        elif not self.capturing:
            self.index = i

    def _fragments(self):
        result = []
        for i, (kind, value) in enumerate(self.rows):
            if kind == "action":
                selected = i == self.index
                key = "press a key..." if selected and self.capturing else self.keymap.text(value)
                mark = " *" if self.keymap.changed(value) else ""
                text = ("  %-42s%s%s" % (self.keymap.label(value), key, mark)).ljust(70)
                style = "reverse" if selected else ""
                result.append((style, text, lambda event, i=i: self._click(event, i)))
            else:
                result.append(("bold" if kind == "header" else "", value))
            result.append(("", "\n"))
        return result[:-1]
