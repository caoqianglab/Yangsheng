"""Fold-local learning on measured molecular profiles and out-of-domain transfer."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import DataError
from .geometry import (
    AXES,
    BASIS,
    adjust,
    band,
    chance,
    column_ranks,
    matched,
    norm,
    project,
    rank,
    value,
)


def supported(matrix, layer, key, minimum):
    arr = matrix.layers[layer][key]
    if minimum:
        return np.where(matrix.counts[layer][key] >= minimum, arr, np.nan)
    return arr


def nanmean(block):
    a = np.asarray(block)
    n = np.isfinite(a).sum(0)
    return np.divide(np.nansum(a, 0), n, out=np.full(a.shape[1], np.nan), where=n > 0)


@dataclass
class Data:
    ids: list
    visits: int
    x: np.ndarray
    alt: np.ndarray | None
    y: np.ndarray
    support: list


def assemble(panel, matrix, cfg):
    """Match molecules to the exact specimens with response, then average by unit."""
    layer = cfg["layer"]
    alt = cfg["alternate"]
    layers = [layer] + ([alt] if alt else [])
    counts = cfg["minimum"]
    keep = set.intersection(*(set(matrix.layers[k]) for k in layers))
    keep = {s for s in keep if all(np.isfinite(supported(matrix, k, s, counts)).any() for k in layers)}
    if cfg["background_fit"] != cfg["anchor"] and cfg["controls"]:
        raise DataError("Change the anchor to fit a different background with controls.")
    unit = matched(
        panel,
        cfg["agents"],
        [cfg["background_fit"]],
        cfg["sign"],
        cfg["controls"],
        cfg["first"],
        allowed=keep,
    )
    if len(unit.ids) < 15:
        raise DataError(
            f"{len(unit.ids)} units have paired marker and response measurements. A model requires 15. Check specimen IDs, layers and peptide support."
        )
    if len(unit.ids) > 1500:
        raise DataError("Limit the modelling set to 1,500 independent units.")
    views = []
    for name in layers:
        views.append(
            np.stack(
                [
                    nanmean([supported(matrix, name, s, counts) for s in visits])
                    for visits in unit.specimens
                ]
            )
        )
    raw = unit.matrices[0]
    if not np.isfinite(project(raw, cfg["mode"])[0]).all():
        raise DataError("A response is constant in the modelling intersection.")
    outcomes = project(raw, cfg["mode"])[0]
    supp = []
    for j, g in enumerate(matrix.features):
        counts_by = [
            v[j] for ss in unit.specimens for s in ss for v in [matrix.counts[layer][s]] if v[j] >= 0
        ]
        m = dict(
            feature=g,
            n=int(np.isfinite(views[0][:, j]).sum()),
            peptides=value(np.median(counts_by)) if counts_by else None,
        )
        measured = np.isfinite(views[0][:, j])
        m["association"] = [None] * 3
        if measured.sum() >= 8 and np.ptp(views[0][measured, j]) > 0:
            r = np.round(outcomes[measured], 12)
            xx = norm(column_ranks(views[0][measured, j, None]))
            m["association"] = [value(v) for v in np.mean(xx * norm(column_ranks(r)), axis=0)]
        if alt:
            ok = np.isfinite(views[0][:, j]) & np.isfinite(views[1][:, j])
            m.update(
                alternate=int(np.isfinite(views[1][:, j]).sum()), both=int(ok.sum()), agreement=None
            )
            if ok.sum() >= 5:
                v, w = [v[ok, j, None] for v in views]
                if np.ptp(v) > 0 and np.ptp(w) > 0:
                    m["agreement"] = value(np.mean(norm(column_ranks(v)) * norm(column_ranks(w))))
        supp.append(m)
    return Data(unit.ids, unit.n_specimens, views[0], views[1] if alt else None, raw, supp)


def scaling(a, coverage):
    ok = np.isfinite(a)
    covered = ok.sum(0) >= max(3, np.ceil(len(a) * coverage))
    return np.flatnonzero(
        covered & (np.max(np.where(ok, a, -np.inf), axis=0) > np.min(np.where(ok, a, np.inf), axis=0))
    )


def transform(a, hold=(), coverage=0.7):
    """Train midranks only. Apply their empirical CDF to future readings."""
    ids = scaling(a, coverage)
    if not len(ids):
        raise DataError(
            "No variable feature meets training coverage in a fold. Review missing cells or the support filter."
        )
    out = [np.zeros((len(x), len(ids))) for x in [a, *hold]]
    for k, j in enumerate(ids):
        train = np.sort(a[np.isfinite(a[:, j]), j])
        z = rank(train)
        mu = z.mean()
        sd = z.std()
        for into, data in zip(out, [a, *hold]):
            v = data[:, j]
            ok = np.isfinite(v)
            r = 0.5 + 0.5 * (
                np.searchsorted(train, v[ok], side="left") + np.searchsorted(train, v[ok], side="right")
            )
            into[ok, k] = (r - mu) / sd
    return ids, out


def operator(x, reg):
    """Ridge coefficients on centered targets with lambda = reg * n."""
    n, p = x.shape
    if p <= n:
        return np.linalg.solve(x.T @ x + (reg * n) * np.eye(p), x.T)
    return np.linalg.solve(x @ x.T + (reg * n) * np.eye(n), x).T


def response_split(pool, train, test, mode):
    """Vectorized response transform. Shape of pool is permutation x unit x agent."""
    a = pool[:, train, :]
    b = pool[:, test, :]
    if mode == "rank":
        # Offset each permutation so binary searches stay inside the corresponding row.
        nr = len(train)
        q = len(pool)
        r = column_ranks(a)
        maps = np.empty(b.shape)
        for j in range(3):
            joined = np.concatenate([a[:, :, j], b[:, :, j]], 1)
            _, indices = np.unique(joined.ravel(), return_inverse=True)
            indices = indices.reshape(q, -1)
            grid = indices + np.arange(q)[:, None] * (int(indices.max()) + 2)
            sorted_grid = np.sort(grid[:, :nr], axis=1).ravel()
            left = np.searchsorted(sorted_grid, grid[:, nr:], side="left")
            right = np.searchsorted(sorted_grid, grid[:, nr:], side="right")
            maps[:, :, j] = 0.5 + 0.5 * (left + right) - np.arange(q)[:, None] * nr
        a = r
        b = maps
    if mode == "z":
        reference = a[:, 0:1, :]
        a = a - reference
        b = b - reference
    avg = a.mean(1, keepdims=True)
    std = a.std(1, keepdims=True)
    var = np.ptp(a, axis=1, keepdims=True) > 0
    std = np.where(var, std, np.nan)
    return ((a - avg) / std) @ BASIS.T, ((b - avg) / std) @ BASIS.T


def order_counts(y, pred):
    """Concordant pairs plus half of prediction ties. Drop outcome ties."""
    i, j = np.triu_indices(y.shape[1], 1)
    delta = np.sign(np.round(y[:, i] - y[:, j], 12))
    valid = (np.abs(delta) > 0) & np.isfinite(delta)
    den = valid.sum(axis=1)
    diff = np.sign(np.round(pred[:, i] - pred[:, j], 12))
    num = np.where(valid, (1 + delta * diff) / 2, 0.0).sum(axis=1)
    return num, den


def splits(n, k, repeats, seed):
    rng = np.random.default_rng(seed)
    for repeat in range(repeats):
        for j, hold in enumerate(np.array_split(rng.permutation(n), k)):
            yield repeat, j, np.setdiff1d(np.arange(n), hold), np.sort(hold)


def fit_coefficients(data, features, cfg):
    ids, (x,) = transform(data.x, coverage=cfg["coverage"])
    y, _ = project(data.y, cfg["mode"])
    w = operator(x, cfg["penalty"]) @ y
    weights = w.copy()
    weights[:, np.ptp(np.round(y, 12), axis=0) == 0] = 0.0
    return dict(
        features=[features[j] for j in ids],
        weights=weights.tolist(),
        n=len(x),
        axes=list(AXES),
        agents=cfg["agents"],
        anchor=cfg["background_fit"],
        direction=cfg["sign"],
        layer=cfg["layer"],
        penalty=cfg["penalty"],
        coverage=cfg["coverage"],
        mode=cfg["mode"],
    )


def cv(data, features, cfg):
    """Permute three-column responses together and refit both models per fold."""
    n = len(data.ids)
    seed = cfg["seed"]
    k = 5
    R = cfg["cycles"]
    P = cfg["permutations"] + 1
    rng = np.random.default_rng(seed + 7001)
    perms = np.vstack([np.arange(n)] + [rng.permutation(n) for _ in range(P - 1)])
    metric = ["ridge", "single"] + (["alternate"] if data.alt is not None else [])
    total = np.zeros((P, len(metric), 3))
    den = np.zeros((P, 3))
    retained = np.zeros(len(features), int)
    signs = np.zeros((len(features), 3), int)
    picked = np.zeros_like(signs)
    folds = []
    foldscores = []
    valid_permutation = np.ones(P, dtype=bool)
    for repeat, j, train, test in splits(n, k, R, seed):
        testviews = [data.x[test]] + ([data.alt[test]] if data.alt is not None else [])
        ids, (x, v, *v2) = transform(data.x[train], testviews, cfg["coverage"])
        retained[ids] += 1
        op = operator(x, cfg["penalty"])
        hats = [z @ op for z in [v, *v2]]
        xn = x / np.linalg.norm(x, axis=0)
        folds.append(
            dict(repeat=repeat + 1, fold=j + 1, train=len(train), test=len(test), features=len(ids))
        )
        batch = max(1, min(64, int(400000 / max(1, len(test) ** 2))))
        for start in range(0, P, batch):
            sl = slice(start, min(P, start + batch))
            a, b = response_split(data.y[perms[sl]], train, test, cfg["mode"])
            valid_permutation[sl] &= np.isfinite(a).all(axis=(1, 2))
            if start == 0 and not np.isfinite(a[0]).all():
                raise DataError(
                    "A training fold contains a constant response. Provide more variable units."
                )
            r = xn.T @ a
            best = np.argmax(np.abs(r), axis=1)
            direction = np.sign(np.take_along_axis(r, best[:, None, :], 1))
            single = np.transpose(v[:, best], (1, 0, 2)) * direction
            predictions = [hats[0] @ a, single] + ([hats[1] @ a] if v2 else [])
            if start == 0:
                coeff = op @ a[0]
                signs[ids] += np.sign(np.round(coeff, 12)).astype(int)
                picked[ids[best[0]], np.arange(3)] += 1
            for z, p in enumerate(predictions):
                num, count = order_counts(b, p)
                total[sl, z] += num
                if z == 0:
                    den[sl] += count
                if start == 0:
                    folds[-1][metric[z]] = [
                        value(i / t) if t else None for i, t in zip(num[0], count[0])
                    ]
            if start == 0:
                for u, t in enumerate(test):
                    foldscores.append(
                        dict(
                            subject=data.ids[t],
                            repeat=repeat + 1,
                            fold=j + 1,
                            observed=b[0, u].tolist(),
                            **{m: p[0, u].tolist() for m, p in zip(metric, predictions)},
                        )
                    )
    vals = np.divide(
        total, den[:, None, :], out=np.full(total.shape, np.nan), where=den[:, None, :] > 0
    )
    vals[~valid_permutation] = np.nan
    results = []
    for j, key in enumerate(AXES):
        summary = dict(axis=key, pairs=int(den[0, j]))
        for k, m in enumerate(metric):
            z = vals[:, k, j]
            summary[m] = dict(c=value(z[0]), p=chance(z[1:] - 0.5, z[0] - 0.5), null=band(z[1:]))
        summary["vs_single"] = value(vals[0, 0, j] - vals[0, 1, j])
        if data.alt is not None:
            summary["change"] = value(vals[0, 2, j] - vals[0, 0, j])
        results.append(summary)
    for item, p in zip(results, adjust([x["ridge"]["p"] for x in results])):
        item["ridge"]["holm"] = p
    model = fit_coefficients(data, features, cfg)
    coef = dict(zip(model["features"], model["weights"]))
    for i, row in enumerate(data.support):
        row.update(
            retained=int(retained[i]),
            sign_sum=signs[i].tolist(),
            picked=picked[i].tolist(),
            coefficients=coef.get(row["feature"]),
        )
    return dict(
        n=n,
        specimens=data.visits,
        metrics=results,
        features=data.support,
        folds=folds,
        assignments=foldscores,
        frozen=model,
    )
