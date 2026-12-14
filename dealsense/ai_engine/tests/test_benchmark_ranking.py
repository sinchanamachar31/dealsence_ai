import math
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from dealsense.ai_engine.evaluation.benchmark_ranking import (
    SEM, candidates, load, metrics, rank, read_pools, shift, service,
)


class BenchmarkTests(unittest.TestCase):
    def test_full_pool_denominators_and_first_hit(self):
        labels = dict.fromkeys(range(12), 0)
        labels.update({1: 1, 5: 2, 11: 2})
        scores = metrics(list(range(12)), labels)
        self.assertEqual(scores["p5"], .2)
        self.assertEqual(scores["r10"], 2/3)
        self.assertEqual(scores["mrr"], .5)
        self.assertAlmostEqual(scores["ndcg"], (1/math.log2(3) + 3/math.log2(7)) /
                               (3 + 3/math.log2(3) + .5))

    def test_zero_hits_and_invalid_rankings(self):
        self.assertTrue(all(x == 0 for x in metrics([2, 1], {1: 0, 2: 0}).values()))
        for order in [[1], [1, 1], [1, 3]]:
            with self.assertRaises(ValueError):
                metrics(order, {1: 1, 2: 0})

    def test_reordered_candidates_and_ties(self):
        records, products, pools, source = load()
        self.assertEqual(len(products), 15)
        self.assertEqual(len(records), 1200)
        for pool in pools.values():
            self.assertEqual(len(pool), 20)
            a = candidates(records, pool)[0]
            b = candidates(records, reversed(pool))[0]
            self.assertEqual(a, b)
            self.assertEqual(rank(dict.fromkeys(reversed(pool), 1)), sorted(pool))

    def test_missing_judgments_never_become_negatives(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.csv"
            text = "product_id,influencer_id,reviewer_label\np,inf_1,\np,inf_2,0\n"
            path.write_text(text)
            self.assertEqual(read_pools(path)["p"], {2: 0})
            path.write_text(text + "p,inf_2,1\n")
            with self.assertRaises(ValueError):
                read_pools(path)

    def test_sensitivity_does_not_mutate_presets(self):
        for preset in service.OBJECTIVE_WEIGHTS.values():
            original = preset.copy()
            updated = shift(preset, preset["audience_relevance"]/2)
            self.assertAlmostEqual(sum(updated.values()), 1)
            self.assertGreater(updated[SEM], preset[SEM])
            self.assertEqual(preset, original)
            with self.assertRaises(ValueError):
                shift(preset, 2)
