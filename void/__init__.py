"""
Runs the Void text editor, https://github.com/public-space/void (Apache 2.0).
Its source is downloaded on first use into the src folder.
"""
import os
import shutil
import subprocess
import sys
import tempfile

from insight.deps import require

REPOSITORY = "https://github.com/public-space/void"
COMMIT = "7f9dd9ae589beada5ee02f970e63b2f55f404f37"  # reviewed version, change to update
REQUIREMENTS = {"_curses": "windows-curses"} if os.name == "nt" else {}

FOLDER = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(FOLDER, "src", COMMIT[:7])


def download():
    """Asks to download the editor, raises ImportError if it stays missing"""
    if os.path.isfile(os.path.join(SOURCE, "void.py")):
        return

    error = "insight.void needs the source of %s (downloaded with git)" % REPOSITORY
    if sys.stdin is None or not sys.stdin.isatty():
        raise ImportError(error)

    try:
        answer = input("insight.void needs %s. Download now? [y/N] " % REPOSITORY)
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        raise ImportError(error)

    os.makedirs(os.path.dirname(SOURCE), exist_ok=True)
    # downloaded aside first, so that a failed download is not taken for a complete one
    partial = tempfile.mkdtemp(dir=os.path.dirname(SOURCE))
    try:
        for command in (["init", "-q"],
                        ["fetch", "-q", "--depth", "1", REPOSITORY, COMMIT],
                        ["checkout", "-q", "FETCH_HEAD"]):
            subprocess.check_call(["git", "-C", partial] + command)
        os.rename(partial, SOURCE)
    except (OSError, subprocess.CalledProcessError) as e:
        shutil.rmtree(partial, ignore_errors=True)
        raise ImportError("%s\nDownload failed: %s" % (error, e))


require(__name__, REQUIREMENTS)
download()
