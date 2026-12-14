"""
Runs the Void text editor, https://github.com/public-space/void (Apache 2.0).
Its source is downloaded on first use into the src folder.
"""
import os

from insight.deps import fetch, require

REPOSITORY = "https://github.com/public-space/void"
COMMIT = "7f9dd9ae589beada5ee02f970e63b2f55f404f37"  # reviewed version, change to update
REQUIREMENTS = {"_curses": "windows-curses"} if os.name == "nt" else {}

SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src", COMMIT[:7])


require(__name__, REQUIREMENTS)
fetch(__name__, REPOSITORY, COMMIT, SOURCE, "void.py")
