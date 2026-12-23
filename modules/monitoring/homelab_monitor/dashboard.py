"""Private read-only dashboard using the same probes as Telegram."""

import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .metrics import collect, panels


class Dashboard(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        rows = "".join(
            f"<tr><th>{html.escape(k)}</th><td>{html.escape(v).replace(chr(10), '<br>')}</td></tr>"
            for k, v in panels(collect()).items()
        )
        page = (
            "<!doctype html><html lang=de><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>Homelab status</title><style>body{font:1rem system-ui;margin:2rem auto;"
            "max-width:48rem;padding:0 1rem}th,td{text-align:left;padding:.5rem;"
            "border-bottom:1px solid #aaa}</style><h1>Homelab status</h1><table>" + rows + "</table></html>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *args):
        pass


def main():
    ThreadingHTTPServer(("0.0.0.0", 9090), Dashboard).serve_forever()
