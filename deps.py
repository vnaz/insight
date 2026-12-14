"""
Installs optional requirements on first use.
Each project declares its own as {module to import: package to install}.
"""
import importlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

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
