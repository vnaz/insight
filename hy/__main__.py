"""
python -m insight.hy             Hy prompt, https://github.com/hylang/hy
python -m insight.hy file.hy     run a Hy program

Do not add an __init__.py here: the folder would then hide the Hy package itself.
"""
import runpy
import sys

from insight.deps import require

REQUIREMENTS = {"hy": "hy"}

if __name__ == "__main__":
    try:
        require("insight.hy", REQUIREMENTS)
    except ImportError as e:
        sys.exit(str(e))
    runpy.run_module("hy", run_name="__main__", alter_sys=True)
