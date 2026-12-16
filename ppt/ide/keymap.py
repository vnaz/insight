import re

from insight.deps import load_config, save_config

# (group, action, label, default key), the keys are prompt_toolkit key names
ACTIONS = [
    ("Everywhere", "commands", "Command list", "f1"),
    ("Everywhere", "shortcuts", "Shortcuts", "f2"),
    ("Everywhere", "menu", "Menu bar", "f10"),
    ("Everywhere", "new", "New file", "c-n"),
    ("Everywhere", "open", "Open a file", "c-o"),
    ("Everywhere", "save", "Save", "c-s"),
    ("Everywhere", "close", "Close the file", "c-w"),
    ("Everywhere", "exit", "Exit", "c-q"),
    ("Everywhere", "explorer", "Show or hide the explorer", "c-e"),
    ("Everywhere", "open_files", "Show or hide the open files", "c-b"),
    ("Everywhere", "search", "Show or hide the search in files", "f7"),
    ("Everywhere", "terminal", "Show or hide the terminal", "c-t"),
    ("Everywhere", "repl", "Show or hide the Python REPL", "c-r"),
    ("Everywhere", "next_panel", "Move between explorer, editor, panel", "f24"),
    ("Everywhere", "find", "Find", "c-f"),
    ("Everywhere", "find_next", "Find next", "f4"),
    ("Everywhere", "syntax", "Change syntax", "f3"),
    ("Everywhere", "goto", "Go to line", "c-g"),
    ("Editor", "select_all", "Select all", "c-a"),
    ("Editor", "copy", "Copy (the line when nothing is selected)", "c-c"),
    ("Editor", "cut", "Cut (the line when nothing is selected)", "c-x"),
    ("Editor", "paste", "Paste", "c-v"),
    ("Editor", "undo", "Undo", "c-z"),
    ("Editor", "redo", "Redo", "c-y"),
]

NAMES = {
    "c-@": "Ctrl+`", "f24": "Ctrl+Tab", "escape": "Esc", "enter": "Enter", "tab": "Tab", "backspace": "Backspace",
    "up": "Up", "down": "Down", "left": "Left", "right": "Right", "home": "Home", "end": "End",
    "pageup": "PageUp", "pagedown": "PageDown", "delete": "Delete", "insert": "Insert",
}

# Ctrl+letter (not the ones which are Tab, Enter and Backspace) and the function keys, alone or with Shift
VALID = re.compile(r"^(c-[a-gj-l n-z@\[\]\\^_]|(c-)?(s-)?f([1-9]|1[0-9]|2[0-4]))$".replace(" ", ""))


def valid(key):
    return isinstance(key, str) and VALID.match(key) is not None


def pretty(key):
    if key in NAMES:
        return NAMES[key]
    prefix = ""
    while key[:2] in ("c-", "s-") and len(key) > 2:
        prefix += "Ctrl+" if key[0] == "c" else "Shift+"
        key = key[2:]
    return prefix + NAMES.get(key, key.upper())


class Keymap:
    """Keys of the actions which can be changed, the changed ones are saved in ~/.insight.json"""

    def __init__(self):
        saved = load_config().get("ide_keys")
        saved = saved if isinstance(saved, dict) else {}
        self.keys = {}
        for group, action, label, default in ACTIONS:
            key = saved.get(action)
            self.keys[action] = key if valid(key) else default

    def key(self, action):
        return self.keys[action]

    def text(self, action):
        return pretty(self.keys[action])

    def default(self, action):
        return next(default for group, name, label, default in ACTIONS if name == action)

    def label(self, action):
        return next(label for group, name, label, default in ACTIONS if name == action)

    def changed(self, action):
        return self.keys[action] != self.default(action)

    def owner(self, key, action):
        """Returns the other action which uses the key, or None"""
        return next((name for name, used in self.keys.items() if used == key and name != action), None)

    def set(self, action, key):
        self.keys[action] = key
        save_config(ide_keys={name: used for name, used in self.keys.items() if used != self.default(name)})
