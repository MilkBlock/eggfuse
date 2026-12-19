"""Serve the EggFuse ABI Doc and its inline replay component through one AideDoc Portal."""

import argparse
import io
import signal
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from aidedoc.server import Handler, Portal, Workspace

ROOT = Path(__file__).resolve().parent
# Support -I without searching the caller's working directory.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from samples import Samples

PREFIX = "/abi-docs/replay/"
ASSETS = {
    "inline.js": "text/javascript",
    "inline.css": "text/css",
    "replay.html": "text/html",
    "explorer.js": "text/javascript",
    "explorer.css": "text/css",
    "token-sequence.js": "text/javascript",
    "graph-panel.js": "text/javascript",
    "graph-layout.mjs": "text/javascript",
    "graph.js": "text/javascript",
}
REPLAY_KEYS = ("dataset", "mode", "id", "step", "target", "inherit", "graph")
INCLUDE = (
    b'<link rel="stylesheet" href="/abi-docs/replay/inline.css">'
    b'<script type="module" src="/abi-docs/replay/inline.js"></script>'
)


class ABIHandler(Handler):
    """Use AideDoc's existing catalog, reader, comments and API routes unchanged."""

    capture = False
    html = False

    def redirect(self, target):
        # AideDoc translates a page name to its immutable version hash.
        if target.startswith("/abi-docs/reference?"):
            query = parse_qs(urlsplit(self.path).query)
            if query.get("page") == ["dataset-quality"] and "dataset" in query:
                target += "&" + urlencode({k: query[k][0] for k in REPLAY_KEYS if k in query})
        super().redirect(target)

    def send_header(self, keyword, value):
        # Permit the existing local Graphviz WebAssembly bundle only inside the layout worker.
        if (
            keyword.lower() == "content-security-policy"
            and urlsplit(self.path).path == PREFIX + "graph.js"
        ):
            value = "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'"
        if self.capture:
            if keyword.lower() == "content-type":
                self.html = value.startswith("text/html")
            if keyword.lower() in ("content-length", "etag"):
                return  # The HTTP/1.0 reader shell will have an extra module tag.
        super().send_header(keyword, value)

    def end_headers(self):
        super().end_headers()
        if self.capture and self.html:
            self.wfile = io.BytesIO()

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path.startswith(PREFIX):
            if self.headers.get("Host", "").split(":")[0].lower() not in ("127.0.0.1", "localhost"):
                return self.json(403, {"error": "Use the local server address"})
            if self.command not in ("GET", "HEAD"):
                return self.json(405, {"error": "Read only"})
            return self.replay(url.path[len(PREFIX) :], parse_qs(url.query))
        if self.command != "GET" or url.path != "/abi-docs/reference":
            return super().do_GET()
        # Only decorate the original HTML shell. No changes to installed or cached assets.
        self.capture = True
        del self.headers["Accept-Encoding"]
        output = self.wfile
        try:
            super().do_GET()
            if self.wfile is not output:
                page = self.wfile.getvalue()
                output.write(page.replace(b"</head>", INCLUDE + b"</head>", 1))
        finally:
            self.wfile = output
            self.capture = self.html = False

    def replay(self, name, query):
        if name in ASSETS:
            return self.send(200, ASSETS[name], (ROOT / name).read_bytes())
        data = self.server.samples
        if name == "datasets":
            return self.json(200, data.meta)
        if name == "sample":
            params = {k: v[0] for k, v in query.items()}
            try:
                view = data.sample(
                    params["scope"],
                    params.get("mode", "all"),
                    params.get("id", ""),
                    params.get("exclude", ""),
                )
            except (KeyError, ValueError):
                return self.json(404, {"error": "No matching verified view"})
            return self.json(200, view)
        return self.json(404, {"error": "Unknown resource"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, help="Directory containing verified local release exports")
    parser.add_argument("--port", type=int, default=8735)
    args = parser.parse_args()
    workspace = Workspace(ROOT.parents[1])
    data = Samples(args.folder)
    if not data.meta:
        raise SystemExit("No verified sample exports in the supplied folder")
    with Portal(("127.0.0.1", args.port), workspace) as site:
        site.samples = data
        site.RequestHandlerClass = ABIHandler
        signal.signal(signal.SIGTERM, signal.default_int_handler)
        try:
            print(
                f"EggFuse ABI Doc http://127.0.0.1:{site.server_port}/reference?page=dataset-quality&review=off",
                flush=True,
            )
            site.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
