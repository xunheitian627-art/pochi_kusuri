# -*- coding: utf-8 -*-
"""
HTML / CSS / JS 版（がわ）を Render の gunicorn（WSGI）で配信するための最小サーバーです。
Start Command に `gunicorn wsgi:application` を指定すると動作します。
※ Streamlit 版（app.py）を使う場合は、Start Command に以下を指定してください:
   streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true
"""

from pathlib import Path
from typing import Callable, Iterable

BASE_DIR = Path(__file__).resolve().parent
DIST_DIR = BASE_DIR / "dist"
STATIC_ROOT = DIST_DIR if (DIST_DIR / "index.html").is_file() else BASE_DIR

# 安全のため、配信対象ファイルを明示的に許可リストで管理します
ALLOWED_FILES: dict[str, tuple[str, str]] = {
    "": ("index.html", "text/html; charset=utf-8"),
    "index.html": ("index.html", "text/html; charset=utf-8"),
    "styles.css": ("styles.css", "text/css; charset=utf-8"),
    "app.js": ("app.js", "application/javascript; charset=utf-8"),
}


def application(
    environ: dict[str, object],
    start_response: Callable[[str, list[tuple[str, str]]], object],
) -> Iterable[bytes]:
    """Render（gunicorn）から呼び出される WSGI エントリポイントです。"""
    raw_path = str(environ.get("PATH_INFO", "/")).lstrip("/")
    entry = ALLOWED_FILES.get(raw_path)

    if entry is None:
        body = "404 Not Found".encode("utf-8")
        start_response(
            "404 Not Found",
            [
                ("Content-Type", "text/plain; charset=utf-8"),
                ("Content-Length", str(len(body))),
            ],
        )
        return [body]

    filename, content_type = entry
    target_path = STATIC_ROOT / filename
    if not target_path.is_file():
        body = "404 Not Found".encode("utf-8")
        start_response(
            "404 Not Found",
            [
                ("Content-Type", "text/plain; charset=utf-8"),
                ("Content-Length", str(len(body))),
            ],
        )
        return [body]

    data = target_path.read_bytes()
    start_response(
        "200 OK",
        [
            ("Content-Type", content_type),
            ("Content-Length", str(len(data))),
            ("Cache-Control", "no-cache"),
        ],
    )
    return [data]
