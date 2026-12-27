"""Post-fit sensitivity analyses. No external clinical labels are used to train a model."""

# Set BLAS limits before importing NumPy or spawning parallel workers.
# ruff: noqa: E402
import os

for env in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[env] = "1"
import csv
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from markers import AGENTS, ANCHOR, MARKERS, SETS
from scipy.special import expit
from scipy.stats import norm, rankdata, spearmanr, zscore
from stress import save

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from yangsheng import analysis as app
from yangsheng.geometry import AXES, adjust, band, project
from yangsheng.learn import assemble, operator, transform
from yangsheng.transfer import index


def read_geo(src):
    with gzip.open(src / "Maps" / "GPL96.annot.gz", "rt", encoding="latin1") as f:
        next(k for k in f if k.startswith("ID\tGene title\tGene symbol"))
        genes = set(MARKERS)
        names = {r[0]: r[2] for r in csv.reader(f, delimiter="\t") if len(r) > 2 and r[2] in genes}
    with gzip.open(next((src / "GSE9782").glob("*GPL96*gz")), "rt", encoding="latin1") as f:
        attrs = []
        it = csv.reader(f, delimiter="\t")
        for r in it:
            if r[:1] == ["!Sample_characteristics_ch1"]:
                attrs.append(r[1:])
            if r[:1] == ["ID_REF"]:
                ids = r[1:]
                break
        probes = defaultdict(list)
        for r in it:
            if r and r[0] in names:
                probes[names[r[0]]].append([float(x) for x in r[1:]])
    labels = {
        s: dict(k.split(" = ", 1) for k in fields if " = " in k) for s, fields in zip(ids, zip(*attrs))
    }
    assert all(
        (v["PGx_Responder"] == "R") == (v["PGx_Response"] in ["MR", "PR", "CR"])
        for v in labels.values()
    )
    return labels, ids, probes


def design(derived):
    job = dict(
        response=(derived / "zurich.csv").read_text(),
        markers=(derived / "zurich_markers.csv").read_text(),
        external=(derived / "external.csv").read_text(),
    )
    p, m, t, _ = app.parsed(job)
    cfg = app.settings(
        p, m, dict(agents=AGENTS, anchor=ANCHOR, layer="Myeloma cells", alternate="CD138 cells")
    )
    return p, m, t, cfg


def fit(x, y):
    cols, (z,) = transform(x, coverage=0.7)
    co = np.zeros((x.shape[1], 3))
    co[cols] = operator(z, 1.0) @ project(y)[0]
    return co


def ext_matrix(t, group):
    names = sorted(t.layers[group])
    a = np.array([t.layers[group][k] for k in names])
    vals = np.array([t.labels[group][k] for k in names])
    ids, (z,) = transform(a)
    Z = np.zeros_like(a)
    Z[:, ids] = z
    return names, Z, vals


def concordance(y, score):
    return np.array([index(y, col)[0] for col in score.T])


def counts(y, P):
    # Rows in P are units, columns are frozen models under resampling.
    a, b = np.where(y[:, None] > y[None, :])
    out = []
    for i in range(0, P.shape[1], 64):
        x = P[:, i : i + 64]
        delta = np.sign(np.round(x[a] - x[b], 12))
        out.append(0.5 + 0.5 * delta.mean(0))
    return np.concatenate(out)


def logistic(y, x):
    beta = np.zeros(x.shape[1])
    for _ in range(60):
        p = expit(x @ beta)
        info = x.T @ (x * (p * (1 - p))[:, None])
        step = np.linalg.solve(info, x.T @ (y - p))
        beta += step
        if max(abs(step)) < 1e-9:
            break
    else:
        raise ValueError("Logistic model has not converged")
    se = np.sqrt(np.linalg.inv(info).diagonal())
    return beta, se


def interactions(out, labels, ids, probes, W):
    groups = ["Study 39 dexamethasone", "Study 39 bortezomib"]
    keys = [k for k in ids if labels[k]["studyCode"] == "39" and labels[k]["PGx_Responder"] != "IE"]
    keep = [ids.index(k) for k in keys]
    n = len(keep)
    assert n == 141
    markers = np.zeros((n, len(MARKERS)))
    for j, g in enumerate(MARKERS):
        if g in probes:
            raw = np.array(probes[g])[:, keep]
            u = rankdata(raw, axis=1).mean(0)
            if np.ptp(u) > 0:
                markers[:, j] = zscore(rankdata(u))
    tr = np.array([float(labels[k]["treatment"] == "PS341") for k in keys])
    scores = zscore(markers @ W)
    Y = np.array([float(labels[k]["PGx_Responder"] == "R") for k in keys])
    strict = np.array([float(labels[k]["PGx_Response"] in ("PR", "CR")) for k in keys])
    covariates = zscore(
        np.array(
            [
                [
                    float(labels[k][f])
                    for f in ["Age_at_Randomization", "Number_of_Prior_Lines", "meanMyelScore"]
                ]
                for k in keys
            ]
        )
    )
    rows = []
    checks = []
    for outcome, y in [("MR or better", Y), ("PR or better", strict)]:
        for j, axis in enumerate(AXES):
            x = scores[:, j]
            for arm in (0, 1):
                ok = tr == arm
                checks.append(
                    dict(
                        outcome=outcome,
                        cohort=groups[arm],
                        axis=axis,
                        n=int(ok.sum()),
                        positive=int(y[ok].sum()),
                        auc=index(y[ok], x[ok])[0],
                    )
                )
            for adjusted in (False, True):
                z = np.c_[np.ones(n), tr, x, tr * x]
                if adjusted:
                    z = np.c_[z, covariates]
                beta, se = logistic(y, z)
                slope = beta[3]
                err = se[3]
                rows.append(
                    dict(
                        outcome=outcome,
                        adjusted=int(adjusted),
                        axis=axis,
                        n=n,
                        estimate=slope,
                        se=err,
                        odds_ratio=np.exp(slope),
                        low=np.exp(slope - 1.96 * err),
                        high=np.exp(slope + 1.96 * err),
                        p=2 * norm.sf(abs(slope / err)),
                    )
                )
    for v, h in zip(rows, adjust([x["p"] for x in rows])):
        v["holm"] = h
    save(out / "apex_interaction.csv", rows)
    save(out / "apex_common_scale.csv", checks)
    rows = []
    for i, x in enumerate(AXES):
        for j, y in enumerate(AXES):
            if j > i:
                rows.append(
                    dict(first=x, second=y, correlation=spearmanr(scores[:, i], scores[:, j]).statistic)
                )
    save(out / "apex_dependence.csv", rows)


