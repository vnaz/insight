import codecs
import os
import re
import subprocess
import sys
import threading

from prompt_toolkit.buffer import Buffer
from prompt_toolkit.document import Document
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.layout import BufferControl, HSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.widgets import TextArea

LIMIT = 200000  # characters of output which are kept
ESCAPES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")


def output_encoding():
    if os.name == "nt":
        import ctypes
        name = "cp%s" % ctypes.windll.kernel32.GetConsoleOutputCP()
        try:
            codecs.lookup(name)
            return name
        except LookupError:
            pass
    return "utf-8"


class Terminal:
    """
    Command line of the folder. Every command runs in the shell and its output is shown,
    programs which ask for input or draw the screen do not work here.
    """

    def __init__(self, folder):
        self.cwd = os.path.abspath(folder)
        self.app = None  # set by the application, threads cannot use get_app()
        self.process = None
        self._chunks = []
        self._lock = threading.Lock()

        self.output = Buffer(read_only=True)
        self.input = TextArea(
            height=1,
            multiline=False,
            prompt="$ ",
            history=InMemoryHistory(),
            accept_handler=self._accept,
            focus_on_click=True,
            style="class:terminal.input",
        )
        header = Window(
            FormattedTextControl(self._header), height=1, style="class:terminal.header"
        )
        screen = Window(BufferControl(self.output, focusable=False), wrap_lines=True)
        self.container = HSplit([header, screen, self.input])

    def _header(self):
        state = "  (running, Ctrl+C stops it)" if self.process else ""
        return " TERMINAL  %s%s" % (self.cwd, state)

    def _show(self, text):
        """Adds text to the output, from any thread"""
        with self._lock:
            self._chunks.append(text)
        self.app.loop.call_soon_threadsafe(self._flush)

    def _flush(self):
        with self._lock:
            added, self._chunks = "".join(self._chunks), []
        if not added:
            return
        text = (self.output.text + added)[-LIMIT:]
        self.output.set_document(Document(text, len(text)), bypass_readonly=True)
        self.app.invalidate()

    def clear(self):
        self.output.set_document(Document("", 0), bypass_readonly=True)

    def _accept(self, buffer):
        command = buffer.text.strip()
        buffer.append_to_history()
        self._flush_now("%s> %s\n" % (self.cwd, command))
        if command:
            self.run(command)
        return False

    def _flush_now(self, text):
        # called in the event loop, so the order of the output stays right
        with self._lock:
            self._chunks.append(text)
        self._flush()

    def run(self, command):
        if self.process:
            self._flush_now("A command is still running, Ctrl+C stops it\n")
            return
        words = command.split(None, 1)
        if words[0].lower() in ("cls", "clear"):
            self.clear()
        elif words[0].lower() == "cd":
            self._chdir(words[1] if len(words) > 1 else "")
        else:
            threading.Thread(target=self._work, args=(command,), daemon=True).start()

    def _chdir(self, argument):
        argument = argument.strip()
        if argument.lower().startswith("/d "):
            argument = argument[3:].strip()
        target = os.path.expanduser(argument.strip("\"'") or "~")
        target = os.path.abspath(os.path.join(self.cwd, target))
        if os.path.isdir(target):
            self.cwd = target
        else:
            self._flush_now("The folder does not exist: %s\n" % target)

    def _work(self, command):
        options = {}
        if os.name != "nt":
            options["start_new_session"] = True
        env = dict(os.environ, PYTHONUNBUFFERED="1", NO_COLOR="1", TERM="dumb")
        decoder = codecs.getincrementaldecoder(output_encoding())(errors="replace")
        try:
            self.process = subprocess.Popen(
                command, shell=True, cwd=self.cwd, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                **options
            )
            self.app.invalidate()
            while True:
                chunk = self.process.stdout.read1(4096)
                if not chunk:
                    break
                text = ESCAPES.sub("", decoder.decode(chunk)).replace("\r\n", "\n").replace("\r", "")
                self._show(text)
            code = self.process.wait()
            if code:
                self._show("[exit code %s]\n" % code)
        except OSError as e:
            self._show("%s\n" % e)
        finally:
            self.process = None
            self.app.invalidate()

    def stop(self):
        """Stops the running command with everything it started"""
        process = self.process
        if process is None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            import signal
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except OSError:
                pass
