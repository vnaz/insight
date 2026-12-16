"""
python -m insight.ppt             Python prompt (ptpython) with the core classes, or the ide editor without ptpython
python -m insight.ppt vim [file ...]    vim editor (pyvim)
python -m insight.ppt ide [folder|file]    ide editor
python -m insight.ppt ptpython          ptpython prompt, asks again to install it after a refusal

ptpython and pyvim are optional, they are offered for installation when needed.

Magic syntax in the prompt:
    ?: name       shows the documentation of a name, like help()
    e: [file]     edits a file (a temporary one without a name) in the editor, Ctrl+S saves
                  and runs it in the prompt, Ctrl+Q cancels
    e: ?name      opens the file where the name is defined, at its line
    vim: [file]   starts the vim editor
    ide: [path]   starts the ide editor
"""
import inspect
import os
import pydoc
import re
import runpy
import shlex
import sys
import tempfile
import traceback

import insight

COMMAND = re.compile(r"^(?P<name>e|vim|ide):\s*(?P<arg>.*)$")

HELP = """\
insight: Folder, File, List, Dict
  ?: name      documentation of a name, for example ?: Folder
  e: [file]    edit a file or new code in the editor and run it (Ctrl+S saves, Ctrl+Q cancels)
  e: ?name     open the file where a name is defined, for example e: ?Folder
  vim: [file]  vim editor        ide: [path]  ide editor
"""


def symbol(text):
    """Returns the expression of a "?: name" line, or None for other input."""
    text = text.strip()
    if "\n" in text or not text.startswith("?:"):
        return None
    return text[2:].strip() or None


def command(text):
    """
    Returns (name, argument) for a "e:", "vim:" or "ide:" line, the argument is ""
    when there is none. Returns None for other input.
    """
    match = COMMAND.match(text.strip())
    if match is None:
        return None
    return match.group("name"), match.group("arg").strip()


def source_of(expression, globals_, locals_):
    """Returns (file, line) where the value of the expression is defined, or None."""
    try:
        value = eval(expression, globals_, locals_)
        if not (inspect.ismodule(value) or inspect.isclass(value) or inspect.isroutine(value)):
            value = type(value)
        path = inspect.getsourcefile(value)
        line = 1 if inspect.ismodule(value) else inspect.getsourcelines(value)[1]
    except Exception as e:
        print("No source file for %s (%s)" % (expression, e))
        return None
    return path, max(line, 1)


def run_vim(args):
    """Starts pyvim, offers to install it first."""
    from insight.deps import optional

    if not optional("vim", {"pyvim": "pyvim"}, ask_again=True):
        print("vim needs pyvim: %s -m pip install pyvim" % sys.executable)
        return
    saved = sys.argv
    sys.argv = ["pyvim"] + args
    try:
        runpy.run_module("pyvim", run_name="__main__", alter_sys=True)
    except SystemExit:
        pass  # :q
    finally:
        sys.argv = saved


def run_ide(args=()):
    """Starts the ide editor, its libraries are required."""
    saved = sys.argv
    sys.argv = ["ide"] + list(args)
    try:
        runpy.run_module("insight.ppt.ide", run_name="__main__", alter_sys=True)  # checks its requirements
    except ImportError as e:
        print(e)
    finally:
        sys.argv = saved


def run_edit(path, globals_, locals_):
    """Edits the file (a new temporary one if None), then runs it when it is Python code."""
    from .editfile import edit_file

    line = 1
    run = True
    if path is not None and path.startswith("?"):
        found = source_of(path[1:].strip(), globals_, locals_)
        if found is None:
            return
        path, line = found
        run = False  # it is a source file of the program, do not run it again
    temporary = path is None
    if temporary:
        handle, path = tempfile.mkstemp(suffix=".py", prefix="insight_")
        os.close(handle)
    try:
        if not edit_file(path, line):
            print("Editing cancelled")
            return
        if not run or not path.lower().endswith((".py", ".pyw")):
            print("Saved", path)
            return
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            code = f.read()
        print("Running", "the edited code" if temporary else path)
        try:
            exec(compile(code, path, "exec"), globals_, locals_)
        except Exception:
            traceback.print_exc()
    finally:
        if temporary:
            os.remove(path)


def show_doc(expression, namespace, local):
    try:
        value = eval(expression, namespace, local)
    except Exception as e:
        print("%s: %s" % (type(e).__name__, e))
        return
    print(pydoc.render_doc(value, renderer=pydoc.plaintext))


def run_magic(repl, line):
    """Runs a "?:", "e:", "vim:" or "ide:" line. Returns False for any other input."""
    expression = symbol(line)
    if expression is not None:
        show_doc(expression, repl.get_globals(), repl.get_locals())
        return True
    found = command(line)
    if found is None:
        return False
    name, arg = found
    if name == "e":
        run_edit(arg.strip("\"'") or None, repl.get_globals(), repl.get_locals())
    elif name == "vim":
        run_vim(shlex.split(arg))
    else:
        run_ide(shlex.split(arg))
    return True


def enable_magic():
    """Teaches ptpython to accept and run the magic lines."""
    from ptpython.repl import PythonRepl
    from ptpython.validator import PythonValidator

    validate = PythonValidator.validate
    eval_sync = PythonRepl.eval
    eval_async = PythonRepl.eval_async

    def validate_magic(self, document):
        if symbol(document.text) is None and command(document.text) is None:
            validate(self, document)

    def eval_magic_sync(self, line):
        if run_magic(self, line):
            return None
        return eval_sync(self, line)

    async def eval_magic(self, line):
        if run_magic(self, line):
            return None
        return await eval_async(self, line)

    PythonValidator.validate = validate_magic
    PythonRepl.eval = eval_magic_sync
    PythonRepl.eval_async = eval_magic


def prompt():
    from ptpython.repl import embed

    enable_magic()
    namespace = {name: getattr(insight, name) for name in ("Folder", "File", "List", "Dict")}
    print(HELP)

    def configure(repl):
        repl.confirm_exit = False  # Ctrl+D exits without asking

    embed(globals=namespace, locals=namespace, history_filename=None, configure=configure)


def main(args):
    from insight.deps import optional

    if args and args[0] == "vim":
        run_vim(args[1:])
    elif args and args[0] == "ide":
        run_ide(args[1:])
    elif args == ["ptpython"]:
        if optional("ppt", {"ptpython": "ptpython"}, ask_again=True):
            prompt()
        else:
            print("ptpython is not installed")
    elif args:
        sys.exit(__doc__.strip())
    elif optional("ppt", {"ptpython": "ptpython"}):
        prompt()
    else:
        print("ptpython is not installed, starting the ide editor")
        run_ide()


if __name__ == "__main__":
    main(sys.argv[1:])
