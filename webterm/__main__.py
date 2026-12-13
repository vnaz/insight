#!/usr/bin/env python3
"""webterm - a terminal in the browser with horizontal (finger) scrolling.

Stdlib only, except pywinpty on Windows. The shell runs in a PTY with a fixed, wide column count
(lines are NOT wrapped to the screen width); the page lets you pan
left/right with your finger like any wide web page, and scroll the
scrollback vertically as usual.

    python -m insight.webterm [--port 7681] [--cols 200] [-- command args...]

(run from the folder that contains the insight package)

Then open the printed URL (it contains a random access token).
"""
import argparse
import base64
import codecs
import os
import queue
import secrets
import shutil
import subprocess
import sys
import struct
import threading
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

if os.name == "nt":
    import winpty
else:
    import fcntl
    import pwd
    import pty
    import termios

SCROLLBACK_BYTES = 512 * 1024  # output replayed when the page (re)connects
FOLDER = os.path.dirname(os.path.abspath(__file__))
STATIC = {"/webterm.css": "text/css", "/webterm.js": "text/javascript"}  # served next to the page


class UnixPty:
    """Command running in a Unix pseudo terminal"""

    def __init__(self, argv, env, cols, rows):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:  # child
            try:
                os.execvpe(argv[0], argv, env)
            finally:
                os._exit(127)
        self.resize(cols, rows)

    def read(self):
        """Returns next output bytes, b"" once the command has finished"""
        try:
            return os.read(self.fd, 65536)
        except OSError:  # EIO once the child exits
            return b""

    def write(self, data):
        while data:
            data = data[os.write(self.fd, data):]

    def resize(self, cols, rows):
        # The kernel sends SIGWINCH to the foreground process group.
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def close(self):
        os.close(self.fd)
        os.waitpid(self.pid, 0)


class WindowsPty:
    """Command running in a Windows pseudo console (pywinpty)"""

    def __init__(self, argv, env, cols, rows):
        self.process = winpty.PtyProcess.spawn(argv, env=env, dimensions=(rows, cols))
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def read(self):
        try:
            return self.process.read(65536).encode("utf-8")
        except (EOFError, OSError):
            return b""

    def write(self, data):
        self.process.write(self.decoder.decode(data))

    def resize(self, cols, rows):
        self.process.setwinsize(rows, cols)

    def close(self):
        self.process.close(force=True)