def robust(x, y, results, p, m, cfg, d, t):
    models = {"Primary": fit(x, y), "CD138 view": fit(d.alt, y)}
    for b in p.backgrounds:
        if b == ANCHOR:
            continue
        conf = {**cfg, "background_fit": b}
        try:
            arr = assemble(p, m, conf)
        except app.DataError:
            continue
        models[b] = fit(arr.x, arr.y)
    for label, terms in SETS.items():
        modified = x.copy()
        modified[:, [g in terms for g in MARKERS]] = np.nan
        models["Omit " + label] = fit(modified, y)
    main = np.zeros((x.shape[1], 3))
    kept, (z,) = transform(x)
    main[kept] = operator(z, 1.0) @ zscore(rankdata(y, axis=0))
    models["Single targets"] = main
    rows = []
    cohorts = {group: ext_matrix(t, group) for group in t.layers}
    for group, (ids, Z, Y) in cohorts.items():
        for name, w in models.items():
            scores = Z @ w
            c = concordance(Y, scores)
            keys = AGENTS if name == "Single targets" else AXES
            for i, a in enumerate(keys):
                rows.append(dict(cohort=group, model=name, axis=a, c=c[i], n=len(Y)))
        if group == "GSE68871 VTD":
            ybin = (Y >= 2).astype(float)
            for j, v in enumerate(concordance(ybin, Z @ models["Primary"])):
                rows.append(dict(cohort="GSE68871 VGPR+", model="Primary", axis=AXES[j], c=v, n=len(Y)))
    for key in ["Primary", "CD138 view", "Single targets"]:
        names = AGENTS if key == "Single targets" else AXES
        members = ["Study " + k + " bortezomib" for k in ["24", "25", "40"]]
        for j, axis in enumerate(names):
            num = den = 0
            for g in members:
                _, Z, Y = cohorts[g]
                c, pairs = index(Y, (Z @ models[key])[:, j])
                num += c * pairs
                den += pairs
            rows.append(
                dict(
                    cohort="Studies 24, 25 and 40",
                    model=key,
                    axis=axis,
                    c=num / den,
                    n=sum(len(cohorts[g][2]) for g in members),
                )
            )
    save(results / "transport_sensitivity.csv", rows)
    return models["Primary"], cohorts


def uncertainty(x, y, W, cohorts, results):
    # Recompute coverage, means, ranks and coefficients within each source resample.
    used = np.flatnonzero(np.isfinite(x).mean(0) >= 0.70)
    assert len(used) == 85
    q = x[:, used]
    n = len(q)

    def fastfit(ix):
        return fit(q[ix], y[ix])

    np.testing.assert_allclose(fastfit(np.arange(n)), W[used], atol=1.0e-12)
    rng = np.random.default_rng(4568)
    loo = np.array([fastfit(np.delete(np.arange(n), k)) for k in range(n)])
    rep = 1999
    draws = rng.integers(n, size=(rep, n))
    Ws = np.array([fastfit(ix) for ix in draws])
    rows = []
    for name, (names, Z, Y) in cohorts.items():
        seen = Z[:, used]
        truth = concordance(Y, Z @ W)
        ids = rng.integers(len(Y), size=(rep, len(Y)))
        for j, axis in enumerate(AXES):
            pred = seen @ Ws[:, :, j].T
            leave = counts(Y, seen @ loo[:, :, j].T)
            source = counts(Y, pred)
            v = []
            for i, b in enumerate(ids):
                v.append(index(Y[b], pred[b, i])[0])
            lo, hi = band(source)
            ll, uu = band(v)
            rows.append(
                dict(
                    cohort=name,
                    axis=axis,
                    n=len(Y),
                    c=truth[j],
                    loo_min=leave.min(),
                    loo_max=leave.max(),
                    source_low=lo,
                    source_high=hi,
                    dual_low=ll,
                    dual_high=uu,
                    valid_dual=int(np.isfinite(v).sum()),
                )
            )
    save(results / "transport_resampling.csv", rows)


def main():
    s, d, o = map(Path, sys.argv[1:4])
    p, m, t, cfg = design(d)
    data = assemble(p, m, cfg)
    assert m.features == t.features == MARKERS
    labels, ids, probes = read_geo(s)
    W, cohorts = robust(data.x, data.y, o, p, m, cfg, data, t)
    raw = json.loads((o / "patients.json").read_text())
    for a in raw["transfer"]:
        keys, X, Y = cohorts[a["cohort"]]
        np.testing.assert_allclose(X @ W, np.array([u["scores"] for u in a["units"]]), atol=1.0e-10)
    interactions(o, labels, ids, probes, W)
    uncertainty(data.x, data.y, W, cohorts, o)
    print("Verified external scores and alternative response definitions.", flush=True)


if __name__ == "__main__":
    main()
