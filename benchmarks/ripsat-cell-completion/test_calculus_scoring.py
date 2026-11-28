import unittest

from calculus_score import matched_rows


class Closure(unittest.TestCase):
    def test_constructor_alignment_preserves_aliases(self):
        ref = [("RipenInput", (7,), "r"), ("Sin", ("r",), "x"), ("Cos", ("r",), "x")]
        # Two ground names may still be distinct in an incomplete subgraph.
        got = [("Cos", ("z",), "b"), ("RipenInput", (7,), "z"), ("Sin", ("z",), "a")]
        self.assertEqual(len(matched_rows(got, ref)), 3)
        broken = [("RipenInput", (8,), "z")]
        with self.assertRaises(ValueError):
            matched_rows(broken, ref)

    def test_wrong_equality_is_rejected(self):
        ref = [("RipenInput", (7,), "r"), ("Sin", ("r",), "x")]
        with self.assertRaises(ValueError):
            matched_rows([("RipenInput", (7,), "z"), ("Sin", ("z",), "z")], ref)


if __name__ == "__main__":
    unittest.main()
