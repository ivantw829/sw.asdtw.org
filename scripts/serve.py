#!/usr/bin/env python3
"""本機預覽伺服器：模擬 GitHub Pages，讓 /about 這類不帶 .html 的網址也能開。

用法：python3 scripts/serve.py [port] [目錄]（預設 8000、_site）
"""
from __future__ import annotations

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


class PagesHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = urlsplit(self.path).path
        local = Path(self.translate_path(path))
        if not local.exists() and not path.endswith("/"):
            if local.with_name(local.name + ".html").is_file():
                self.path = path + ".html"
                return super().send_head()
        if not local.exists():
            self.send_response(404)
            not_found = Path(self.directory) / "404.html"
            body = not_found.read_bytes() if not_found.is_file() else b"404"
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return None
        return super().send_head()


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    root = sys.argv[2] if len(sys.argv) > 2 else "_site"
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(PagesHandler, directory=root))
    print(f"預覽：http://localhost:{port}/")
    server.serve_forever()


if __name__ == "__main__":
    main()
