"""Static slicing and signature isolation. No SDK or data store required."""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from offline import projected_forks as audit


class ProjectionReport(unittest.TestCase):
    def test_missing_parent_cannot_masquerade_as_a_complete_scope(self):
        names = {"DS2-P", "DS2-H", "Fresh-Same90"}
        with patch.object(Path, "is_file", lambda p: p.name.split(".")[0] in names):
            self.assertEqual(set(dict(audit.selections(Path("/test")))), names)
            names.add("DS1")
            sets = dict(audit.selections(Path("/test")))
            self.assertEqual(list(sets["DS2-H+"]), ["DS1", "DS2-P", "DS2-H"])
            self.assertNotIn("Fresh-Same90+", sets)

    def test_metric_digest_is_checked_before_evaluation(self):
        path = Mock()
        path.read_bytes.return_value = b"raise AssertionError('not the reviewed module')"
        with self.assertRaisesRegex(ValueError, "unexpected ds_projected_forks"):
            audit.pinned_metric(path)

    def test_short_inputs_are_rejected(self):
        with patch.object(audit, "checked_records", return_value=[("sample", {}, b"")]):
            with self.assertRaisesRegex(ValueError, "wrong size"):
                list(audit.records({"Fresh-Same90": Path("/mock")}))

    def test_manifest_does_not_mix_distinct_orders_at_equal_counts(self):
        a, b, c = [audit.SEGMENTS[n] for n in ("Fresh-Append", "Fresh-PairFirst", "Fresh-PairPlus")]
        self.assertEqual(a.count, b.count)
        self.assertEqual(b.count, c.count)
        self.assertEqual(len({s.sha256 for s in (a, b, c)}), 3)
        self.assertEqual(a.sha256, audit.SEGMENTS["Fresh-Audit"].sha256)
