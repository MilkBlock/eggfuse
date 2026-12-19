"""A loopback-only ABI Doc extension. Only compact, verified exports are served."""

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
# Python -I deliberately omits the script directory. Never import from the caller's cwd.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from samples import SEGMENTS, Samples

__all__ = ["SEGMENTS", "Samples"]


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header(
            "Cache-Control", "no-store" if mime.startswith("application/json") else "no-cache"
        )
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; "
            "base-uri 'none'; object-src 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return self.send_error(403)
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path in self.server.files:
            file, mime = self.server.files[url.path]
            return self.respond(file.read_bytes(), mime)
        data = self.server.samples
        if url.path == "/api/datasets":
            result = data.meta
        elif url.path == "/api/sample":
            try:
                result = data.sample(
                    q["scope"], q.get("mode", "all"), q.get("id", ""), q.get("exclude", "")
                )
            except (KeyError, ValueError):
                return self.send_error(404, "No matching verified view")
        else:
            return self.send_error(404)
        self.respond(
            json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode(),
            "application/json; charset=utf-8",
        )

    def log_message(self, fmt, *args):
        pass


def static_files():
    bundle = next(
        (
            p.parent
            for p in (Path.home() / ".cache/aidedoc").glob("*/build/assets/reference/viz-X7LMNPNL.js")
            if (p.parent / "chunk-5TBO732O.js").is_file()
        ),
        None,
    )
    if not bundle:
        raise SystemExit("Local AideDoc Graphviz bundle is unavailable")
    files = {
        "/abi-docs/samples": (ROOT / "index.html", "text/html; charset=utf-8"),
        "/explorer.css": (ROOT / "explorer.css", "text/css; charset=utf-8"),
    }
    files["/"] = files["/abi-docs/samples"]
    for file in [
        ROOT / "explorer.js",
        ROOT / "graph.js",
        ROOT / "graph-layout.mjs",
        ROOT / "graph-panel.js",
        ROOT / "token-sequence.js",
        bundle / "viz-X7LMNPNL.js",
        bundle / "chunk-5TBO732O.js",
    ]:
        files["/" + file.name] = (file, "text/javascript; charset=utf-8")
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--port", type=int, default=8736)
    args = parser.parse_args()
    files = static_files()
    data = Samples(args.folder)
    if not data.meta:
        raise SystemExit("No verified sample exports in the supplied folder")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as site:
        site.samples = data
        site.files = files
        print("ABI samples ready", {k: v["own"] for k, v in data.meta.items()}, flush=True)
        site.serve_forever()


if __name__ == "__main__":
    main()
