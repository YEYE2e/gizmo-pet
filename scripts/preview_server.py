#!/usr/bin/env python3
"""Serve the local Gizmo preview (no external services required).

Usage:
    python scripts/preview_server.py            # http://127.0.0.1:8765/preview/
    python scripts/preview_server.py --port 9000 --no-open
"""
from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".webp": "image/webp",
        ".png": "image/png",
        ".gif": "image/gif",
        ".svg": "image/svg+xml",
    }

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):  # keep the console quiet and readable
        if "--verbose" in __import__("sys").argv:
            super().log_message(fmt, *args)


class ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-open", action="store_true", help="do not open the default browser")
    args = ap.parse_args()
    url = f"http://{args.host}:{args.port}/preview/"
    handler = functools.partial(Handler, directory=str(ROOT))
    with ReusableThreadingTCPServer((args.host, args.port), handler) as httpd:
        print(f"Gizmo Pet Lab preview: {url}")
        print("Pulsa Ctrl+C para detener.")
        if not args.no_open:
            threading.Timer(0.4, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServidor detenido.")


if __name__ == "__main__":
    main()
