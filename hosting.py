"""Lets a Python web host (such as PythonAnywhere) run the game. See README.md."""
import io
from http.client import responses

import server

_c = server.db()
_c.executescript(server.SCHEMA)
_c.close()
for _city in server.E.CITIES.values():
    _city.benchmark()


class Call(server.Web):
    """One web request, handled without opening a port."""

    def __init__(self, env):
        self.path = env.get("PATH_INFO", "/")
        self.rfile, self.wfile = env["wsgi.input"], io.BytesIO()
        self.headers = {"Content-Type": env.get("CONTENT_TYPE", ""), "Content-Length": env.get("CONTENT_LENGTH") or "0",
                        "Cookie": env.get("HTTP_COOKIE", ""),
                        "X-Forwarded-Proto": env.get("HTTP_X_FORWARDED_PROTO") or env.get("wsgi.url_scheme", "")}
        self.code, self.sent = 200, []

    def send_response(self, code, message=None):
        self.code = code

    def send_header(self, key, value):
        self.sent.append((key, value))

    def end_headers(self):
        pass


def application(env, start_response):
    call = Call(env)
    method = env["REQUEST_METHOD"]
    if method in ("GET", "HEAD"):
        call.do_GET()
    elif method == "POST":
        call.do_POST()
    else:
        call.send(405, b"Not allowed", "text/plain")
    start_response(f"{call.code} {responses.get(call.code, '')}", call.sent)
    return [b"" if method == "HEAD" else call.wfile.getvalue()]
