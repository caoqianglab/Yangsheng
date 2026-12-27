"""Patient-balanced decomposition of a matched three-agent assay."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import DataError

AXES = ("shared", "between", "within")
LABELS = ("Shared response", "Pair versus third", "Within pair")
BASIS = np.array([[1.0, 1, 1], [1, 1, -2], [1, -1, 0]]) / np.sqrt([3, 6, 2])[:, None]
EPS = 1e-12


def rank(x):
    """Midranks, one-based, along the last axis, for finite arrays."""
    a = np.asarray(x, dtype=float)
    order = np.argsort(a, axis=-1, kind="stable")
    n = a.shape[-1]
    asc = np.take_along_axis(a, order, axis=-1)
    same = asc[..., 1:] == asc[..., :-1]
    start = np.broadcast_to(np.arange(1, n + 1, dtype=float), a.shape).copy()
    end = start.copy()
    start[..., 1:][same] = 0
    end[..., :-1][same] = n + 1
    out = np.empty_like(start)
    np.put_along_axis(
        out,
        order,
        0.5
        * (
            np.maximum.accumulate(start, axis=-1)
            + np.minimum.accumulate(end[..., ::-1], axis=-1)[..., ::-1]
        ),
        axis=-1,
    )
    return out


def norm(a):
    # Translate before averaging to preserve small contrasts on large offsets.
    x = a - a[..., 0:1, :]
    x = x - x.mean(-2, keepdims=True)
    s = np.sqrt(np.mean(x * x, axis=-2, keepdims=True))
    return np.divide(
        x, s, out=np.full(x.shape, np.nan), where=(s > 0) & (np.ptp(a, axis=-2, keepdims=True) > 0)
    )


def column_ranks(a):
    return rank(np.swapaxes(a, -1, -2)).swapaxes(-1, -2)


def project(x, mode="rank"):
    a = np.asarray(x, dtype=float)
    if mode not in ("rank", "z"):
        raise DataError("Choose rank or standardized response.")
    if a.ndim < 2 or a.shape[-2] < 1 or not np.isfinite(a).all() or a.shape[-1] != 3:
        raise DataError("The three response columns must be finite.")
    z = norm(column_ranks(a) if mode == "rank" else a)
    scores = z @ BASIS.T
    return scores, np.mean(scores * scores, axis=-2) / 3


def rho(a, b):
    """Column-wise Spearman coefficient for finite, matched arrays."""
    a = np.asarray(a)
    b = np.asarray(b)
    if a.shape != b.shape:
        raise ValueError("Mismatched dimensions")

    def clean(scores):
        # Avoid arbitrary ranks for equal sums or differences of standardized ranks.
        x = np.round(scores, 12)
        z = norm(column_ranks(x))
        return np.where((np.ptp(x, axis=-2, keepdims=True) > 0), z, np.nan)

    return np.mean(clean(a) * clean(b), axis=-2)


def value(x):
    return float(x) if np.isfinite(x) else None


def band(x):
    v = np.asarray(x)
    v = v[np.isfinite(v)]
    return (
        [float(n) for n in np.percentile(v, [2.5, 97.5])]
        if len(v) >= 30 and len(v) >= 0.8 * len(x)
        else [None, None]
    )


def chance(null, observed, twosided=True):
    sim = np.asarray(null)
    v = sim[np.isfinite(sim)]
    if not np.isfinite(observed) or len(v) < max(19, 0.8 * len(sim)):
        return None
    test = np.abs(v) >= abs(observed) - EPS if twosided else v >= observed - EPS
    return (int(test.sum()) + 1) / (len(v) + 1)


def adjust(ps):
    """Holm adjustment, counting undefined preplanned hypotheses as untested."""
    ids = sorted([i for i, v in enumerate(ps) if v is not None], key=ps.__getitem__)
    corrected = [None] * len(ps)
    last = 0.0
    for j, i in enumerate(ids):
        last = max(last, min(1.0, (len(ps) - j) * ps[i]))
        corrected[i] = last
    return corrected


@dataclass
class Match:
    ids: list
    specimens: list
    matrices: list
    n_specimens: int


def matched(panel, agents, contexts, sign=1, controls=(), first=False, allowed=None):
    """Match specimens before collapsing their measurements within subjects."""
    columns = [[panel.measures.get((b, a), {}) for a in agents] for b in contexts]
    control = [panel.measures.get((contexts[0], a), {}) for a in controls]
    present = set.intersection(*(set(m) for m in [o for row in columns for o in row] + control))
    if allowed is not None:
        present.intersection_update(allowed)
    grouping = {}
    for k in sorted(present):
        grouping.setdefault(panel.subjects[k], []).append(k)
    ids = sorted(grouping)
    specimens = [grouping[g][:1] if first else grouping[g] for g in ids]
    mats = []
    for j, row in enumerate(columns):
        data = []
        for s in specimens:
            block = np.array([[m[key] for m in row] for key in s], float)
            if control:
                offset = np.median([[c[key] for c in control] for key in s], axis=1)
                block = block - offset[:, None]
            data.append(sign * block.mean(0))
        mats.append(np.asarray(data, dtype=float).reshape(len(ids), len(agents)))
    return Match(ids, specimens, mats, sum(map(len, specimens)))


def energy(x, mode="rank", repeats=499, seed=91):
    score, f = project(x, mode)
    if not np.isfinite(f).all():
        raise DataError("A selected agent is constant in this matched set. Change the panel.")
    rng = np.random.default_rng(seed)
    n = len(x)
    boot = []
    null = []
    for offset in range(0, repeats, 64):
        q = min(64, repeats - offset)
        indices = rng.integers(n, size=(q, n))
        boot.append(project(x[indices], mode)[1])
        scram = np.stack(
            [x[rng.permuted(np.tile(np.arange(n), (q, 1)), axis=1), j] for j in range(3)], axis=-1
        )
        null.append(project(scram, mode)[1])
    u = np.vstack(boot)
    v = np.vstack(null)
    stats = []
    for j, axis in enumerate(AXES):
        stats.append(
            dict(
                axis=axis,
                share=float(f[j]),
                ci=band(u[:, j]),
                null50=float(np.median(v[:, j])),
                p=chance(v[:, j] - 1 / 3, f[j] - 1 / 3),
                valid=int(np.isfinite(u[:, j]).sum()),
            )
        )
    return score, stats


def carry(x, y, mode="rank", repeats=499, seed=91):
    """Re-estimate coordinates after every paired resample, never pairing different units."""
    if len(x) != len(y):
        raise DataError("Backgrounds must be matched on the same units.")
    a, ea = project(x, mode)
    b, eb = project(y, mode)
    if not (np.isfinite(ea).all() and np.isfinite(eb).all()):
        raise DataError("A response is constant on this intersection.")
    point = rho(a, b)
    n = len(x)
    rng = np.random.default_rng(seed)
    boot = []
    null = []
    for offset in range(0, repeats, 48):
        q = min(48, repeats - offset)
        idx = rng.integers(n, size=(q, n))
        xa = project(x[idx], mode)[0]
        xb = project(y[idx], mode)[0]
        ok = np.all(np.isfinite(xa) & np.isfinite(xb), axis=(-2, -1))
        z = rho(xa, xb)
        z[~ok] = np.nan
        boot.append(z)
        shuffled = rng.permuted(np.tile(np.arange(n), (q, 1)), axis=1)
        null.append(rho(np.broadcast_to(a, (q, n, 3)), b[shuffled]))
    bb = np.vstack(boot)
    ns = np.vstack(null)
    measures = [
        dict(
            axis=k,
            rho=value(point[j]),
            ci=band(bb[:, j]),
            p=chance(ns[:, j], point[j]),
            anchor_share=float(ea[j]),
            other_share=float(eb[j]),
        )
        for j, k in enumerate(AXES)
    ]
    paired = [
        dict(axis=AXES[j], gap=value(point[0] - point[j]), ci=band(bb[:, 0] - bb[:, j])) for j in [1, 2]
    ]
    return measures, paired


def panels(panel, cfg):
    agents = cfg["agents"]
    anchor = cfg["anchor"]
    sign = cfg["sign"]
    ctrl = cfg["controls"]
    mode = cfg["mode"]
    reps = cfg["repeats"]
    seed = cfg["seed"]
    opts = dict(sign=sign, controls=ctrl, first=cfg["first"])
    base = matched(panel, agents, [anchor], **opts)
    if len(base.ids) < 8:
        raise DataError(
            f"Only {len(base.ids)} independent units have all selected measurements. At least eight are required."
        )
    raw = base.matrices[0]
    score, stats = energy(raw, mode, reps, seed)
    traces = []
    pairs = []
    for i, (id_, s, v, sc) in enumerate(zip(base.ids, base.specimens, raw, score)):
        traces.append(dict(subject=id_, replicates=len(s), raw=v.tolist(), scores=sc.tolist()))
    for j, b in enumerate(panel.backgrounds):
        if b == anchor:
            continue
        pair = matched(panel, agents, [anchor, b], **opts)
        info = dict(background=b, n=len(pair.ids), specimens=pair.n_specimens)
        if len(pair.ids) < 8:
            pairs.append(dict(**info, reason="Fewer than eight complete units."))
            continue
        try:
            axes, gaps = carry(*pair.matrices, mode, reps, seed + 101 + j)
            from .lenses import background_drift

            pairs.append(
                dict(
                    **info,
                    metrics=axes,
                    gaps=gaps,
                    **background_drift(pair, mode, reps, seed + 101 + j),
                )
            )
        except DataError as e:
            pairs.append(dict(**info, reason=str(e)))
    metrics = [item for p in pairs for item in p.get("metrics", [])]
    for item, p in zip(metrics, adjust([x["p"] for x in metrics])):
        item["holm"] = p
    return base, dict(
        n=len(base.ids),
        specimens=base.n_specimens,
        axes=stats,
        units=traces,
        correlations=(norm(column_ranks(raw)).T @ norm(column_ranks(raw)) / len(raw)).tolist(),
        contexts=pairs,
        base_excluded=len(panel.subjects) - sum(len(v) for v in base.specimens),
    )
