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
| `python -m insight ptk` | Terminal interface (experimental) | `prompt_toolkit`, `pygments` |
| `python -m insight ttk` | Terminal code editor | `pyTermTk`, `pygments` |
| `python -m insight void` | [Void](https://github.com/public-space/void) text editor, in the current folder | its source (with `git`); `windows-curses` on Windows |
| `python -m insight vim` | [pyvim](https://pypi.org/project/pyvim/) editor | `pyvim` |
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

## Terminal interface (`ptk`)

An early prototype built on `prompt_toolkit`, with a list, an editor pane and a status line. Ctrl+Q exits.

## Shell in the browser (`webterm`)

Works on Windows, Linux and macOS. A terminal with a wide, fixed number of columns that you can scroll sideways, including by touch.

```bash
python -m insight.webterm --port 7681 --cols 200 --open
```

It runs your login shell, or PowerShell on Windows, and prints a link containing a random access token. Anyone with that link has a shell on your machine. The page loads `xterm.js` from a CDN, so the browser needs internet access.

## Void editor (`void`)

```bash
python -m insight.void            # start screen, files of the current folder
python -m insight.void notes.txt  # open a file
```

[Void](https://github.com/public-space/void) is a separate Apache 2.0 project with Vim-like keys. On first use it is downloaded into `void/src/`, at the commit set in `void/__init__.py`. Ctrl+F opens its file finder. Running commands in its built-in terminal (Ctrl+T) does not work on Windows.

## pyvim editor (`vim`)

```bash
python -m insight.vim notes.txt
```

[pyvim](https://pypi.org/project/pyvim/) is a Vim clone written in Python. `:q` exits.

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
ptk/          prompt_toolkit interface
ttk/           pyTermTk editor
webterm/       browser terminal
void/          downloads and runs the Void editor
vim/           runs the pyvim editor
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
