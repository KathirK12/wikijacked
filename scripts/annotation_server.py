#!/usr/bin/env python3
"""Serve annotation/ on http://127.0.0.1:8765 (local only). POST /save writes the
posted CSV to annotation/will_labels.csv, so nothing has to be moved by hand."""
import http.server, os, functools
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "annotation")
class H(http.server.SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/save":
            self.send_error(404); return
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))[:200000]
        with open(os.path.join(ROOT, "will_labels.csv"), "wb") as f:
            f.write(body)
        self.send_response(200); self.end_headers(); self.wfile.write(b"saved")
http.server.ThreadingHTTPServer(("127.0.0.1", 8765), functools.partial(H, directory=ROOT)).serve_forever()
