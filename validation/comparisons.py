"""Paired comparisons for fixed clinical scores and cross-system checks.

These exploratory comparisons interrogate the first external results. The source
model remains fixed for paired tests. Also inspect the dual resampling output.
"""

import sys
from pathlib import Path

import numpy as np
from markers import AGENTS
from scipy.stats import norm, rankdata, zscore
from stress import save
from transport import design, ext_matrix, fit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from yangsheng import analysis as app
from yangsheng.geometry import AXES, adjust, band, project
from yangsheng.learn import assemble, operator, order_counts, transform


def delong(y, z):
    case = z[y == 1]
    ctrl = z[y == 0]
    q = np.sign(np.round(case[:, None] - ctrl[None, :], 12)) * 0.5 + 0.5
    va = q.mean(axis=1)
    vb = q.mean(axis=0)
    cov = np.cov(va.T, ddof=1) / len(case) + np.cov(vb.T, ddof=1) / len(ctrl)
    return va.mean(0), cov


def pooled(t, W):
    groups = ["Study " + s + " bortezomib" for s in ("24", "25", "40")]
    rows = []
    rng = np.random.default_rng(719)
    for j, name in enumerate(AXES):
        vect = []
        for group in groups:
            names, X, y = ext_matrix(t, group)
            score = X @ W[:, j]
            vect.append((score[y == 1], score[y == 0]))
        c = sum(len(a) * len(b) for a, b in vect)
        accum = None
        for a, b in vect:

            def count(u, v):
                return (0.5 + 0.5 * np.sign(np.round(u[:, :, None] - v[:, None, :], 12))).sum(
                    axis=(1, 2)
                )

            Z = np.r_[a, b]
            ix = rng.permuted(np.tile(np.arange(len(Z)), (4999, 1)), axis=1)
            perm = count(Z[ix[:, : len(a)]], Z[ix[:, len(a) :]])
            boot = count(rng.choice(a, (1999, len(a))), rng.choice(b, (1999, len(b))))
            base = count(a[None], b[None])
            w = np.r_[base, boot, perm]
            accum = w if accum is None else accum + w
        accum = accum / c
        lo, hi = band(accum[1:2000])
        prob = (np.sum(np.abs(accum[2000:] - 0.5) >= abs(accum[0] - 0.5) - 1e-12) + 1) / 5000
        rows.append(dict(axis=name, n=98, pairs=c, c=accum[0], low=lo, high=hi, p=prob))
    for v, h in zip(rows, adjust([v["p"] for v in rows])):
        v["holm"] = h
    return rows


def main():
    derived, results = map(Path, sys.argv[1:3])
    p, m, t, cfg = design(derived)
    d = assemble(p, m, cfg)
    W = fit(d.x, d.y)
    B = fit(d.alt, d.y)
    drug = np.zeros_like(W)
    kept, (z,) = transform(d.x)
    drug[kept] = operator(z, 1.0) @ zscore(rankdata(d.y, axis=0))
    labels = [
        "Pair versus third",
        "Shared",
        "Bortezomib",
        "Ixazomib",
        "Carfilzomib",
        "CD138 pair versus third",
    ]
    weights = np.column_stack([W[:, 1], W[:, 0], drug, B[:, 1]])
    rows = []
    for group in [
        "Study 39 bortezomib",
        "Study 39 dexamethasone",
        "Study 25 bortezomib",
        "Study 40 bortezomib",
        "GSE68871 VTD",
    ]:
        names, X, Y = ext_matrix(t, group)
        if group == "GSE68871 VTD":
            Y = (Y >= 2).astype(float)
        z = X @ weights
        auc, cov = delong(Y, z)
        for i in range(1, len(labels)):
            delta = auc[0] - auc[i]
            se = np.sqrt(cov[0, 0] + cov[i, i] - 2 * cov[0, i])
            rows.append(
                dict(
                    cohort=group,
                    n=len(Y),
                    positives=int(Y.sum()),
                    reference=labels[0],
                    comparator=labels[i],
                    reference_auc=auc[0],
                    other_auc=auc[i],
                    delta=delta,
                    se=se,
                    low=delta - 1.96 * se,
                    high=delta + 1.96 * se,
                    p=2 * norm.sf(abs(delta / se)),
                )
            )
    for v, h in zip(rows, adjust([v["p"] for v in rows])):
        v["holm"] = h
    save(results / "paired_auc.csv", rows)
    save(results / "within_study_pool.csv", pooled(t, W))
    job = dict(
        response=(derived / "prism.csv").read_text(), markers=(derived / "ccle_markers.csv").read_text()
    )
    panel, matrix, *_ = app.parsed(job)
    items = []
    for layer, cutoff in [("Published protein", 0), ("Peptide half 1", 1), ("Peptide half 2", 1)]:
        opts = app.settings(
            panel, matrix, dict(agents=AGENTS, anchor="Primary", layer=layer, minimum=cutoff)
        )
        cells = assemble(panel, matrix, opts)
        assert m.features == matrix.features
        kept, (z,) = transform(cells.x)
        scores = z @ W[kept]
        y = project(cells.y)[0]
        retention = np.sum(W[kept] ** 2, axis=0) / np.sum(W**2, axis=0)
        mapped = np.sum(np.isin(kept, np.flatnonzero(np.any(W != 0, axis=1))))
        # Projected continuous outcomes contain structural ties after rotation.
        # Use the same difference tolerance as the fold-level validation.
        num, den = order_counts(y[None], scores[None])
        for j, axis in enumerate(AXES):
            pairs = int(den[0, j])
            c = num[0, j] / pairs if pairs else np.nan
            items.append(
                dict(
                    layer=layer,
                    axis=axis,
                    n=len(y),
                    mapped=mapped,
                    retained=retention[j],
                    c=c,
                    pairs=pairs,
                )
            )
    save(results / "protein_projection.csv", items)
    print("Completed paired and within-study comparisons.")


if __name__ == "__main__":
    main()
