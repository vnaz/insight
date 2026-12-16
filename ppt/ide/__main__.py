"""
python -m insight.ppt.ide [folder | file]    editor for a folder, like VSCode but in the terminal

F2 shows all keys, and changes them.
"""
import os
import sys

import insight
from prompt_toolkit import Application
from prompt_toolkit.filters import Condition, has_focus
from prompt_toolkit.input.ansi_escape_sequences import ANSI_SEQUENCES
from prompt_toolkit.key_binding import DynamicKeyBindings, KeyBindings
from prompt_toolkit.keys import Keys
from prompt_toolkit.layout import ConditionalContainer, Dimension, Float, HSplit, Layout, VSplit, Window
from prompt_toolkit.styles import Style
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.widgets import MenuContainer, MenuItem
from pygments.lexers import get_all_lexers

from .dialogs import Confirm, Info, Prompt
from .editor import Editor
from .explorer import Explorer
from .find import Find, Highlight
from .keymap import Keymap
from .openfiles import OpenFiles
from .search import Options, Search
from .status import StatusBar
from .pyconsole import Repl
from .shortcuts import Shortcuts
from .terminal import Terminal

# prompt_toolkit has no Ctrl+Tab. Terminals which tell it apart from Tab send one of these, it is read as F24.
for sequence in ("\x1b[27;5;9~", "\x1b[9;5u"):
    ANSI_SEQUENCES[sequence] = Keys.F24

CORE = ("Folder", "File", "List", "Dict")

# No background colours: the terminal keeps its own. Colours of the code are the ones of the terminal palette.
STYLE = Style.from_dict({
    "menu-bar": "fg:default bg:default reverse",
    "menu-bar.selected-item": "fg:default bg:default noreverse bold",
    "menu menu-bar.selected-item": "reverse",  # the same class marks the item in an open menu
    "menu": "fg:default bg:default",
    "menu.border": "fg:default bg:default",
    "shadow": "bg:default",
    "scrollbar.background": "bg:default",
    "scrollbar.button": "reverse",
    "scrollbar.arrow": "bg:default",
    "explorer": "",
    "explorer.selected": "reverse",
    "line": "ansibrightblack",
    "line-number": "ansibrightblack",
    "line-number.current": "bold",
    "status": "reverse",
    "find.match": "underline",
    "terminal.header": "reverse",
    "terminal.input": "bold",
    "frame.border": "bold",
    "prompt.item": "",
    "prompt.selected": "reverse",
    "completion-menu": "fg:default bg:default",
    "completion-menu.completion": "fg:default bg:default",
    "completion-menu.completion.current": "fg:default bg:default reverse",
    "pygments.keyword": "ansimagenta",
    "pygments.keyword.constant": "ansimagenta",
    "pygments.name.builtin": "ansicyan",
    "pygments.name.function": "ansiblue",
    "pygments.name.class": "ansiblue bold",
    "pygments.name.decorator": "ansiyellow",
    "pygments.name.exception": "ansired",
    "pygments.name.tag": "ansimagenta",
    "pygments.name.attribute": "ansiblue",
    "pygments.literal.string": "ansigreen",
    "pygments.literal.number": "ansiyellow",
    "pygments.comment": "ansibrightblack",
    "pygments.operator.word": "ansimagenta",
    "pygments.generic.heading": "bold",
    "pygments.generic.subheading": "bold",
    "pygments.generic.deleted": "ansired",
    "pygments.generic.inserted": "ansigreen",
    "pygments.error": "ansired",
})


