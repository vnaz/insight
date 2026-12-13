"""
Installs optional requirements on first use.
Each project declares its own as {module to import: package to install}.
"""
import importlib
import importlib.util
import subprocess
import sys

def missing(requirements):
    """Returns packages which are needed and not installed"""
    return [package for module, package in requirements.items()
            if importlib.util.find_spec(module) is None]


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
