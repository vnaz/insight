from . import *

def __main__():
    from platform import system

    if system() == 'Windows':
        try:
            import pyreadline3
        except ModuleNotFoundError:
            print("You can try 'python -m pip readline3' to have terminal auto-cmpletions on windows")

__main__()