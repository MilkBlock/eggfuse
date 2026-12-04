import gzip
import json
from pathlib import Path
import tempfile
import unittest

from eggfuse.ripsat.feature_lessons import load_feature_lessons


class FeatureLessonsTest(unittest.TestCase):
    def test_round_trip_and_evidence_validation(self):
        stage = dict(level=0, initial=[], terminal_sha256="a"*64, feature_entrypoint="fixture.replay",
                     abi_enabled=True, opportunities=1,
                     autonomous=dict(status="unmeasured", attempts=None, successes=None))
        stage["receipt"] = dict(initial=[], terminal_sha256=stage["terminal_sha256"],
                                entries_enabled={"fixture": True}, verified_opportunities=1)
        doc = dict(schema="eggfuse.feature-full-lessons/v1", lessons=[dict(feature="CELL_REF", dl=stage, playgrounds=[])])
        with tempfile.TemporaryDirectory() as root:
            for suffix in (".json", ".json.gz"):
                p = Path(root)/("fixture"+suffix)
                with (gzip.open if suffix.endswith(".gz") else open)(p, "wt") as f:
                    json.dump(doc, f)
                self.assertEqual(load_feature_lessons(p), doc)
            p = Path(root)/"bad.json"
            for field, value in [("abi_enabled", False), ("opportunities", 0),
                                 ("autonomous", dict(status="unmeasured", attempts=0, successes=0)),
                                 ("autonomous", dict(status="measured", attempts=1, successes=2))]:
                changed = dict(doc, lessons=[dict(doc["lessons"][0], dl=dict(stage, **{field:value}))])
                p.write_text(json.dumps(changed))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    load_feature_lessons(p)
