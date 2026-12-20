"""Static receipt consistency. No shard, training runtime or portal is needed."""

import unittest

from offline.fresh_pins import PINS
from replay.releases import ISSUANCES, SEGMENTS, segments_with_issuances


def example():
    """Small counter fixture, independent of the number and names of later shards."""
    return dict(
        ISSUANCES["Fresh-EggCC"],
        summary="a" * 64,
        issued=4,
        counts={
            "candidates": 12,
            "receiver_calls": 40,
            "cross_round_duplicates": 3,
            "selected": 8,
            "productive": 7,
            "probe/incomplete": 1,
            "rejected/no gain": 1,
            "repeat_cell": 1,
            "repeat_ancestry": 1,
        },
        request=dict(seed=0, coverage_seed=0, rounds=2, trials=30, draws=8, program="sum-divisors"),
        positions=16,
        refs=10,
        arity={"2": 2, "3": 2},
        draws=dict(all=4, fork=2, late=2),
        third=dict(prefixes=1, branching=1),
    )


class QualitySeriesTest(unittest.TestCase):
    def verify(self, receipt):
        return segments_with_issuances(SEGMENTS, {"Fresh-Test": receipt})["Fresh-Test"]

    def test_registered_receipts_match_export_pins_without_merging_releases(self):
        pins = {pin.name: pin for pin in PINS.values()}
        self.assertEqual(len(pins), len(PINS))
        releases = dict(SEGMENTS)
        segments = segments_with_issuances(releases, ISSUANCES)
        self.assertEqual(releases, SEGMENTS)
        self.assertTrue(SEGMENTS.keys().isdisjoint(ISSUANCES))
        for name, issue in ISSUANCES.items():
            with self.subTest(name=name):
                pin = pins[name]
                segment = segments[name]
                self.assertEqual(
                    (segment.release, segment.pool, segment.ancestors), (None, None, ())
                )
                for key in ("issued", "bank", "revision", "order", "program", "evidence"):
                    self.assertEqual(issue[key], getattr(pin, key))
                self.assertEqual(issue["counts"]["selected"], pin.decisions)
                if name != "Fresh-EggCC":
                    self.assertEqual(issue["summary"], pin.issuance_sha256)
                    self.assertEqual(issue["positions"], pin.positions)
                    self.assertEqual(issue["refs"], pin.refs)

    def test_complete_third_is_explicit_and_separate_from_last_slot_priority(self):
        issue = example()
        req = issue['request']
        req.update(prefix='tuples', eligibility='visible', prefer_novel=True, reserve_first=True,
                   protect_pairs=True, finish_pair=True, complete_third=False)
        self.verify(issue)
        req['complete_third'] = True
        self.verify(issue)
        for patch in (dict(prefix='feeders'), dict(program='mini'), dict(eligibility='observe'),
                      dict(complete_third=1), dict(finish_pair=False), dict(reserve_first=False)):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.verify(dict(issue, request=dict(req, **patch)))

    def test_prior_ranking_requires_explicit_evidence_even_when_disabled(self):
        issue = example()
        req = issue["request"]
        prior = dict(world="a"*64, native="b"*64, first_seen_order="c"*64, count=165)
        req.update(prefix="feeders", eligibility="visible", prefer_novel=True, reserve_first=True,
                   protect_pairs=True, finish_pair=True, prefer_unseen=False, ranking_prior=prior)
        stats = dict(outside_prior=0, charged=56, paths="d"*64, cost_pin="e"*64)
        with self.assertRaises(ValueError):
            self.verify(issue)
        issue["marginal"] = stats
        self.verify(issue)
        req["prefer_unseen"] = True
        self.verify(issue)
        for change in (dict(prefer_unseen=1), dict(finish_pair=False), dict(ranking_prior=None),
                       dict(ranking_prior=dict(prior, count=True)), dict(ranking_prior=dict(prior, ancestries=[]))):
            with self.assertRaises(ValueError):
                self.verify(dict(issue, request=dict(req, **change)))
        for change in (dict(outside_prior=5), dict(charged=15), dict(paths=""), dict(charged=121)):
            with self.assertRaises(ValueError):
                self.verify(dict(issue, marginal=dict(stats, **change)))

    def test_no_implicit_legacy_defaults_for_new_entries(self):
        with self.assertRaises(ValueError):
            self.verify(ISSUANCES["Fresh-EggCC"])
        for key in example():
            receipt = example()
            del receipt[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify(receipt)

    def test_zero_modes_and_no_third_slot_are_valid(self):
        receipt = example()
        receipt.update(draws=dict(all=4, fork=0, late=0), third=dict(prefixes=2, branching=0))
        self.assertEqual(self.verify(receipt).count, 4)
        receipt.update(arity={"1": 4}, refs=4, third=dict(prefixes=0, branching=0))
        self.assertEqual(self.verify(receipt).count, 4)

    def test_a_later_fork_can_occur_after_a_fixed_third_slot(self):
        receipt = example()
        receipt.update(arity={"2": 2, "4": 2}, refs=12, third=dict(prefixes=1, branching=0))
        self.assertEqual(self.verify(receipt).count, 4)

    def test_policy_names_can_evolve_but_known_flags_have_types(self):
        receipt = example()
        request = receipt["request"]
        request.update(prefix="new", eligibility="future", prefer_novel=False, extra_policy="v2")
        self.assertEqual(self.verify(receipt).count, 4)
        for key, value in (("prefix", ""), ("eligibility", True), ("prefer_novel", 0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify(dict(receipt, request={**request, key: value}))

    def test_bounded_optional_control_settings(self):
        issue = example()
        req = dict(issue["request"], eligibility="visible", cross_checks=4, cross_panel=True)
        self.assertEqual(self.verify(dict(issue, request=req)).count, 4)
        for patch in (
            dict(cross_checks=0),
            dict(cross_checks=5),
            dict(cross_checks=True),
            dict(eligibility="observe"),
            dict(cross_panel=0),
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.verify(dict(issue, request=dict(req, **patch)))

    def test_protection_is_a_refinement_of_existing_pairing(self):
        issue = example()
        request = dict(issue["request"], eligibility="visible", prefer_novel=True,
                       reserve_first=True, protect_pairs=True)
        self.assertEqual(self.verify(dict(issue, request=request)).count, 4)
        for edit in (dict(prefer_novel=False), dict(reserve_first=False), dict(protect_pairs=1)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.verify(dict(issue, request=dict(request, **edit)))

    def test_counts_require_real_nonnegative_integers(self):
        for block in ("counts", "draws", "request", "arity", "third"):
            for key, n in example()[block].items():
                if type(n) is not int:
                    continue
                for invalid in (-1, True, False, float(n)):
                    receipt = example()
                    receipt[block][key] = invalid
                    with self.subTest(block=block, key=key, value=invalid):
                        with self.assertRaises(ValueError):
                            self.verify(receipt)
        for key in ("positions", "refs", "issued"):
            for value in (True, -1):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.verify({**example(), key: value})

    def test_missing_dimensions_and_misaligned_rejections(self):
        for block in ("draws", "request", "third", "counts"):
            for key in example()[block]:
                receipt = example()
                del receipt[block][key]
                with self.subTest(block=block, key=key), self.assertRaises(ValueError):
                    self.verify(receipt)
        receipt = example()
        # Moving a rejection upstream preserves total unissued rows but changes the funnel.
        receipt["counts"]["probe/incomplete"] += 1
        receipt["counts"]["rejected/no gain"] -= 1
        with self.assertRaises(ValueError):
            self.verify(receipt)

    def test_invalid_denominators_and_signatures(self):
        for key, value in (
            ("summary", "f" * 63), ("summary", "x" * 64), ("summary", None),
            ("positions", 3), ("refs", 11), ("arity", {"02": 2, "3": 2}),
            ("arity", {"2": 2, "3": 3}), ("counts.candidates", 7),
            ("request.draws", 7), ("request.rounds", 1), ("draws.all", 5),
            ("draws.fork", 1), ("draws.late", 3), ("third.prefixes", 0),
            ("third.prefixes", 2), ("third.branching", 2), ("third.branching", 0),
            ("draws.late", 0),
        ):
            receipt = example()
            section, sep, field = key.partition(".")
            if sep:
                receipt[section][field] = value
            else:
                receipt[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.verify(receipt)
