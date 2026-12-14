import sys, io, os, re, html, ast, json, shutil, secrets, textwrap, traceback, pkgutil, rlcompleter

from insight import *
from string import Template
from http.server import SimpleHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, urlsplit, parse_qs, quote, unquote
from codeop import CommandCompiler

class WebServer(SimpleHTTPRequestHandler):
    server = None
    folder = os.path.dirname(__file__)
    handlers = {}
    post = {}
    token = secrets.token_urlsafe(16)  # required by every POST
    max_edit = 2 * 1024 * 1024
    max_history = 100
    compile = CommandCompiler()
    # variables of the REPL, kept between runs; __name__ lets run files start their main block
    namespace = dict(globals(), __name__='__main__')


    @staticmethod
    def is_expression(src):
        "Checks if the argument code is expression"
        try:
            node = ast.parse(src, mode="exec")
        except SyntaxError as e:
            raise e
            # return False
        # If module.body has exactly one Expr node and no other nodes, it's an expression
        body = node.body
        return len(body) == 1 and isinstance(body[0], ast.Expr)


    def log(self, message, level='debug'):
        "Internal logging"
        pass
        #print(message)


    def copyfile(self, src, dst, replace={}, transform = None, buffer=1024, encoding='utf-8'):
        "Copies src stream to HTTP response stream, allows functional transformation and direct replace of source text"
        while data := src.read(buffer).decode(encoding):
            if callable(transform):
                data = transform(data)
            for x in replace:
                data = str.replace(data, x, replace[x])
            dst.write(data.encode(encoding))


    def write(self, data):
        "Writes givet string/binary data to response"
        if not isinstance(data, bytes):
            data = str(data).encode('utf-8')
        self.wfile.write(data)


    def read_text(self, path):
        "Returns contents of a file the editor can safely save back, None for binary or large files"
        if os.path.getsize(path) > self.max_edit:
            return None
        with open(path, 'rb') as f:
            data = f.read()
        if b'\0' in data:
            return None
        try:
            return data.decode('utf-8')
        except UnicodeDecodeError:
            return None


    def save_text(self, path, text):
        "Writes editor contents to the file, keeping its line endings"
        root = os.path.realpath('.')
        if os.path.commonpath([root, os.path.realpath(path)]) != root:
            raise PermissionError("only files inside %s can be saved" % root)
        old = self.read_text(path) if os.path.isfile(path) else ''
        if old is None:
            raise ValueError("not a text file")
        text = text.replace('\r\n', '\n')  # browsers submit CRLF
        if '\r\n' in old:
            text = text.replace('\n', '\r\n')
        with open(path, 'wb') as f:
            f.write(text.encode('utf-8'))


    def handler_edit(self):
        "Edit file handler"
        path = self.local_path('/edit')
        status = ''
        if self.command == 'POST':
            try:
                self.save_text(path, self.post.get('code', [''])[0])
                status = 'Saved'
            except (OSError, ValueError) as e:
                status = 'Not saved: %s' % e

        data = ''
        if os.path.isfile(path):
            data = self.read_text(path)
            if data is None:
                return self.send_error(415, "Not a text file")

        with open('%s/edit.html' % self.folder, 'r', encoding='utf-8') as f:
            page = f.read()
        values = {
            'token': self.token,
            'path': html.escape(path),
            'status': html.escape(status),
            'run': '' if path.lower().endswith(('.py', '.pyw')) else 'hidden',
            # the HTML parser drops one newline right after <textarea>
            'file': '\n' + html.escape(data),
        }
        page = re.sub('@(token|path|status|file|run)', lambda m: values[m.group(1)], page)

        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        self.write(page)
    handlers['/edit'] = handler_edit


    def history(self):
        "The _history_ variable of the REPL: list of (result, input), oldest first"
        if not isinstance(self.namespace.get('_history_'), list):
            self.namespace['_history_'] = []
        return self.namespace['_history_']


    def execute(self, source):
        "Runs the code, returns everything it printed (HTML) or the traceback"
        self.namespace['self'] = self
        buffer = io.BytesIO()
        stdout = sys.stdout
        sys.stdout = io.TextIOWrapper(buffer, encoding='utf-8', newline='\n', write_through=True)
        try:
            if (self.is_expression(source)):
                result = eval(source, self.namespace)
                if result is not None:
                    print(result)
            else:
                exec(source, self.namespace)
        except Exception:
            print(html.escape(traceback.format_exc()))
        finally:
            sys.stdout.flush()
            output = buffer.getvalue().decode('utf-8', 'replace')
            sys.stdout = stdout
        return output


    def delete_history(self, index):
        "Removes one item of _history_"
        history = self.history()
        if index.isdigit() and int(index) < len(history):
            del history[int(index)]
            self.send_response(204)
            self.end_headers()
        else:
            self.send_error(404, "No such history item")


    def handler_repl(self):
        "REPL page handler"
        self.log("handler_repl")
        if 'delete' in self.post:
            return self.delete_history(self.post['delete'][0])

        code = self.post.get('code', [''])[0]
        # "run" holds the selected part when only that has to be executed
        source = textwrap.dedent(self.post.get('run', [code])[0].replace('\r\n', '\n'))
        self.history()
        if source.strip():
            result = self.execute(source)
            history = self.history()  # the code may have changed it
            history.append((result, source))
            del history[:-self.max_history]

        with open('%s/repl.html' % self.folder, 'r', encoding='utf-8') as f:
            page = f.read()
        values = {
            'token': self.token,
            'code': html.escape(code),
            # "<" is escaped so the data cannot close its <script> element
            'history': json.dumps(self.history(), default=str).replace('<', '\\u003c'),
        }

        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        # one pass, so placeholders inside the code (decorators like @code) stay as they are
        self.write(re.sub('@(token|code|history)', lambda m: values[m.group(1)], page))
    handlers['/repl'] = handler_repl


    def completions(self, line):
        "What completion offers at the end of the line, as in the Python interpreter"
        module = re.match(r'\s*(?:import|from)\s+(\w*)$', line)
        if module:
            names = set(sys.builtin_module_names)
            names.update(m.name for m in pkgutil.iter_modules())
            return sorted(n for n in names if n.startswith(module.group(1)))

        word = re.search(r'[\w.]*$', line).group()
        if not word:
            return []
        completer = rlcompleter.Completer(self.namespace)
        matches = []
        while (match := completer.complete(word, len(matches))) is not None:
            matches.append(match)
        # the editor replaces only the part after the last dot
        return [m[word.rfind('.') + 1:] for m in matches]


    def handler_complete(self):
        "Autocompletion of the REPL, answers with a JSON list"
        # completion evaluates attributes, so only POST, which has its token checked
        if self.command != 'POST':
            return self.send_error(405)
        body = json.dumps(self.completions(self.post.get('line', [''])[0])).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.write(body)
    handlers['/complete'] = handler_complete


    def local_path(self, prefix):
        "Translates request URL to a path: /~ is the server's own folder, the rest is the current one"
        path = unquote(urlsplit(self.path).path)
        if path == prefix or path.startswith(prefix + '/'):
            path = path[len(prefix):]
        if path.startswith('/~'):
            return os.path.join(self.folder, path[2:].lstrip('/'))
        return ".%s" % (path or '/')


    def list_folder(self, path):
        "Writes folder contents as HTML page"
        base = path[1:].strip('/')
        rows = []
        if base:
            parent = base.rpartition('/')[0]
            rows.append('<li class="dir"><a href="/fs/%s">..</a></li>' % quote(parent))

        with os.scandir(path) as entries:
            entries = sorted(entries, key=lambda e: (not e.is_dir(), e.name.lower()))

        for entry in entries:
            url = quote(("%s/%s" % (base, entry.name)).lstrip('/'))
            name = html.escape(entry.name)
            if entry.is_dir():
                rows.append('<li class="dir"><a href="/fs/%s">%s/</a></li>' % (url, name))
            else:
                text = self.read_text(entry.path) is not None
                button = '<a class="raw" href="/edit/%s">edit</a>' % url if text else ''
                rows.append('<li><a href="/%s/%s">%s</a><span>%s bytes</span>%s<a class="raw" href="/fs/%s">raw</a></li>'
                            % ('edit' if text else 'fs', url, name, format(entry.stat().st_size, ','), button, url))

        with open('%s/fs.html' % self.folder, 'r', encoding='utf-8') as f:
            page = f.read()
        page = page.replace('@path', html.escape('/' + base)).replace('@rows', '\n'.join(rows))

        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        self.write(page)


    def handler_fs(self):
        "Filesystem file/folder handler"
        path = self.local_path('/fs')

        self.log("handler_fs %s" % path)
        if os.path.isdir(path):
            self.list_folder(path)
        elif os.path.isfile(path):
            self.send_response(200)
            self.send_header('Content-type', self.guess_type(path))
            self.end_headers()
            with open(path, 'rb') as f:
                shutil.copyfileobj(f, self.wfile)
        else:
            self.send_error(404)
    handlers['/fs'] = handler_fs


    def handler_default(self):
        "Homepage handler" 
        self.log("handler_home")
        if self.path in ('', '/'):
            self.handler_repl()
        else:
            self.handler_fs()


    def handle_request(self):
        "Base request handler"
        # a foreign host name means another site is pointing its domain at this server
        if self.server.server_address[0] == '127.0.0.1' and \
                urlsplit('//' + self.headers.get('Host', '')).hostname not in ('localhost', '127.0.0.1'):
            return self.send_error(403, "Unknown host")
        try:
            for handler in self.handlers:
                if self.path.startswith(handler):
                    return self.handlers[handler](self)
            self.handler_default()
        except Exception:
            import traceback
            self.wfile.write(("<pre>\n%s\n</pre>" % traceback.format_exc()).encode('utf-8'))


    def do_POST(self):
        "POST request base handler"
        self.log("do_POST: %s" % self.path)

        nbytes = int(self.headers.get('content-length'))
        self.post = parse_qs(self.rfile.read(nbytes).decode('utf-8'), keep_blank_values=True)
        if not secrets.compare_digest(self.post.get('token', [''])[0].encode(), self.token.encode()):
            return self.send_error(403, "Reload the page and try again")

        # from email.parser import BytesParser
        # msg = BytesParser(policy=default).parsebytes(b"Content-Type: " + content_type_header.encode() + b"\r\n\r\n" + raw_bytes)
        # parts = []
        # for part in msg.iter_parts():
        #     disposition = part.get_content_disposition()  # 'form-data'
        #     name = part.get_param("name", header="content-disposition")
        #     filename = part.get_param("filename", header="content-disposition")
        #     payload = part.get_content()
        #     parts.append({"name": name, "filename": filename, "content_type": part.get_content_type(), "payload": payload})

        self.handle_request()


    def do_GET(self):
        "GET request base handler"
        self.log("do_GET: %s" % self.path)
        self.handle_request()
            

    @staticmethod
    def stop():
        "Stop currently running web server"
        if WebServer.server is None:
            return
        WebServer.server.shutdown()
        WebServer.server.socket.close()
        print('Server stopped.')


    @staticmethod
    def run(hostName = 'localhost', serverPort = 8080):
        "Starting web server"
        if (WebServer.server is not None):
            return WebServer.server
        
        server = HTTPServer((hostName, serverPort), WebServer)
        WebServer.server = server

        print('Server started http://%s:%s' % (hostName, serverPort))
        
        try:
            import threading, time
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            while thread.is_alive:
                time.sleep(1)
        except KeyboardInterrupt:
            exit(0)
            
        return server


if __name__ == '__main__':
    server = WebServer.run()