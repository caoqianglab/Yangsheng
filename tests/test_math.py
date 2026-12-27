"""Analytic identities, adversarial scale checks and independent calculations."""

import itertools
import unittest

import numpy as np

from yangsheng import analysis as app
from yangsheng.data import DataError, molecular, responses, write_csv
from yangsheng.geometry import BASIS, adjust, carry, energy, matched, project, rank
from yangsheng.learn import operator, order_counts, response_split, splits, transform
from yangsheng.lenses import peptide_table
from yangsheng.transfer import evaluate, index


def manual_rank(v):
    return np.array([sum(b < a for b in v) + 0.5 * (1 + sum(a == b for b in v)) for a in v])


def empirical(train, y):
    return np.asarray([0.5 + sum(k < v for k in train) + 0.5 * sum(k == v for k in train) for v in y])


def slow_project(a):
    x = np.stack([manual_rank(c) for c in a.T], 1)
    x = (x - x.mean(0)) / x.std(0)
    s = np.stack(
        [
            x.sum(1) / np.sqrt(3),
            (x[:, 0] + x[:, 1] - 2 * x[:, 2]) / np.sqrt(6),
            (x[:, 0] - x[:, 1]) / np.sqrt(2),
        ],
        1,
    )
    return s, (s * s).mean(0) / 3


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(81)
        self.x = self.rng.integers(0, 7, size=(55, 3))

    def test_basis(self):
        np.testing.assert_allclose(BASIS @ BASIS.T, np.eye(3), atol=1.0e-15)

    def test_ties(self):
        for n in [1, 2, 3, 50, 80]:
            x = self.rng.integers(-3, 6, (2, 3, n))
            np.testing.assert_array_equal(rank(x), np.apply_along_axis(manual_rank, -1, x))

    def test_independent_coordinate_math(self):
        s, sh = project(self.x)
        m, r = slow_project(self.x)
        np.testing.assert_allclose(s, m, atol=1e-14)
        np.testing.assert_allclose(sh, r)
        self.assertAlmostEqual(sh.sum(), 1.0)

    def test_agreement_by_hand(self):
        x = np.arange(10)
        s, v = project(np.c_[x, x, x])
        np.testing.assert_allclose(v, [1, 0, 0], atol=1e-15)
        a, b = carry(np.c_[x, x, x], np.c_[x, x, x], repeats=49)
        self.assertIsNone(a[1]["rho"])
        self.assertIsNone(a[2]["rho"])
        self.assertAlmostEqual(a[0]["rho"], 1.0)

    def test_analytic_opposite(self):
        x = np.arange(51)
        s, v = project(np.c_[x, x, -x])
        np.testing.assert_allclose(v, [1 / 9, 8 / 9, 0], atol=1e-15)

    def test_numerical_stability_large_offset(self):
        # Differences between represented double values can be much smaller than their offset.
        a = self.rng.integers(0, 9, (101, 3)).astype(float) * 2 + 1e16
        s, v = project(a, "z")
        np.testing.assert_allclose(s.mean(0), 0.0, atol=5e-13)
        np.testing.assert_allclose(v, project(a - a[0], "z")[1], atol=1e-12)

    def test_permuting_axes(self):
        z, v = project(self.x)
        for perm in itertools.permutations(range(3)):
            s, u = project(self.x[:, perm])
            self.assertAlmostEqual(u[0], v[0])
            self.assertAlmostEqual(u.sum(), 1.0)
        s, u = project(self.x[:, [1, 0, 2]])
        np.testing.assert_allclose(z[:, 2], -s[:, 2], atol=1e-13)
        np.testing.assert_allclose(z[:, :2], s[:, :2], atol=1e-13)

    def test_monotone_and_sign_flip(self):
        s, u = project(self.x)
        a, b = project(np.exp(self.x))
        np.testing.assert_allclose(a, s, atol=1.0e-14)
        np.testing.assert_allclose(project(-self.x)[0], -s, atol=1.0e-14)

    def test_degenerate(self):
        self.assertRaises(DataError, energy, np.ones((20, 3)))
        self.assertRaises(DataError, energy, np.full((20, 3), 0.1), "z")
        self.assertRaises(DataError, project, np.array([[np.nan, 2, 3]]))

    def test_holm(self):
        np.testing.assert_allclose(adjust([0.02, 0.04, 0.001]), [0.04, 0.04, 0.003])
        self.assertEqual(adjust([0.05, None]), [0.10, None])

    def test_pairing_precedes_repeat_averaging(self):
        h = ["subject", "specimen", "agent", "background", "response"]
        rows = [h]
        for unit, sp, mm in [("u", "v1", 1), ("u", "v2", 5), ("u", "v3", 9), ("z", "v4", 3)]:
            for j, a in enumerate("ABCD"):
                rows.append([unit, sp, a, "r", mm + j])
                if not (sp == "v2" and a == "B"):
                    rows.append([unit, sp, a, "s", 7 + mm + j])
        p = responses(write_csv(rows))
        m = matched(p, ["A", "B", "C"], ["r", "s"])
        self.assertEqual(m.ids, ["u", "z"])
        self.assertEqual(m.specimens, [["v1", "v3"], ["v4"]])
        self.assertEqual(m.n_specimens, 3)
        np.testing.assert_array_equal(m.matrices[0][0], [5, 6, 7])
        m = matched(p, ["A", "B", "C"], ["r", "s"], sign=-1, controls=["D"], first=True)
        np.testing.assert_array_equal(m.matrices[0][0], [3, 2, 1])
        np.testing.assert_array_equal(m.matrices[1][0], [-4, -5, -6])

    def test_matched_constant_and_negation(self):
        y = self.x[::-1]
        a, b = carry(self.x, y, repeats=59)
        c, d = carry(-self.x, -y, repeats=59)
        np.testing.assert_allclose([v["rho"] for v in a], [v["rho"] for v in c], atol=1e-12)


