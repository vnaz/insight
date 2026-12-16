# insight

A toolkit for exploring and working with source code from Python. A small core of file and collection classes can be used on its own, or through one of several front ends: a web REPL and editor, terminal interfaces, or a shell in the browser.

Each front end has its own optional requirements, which are installed only when you first use it.

## Getting started

You need Python 3.9 or newer. The folder must be named `insight`, because it is imported as a package.

```bash
git clone https://github.com/vnaz/insight.git
python -m insight
```

Run `python -m` commands from the folder that **contains** `insight`.

To run them from any folder, add that parent folder to Python's search path with a `.pth` file. In PowerShell, from the parent folder:

```powershell
$dir = python -m site --user-site
New-Item -ItemType Directory -Force $dir | Out-Null
(Get-Location).Path | Set-Content -Encoding ascii "$dir\insight.pth"
```

## Choosing a mode

On the first run, `python -m insight` asks how you want to work and remembers the answer in `~/.insight.json`.

| Command | What you get | Installs on first use |
|---|---|---|
| `python -m insight python` | Python prompt with the core classes (default) | `pyreadline3` on Windows (optional); nothing elsewhere |
| `python -m insight http` | Web REPL, file browser and editor | nothing |
| `python -m insight ppt` | Python prompt ([ptpython](https://github.com/prompt-toolkit/ptpython)), vim and ide editors | `ptpython`, `pyvim`, asked when needed |
| `python -m insight ttk` | Terminal code editor | `pyTermTk`, `pygments` |
| `python -m insight hy` | [Hy](https://github.com/hylang/hy) prompt | `hy` |
| `python -m insight ai` | Terminal chat through [duck.ai](https://duck.ai) | [Zai-Kun/duck.ai](https://github.com/Zai-Kun/duck.ai) source (with `git`), `aiohttp` |
| `python -m insight webterm` | Your shell in the browser | `pywinpty` on Windows; nothing on Linux and macOS |

`python -m insight --setup` asks again.

You are asked before anything is installed. Without an interactive terminal, you get an `ImportError` showing the `pip` command instead.

## Core classes

```python
from insight import Folder

files = Folder("insight").files(".py")          # files with ".py" in the name
files.filter(lambda f: f.contains("import"))    # keep the files that match
files.lines("def ")                             # call a method on every file
```

| Class | Purpose |
|---|---|
| `Folder` | Finds files under a directory by name, regular expression or function |
| `File` | Reads a file as UTF-8 and searches its contents or lines |
| `List` | A list with `filter`, `map`, `group` and `sort`; attributes and calls apply to every item |
| `Dict` | A dictionary whose attributes and calls apply to every value |

## Web interface (`http`)

```bash
python -m insight http
```

Open <http://localhost:8080>. The folder you start it from is the one you browse and edit.

**REPL**

| Keys | Action |
|---|---|
| Ctrl+Enter | Run the selection, or everything |
| Alt+Enter | Run the current or selected lines |
| Ctrl+Space | Autocomplete |
| Ctrl+Left / Ctrl+Right | Previous / next run in the history |
| Alt+Left / Alt+Right | Result / Input tab |
| Ctrl+Del | Delete the shown run from the history |

Variables are kept between runs until the server stops. The history is available in code as `_history_`, a list of `(result, input)` tuples holding the last 100 runs.

**Files and editor:** browse folders, then edit and save UTF-8 text files up to 2 MB (Ctrl+S). Python files have a **Run** button that runs the editor's contents in the REPL.

> **Security:** the REPL runs any Python code with your permissions. The server listens on `localhost` only and checks a token on every POST request. Do not expose it to a network.

## Terminal editor (`ttk`)

Pick a file in the browser on the left and edit it, with syntax highlighting. The browser closes when a file opens.

| Keys | Action |
|---|---|
| Ctrl+C | Open or close the file browser |
| Alt+X | Enter a Python command (not executed yet) |
| Ctrl+S | Save |
| Ctrl+D | Exit (press twice to discard unsaved changes) |

Binary files and files that are not UTF-8 open read-only.

## Python prompt and editors (`ppt`)

```bash
python -m insight.ppt                  # ptpython prompt, or the ide editor if ptpython is not installed
python -m insight.ppt vim notes.txt    # vim editor
python -m insight.ppt ide              # ide editor
```

[ptpython](https://github.com/prompt-toolkit/ptpython) is an improved Python prompt with completion, syntax highlighting and multiline editing. It starts with `Folder`, `File`, `List` and `Dict` already available. [pyvim](https://pypi.org/project/pyvim/) is a Vim clone written in Python, `:q` exits. The `ide` is an editor of our own in the `ppt/ide/` folder, a separate project with its own requirements (`prompt_toolkit`, `pygments`), also started with `python -m insight.ppt.ide [folder|file]`. See below. ptpython and pyvim are optional: when one is needed and missing, `ppt` asks whether to install it. A refusal is remembered in `~/.insight.json`, and `python -m insight.ppt ptpython` or `vim` asks again.

The prompt prints these commands when it starts. They are written with a colon:

- `?: name` shows the documentation of a name, for example `?: Folder` or `?: Folder.sort`.
- `e: [file]` edits code in the editor (a full screen editor with Python highlighting) and runs it in the prompt. Without a file it starts with an empty temporary one. Ctrl+S saves and runs a `.py` file, Ctrl+Q cancels.
- `e: ?name` opens the file where a name is defined, at its line, without running it, for example `e: ?Folder`.
- `vim: [file]` and `ide:` start the two editors from the prompt.

### The ide

A terminal version of the VSCode layout for the current folder: a menu bar (File, Edit, View, Help), the folder tree on the left, the editor with syntax highlighting, a bottom panel with a terminal or a Python REPL, and a status line. F2 (Help, Shortcuts) opens a popup with every key for each part of the window. It scrolls and shrinks with the terminal. The keys of the actions at the top (open, save, find, copy and so on) can be changed there: select one, press Enter, then the new key (Ctrl with a letter, or a function key); R sets it back. Changed keys are saved in `~/.insight.json`. The ide has no colours of its own for the background, it uses the colours of your terminal.

| Key | Action |
|---|---|
| F1 | Command list: type to filter, Enter runs, Esc closes |
| F2 | Shortcuts: all keys, change them |
| F10 | Menu bar |
| Ctrl+N / Ctrl+O / Ctrl+S | New file / open a file / save (asks for a name for a new file; Save As is in the File menu) |
| Ctrl+Z / Ctrl+Y | Undo / redo |
| Ctrl+X / Ctrl+C / Ctrl+V / Ctrl+A | Cut / copy / paste / select all (Shift with the arrows or the mouse selects; without a selection cut and copy take the line) |
| Ctrl+F / F4 / Ctrl+G | Find in the file as you type (Enter or Down next, Up previous, Esc closes) / find next / go to line |
| F3 | Change the syntax highlighting |
| Ctrl+E | Show or hide the folder tree |
| Ctrl+B | Show or hide the list of open files (Delete closes one) |
| Ctrl+W | Close the file |
| F7 | Search in the files of the folder; Alt+R regex, Alt+C match case, Alt+W whole word (the same in Find) |
| Ctrl+T | Show or hide the terminal |
| Ctrl+R | Show or hide the Python REPL, in the same place as the terminal. Enter runs the code once it is finished (a block ends with an empty line), Alt+Enter adds a new line, Tab completes names (the `ide` variable is the editor itself, for example `ide.editor.buffer.text`) |
| Ctrl+Tab or F6 | Move between the left side, the editor and the bottom panel (many terminals send Ctrl+Tab as a plain Tab, use F6 there) |
| Ctrl+Q | Exit (asks when there are unsaved changes) |

The keys of the tree, open files, search, terminal and REPL go to that window, and hide it when the cursor is already in it.

In the folder tree use the arrows, Enter to open or fold, F5 to read the folders again. The terminal runs one command at a time in the shell (`cd` and `cls` are built in), Ctrl+C stops it, Esc goes back to the editor. Programs which ask for input or draw the screen do not work in it. Files must be UTF-8 text up to 5 MB. Colours are made for a dark terminal.

A line starting with `e:`, `vim:` or `ide:` is always taken as a command, so a Python annotation such as `e: int` is not available in this prompt.

## Shell in the browser (`webterm`)

Works on Windows, Linux and macOS. A terminal with a wide, fixed number of columns that you can scroll sideways, including by touch.

```bash
python -m insight.webterm --port 7681 --cols 200 --open
```

It runs your login shell, or PowerShell on Windows, and prints a link containing a random access token. Anyone with that link has a shell on your machine. The page loads `xterm.js` from a CDN, so the browser needs internet access.

## Hy (`hy`)

```bash
python -m insight.hy            # Hy prompt
python -m insight.hy file.hy    # run a program
```

[Hy](https://github.com/hylang/hy) is a Lisp dialect that runs on Python. The core classes are available with `(import insight [Folder])`. The `hy/` folder must not get an `__init__.py`, or it would hide the Hy package.

## AI chat (`ai`)

```bash
python -m insight.ai
```

A terminal chat using [Zai-Kun/duck.ai](https://github.com/Zai-Kun/duck.ai), an unofficial client for DuckDuckGo's AI chat. Your messages are sent to DuckDuckGo. It relies on an undocumented interface last updated in the library in October 2024, so it may not work.

## Project layout

```
__init__.py    core classes: Folder, File, List, Dict
__main__.py    start menu
deps.py        installs a front end's requirements on first use
parser/        rule-based text parser
http/          web interface
ppt/           ptpython prompt, vim editor
ppt/ide/       editor on prompt_toolkit
ttk/           pyTermTk editor
webterm/       browser terminal
hy/            runs the Hy prompt
ai/            chat through duck.ai
```

## Adding a front end

1. Create a folder with a `__main__.py`.
2. If it needs packages, declare them in its `__init__.py`:

   ```python
   from insight.deps import require

   REQUIREMENTS = {"module_to_import": "package-to-install"}

   require(__name__, REQUIREMENTS)
   ```

3. Add it to `MODES` in `__main__.py`.

Do not add an `__init__.py` to `http/` or `hy/`: it would hide the `http` or `hy` package for anything run from the project folder.
