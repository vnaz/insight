"""
python -m insight.ppt.ide    editor with a file list, an editor pane and a status line, Ctrl+Q exits
"""
from insight.deps import require

REQUIREMENTS = {"prompt_toolkit": "prompt_toolkit", "pygments": "pygments"}

require(__name__, REQUIREMENTS)
