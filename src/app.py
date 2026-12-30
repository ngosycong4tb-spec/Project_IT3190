"""Giao diện web cục bộ cho đồ án IT3190. Chạy bằng `python -m src.app`."""

from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import preprocess
from .pipeline import ForecastError, ForecastPipeline


ASSETS = Path(__file__).with_name("tv5_web")
DEFAULT_MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
TUNED_RF_PARAMS = {
    "n_estimators": 150,
    "max_depth": 10,
    "min_samples_leaf": 10,
    "max_features": 0.5,
    "random_state": 42,
    "n_jobs": -1,
}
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
            elif url.path == "/api/actual":
                query = parse_qs(url.query)
                try:
                    result = pipeline.actuals(query.get("at", [""])[0])
                except ForecastError as exc:
                    self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                else:
                    self.send_json(result)
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def is_models_ready(models_dir: Path) -> bool:
    meta_path = models_dir / "metadata.json"
    if not meta_path.is_file():
        return False
    try:
        info = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, UnicodeError, OSError):
        return False
    model_type = info.get("model_type")
    if model_type not in ("rf", "hgb", "lr", "ens"):
        return False
    if info.get("max_horizon") != preprocess.MAX_H:
        return False
    expected_cols = {mode: preprocess.load_dataset(mode, 1)[3] for mode in preprocess.MAX_H}
    if info.get("feature_columns") != expected_cols:
        return False
    pattern = f"{model_type}_{{mode}}_h{{h:02d}}.joblib"
    if info.get("model_filename_pattern") != pattern:
        return False
    return all(
        (models_dir / pattern.format(mode=mode, h=h)).is_file()
        for mode, max_h in preprocess.MAX_H.items()
        for h in range(1, max_h + 1)
    )


def ensure_models(models_arg: Path | None, model_type: str = "ens", retrain: bool = False) -> Path:
    if models_arg is not None:
        return models_arg
    if not retrain and is_models_ready(DEFAULT_MODELS_DIR):
        print(f"Đã có đủ 114 mô hình TV3 tại {DEFAULT_MODELS_DIR}.", flush=True)
        return DEFAULT_MODELS_DIR

    print(
        f"Chưa có đủ bộ mô hình TV3 tại {DEFAULT_MODELS_DIR} (hoặc đặc trưng đã cập nhật). "
        f"Đang tự động huấn luyện 114 mô hình ({model_type.upper()})...",
        flush=True,
    )
    from . import train_regression

    train_regression.export_production_models(model_type, dict(TUNED_RF_PARAMS))
    return DEFAULT_MODELS_DIR


def main():
    parser = argparse.ArgumentParser(description="Mở dashboard PM2.5 trên máy tính này (tự động huấn luyện nếu thiếu mô hình).")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--models", type=Path, help="Thư mục mô hình TV3 hoặc một tệp .joblib gộp (mặc định: tự dùng/train models/)")
    parser.add_argument("--model-type", default="ens", choices=("ens", "rf", "hgb", "lr"), help="Loại mô hình tự huấn luyện khi chưa có models/ (mặc định: ens)")
    parser.add_argument("--retrain", action="store_true", help="Ép huấn luyện lại toàn bộ 114 mô hình trước khi chạy web")
    args = parser.parse_args()
    try:
        model_path = ensure_models(args.models, model_type=args.model_type, retrain=args.retrain)
        print(f"Đang nạp mô hình TV3 từ {model_path} ...", flush=True)
        with make_server(ForecastPipeline(model_path), args.port) as server:
            print(f"Mở http://127.0.0.1:{server.server_port} để xem dự báo. Nhấn Ctrl+C để dừng.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ForecastError, OSError) as exc:
        parser.exit(1, f"Lỗi: {exc}\n")


if __name__ == "__main__":
    main()
