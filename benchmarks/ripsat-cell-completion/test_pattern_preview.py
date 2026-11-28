import unittest

from pattern_preview import initial_rows, zero_chain_depth


class ZeroChainCertificate(unittest.TestCase):
    def test_missing_evidence_or_mismatched_timing(self):
        x = ("RipenInput", 1)
        chain = ("Mul", ("Ln", ("RipenInput", 2)), ("Sub", x, x))
        with self.assertRaises(KeyError):
            zero_chain_depth(chain, {})
        rejected = {
            "credit": {"origins": [[1, 1], [2, 1]]},
            "requests": [dict(rule=5, run=1, token=1), dict(rule=3, run=1, token=2)],
        }
        self.assertIsNone(zero_chain_depth(chain, rejected))
        self.assertIsNone(zero_chain_depth(("Mul", x, ("Sub", x, x)), {}))
        self.assertIsNone(zero_chain_depth(("Mul", ("Const", 0), ("Sub", x, x)), {}))
        self.assertIsNone(zero_chain_depth(("Sub", x, x), {}))

    def test_shared_subterms_are_counted_once(self):
        x = ("RipenInput", 37)
        sine = ("Sin", x)
        entry = ("Diff", x, ("Add", sine, sine))
        self.assertEqual(len(initial_rows([entry])), 4)
