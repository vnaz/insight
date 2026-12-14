"""
python -m insight.vim [file ...]    edit with pyvim, https://pypi.org/project/pyvim/
"""
import runpy

if __name__ == "__main__":
    runpy.run_module("pyvim", run_name="__main__", alter_sys=True)
