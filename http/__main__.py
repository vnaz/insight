import sys, io, os, html, ast, shutil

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
    text_types = {'', '.py', '.txt', '.md', '.json', '.html', '.css', '.js', '.toml', '.yml', '.yaml', '.ini', '.cfg', '.php', '.gitignore'}
    compile = CommandCompiler()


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


    def handler_edit(self):
        "Edit file handler"
        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        
        path = self.local_path('/edit')
        
        data = ''
        if os.path.exists(path) and os.path.isfile(path):
            data = open(path, 'r', encoding='utf-8').read()
        
        f = open('%s/edit.html' % self.folder, 'rb')
        self.copyfile(f, self.wfile, transform=lambda x: x.replace('@file', html.escape(data)))
    handlers['/edit'] = handler_edit


    def handler_repl(self):
        "REPL page handler"
        self.log("handler_repl")
        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        page = open('%s/repl.html' % self.folder, 'r', encoding='utf-8').read()
        
        code = ''
        if 'code' in self.post:
            code = self.post['code'][0]
        page = page.replace('@code', html.escape(code))

        idx = page.find("@result")
        if (idx > 0):
            self.write(page[:idx])
        else:
            self.write(page)

        stdout = sys.stdout
        sys.stdout = io.TextIOWrapper(self.wfile, encoding='utf-8', write_through=True)
        try:
            if (self.is_expression(code)):
                result = eval(code)
                if result is not None:
                    print(result)
            else:
                exec(code)
        finally:
            # detach, otherwise discarding the wrapper closes the response stream
            sys.stdout.detach()
            sys.stdout = stdout

        if (idx > 0):
            self.write(page[idx+7:])
    handlers['/repl'] = handler_repl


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
                text = os.path.splitext(entry.name)[1].lower() in self.text_types
                rows.append('<li><a href="/%s/%s">%s</a><span>%s bytes</span><a class="raw" href="/fs/%s">raw</a></li>'
                            % ('edit' if text else 'fs', url, name, format(entry.stat().st_size, ','), url))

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
        self.post = parse_qs(self.rfile.read(nbytes).decode('utf-8'))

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