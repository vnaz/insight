"""
Chat with AI models through duck.ai, using https://github.com/Zai-Kun/duck.ai
Its source is downloaded on first use into the src folder.
"""
import os
import sys

from insight.deps import fetch, require

REPOSITORY = "https://github.com/Zai-Kun/duck.ai"
COMMIT = "21a3c252d41bfc26639375886bf198446ffb9423"  # reviewed version, change to update
REQUIREMENTS = {"aiohttp": "aiohttp"}

SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src", COMMIT[:7])

require(__name__, REQUIREMENTS)
fetch(__name__, REPOSITORY, COMMIT, SOURCE, "duck_ai/__init__.py")
sys.path.append(SOURCE)  # makes duck_ai importable
