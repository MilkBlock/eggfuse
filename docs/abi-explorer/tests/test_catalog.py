"""Keep the current ABI catalog reachable without changing old contract revisions."""

import json
import re
import unittest
from pathlib import Path
from urllib.parse import parse_qs

DOCS = Path(__file__).resolve().parents[2] / "abi-contracts"
REFERENCE = re.compile(r"\]\(/reference\?([^)]+)\)")


class CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.documents = {
            p.stem: json.loads(p.read_text(encoding="utf-8")) for p in DOCS.glob("*.json")
        }

    def test_current_links_resolve_and_every_page_is_reachable(self):
        pending = ["overview"]
        visited = set()
        while pending:
            page = pending.pop()
            if page in visited:
                continue
            visited.add(page)
            doc = self.documents[page]
            self.assertEqual(doc["id"], page)
            current = json.dumps(doc["versions"][0], ensure_ascii=False)
            for query in REFERENCE.findall(current):
                target = parse_qs(query).get("page", [None])[0]
                self.assertIn(target, self.documents, f"{page} links to {target}")
                pending.append(target)
        self.assertEqual(visited, set(self.documents))

    def test_overview_keeps_primary_tasks_one_click_away(self):
        summary = self.documents["overview"]["versions"][0]["summary"]
        targets = {parse_qs(query)["page"][0] for query in REFERENCE.findall(summary)}
        for page in ("project-map", "metrics", "dataset-quality", "token-stream"):
            self.assertIn(page, targets)