class PredictionTests(unittest.TestCase):
    def test_continuous_projection_roundoff_is_not_a_comparison(self):
        y = np.array([[[0.1 + 0.2], [0.3], [0.6], [0.8]]])
        pred = np.array([[[0.2], [0.1], [0.4], [0.4]]])
        num, den = order_counts(y, pred)
        self.assertEqual(den[0, 0], 5)
        self.assertEqual(num[0, 0], 4.5)

    def test_distinguishable_projection_differences_remain_comparable(self):
        y = np.array([[[0.0], [1e-8], [0.8]]])
        num, den = order_counts(y, -y)
        self.assertEqual(den[0, 0], 3)
        self.assertEqual(num[0, 0], 0)

    def setUp(self):
        self.rng = np.random.default_rng(3)

    def test_rank_transform_unseen_extremes(self):
        train = np.array([[2.0, np.nan], [2, 0], [5, 0], [6, 0], [7, 0]])
        hold = np.array([[1, 0], [2, 0], [3, 0], [9, 1], [np.nan, 0]])
        ids, (x, xt) = transform(train, [hold])
        self.assertEqual(list(ids), [0])
        y = manual_rank(train[:, 0])
        np.testing.assert_allclose(xt[:, 0], (np.array([0.5, 1.5, 2.5, 5.5, 3]) - y.mean()) / y.std())

    def test_label_transform_matches_scalar(self):
        y = self.rng.integers(0, 6, (13, 35, 3)).astype(float)
        train = np.arange(26)
        val = np.arange(26, 35)
        for mode in ["rank", "z"]:
            u, v = response_split(y, train, val, mode)
            for j, a in enumerate(y):
                tr = a[train]
                te = a[val]
                if mode == "rank":
                    te = np.stack([empirical(c, d) for c, d in zip(tr.T, te.T)], axis=1)
                    tr = np.stack([manual_rank(c) for c in tr.T], axis=1)
                for into, item in [(u, tr), (v, te)]:
                    np.testing.assert_allclose(
                        into[j], ((item - tr.mean(0)) / tr.std(0)) @ BASIS.T, atol=1e-13
                    )

    def test_no_dependence_on_other_test_points(self):
        x = self.rng.normal(size=(1, 90, 3))
        a, b = np.arange(70), np.arange(70, 90)
        u, v = response_split(x, a, b, "rank")
        x[0, b[1:], :] *= 30000
        q, t = response_split(x, a, b, "rank")
        np.testing.assert_allclose(q, u)
        np.testing.assert_allclose(v[:, 0], t[:, 0])

    def test_operator_augmented_least_squares(self):
        for n, d in [(20, 11), (13, 44), (25, 25)]:
            x = self.rng.normal(size=(n, d))
            y = self.rng.normal(size=(n, 3))
            lhs = np.r_[x, np.eye(d) * np.sqrt(n * 0.35)]
            rhs = np.r_[y, np.zeros((d, 3))]
            gold = np.linalg.lstsq(lhs, rhs, rcond=None)[0]
            np.testing.assert_allclose(operator(x, 0.35) @ y, gold, atol=1e-13)

    def test_concordance_brute_force(self):
        for n in [5, 21, 78]:
            for _ in range(8):
                z = self.rng.integers(-3, 3, (n, 3))
                p = self.rng.integers(-4, 6, (n, 3))
                q, d = order_counts(z[None], p[None])
                for j in range(3):
                    y = z[:, j]
                    h = p[:, j]
                    scores = [
                        (np.sign(h[a] - h[b]) + 1) * 0.5
                        for a in range(n)
                        for b in range(n)
                        if y[a] > y[b]
                    ]
                    c, count = index(y, h)
                    self.assertEqual(count, len(scores))
                    self.assertEqual(d[0, j], count)
                    if count:
                        self.assertAlmostEqual(c, np.mean(scores))
                        self.assertAlmostEqual(c, q[0, j] / count)

    def test_concordance_tied_predictions(self):
        self.assertEqual(index(np.arange(9), np.ones(9)), (0.5, 36))
        self.assertEqual(index(np.array([0, 0, 1, 1]), np.array([0.1, 0.4, 0.35, 0.8])), (0.75, 4))

    def test_splits(self):
        for j in range(4):
            seen = []
            for rep, fold, tr, te in splits(61, 5, 4, 111):
                if rep != j:
                    continue
                seen += list(te)
                self.assertFalse(set(tr) & set(te))
            self.assertEqual(sorted(seen), list(range(61)))

    def test_external_labels_do_not_change_score(self):
        data = app.demo()
        ext = molecular(data["external"], True)
        m = {
            "axes": ["shared", "between", "within"],
            "features": ["Protein 01", "Protein 02", "Protein 03"],
            "weights": [[0, 1, 1], [1, 0, -1], [2, 0, 1]],
        }
        a = evaluate(m, ext, 49, 13)
        for d in ext.labels.values():
            for k in d:
                d[k] = 1 - d[k]
        b = evaluate(m, ext, 49, 13)
        for l, q in zip(a, b):
            np.testing.assert_equal(
                [x["scores"] for x in l["units"]], [x["scores"] for x in q["units"]]
            )
            for u, w in zip(l["metrics"], q["metrics"]):
                if u["c"] is not None:
                    self.assertAlmostEqual(u["c"] + w["c"], 1)

    def test_no_mapping(self):
        ext = molecular("subject,cohort,outcome,Abc\ns1,n,1,34\ns2,n,0,11", True)
        m = dict(axes=["shared","between","within"], features=["ABC"], weights=[[1, 1, 1]])
        self.assertEqual(evaluate(m, ext, 49, 13)[0]["mapped"], 0)

    def test_unique_peptides(self):
        rows = [["specimen", "protein", "peptide", "value"]]
        for s in range(4):
            for j in range(5):
                rows.append([str(s), "X", str(j), float(j + s)])
        x = peptide_table(write_csv(rows))
        y = peptide_table(write_csv([rows[0]] + rows[:0:-1]))
        for k in x.layers:
            for s in x.layers[k]:
                np.testing.assert_equal(x.layers[k][s], y.layers[k][s])
                self.assertEqual(
                    x.counts[k][s][0], {"All peptides": 5, "Peptide half 1": 3, "Peptide half 2": 2}[k]
                )

    def test_end_to_end_determinism(self):
        job = app.demo()
        job["settings"].update(repeats=49, permutations=19, cycles=1)
        a = app.run(job)
        b = app.run(job)
        self.assertEqual(app.canonical(a), app.canonical(b))
        self.assertEqual(a["response"]["n"], 90)
        self.assertEqual(a["model"]["n"], 90)
        self.assertEqual(len(a["model"]["assignments"]), 90)
        for v in a["model"]["metrics"]:
            self.assertGreater(v["pairs"], 0)


if __name__ == "__main__":
    unittest.main()
