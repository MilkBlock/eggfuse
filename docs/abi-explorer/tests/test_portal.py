"""Check the AideDoc adapter in memory. No server, sockets or export directory required."""

import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from replay.portal import ABIHandler


class PortalTest(unittest.TestCase):
    def setUp(self):
        self.samples = Mock(meta={"example": {"count": 2}})
        self.samples.sample.return_value = {"id": "row"}

    def get(self, path):
        # Exercise the real AideDoc request handler with a byte stream and a stubbed reader.
        stream = Mock()
        stream.makefile.return_value = io.BytesIO(
            f"GET {path} HTTP/1.0\r\nHost: 127.0.0.1:8735\r\n\r\n".encode()
        )
        response = io.BytesIO()
        stream.sendall.side_effect = response.write

        def forward(handler):
            handler.send(200, "text/html", b"<head></head><body>Reader</body>")

        server = SimpleNamespace(
            original=SimpleNamespace(prefix="/api-docs", forward=forward),
            abi=SimpleNamespace(prefix="/abi-docs", forward=forward),
            samples=self.samples,
        )
        with patch.object(ABIHandler, "log_message"):
            ABIHandler(stream, ("127.0.0.1", 0), server)
        headers, body = response.getvalue().split(b"\r\n\r\n", 1)
        self.assertIn(b"200 OK", headers)
        return headers, body

    def test_only_abi_reader_mounts_inline_viewer(self):
        _, page = self.get("/abi-docs/reference?version=one")
        self.assertEqual(page.count(b"/abi-docs/replay/inline.js"), 1)
        self.assertEqual(page.count(b"/abi-docs/replay/inline.css"), 1)
        self.assertTrue(page.endswith(b"</head><body>Reader</body>"))
        _, other = self.get("/api-docs/reference")
        self.assertEqual(other, b"<head></head><body>Reader</body>")

    def test_browser_paths_are_independent_of_the_source_tree(self):
        resources = {
            "text/javascript": (
                "inline.js",
                "explorer.js",
                "token-sequence.js",
                "graph-panel.js",
                "graph-layout.mjs",
                "graph.js",
                "quality.mjs",
                "inventory.mjs",
                "third-pairs.mjs",
                "comparison.mjs",
            ),
            "text/css": ("inline.css", "explorer.css", "third-pairs.css"),
            "text/html": ("replay.html",),
        }
        for mime, names in resources.items():
            for name in names:
                with self.subTest(name=name):
                    headers, body = self.get("/abi-docs/replay/" + name)
                    self.assertIn(mime.encode(), headers)
                    self.assertTrue(body)

    def test_static_evidence_is_separate_from_available_samples(self):
        from replay.releases import CATALOG

        _, evidence = self.get("/abi-docs/replay/evidence")
        self.assertEqual(json.loads(evidence), CATALOG)
        self.samples.sample.assert_not_called()

    def test_inherited_scope_and_fixed_replay_link(self):
        _, catalog = self.get("/abi-docs/replay/datasets")
        self.assertEqual(json.loads(catalog), self.samples.meta)
        _, view = self.get("/abi-docs/replay/sample?scope=DS2-H%2B&mode=late&id=row&exclude=previous")
        self.samples.sample.assert_called_once_with("DS2-H+", "late", "row", "previous")
        self.assertEqual(json.loads(view), {"id": "row"})