class Ide:
    def __init__(self, path="."):
        path = os.path.abspath(path)
        self.folder = os.path.dirname(path) if os.path.isfile(path) else path
        self.side = "explorer"  # "explorer", "open_files", "search" or None
        self.options = Options()
        self.panel = None  # "terminal", "repl" or None

        self.keymap = Keymap()
        self.editor = Editor(self.keymap)
        self.find = Find(self.editor, self.options)
        self.editor.processors.append(Highlight(self.find))
        self.explorer = Explorer(self.folder, self.open_file)
        self.terminal = Terminal(self.folder)
        self.repl = Repl({**{name: getattr(insight, name) for name in CORE}, "ide": self})
        self.prompt = Prompt()
        self.confirm = Confirm()
        self.info = Info()
        self.keywindow = Shortcuts(self.keymap, self._keys_changed)
        self.status = StatusBar(self)
        self.open_files = OpenFiles(self.editor, self.show_file, self.close_file)
        self.search = Search(self.folder, self.options, self.open_at)
        body = HSplit([
            VSplit([
                self._side("explorer", self.explorer.window),
                self._side("open_files", self.open_files.container),
                self._side("search", self.search.container),
                self.editor.container,
            ]),
            self._panel("terminal", self.terminal.container),
            self._panel("repl", self.repl.container),
            self.status.container,
        ])

        self.menu = MenuContainer(
            body=body,
            menu_items=self._menus(),
            floats=[Float(top=1, right=2, content=self.find.container), Float(content=self.prompt.container), Float(content=self.confirm.container), Float(content=self.keywindow.container), Float(content=self.info.container),
                    Float(xcursor=True, ycursor=True, content=CompletionsMenu(max_height=10))],
        )

        self._bindings = self._build_keys()
        self._old = []
        self.app = Application(
            layout=Layout(self.menu, focused_element=self.explorer.window),
            key_bindings=DynamicKeyBindings(lambda: self._bindings),
            style=STYLE,
            include_default_pygments_style=False,
            full_screen=True,
            mouse_support=True,
        )
        self.app.ttimeoutlen = 0.1  # Escape does not wait for a longer key
        self.app.timeoutlen = 0.3  # nor long for a letter which would make it Alt+letter
        self.terminal.app = self.app
        self.search.app = self.app

        if os.path.isfile(path):
            self.open_file(path)

    def _keys_changed(self):
        """A key was changed in the shortcuts window"""
        self._old.append(self._bindings)  # keeps the old one alive, the cache compares ids
        self._bindings = self._build_keys()
        self.editor.rebuild_keys()
        self.menu.menu_items = self._menus()

    def _build_keys(self):
        keys = KeyBindings()
        free = Condition(lambda: not (self.prompt.visible or self.confirm.visible or self.keywindow.visible
                                or self.info.visible))
        reading = Condition(lambda: self.info.visible)
        prompting = Condition(lambda: self.prompt.visible)
        confirming = Condition(lambda: self.confirm.visible)
        in_terminal = has_focus(self.terminal.input.window)
        in_repl = has_focus(self.repl.input.window)
        in_menu = has_focus(self.menu.window)
        in_search = has_focus(self.search.input.window)
        in_results = has_focus(self.search.results)
        in_find = has_focus(self.find.input.window)

        actions = {
            "commands": self.commands,
            "shortcuts": self.shortcuts,
            "new": self.new_file,
            "open": self.open_dialog,
            "save": self.save,
            "exit": self.exit,
            "close": lambda: self.close_file(self.editor.current),
            "explorer": lambda: self.toggle_side("explorer"),
            "open_files": lambda: self.toggle_side("open_files"),
            "search": lambda: self.toggle_side("search"),
            "terminal": lambda: self.toggle_panel("terminal"),
            "repl": lambda: self.toggle_panel("repl"),
            "next_panel": self.next_focus,
            "find": self.find_dialog,
            "find_next": self.find_next,
            "goto": self.goto_dialog,
            "syntax": self.syntax_dialog,
        }
        for action, function in actions.items():
            keys.add(self.keymap.key(action), filter=free)(lambda event, function=function: function())

        if "f6" not in self.keymap.keys.values():  # for the terminals which send Ctrl+Tab as Tab
            keys.add("f6", filter=free)(lambda event: self.next_focus())

        @keys.add(self.keymap.key("menu"), filter=free)
        def open_menu(event):
            self.menu.selected_menu = [0]
            event.app.layout.focus(self.menu.window)

        @keys.add("escape", filter=free & in_menu)
        def close_menu(event):
            event.app.layout.focus_last()

        @keys.add("escape", filter=free & in_terminal)
        def leave_terminal(event):
            self.focus_editor()

        @keys.add("c-c", filter=free & in_terminal)
        def stop_command(event):
            self.terminal.stop()

        completing = Condition(lambda: self.repl.input.buffer.complete_state is not None)
        keys.add("enter", filter=free & in_repl)(lambda event: self.repl.enter())
        keys.add("escape", "enter", filter=free & in_repl)(lambda event: self.repl.new_line())  # Alt+Enter
        keys.add("tab", filter=free & in_repl)(lambda event: self.repl.complete())
        keys.add("s-tab", filter=free & in_repl)(lambda event: self.repl.complete(-1))
        keys.add("escape", filter=free & in_repl & completing)(
            lambda event: self.repl.input.buffer.cancel_completion())
        keys.add("escape", filter=free & in_repl & ~completing)(lambda event: self.focus_editor())

        keys.add("escape", filter=free & (in_search | in_results))(lambda event: self.focus_editor())

        @keys.add("down", filter=free & in_search)
        def to_results(event):
            if self.search.rows:
                event.app.layout.focus(self.search.results)

        for name, label, letter in Options.NAMES:
            keys.add("escape", letter.lower(), filter=free & (in_find | in_search | in_results))(
                lambda event, name=name: (self.options.toggle(name), self.find.update()))
        keys.add("escape", filter=free & in_find)(lambda event: self.find.close())
        keys.add("up", filter=free & in_find)(lambda event: self.find.move(-1))
        keys.add("down", filter=free & in_find)(lambda event: self.find.move(1))
        keys.add("c-c", filter=free & in_repl)(lambda event: self.repl.cancel())
        keys.add("c-l", filter=free & in_repl)(lambda event: self.repl.clear())

        for key in ("escape", "enter", "q"):
            keys.add(key, filter=reading, eager=True)(lambda event: self.info.close())

        @keys.add("escape", filter=prompting)  # not eager, Alt+letter starts with Escape
        def close_prompt(event):
            self.prompt.close()

        keys.add("up", filter=prompting, eager=True)(lambda event: self.prompt.move(-1))
        keys.add("down", filter=prompting, eager=True)(lambda event: self.prompt.move(1))

        for key in ("y", "Y"):
            keys.add(key, filter=confirming, eager=True)(lambda event: self.confirm.answer(True))
        for key in ("n", "N", "escape", "c-c"):
            keys.add(key, filter=confirming, eager=True)(lambda event: self.confirm.answer(False))
        return keys

    def _commands(self):
        """All commands as (menu, label, keys, function), None for a line in the menu"""
        k = self.keymap.text
        editor = self.editor
        return [
            ("File", "New", k("new"), self.new_file),
            ("File", "Open...", k("open"), self.open_dialog),
            None,
            ("File", "Save", k("save"), self.save),
            ("File", "Save As...", "", self.save_as),
            ("File", "Close", k("close"), lambda: self.close_file(editor.current)),
            None,
            ("File", "Exit", k("exit"), self.exit),
            ("Edit", "Undo", k("undo"), editor.undo),
            ("Edit", "Redo", k("redo"), editor.redo),
            None,
            ("Edit", "Cut", k("cut"), editor.cut),
            ("Edit", "Copy", k("copy"), editor.copy),
            ("Edit", "Paste", k("paste"), editor.paste),
            ("Edit", "Select All", k("select_all"), editor.select_all),
            None,
            ("Edit", "Find...", k("find"), self.find_dialog),
            ("Edit", "Find Next", k("find_next"), self.find_next),
            ("Edit", "Search in Files", k("search"), lambda: self.toggle_side("search")),
            ("Edit", "Go to Line...", k("goto"), self.goto_dialog),
            ("View", "Commands...", k("commands"), self.commands),
            None,
            ("View", "Explorer", k("explorer"), lambda: self.toggle_side("explorer")),
            ("View", "Open Files", k("open_files"), lambda: self.toggle_side("open_files")),
            ("View", "Search", k("search"), lambda: self.toggle_side("search")),
            ("View", "Terminal", k("terminal"), lambda: self.toggle_panel("terminal")),
            ("View", "Python REPL", k("repl"), lambda: self.toggle_panel("repl")),
            ("View", "Next Panel", k("next_panel"), self.next_focus),
            ("View", "Syntax...", k("syntax"), self.syntax_dialog),
            None,
            ("View", "Refresh Explorer", "F5", self.explorer.refresh),
            ("Help", "Commands...", k("commands"), self.commands),
            ("Help", "Shortcuts...", k("shortcuts"), self.shortcuts),
            ("Help", "About", "", self.about),
        ]

    def _menus(self):
        menus, line = [], False
        for command in self._commands():
            if command is None:
                line = True
                continue
            menu, label, keys, function = command
            if not menus or menus[-1].text != menu:
                menus.append(MenuItem(menu, children=[]))
            elif line:
                menus[-1].children.append(MenuItem("-", disabled=True))
            line = False
            menus[-1].children.append(MenuItem("%-24s%s" % (label, keys), handler=function))
        return menus

    def show(self, path):
        try:
            return os.path.relpath(path, self.folder)
        except ValueError:
            return path

    def say(self, message):
        self.status.say(message)

    # focus and panels

    def focus_editor(self):
        self.app.layout.focus(self.editor.window)

    def _side(self, name, container):
        """A view on the left side, one of them is shown at a time"""
        return ConditionalContainer(
            VSplit([container, Window(width=1, char="|", style="class:line")]),
            filter=Condition(lambda: self.side == name))

    def _side_focus(self, name):
        return {"explorer": self.explorer.window,
                "open_files": self.open_files.window,
                "search": self.search.input.window}[name]

    def toggle_side(self, name):
        """Shows the view and goes to it, hides it when the cursor is already there"""
        focused = [self._side_focus(name)] + ([self.search.results] if name == "search" else [])
        if self.side == name and self.app.layout.current_window in focused:
            self.side = None
            self.focus_editor()
            return
        if self.side != name and name == "open_files":
            self.open_files.show_current()
        self.side = name
        self.app.layout.focus(self._side_focus(name))

    def focus_explorer(self):
        self.side = "explorer"
        self.app.layout.focus(self.explorer.window)

    def _panel(self, name, container):
        """The bottom panel, the terminal and the REPL take the same place"""
        return ConditionalContainer(
            HSplit([Window(height=1, char="-", style="class:line"), container],
                   height=Dimension(min=4, preferred=12, max=12)),
            filter=Condition(lambda: self.panel == name))

    def toggle_panel(self, name):
        """Shows the panel and goes to it, hides it when the cursor is already there"""
        window = (self.terminal if name == "terminal" else self.repl).input.window
        if self.panel == name and self.app.layout.current_window is window:
            self.panel = None
            self.focus_editor()
            return
        self.panel = name
        self.app.layout.focus(window)

    def next_focus(self):
        order = []
        if self.side:
            order.append(self._side_focus(self.side))
        order.append(self.editor.window)
        if self.panel:
            order.append((self.terminal if self.panel == "terminal" else self.repl).input.window)
        current = self.app.layout.current_window
        index = order.index(current) if current in order else -1
        self.app.layout.focus(order[(index + 1) % len(order)])

    # commands

    def commands(self):
        items = []
        for command in self._commands():
            if command is not None and command[1] != "Commands...":
                menu, label, keys, function = command
                items.append(("%s: %s" % (menu, label), keys, function))
        items += [
            ("View: Focus Explorer", "", self.focus_explorer),
            ("View: Focus Editor", "", self.focus_editor),
            ("Terminal: Clear", "", self.terminal.clear),
            ("Terminal: Stop Command", "Ctrl+C", self.terminal.stop),
            ("REPL: Clear", "Ctrl+L", self.repl.clear),
        ]
        self.prompt.commands("Commands", items)

    def syntax_dialog(self):
        def choose(name):
            self.editor.set_language(name)
            self.focus_editor()

        names = sorted({lexer[0] for lexer in get_all_lexers()}, key=str.lower)
        items = [("Auto (from the file name)", "", lambda: choose(None)),
                 ("Plain text", "", lambda: choose(""))]
        items += [(name, "", lambda name=name: choose(name)) for name in names]
        self.prompt.commands("Syntax (now: %s)" % self.editor.language, items)

    def open_dialog(self):
        self.prompt.ask("Open file (from %s)" % os.path.basename(self.folder), "", self._open_text)

    def _path(self, text):
        return os.path.abspath(os.path.join(self.folder, os.path.expanduser(text.strip().strip("\"'"))))

    def _open_text(self, text):
        if not text.strip():
            return
        path = self._path(text)
        if os.path.isdir(path):
            self.say("%s is a folder" % self.show(path))
        elif not os.path.isfile(path):
            self.say("%s does not exist" % self.show(path))
        else:
            self.open_file(path)

    def open_file(self, path):
        try:
            self.editor.open(path)
        except (OSError, ValueError) as e:
            self.say("Cannot open %s: %s" % (self.show(path), e))
            return False
        self.say("")
        self.explorer.select(os.path.abspath(path))
        self.focus_editor()
        return True

    def open_at(self, path, line, start, end):
        """Opens the file and selects the part of the line, for a result of the search"""
        if self.open_file(path):
            self.editor.goto(line)
            if end > start:
                offset = self.editor.buffer.cursor_position
                self.editor.select(offset + start, offset + end)

    def show_file(self, file):
        self.editor.current = file
        self.say("")
        self.focus_editor()

    def close_file(self, file):
        def close():
            focused = self.app.layout.has_focus(file.window)
            self.editor.close(file)
            if focused:
                self.focus_editor()

        if file.modified:
            self.confirm.ask("%s has unsaved changes. Close it anyway?" % file.name, close)
        else:
            close()

    def save(self):
        if self.editor.path:
            self._save(None)
        else:
            self.save_as()

    def save_as(self):
        self.prompt.ask("Save as (from %s)" % os.path.basename(self.folder), "", self._save_as)

    def new_file(self):
        self.editor.new()
        self.say("")
        self.focus_editor()

    def find_dialog(self):
        self.find.show()

    def find_next(self):
        if self.find.text:
            self.find.move(1)
        else:
            self.find.show()

    def goto_dialog(self):
        self.prompt.ask("Go to line (1-%s)" % self.editor.buffer.document.line_count, "", self._goto)

    def _goto(self, text):
        if text.strip().isdigit():
            self.editor.goto(int(text))
            self.focus_editor()
        elif text.strip():
            self.say("Not a line number: %s" % text.strip())

    def shortcuts(self):
        self.keywindow.show()

    def about(self):
        k = self.keymap.text
        self.info.show("Help", "\n".join([
            "insight ide",
            "",
            "Editor for a folder in the terminal: the folder tree on the left, the file in the",
            "middle, a terminal or a Python REPL at the bottom.",
            "",
            "  %-10s Commands, type to find one" % k("commands"),
            "  %-10s All keys, and changing them" % k("shortcuts"),
            "  %-10s Syntax highlighting" % k("syntax"),
            "  %-10s Menu bar" % k("menu"),
            "",
            "Folder: %s" % self.folder,
            "Changed keys are saved in ~/.insight.json",
            "",
            "Esc or Enter closes this window.",
        ]))

    def _save_as(self, text):
        if not text.strip():
            return
        path = self._path(text)
        if os.path.exists(path):
            self.confirm.ask("%s exists. Overwrite it?" % self.show(path), lambda: self._save(path))
        else:
            self._save(path)

    def _save(self, path):
        try:
            saved = self.editor.save(path)
        except OSError as e:
            self.say("Cannot save: %s" % e)
            return
        self.say("Saved %s" % self.show(saved))
        self.explorer.refresh()

    def exit(self):
        unsaved = [file.name for file in self.editor.files if file.modified]
        if unsaved:
            self.confirm.ask("Unsaved changes in %s. Exit anyway?" % ", ".join(unsaved), self.app.exit)
        else:
            self.app.exit()

    def run(self):
        try:
            self.app.run()
        finally:
            self.terminal.stop()


def main(args):
    target = args[0] if args else "."
    if not os.path.exists(target):
        sys.exit("No such file or folder: %s" % target)
    Ide(target).run()


if __name__ == "__main__":
    main(sys.argv[1:])
