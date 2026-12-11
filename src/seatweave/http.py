"""Run operator API calls through the persisted rack and capture journal."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
from urllib.parse import unquote, urlsplit

from .projection.contracts import DEFAULT_MODE
from .runtime import MAX_INPUT, decode, run


READ = {'board':'board','export':'export','journal':'journal','evidence':'evidence','card':'card'}
WRITE = {
    '/boot':('boot',('document',),()),
    '/capture':('capture',('document',),()),
    '/project':('project',('capture','rack'),(('mode',DEFAULT_MODE),)),
    '/publish':('publish',('capture','rack'),(('mode',DEFAULT_MODE),)),
    '/install':('install',('rack','card'),()),
    '/route':('route',('rack','row','request'),()),
}


def query(path,route):
    if route=='/healthz':
        return run(path,'health')
    if route=='/routes':
        return {'GET':['/healthz','/routes',*(f'/{name}/<id>' for name in READ)],'POST':sorted(WRITE)}
    pieces = route.removeprefix('/').split('/')
    if len(pieces)==2 and pieces[0] in READ and pieces[1]:
        return run(path,READ[pieces[0]],unquote(pieces[1]))
    raise LookupError('unknown endpoint')


def apply(path,route,body):
    if route not in WRITE:
        raise LookupError('unknown endpoint')
    action,required,optional = WRITE[route]
    options = dict(optional)
    if not isinstance(body,dict) or set(required)-body.keys() or body.keys()-set(required)-options.keys():
        raise ValueError('unexpected request fields')
    values = [body[name] for name in required] + [body.get(name,default) for name,default in optional]
    return run(path,action,*values)


def host_service(path,host,port):
    class Reply(BaseHTTPRequestHandler):
        def respond(self, action):
            try:
                payload = action()
                status = 200
            except (ValueError,LookupError,sqlite3.Error) as error:
                status = 404 if isinstance(error,LookupError) else (503 if isinstance(error,sqlite3.Error) else 400)
                payload = {'error':str(error)}
            response = json.dumps(payload,ensure_ascii=True,sort_keys=True).encode('ascii')
            self.send_response(status)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def do_GET(self):
            self.respond(lambda:query(path,urlsplit(self.path).path))

        def do_POST(self):
            def read():
                length = int(self.headers.get('Content-Length','0'))
                if not 0<length<=MAX_INPUT:
                    raise ValueError('invalid request length')
                return apply(path,urlsplit(self.path).path,decode(self.rfile.read(length)))

            self.respond(read)

    with ThreadingHTTPServer((host,port),Reply) as listener:
        try:
            listener.serve_forever()
        except KeyboardInterrupt:
            pass
