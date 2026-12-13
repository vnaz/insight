import os

from insight.deps import require

REQUIREMENTS = {"winpty": "pywinpty"} if os.name == "nt" else {}

require(__name__, REQUIREMENTS)
