"""Complementary views of measured response and peptide evidence."""

import hashlib
import math
from collections import defaultdict

import numpy as np

from .data import MAX_CELLS, MAX_FEATURES, DataError, Matrix, ident, numeric, table
from .geometry import adjust, band, chance, matched, norm, project, rank, rho, value


def peptide_table(text):
    """Peptide keys are opaque. A key must always identify the same protein."""
    _, it = table(text, ["specimen", "protein", "peptide", "value"], False, "peptide")
    rows = defaultdict(dict)
    names = {}
    seen = set()
    terms = {}
    keys = defaultdict(set)
    for i, cells, _ in it:
        s, g, k = [ident(x) for x in cells[:3]]
        if names.setdefault(g.casefold(), g) != g:
            raise DataError(f"Protein capitalization differs at row {i}.")
        if terms.setdefault(k, g) != g:
            raise DataError(f"Peptide key in row {i} maps to more than one protein.")
        if (s, k) in seen:
            raise DataError(
                f"Repeated specimen and peptide in row {i}. Collapse technical repeats first."
            )
        seen.add((s, k))
        val = numeric(cells[3], i)
        if math.isfinite(val):
            rows[s][k] = val
            keys[g].add(k)
        if len(names) > MAX_FEATURES or len(rows) > 12000 or len(names) * len(rows) * 3 > MAX_CELLS:
            raise DataError(
                "Reduce the specimen or protein count before forming the three peptide views."
            )
    features = sorted(keys)
    if not features:
        raise DataError("At least one observed peptide measurement is needed.")
    if any(
        g.casefold()
        in {
            "subject",
            "specimen",
            "response",
            "background",
            "agent",
            "layer",
            "cohort",
            "outcome",
            "treatment",
            "patient",
            "name",
            "email",
            "patientid",
        }
        for g in features
    ):
        raise DataError("Protein names must not use reserved identifiers or outcome labels.")
    index = {g: i for i, g in enumerate(features)}
    sides = {
        k: j % 2
        for g in features
        for j, k in enumerate(sorted(keys[g], key=lambda k: hashlib.sha256(k.encode()).digest()))
    }
    labels = ["All peptides", "Peptide half 1", "Peptide half 2"]
    layers = {k: {} for k in labels}
    counts = {k: {} for k in labels}
    for sid, kv in rows.items():
        block = [defaultdict(list) for k in labels]
        for k, v in kv.items():
            j = index[terms[k]]
            block[0][j].append(v)
            block[1 + sides[k]][j].append(v)
        for d, k in zip(block, labels):
            x = np.full(len(features), np.nan)
            q = np.zeros(len(features), int)
            for j, v in d.items():
                x[j] = float(np.median(v))
                q[j] = len(v)
            layers[k][sid] = x
            counts[k][sid] = q
    return Matrix(features, layers, counts, {})


def pair_lens(panel, cfg):
    """Test two-agent contrasts even when the third member is absent."""
    anchor = cfg["anchor"]
    ans = []
    for ix, b in enumerate(panel.backgrounds):
        if b == anchor:
            continue
        for j, k in [(0, 1), (0, 2), (1, 2)]:
            drugs = [cfg["agents"][j], cfg["agents"][k]]
            if any((b, d) not in panel.measures for d in drugs):
                continue
            m = matched(panel, drugs, [anchor, b], cfg["sign"], cfg["controls"], cfg["first"])
            n = len(m.ids)
            if n < 8:
                continue

            def delta(a):
                z = norm(rank(a.swapaxes(-1, -2)).swapaxes(-1, -2) if cfg["mode"] == "rank" else a)
                return (z[..., 0:1] - z[..., 1:2]) / np.sqrt(2.0)

            x, y = m.matrices
            left = delta(x)
            right = delta(y)
            r = rho(left, right)[0]
            if not np.isfinite(r):
                continue
            rng = np.random.default_rng(cfg["seed"] + 200 + ix)
            sim = []
            null = []
            for offset in range(0, cfg["repeats"], 64):
                q = min(64, cfg["repeats"] - offset)
                inds = rng.integers(n, size=(q, n))
                a, bx = delta(x[inds]), delta(y[inds])
                v = rho(a, bx)[:, 0]
                v[~(np.isfinite(a) & np.isfinite(bx)).all(axis=(1, 2))] = np.nan
                sim.extend(v)
                shuffled = rng.permuted(np.tile(np.arange(n), (q, 1)), axis=1)
                null.extend(rho(np.broadcast_to(left, (q, n, 1)), right[shuffled])[:, 0])
            ans.append(
                dict(background=b, agents=drugs, n=n, rho=value(r), ci=band(sim), p=chance(null, r))
            )
    for row, p in zip(ans, adjust([z["p"] for z in ans])):
        row["holm"] = p
    return ans


def substitutions(panel, cfg):
    """Replace one agent while preserving the reference subjects and specimens."""
    selected = cfg["agents"]
    anchor = cfg["anchor"]
    rows = []
    for drug in panel.agents:
        if drug in selected + cfg["controls"] or (anchor, drug) not in panel.measures:
            continue
        m = matched(panel, selected + [drug], [anchor], cfg["sign"], cfg["controls"], cfg["first"])
        if len(m.ids) < 8:
            continue
        v = m.matrices[0]
        base = project(v[:, :3], cfg["mode"])[1]
        if not np.isfinite(base).all() or np.ptp(v[:, 3]) == 0:
            continue
        for i, k in enumerate(selected):
            x = v[:, :3].copy()
            x[:, i] = v[:, 3]
            z = project(x, cfg["mode"])[1]
            rows.append(
                dict(
                    incoming=drug,
                    replaced=k,
                    n=len(m.ids),
                    baseline=float(base[0]),
                    share=float(z[0]),
                    delta=float(z[0] - base[0]),
                )
            )
    return rows


def stability(m, mode):
    """Describe influence and how much the orientation changes the two contrasts."""
    y = m.matrices[0]
    n = len(y)
    _, base = project(y, mode)
    pairs = []
    for ij in [(0, 1, 2), (0, 2, 1), (1, 2, 0)]:
        _, sh = project(y[:, ij], mode)
        pairs.append(dict(order=list(ij), shares=sh.tolist()))
    loo = []
    if n <= 650:
        for i, sid in enumerate(m.ids):
            f = project(np.delete(y, i, axis=0), mode)[1]
            if np.isfinite(f).all():
                loo.append(dict(subject=sid, changes=(f - base).tolist()))
        loo.sort(key=lambda a: -max(map(abs, a["changes"])))
    return dict(rotations=pairs, influence=loo)


def background_drift(pair, mode, repeats, seed):
    a, b = pair.matrices

    def similarity(x, y):
        p = project(x, mode)[1]
        q = project(y, mode)[1]
        return np.minimum(p, q).sum(axis=-1)

    rng = np.random.default_rng(seed)
    sims = []
    for k in range(0, repeats, 64):
        idx = rng.integers(0, len(a), size=(min(repeats - k, 64), len(a)))
        sims.extend(similarity(a[idx], b[idx]))
    return dict(overlap=value(similarity(a, b)), interval=band(sims))
