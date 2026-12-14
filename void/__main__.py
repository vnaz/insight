"""
python -m insight.void [file]    edit in the current folder
"""
import os
import subprocess
import sys

from . import SOURCE

if __name__ == "__main__":
    # a separate process: Void imports its own top level packages (core, ui, ...)
    sys.exit(subprocess.call([sys.executable, os.path.join(SOURCE, "void.py")] + sys.argv[1:]))
