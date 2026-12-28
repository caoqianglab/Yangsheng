"""Stable run identity across JSON encoders, training jobs and frozen scores."""

import copy
import json
import unittest

from yangsheng.analysis import demo, inspect, run
from yangsheng.data import DataError
from yangsheng.export import archive
from yangsheng.transfer import normalized_score


class IdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.job = demo()
        cls.job["settings"].update(repeats=49, cycles=1, permutations=19, penalty=1.0)
        cls.trained = run(cls.job)

    def test_browser_integral_penalty(self):
        job = copy.deepcopy(self.job)
        job["settings"]["penalty"] = 1
        other = run(job, desktop=True)
        self.assertEqual(self.trained["id"], other["id"])
        self.assertEqual(archive(self.trained), archive(other))
        self.assertEqual(archive(self.trained, True), archive(other, True))

    def test_integer_percent_coverage(self):
        x = copy.deepcopy(self.job)
        x["settings"].update(coverage=1, penalty=2)
        cfg = inspect(x)["settings"]
        self.assertIs(type(cfg["penalty"]), float)
        self.assertIs(type(cfg["coverage"]), float)
        self.assertIs(type(x["settings"]["coverage"]), int)

    def test_whole_numbers_from_other_encoders(self):
        x = copy.deepcopy(self.job)
        x["settings"].update(sign=1.0, cycles=1.0, seed=1729.0, repeats=49.0, minimum=-0.0)
        self.assertEqual(archive(run(x)), archive(self.trained))

    def test_decimal_counts_stay_invalid(self):
        for key in ("sign", "cycles", "minimum", "seed", "repeats", "permutations"):
            for value in (1.1, False, "2", 49.25, float("nan"), float("inf")):
                with self.subTest(key=key, value=value), self.assertRaises(DataError):
                    inspect({**self.job, "settings": {key: value}})

    def test_decimal_parameter_does_not_lose_precision(self):
        x = copy.deepcopy(self.job)
        x["settings"].update(coverage=0.8112, penalty=1.000000001)
        cfg = inspect(x)["settings"]
        self.assertEqual(cfg["penalty"], 1.000000001)
        self.assertEqual(cfg["coverage"], 0.8112)
        self.assertNotEqual(run(x)["id"], self.trained["id"])

    def test_frozen_score_after_json_roundtrip(self):
        x = dict(
            model=self.trained["frozen"],
            external=self.job["external"],
            settings=dict(repeats=49, coverage=1.0),
        )
        y = json.loads(json.dumps(x, sort_keys=True))
        y["model"].update(penalty=1, direction=1.0)
        y["settings"].update(coverage=1, penalty=1)
        before = json.dumps(y)
        left, right = run(x), run(y, desktop=True)
        self.assertEqual(left["hashes"], right["hashes"])
        self.assertEqual(left["id"], right["id"])
        self.assertEqual(archive(left), archive(right))
        self.assertEqual(archive(left, True), archive(right, True))
        self.assertEqual(json.dumps(y), before)

    def test_normalization_including_zero(self):
        x = dict(features=["A"], axes=["shared", "between", "within"], weights=[[0, 1, -1]])
        y = dict(reversed(list(x.items())))
        y.update(weights=[[-0.0, 1.0, -1.0]])
        self.assertEqual(json.dumps(normalized_score(x)), json.dumps(normalized_score(y)))

    def test_bad_frozen_count_or_direction(self):
        for k, v in [("n", 2.5), ("direction", True), ("penalty", False), ("coverage", 0.0)]:
            with self.subTest(k=k, v=v), self.assertRaises(DataError):
                normalized_score({**self.trained["frozen"], k: v})

    def test_table_text_still_contributes_to_identity(self):
        x = copy.deepcopy(self.job)
        x["response"] = x["response"].replace("\r\n", "\n")
        self.assertNotEqual(run(x)["id"], self.trained["id"])

    def test_nonzero_score_change_is_detected(self):
        x = dict(model=self.trained["frozen"], external=self.job["external"], settings={"repeats": 49})
        y = copy.deepcopy(x)
        y["model"]["weights"][0][0] += 1e-11
        self.assertNotEqual(run(x)["id"], run(y)["id"])


if __name__ == "__main__":
    unittest.main()
