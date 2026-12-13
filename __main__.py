from . import *

def __main__():
    from platform import system

    if system() == 'Windows':
        try:
            import pyreadline3
        except ModuleNotFoundError:
            print("You can try 'python -m pip install pyreadline3' to have terminal auto-completions on windows")

__main__()