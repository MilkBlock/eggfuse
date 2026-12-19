import unittest
from copy import deepcopy

from replay.releases import ISSUANCES
from replay.retention import check_retention


class RetentionTests(unittest.TestCase):
    def test_missing_stays_unmeasured(self):
        check_retention({})
        for issue in ISSUANCES.values():
            check_retention(issue)

    def test_protected_loss_is_charged_to_admission(self):
        issue = ISSUANCES["Fresh-Protected"]
        losses = issue["retention"]["losses"]
        self.assertEqual(list(losses["branching"].values()), [4, 4, 4, 0])
        self.assertEqual(losses["productive_to_issued"]["by_reason"], {"repeat_ancestry": 4})
        for path, field, value in (
            (("losses", "branching"), "issued", 1),
            (("losses", "productive_to_issued"), "lost", True),
            (("losses", "productive_to_issued"), "by_reason", {"multiple": 4}),
            (("stages", "selected", "later"), "independent", 5),
        ):
            modified = deepcopy(issue)
            target = modified["retention"]
            for key in path:
                target = target[key]
            target[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_retention(modified)