class Session:
    """One shell in a PTY, shared by every open tab."""

    def __init__(self, argv, cols, rows=40):
        self.argv = argv
        self.cols, self.rows = cols, rows
        self.lock = threading.Lock()
        self.subs = set()
        self.buf = bytearray()
        self.pty = None

    def ensure_running(self):
        with self.lock:
            if self.pty is not None:
                return
            env = dict(os.environ, TERM="xterm-256color", COLORTERM="truecolor")
            backend = WindowsPty if os.name == "nt" else UnixPty
            self.pty = backend(self.argv, env, self.cols, self.rows)
            self.buf.clear()
            threading.Thread(target=self._reader, args=(self.pty,), daemon=True).start()

    def _reader(self, terminal):
        while data := terminal.read():
            with self.lock:
                self.buf += data
                if len(self.buf) > SCROLLBACK_BYTES:
                    del self.buf[: len(self.buf) - SCROLLBACK_BYTES]
                for q in self.subs:
                    q.put(("out", data))
        try:
            terminal.close()
        except OSError:
            pass
        with self.lock:
            self.pty = None
            for q in self.subs:
                q.put(("exit", b""))

    def subscribe(self):
        q = queue.Queue()
        with self.lock:
            if self.buf:
                q.put(("out", bytes(self.buf)))
            self.subs.add(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            self.subs.discard(q)

    def write(self, data):
        terminal = self.pty
        if terminal is not None:
            terminal.write(data)

    def resize(self, cols, rows):
        self.cols = max(20, min(int(cols), 2000))
        self.rows = max(5, min(int(rows), 500))
        with self.lock:
            if self.pty is not None:
                self.pty.resize(self.cols, self.rows)


def make_handler(session, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _authorized(self):
            t = parse_qs(urlsplit(self.path).query).get("t", [""])[0]
            if secrets.compare_digest(t, token):
                return True
            self.send_error(403, "bad or missing token")
            return False

        def _file(self, name, content_type, replace=None):
            # read on every request, so edits to the page files show up on reload
            with open(os.path.join(FOLDER, name), encoding="utf-8") as f:
                text = f.read()
            for old, new in (replace or {}).items():
                text = text.replace(old, new)
            body = text.encode()
            self.send_response(200)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            # the page's static code needs no token (it holds nothing secret)
            if path in STATIC:
                return self._file(path[1:], STATIC[path])
            if not self._authorized():
                return
            if path == "/":
                self._file("webterm.html", "text/html", {"@cols": str(session.cols)})
            elif path == "/events":
                self._events()
            else:
                self.send_error(404)

        def _events(self):
            session.ensure_running()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            q = session.subscribe()
            try:
                while True:
                    try:
                        kind, data = q.get(timeout=15)
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        continue
                    if kind == "out":  # coalesce whatever else is queued
                        chunks = [data]
                        try:
                            while True:
                                k, d = q.get_nowait()
                                if k != "out":
                                    q.put((k, d))
                                    break
                                chunks.append(d)
                        except queue.Empty:
                            pass
                        msg = b"data: " + base64.b64encode(b"".join(chunks)) + b"\n\n"
                    else:
                        msg = b"event: exit\ndata: \n\n"
                    self.wfile.write(msg)
                    self.wfile.flush()
                    if kind == "exit":
                        break
            except OSError:  # browser went away
                pass
            finally:
                session.unsubscribe(q)

        def do_POST(self):
            path = urlsplit(self.path).path
            if not self._authorized():
                return
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if path == "/input":
                session.write(body)
            elif path == "/resize":
                d = json.loads(body)
                session.resize(d["cols"], d["rows"])
            else:
                self.send_error(404)
                return
            self.send_response(204)
            self.end_headers()

    return Handler


def link(url):
    "URL as a clickable terminal hyperlink (OSC 8) when printing to a terminal"
    if not sys.stdout.isatty():
        return url
    return f"\033]8;;{url}\033\\{url}\033]8;;\033\\"


def open_url(url):
    "Open url in the browser: Android's via termux-open-url (works inside proot too), else the desktop default"
    opener = shutil.which("termux-open-url")
    if opener:
        subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        webbrowser.open(url)


def login_shell():
    """$SHELL, else the shell from the passwd entry (e.g. when started from a
    service / proot without $SHELL), else /bin/sh."""
    shell = os.environ.get("SHELL")
    if not shell:
        try:
            shell = pwd.getpwuid(os.getuid()).pw_shell
        except KeyError:
            pass
    return shell or "/bin/sh"


def default_command():
    if os.name == "nt":
        return [shutil.which("pwsh") or shutil.which("powershell") or os.environ["COMSPEC"]]
    return [login_shell(), "-l"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7681)
    ap.add_argument("--cols", type=int, default=200, help="initial terminal width (changeable in the page)")
    ap.add_argument("-o", "--open", action="store_true", help="open the page in the browser on start")
    ap.add_argument("command", nargs="*", help="command to run (default: your login shell, PowerShell on Windows)")
    args = ap.parse_args()

    argv = args.command or default_command()
    token = secrets.token_urlsafe(16)
    session = Session(argv, args.cols)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(session, token))
    server.daemon_threads = True
    url = f"http://{'localhost' if args.host == '127.0.0.1' else args.host}:{args.port}/?t={token}"
    print(link(url), flush=True)
    if args.open:
        open_url(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
