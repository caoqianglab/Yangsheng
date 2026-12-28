"""External mapping without access to training rows or to fitted outcomes."""

import numpy as np

from .data import DataError, ident
from .geometry import AXES, adjust, band, chance, value
from .learn import scaling, transform


def index(y, p):
    """Order concordance using a Fenwick tree. Ordinal or binary outcome."""
    y = np.asarray(y)
    p = np.asarray(p)
    if y.ndim != 1 or y.shape != p.shape or not (np.isfinite(y).all() and np.isfinite(p).all()):
        raise DataError("Order concordance requires matching finite vectors.")
    ix = np.argsort(y)
    v = y[ix]
    _, loc = np.unique(np.round(p[ix], 12), return_inverse=True)
    cap = len(y) + 1
    tree = [0] * cap
    lo = 0
    num = 0
    den = 0

    def prefix(i):
        s = 0
        while i:
            s += tree[i]
            i -= i & -i
        return s

    for hi in list(np.flatnonzero(v[:-1] != v[1:]) + 1) + [len(v)]:
        # Query all subjects at a common outcome before counting any of them.
        for r in loc[lo:hi]:
            j = int(r)
            num += prefix(j) + prefix(j + 1)
        den += int(hi - lo) * int(lo)
        for r in loc[lo:hi]:
            j = int(r) + 1
            while j < cap:
                tree[j] += 1
                j += j & -j
        lo = hi
    return (num / (2 * den) if den else np.nan), den


def concordance(y, p, repeats, seed):
    c, pairs = index(y, p)
    if not pairs or np.ptp(np.round(p, 12)) == 0:
        return dict(c=None, pairs=int(pairs), ci=[None, None], p=None)
    rng = np.random.default_rng(seed)
    boot = []
    null = []
    for _ in range(repeats):
        ix = rng.integers(0, len(y), size=len(y))
        boot.append(index(y[ix], p[ix])[0])
        null.append(index(rng.permutation(y), p)[0])
    return dict(c=c, pairs=int(pairs), ci=band(boot), p=chance(np.array(null) - 0.5, c - 0.5))


SCORE_FIELDS = (
    "features", "weights", "n", "axes", "agents", "anchor",
    "direction", "layer", "penalty", "coverage", "mode",
)


def checked(model):
    if not isinstance(model, dict) or model.get("axes") != list(AXES):
        raise DataError("Use a Yangsheng frozen score with three axes.")
    if not set(model).issubset(SCORE_FIELDS):
        raise DataError("The score contains unknown fields. Use the original score export.")
    if "agents" in model and (
        not isinstance(model["agents"], list)
        or len(model["agents"]) != 3
        or not all(isinstance(v, str) and ident(v) == v for v in model["agents"])
    ):
        raise DataError("The score must contain a three-agent description.")
    for key in ("anchor", "layer"):
        if key in model and (not isinstance(model[key], str) or ident(model[key]) != model[key]):
            raise DataError("Invalid frozen score description.")
    for key, low, high in [("coverage", 0.3, 1.0), ("penalty", 0.001, 1000), ("n", 1, 1500)]:
        if key in model and (type(model[key]) not in (float, int) or not low <= model[key] <= high):
            raise DataError("A frozen score parameter is outside the supported range.")
    if "n" in model and int(model["n"]) != model["n"]:
        raise DataError("The training count must be a whole number.")
    sign = model.get("direction", 1)
    if (
        model.get("mode", "rank") not in ("rank", "z")
        or type(sign) not in (int, float)
        or sign not in (1, -1)
    ):
        raise DataError("Invalid frozen response direction or scale.")
    feats = model.get("features")
    if (
        not isinstance(feats, list)
        or not 1 <= len(feats) <= 1500
        or not all(isinstance(x, str) and ident(x) == x for x in feats)
    ):
        raise DataError("The score has invalid feature names.")
    if len(set(g.casefold() for g in feats)) != len(feats):
        raise DataError("Frozen feature names must be unique.")
    raw = model.get("weights")
    if not isinstance(raw, list) or not all(
        isinstance(row, list) and all(type(n) in (int, float) for n in row) for row in raw
    ):
        raise DataError("Frozen weights must be numeric.")
    try:
        w = np.array(model["weights"], float)
    except (ValueError, KeyError, TypeError, OverflowError):
        raise DataError("Cannot read the coefficient matrix.") from None
    if w.shape != (len(feats), 3) or not np.isfinite(w).all() or np.any(np.abs(w) > 1e10):
        raise DataError("Provide one finite row of three coefficients per marker.")
    return feats, w


def normalized_score(model):
    """Restore types and field order after a browser JSON round trip."""
    _, weights = checked(model)
    # JavaScript writes 1.0 as 1 and negative zero as 0. Normalize before
    # fingerprinting and export, preserving the original input object.
    result = {k: model[k] for k in SCORE_FIELDS if k in model}
    weights[weights == 0] = 0.0
    result["weights"] = weights.tolist()
    for k in ("penalty", "coverage"):
        if k in result:
            result[k] = float(result[k])
    for k in ("n", "direction"):
        if k in result:
            result[k] = int(result[k])
    return result


def evaluate(model, ext, repeats, seed, coverage=0.7):
    feats, coef = checked(model)
    lookup = {v: i for i, v in enumerate(ext.features)}
    terms = []
    for ix, (name, matrix) in enumerate(ext.layers.items()):
        ids = sorted(matrix)
        X = np.array(
            [[matrix[k][lookup[f]] if f in lookup else np.nan for f in feats] for k in ids], float
        )
        y = np.array([ext.labels[name][k] for k in ids], float)
        part = dict(
            cohort=name,
            available=len(ids),
            labelled=int(np.isfinite(y).sum()),
            total_features=len(feats),
        )
        terms.append(part)
        mapped = scaling(X, coverage)
        part.update(mapped=len(mapped), features=[feats[i] for i in mapped])
        if not len(mapped):
            part["reason"] = "No variable exact matches meet cohort coverage."
            continue
        ixmap, (z,) = transform(X, coverage=coverage)
        wg = coef[ixmap]
        all2 = np.sum(coef**2, axis=0)
        norm2 = np.sum(wg**2, axis=0)
        present = np.isfinite(X[:, ixmap]) @ (wg**2)
        score = z @ wg
        rows = []
        for j, axis in enumerate(AXES):
            valid = (present[:, j] >= norm2[j] * 0.5) & np.isfinite(y) & (norm2[j] > 0)
            m = dict(
                axis=axis,
                retention=value(norm2[j] / all2[j]) if all2[j] > 0 else None,
                n=int(valid.sum()),
                levels=int(len(np.unique(y[valid]))),
                pairs=0,
                c=None,
                ci=[None, None],
                p=None,
            )
            if valid.sum() >= 5 and m["levels"] >= 2:
                m.update(concordance(y[valid], score[valid, j], repeats, seed + 701 + ix))
            rows.append(m)
        part["metrics"] = rows
        part["units"] = [
            dict(
                subject=k,
                outcome=value(y[i]),
                scores=[
                    value(score[i, j]) if present[i, j] >= 0.5 * norm2[j] and norm2[j] > 0 else None
                    for j in range(3)
                ],
            )
            for i, k in enumerate(ids)
        ]
    tests = [r for t in terms for r in t.get("metrics", [])]
    for item, p in zip(tests, adjust([t["p"] for t in tests])):
        item["holm"] = p
    return terms
