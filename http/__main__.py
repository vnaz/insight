import sys, io, os, html, ast

from insight import *
from string import Template
from http.server import SimpleHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
from codeop import CommandCompiler

class WebServer(SimpleHTTPRequestHandler):
    server = None
    folder = os.path.dirname(__file__)
    handlers = {}
    post = {}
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
        
        path = self.path.replace('/edit', '')
        if path.startswith('/~'):
            path = path.replace('/~', '%s\\' % self.folder)
        else:
            path = ".%s" % path
        
        data = ''
        if os.path.exists(path) and os.path.isfile(path):
            data = open(path, 'r', encoding='utf-8').read()
        
        f = open('%s/edit.html' % self.folder, 'rb')
        self.copyfile(f, self.wfile, lambda x: x.replace('@file', html.escape(data)))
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
                print(eval(code))
            else:
                exec(code)
        finally:
            # detach, otherwise discarding the wrapper closes the response stream
            sys.stdout.detach()
            sys.stdout = stdout

        if (idx > 0):
            self.write(page[idx+7:])
    handlers['/repl'] = handler_repl


    def handler_fs(self):
        "Filesystem file/folder handler"
        path = self.path = self.path.replace("/fs", "")
        path = path

        if path.startswith('/~'):
            path = path.replace('/~', '%s\\' % self.folder)
        else:
            path = ".%s" % path

        self.log("handler_fs %s" % path)
        if (os.path.exists(path)):
            self.send_response(200)
        else:
            self.send_response(404)
            return

        if os.path.isdir(path):
            f = self.list_directory(path)
        elif os.path.isfile(path):
            self.send_header('Content-type', self.guess_type(path))
            self.end_headers()
            f = open(path, 'rb')
        
        try:
            self.copyfile(f, self.wfile)
        finally:
            f.close()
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