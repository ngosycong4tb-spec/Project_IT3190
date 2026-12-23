"""Giao diện web cục bộ cho đồ án IT3190. Chạy bằng `python -m src.app`."""

from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .pipeline import ForecastError, ForecastPipeline


ASSETS = Path(__file__).with_name("tv5_web")
STATIC_ROUTES = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}


def make_server(pipeline: ForecastPipeline, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def send_body(self, status, kind, body):
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, data, status=HTTPStatus.OK):
            self.send_body(status, "application/json", json.dumps(data, ensure_ascii=False).encode("utf-8"))

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path in STATIC_ROUTES:
                name, kind = STATIC_ROUTES[url.path]
                self.send_body(HTTPStatus.OK, kind, (ASSETS / name).read_bytes())
            elif url.path == "/api/config":
                self.send_json(pipeline.metadata())
            elif url.path == "/api/forecast":
                query = parse_qs(url.query)
                try:
                    result = pipeline.forecast(
                        query.get("at", [""])[0],
                        query.get("mode", ["demo"])[0],
                        query.get("standard", ["2012"])[0],
                    )
                except ForecastError as exc:
                    self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                else:
                    self.send_json(result)
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description="Mở dashboard PM2.5 trên máy tính này.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--models", type=Path, help="Thư mục mô hình TV3 hoặc một tệp .joblib gộp")
    args = parser.parse_args()
    try:
        with make_server(ForecastPipeline(args.models), args.port) as server:
            print(f"Mở http://127.0.0.1:{server.server_port} để xem dự báo. Nhấn Ctrl+C để dừng.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ForecastError, OSError) as exc:
        parser.exit(1, f"Lỗi: {exc}\n")


if __name__ == "__main__":
    main()
