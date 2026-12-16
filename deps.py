"""
Installs optional requirements on first use.
Each project declares its own as {module to import: package to install}.
"""
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

CONFIG = os.path.join(os.path.expanduser("~"), ".insight.json")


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


def installed(module):
    spec = importlib.util.find_spec(module)
    # a folder without __init__.py (such as insight/hy) is not the package
    return spec is not None and spec.origin not in (None, "namespace")


def missing(requirements):
    """Returns packages which are needed and not installed"""
    return [package for module, package in requirements.items()
            if not installed(module)]


def require(name, requirements):
    """Asks to install missing packages of the named project, raises ImportError if they stay missing"""
    packages = missing(requirements)
    if not packages:
        return

    command = [sys.executable, "-m", "pip", "install"] + packages
    error = "%s needs: %s\nInstall with: %s" % (name, ", ".join(packages), " ".join(command))

    if sys.stdin is None or not sys.stdin.isatty():
        raise ImportError(error)

    try:
        answer = input("%s needs %s. Install now? [y/N] " % (name, ", ".join(packages)))
    except (EOFError, KeyboardInterrupt):
        answer = ""

    if answer.strip().lower() not in ("y", "yes") or subprocess.call(command) != 0:
        raise ImportError(error)

    importlib.invalidate_caches()


def optional(name, requirements, ask_again=False):
    """
    Offers to install packages which a project can work without. Returns True when
    they are installed. A refusal is remembered and not asked again, unless ask_again.
    """
    packages = missing(requirements)
    if not packages:
        return True
    declined = load_config().get("declined", [])
    if (not ask_again and set(packages) <= set(declined)) or sys.stdin is None or not sys.stdin.isatty():
        return False

    try:
        answer = input("%s can use %s. Install now? [y/N] " % (name, ", ".join(packages)))
    except (EOFError, KeyboardInterrupt):
        print()
        answer = ""

    if answer.strip().lower() in ("y", "yes") and \
            subprocess.call([sys.executable, "-m", "pip", "install"] + packages) == 0:
        importlib.invalidate_caches()
        return True

    save_config(declined=sorted(set(declined) | set(packages)))
    return False


def fetch(name, repository, commit, target, marker):
    """
    Asks to download one commit of a git repository into the target folder,
    for sources which pip cannot install. The marker is a file of the repository.
    Raises ImportError if the source stays missing.
    """
    if os.path.isfile(os.path.join(target, marker)):
        return

    error = "%s needs the source of %s (downloaded with git)" % (name, repository)
    if sys.stdin is None or not sys.stdin.isatty():
        raise ImportError(error)

    try:
        answer = input("%s needs %s. Download now? [y/N] " % (name, repository))
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        raise ImportError(error)

    os.makedirs(os.path.dirname(target), exist_ok=True)
    # downloaded aside first, so that a failed download is not taken for a complete one
    partial = tempfile.mkdtemp(dir=os.path.dirname(target))
    try:
        for command in (["init", "-q"],
                        ["fetch", "-q", "--depth", "1", repository, commit],
                        ["checkout", "-q", "FETCH_HEAD"]):
            subprocess.check_call(["git", "-C", partial] + command)
        os.rename(partial, target)
    except (OSError, subprocess.CalledProcessError) as e:
        shutil.rmtree(partial, ignore_errors=True)
        raise ImportError("%s\nDownload failed: %s" % (error, e))
