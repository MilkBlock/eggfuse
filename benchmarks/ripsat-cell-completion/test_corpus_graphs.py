import unittest

from corpus_graphs import canonical


class CanonicalGraphTest(unittest.TestCase):
    def test_rename_and_reorder_preserving_actual_interface(self):
        g = [
            ("RipenInput", (7,), "x"),
            ("RipenInput", (8,), "y"),
            ("Sub", ("x", "y"), "r"),
            ("Sin", ("x",), "s"),
        ]
        h = [
            ("Sin", ("b",), "d"),
            ("Sub", ("b", "a"), "c"),
            ("RipenInput", (1,), "a"),
            ("RipenInput", (0,), "b"),
        ]
        self.assertEqual(canonical(g), canonical(h))
        self.assertNotEqual(
            canonical(g, pin_boundaries=True), canonical(h, pin_boundaries=True)
        )
        self.assertEqual(
            canonical(g, pin_boundaries=True), canonical(g[::-1], pin_boundaries=True)
        )

    def test_scalar_positions_and_equality(self):
        g = [("Const", (1,), "a"), ("Const", (2,), "b"), ("Sub", ("a", "b"), "r")]
        for variant in [
            [*g[:2], ("Sub", ("b", "a"), "r")],
            [*g[:2], ("Sub", ("a", "a"), "r")],
            [*g[:2], ("Sub", ("a", "b"), "a")],
            [("Const", (3,), "a"), *g[1:]],
        ]:
            self.assertNotEqual(canonical(g), canonical(variant))

    def test_boundary_not_scalar_literal(self):
        g = [("Const", (0,), "x"), ("RipenInput", (0,), "y")]
        self.assertEqual(canonical(g), canonical([g[0], ("RipenInput", (91,), "y")]))
        self.assertNotEqual(canonical(g), canonical([("Const", (91,), "x"), g[1]]))


if __name__ == "__main__":
    unittest.main()
