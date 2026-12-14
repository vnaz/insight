"""
python -m insight            start in the saved mode (asks on the first run)
python -m insight --setup    choose the mode again
python -m insight <mode>     start a mode once: python, http, ptk, ttk, webterm, void, vim, hy, ai
"""
import code
import importlib
import json
import os
import runpy
import sys

import insight
from insight.deps import missing, require

# Tab completion and history in the plain prompt, built in outside Windows
REQUIREMENTS = {"readline": "pyreadline3"} if os.name == "nt" else {}

CONFIG = os.path.join(os.path.expanduser("~"), ".insight.json")

MODES = {
    "python": "plain Python prompt with the base classes (default)",
    "http": "web interface on http://localhost:8080",
    "ptk": "terminal interface (prompt_toolkit)",
    "ttk": "terminal code viewer (pyTermTk)",
    "webterm": "shell in the browser (http://localhost:7681)",
    "void": "Void, a Vim-like terminal editor (downloaded on first use)",
    "vim": "pyvim, a Vim clone written in Python",
    "hy": "Hy prompt, a Lisp dialect of Python",
    "ai": "chat with AI models through duck.ai",
}


def load_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            config = json.load(f)
    except (OSError, ValueError):
        return {}
    return config if isinstance(config, dict) else {}


def save_config(**values):
    config = dict(load_config(), **values)
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(config, f)


def load_mode():
    mode = load_config().get("mode")
    return mode if mode in MODES else None


def offer_completion():
    """Asks once to install what Tab completion needs, the prompt works without it"""
    if not missing(REQUIREMENTS) or load_config().get("skip_completion") or not sys.stdin.isatty():
        return
    try:
        require("insight", REQUIREMENTS)
    except ImportError as e:
        print(e)
        save_config(skip_completion=True)


def ask_mode():
    names = list(MODES)
    print("How do you want to use insight?")
    for i, name in enumerate(names, 1):
        print("  %s) %-7s %s" % (i, name, MODES[name]))

    while True:
        try:
            answer = input("Choice [1]: ").strip().lower() or "1"
        except (EOFError, KeyboardInterrupt):
            print()
            return "python"
        if answer in MODES:
            return answer
        if answer in [str(i) for i in range(1, len(names) + 1)]:
            return names[int(answer) - 1]


def python_prompt():
    namespace = {name: getattr(insight, name) for name in ("Folder", "File", "List", "Dict")}

    offer_completion()
    try:
        import readline
        import rlcompleter
        readline.set_completer(rlcompleter.Completer(namespace).complete)
        readline.parse_and_bind("tab: complete")
    except ImportError:
        pass  # no completion

    code.interact(banner="insight: Folder, File, List, Dict", local=namespace, exitmsg="")


def start(mode):
    if mode == "python":
        python_prompt()
    else:
        sys.argv[1:] = []  # the front end must not parse our arguments
        runpy.run_module("insight." + mode, run_name="__main__", alter_sys=True)


def main(args):
    setup = args == ["--setup"]
    if setup:
        save_config(skip_completion=False)
    if args and not setup:
        if len(args) > 1 or args[0] not in MODES:
            sys.exit(__doc__.strip())
        mode, first_time = args[0], False
    else:
        mode = None if setup else load_mode()
        first_time = mode is None
        if first_time:
            mode = ask_mode() if sys.stdin.isatty() else "python"

    if mode != "python":
        try:
            importlib.import_module("insight." + mode)  # checks its requirements
        except ImportError as e:
            print(e)
            if args and not setup:
                sys.exit(1)
            mode, first_time = "python", False

    if first_time and sys.stdin.isatty():
        save_config(mode=mode)
        print("Saved. Change it with: python -m insight --setup")

    start(mode)


if __name__ == "__main__":
    main(sys.argv[1:])
