"""Subject matching, reference panels, biological strata and linkage controls."""

# Set BLAS limits before importing NumPy or spawning parallel workers.
# ruff: noqa: E402
import os

for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from markers import AGENTS, ANCHOR, SETS
from openpyxl import load_workbook
from scipy.stats import rankdata, zscore

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from peptide_views import samples

from yangsheng import analysis as app
from yangsheng.data import molecular, responses
from yangsheng.geometry import AXES, adjust, band, matched, project, rho
from yangsheng.learn import assemble


def save(path, rows):
    cols = list(dict.fromkeys(k for x in rows for k in x))
    with path.open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(
                {k: ("" if isinstance(v, float) and not np.isfinite(v) else v) for k, v in r.items()}
            )


def metadata(src):
    book = load_workbook(next((src / "MYELOMICS").glob("*_1_*")), data_only=True, read_only=True)
    it = book.active.values
    header = next(it)
    r = {row[1]: dict(zip(header, row)) for row in it}
    book.close()
    return r


def point_metrics(m, mode, main=None):
    s0, f0 = project(m.matrices[0], mode)
    if len(m.matrices) == 1:
        return [dict(axis=a, share=f0[j]) for j, a in enumerate(AXES)]
    s1, f1 = project(m.matrices[1], mode)
    corr = rho(s0, s1)
    overlap = np.minimum(f0, f1).sum()
    rows = [
        dict(axis=a, share=f0[j], second_share=f1[j], rank=corr[j], overlap=overlap)
        for j, a in enumerate(AXES)
    ]
    if main is not None:
        wrong = np.array([main.matrices[0][main.ids.index(k)] for k in m.ids])
        naive = rho(project(wrong, mode)[0], s1)
        for j, r in enumerate(rows):
            r.update(before_matching=naive[j], delta=naive[j] - corr[j])
    return rows


def validity(src, derived, results):
    p = responses((derived / "zurich.csv").read_text())
    meta = metadata(src)
    ctrl = json.loads((derived / "counts.json").read_text())["zurich"]["controls"]
    conditions = [
        ("All", "rank", None, False, []),
        ("Continuous", "z", None, False, []),
        ("First specimen", "rank", None, True, []),
        ("Control median", "rank", None, False, ctrl),
    ]
    for lab, k, v in [
        ("Clonal", "Clonality", "clonal"),
        ("Plasma cell myeloma", "Diagnosis", "Plasma cell myeloma"),
        ("Untreated", "Treatment_stage", "untreated"),
    ]:
        conditions.append((lab, "rank", {s for s in meta if meta[s][k] == v}, False, []))
    rows = []
    for name, mode, allow, first, control in conditions:
        main = matched(p, AGENTS, [ANCHOR], first=first, controls=control, allowed=allow)
        for b in [ANCHOR, *sorted(set(p.backgrounds) - {ANCHOR})]:
            m = matched(
                p,
                AGENTS,
                [ANCHOR, b] if b != ANCHOR else [ANCHOR],
                first=first,
                controls=control,
                allowed=allow,
            )
            if len(m.ids) < 8:
                continue
            for v in point_metrics(m, mode, main):
                rows.append(
                    dict(
                        source="Zurich",
                        design=name,
                        context=b,
                        n=len(m.ids),
                        specimens=m.n_specimens,
                        **v,
                    )
                )
    lines = responses((derived / "prism.csv").read_text())
    tissue = {
        r["specimen"]: r["tissue"]
        for r in csv.DictReader(open(derived / "tissues.csv", encoding="utf8"))
    }
    for name, agents, mode, control in [
        ("All", AGENTS, "rank", []),
        ("Continuous", AGENTS, "z", []),
        ("Control median", AGENTS, "rank", ["Background median"]),
        ("Citrate", [AGENTS[0], "Ixazomib-citrate", AGENTS[2]], "rank", []),
        ("Oprozomib", [AGENTS[0], AGENTS[1], "Oprozomib"], "rank", []),
    ]:
        matched(lines, agents, ["Primary"], controls=control)
        for b in lines.backgrounds:
            m = matched(
                lines, agents, ["Primary", b] if b != "Primary" else ["Primary"], controls=control
            )
            if len(m.ids) < 8:
                continue
            for v in point_metrics(m, mode):
                rows.append(
                    dict(
                        source="PRISM",
                        design=name,
                        context=b,
                        n=len(m.ids),
                        specimens=m.n_specimens,
                        **v,
                    )
                )
    save(results / "robustness.csv", rows)
    group = []
    for b in ["Primary", "Secondary matched", "Secondary 5-position"]:
        m = matched(lines, AGENTS, ["Primary", b] if b != "Primary" else ["Primary"])
        labels = np.array([tissue[s] for s in m.ids])
        index = [k for k, v in Counter(labels).items() if v >= 8]
        groups = [np.where(labels == k)[0] for k in index]
        for k, ix in zip(index, groups):
            for kind, w in [("Single tissue", ix), ("Omit tissue", np.where(labels != k)[0])]:
                import dataclasses

                partial = dataclasses.replace(m, matrices=[a[w] for a in m.matrices])
                for v in point_metrics(partial, "rank"):
                    group.append(dict(context=b, tissue=k, design=kind, n=len(w), **v))
        within = [np.vstack([zscore(rankdata(a[ix], axis=0)) for ix in groups]) for a in m.matrices]
        partial = dataclasses.replace(m, matrices=within)
        for v in point_metrics(partial, "z"):
            group.append(
                dict(context=b, tissue="Pooled", design="Within tissue", n=len(within[0]), **v)
            )
    save(results / "tissue.csv", group)


def linkage(derived, results):
    rng = np.random.default_rng(3517)
    rows = []
    for folder, ref in [("zurich", ANCHOR), ("prism", "Primary")]:
        p = responses((derived / (folder + ".csv")).read_text())
        for bg in p.backgrounds:
            if bg == ref:
                continue
            m = matched(p, AGENTS, [ref, bg])
            if len(m.ids) < 8:
                continue
            a, b = m.matrices
            x, fx = project(a)
            y, fy = project(b)
            X = zscore(rankdata(np.round(x, 12), axis=0))
            Y = zscore(rankdata(np.round(y, 12), axis=0))
            n = len(x)
            actual = rho(x, y)
            o = np.minimum(fx, fy).sum()
            for fraction in [0, 0.1, 0.25, 0.5, 0.75, 1]:
                r = []
                for _ in range(499):
                    idx = np.arange(n)
                    s = rng.choice(n, size=int(round(n * fraction)), replace=False)
                    if len(s) > 1:
                        idx[s] = np.roll(s, 1)
                    r.append((X * Y[idx]).mean(0))
                null = np.array(r)
                for j, axis in enumerate(AXES):
                    v = null[:, j]
                    q = np.percentile(v, [2.5, 50, 97.5])
                    rows.append(
                        dict(
                            source=folder,
                            context=bg,
                            n=n,
                            fraction=fraction,
                            altered=len(s),
                            overlap=o,
                            axis=axis,
                            observed=actual[j],
                            median=q[1],
                            low=q[0],
                            high=q[2],
                        )
                    )
    save(results / "linkage.csv", rows)


def comparators(derived, results):
    rng = np.random.default_rng(8269)
    p = responses((derived / "prism.csv").read_text())
    ref = matched(p, AGENTS, ["Primary"])
    a = ref.matrices[0]
    data = np.load(derived / "comparators.npz", allow_pickle=False)
    lookup = {k: i for i, k in enumerate(data["ids"])}
    others = data["data"][[lookup[u] for u in ref.ids]]
    ok = np.isfinite(others).mean(0) >= 0.75
    x = others[:, ok]
    x = x[:, np.nanstd(x, axis=0) > 0]

    def dispersion(x):
        return np.stack([np.log(np.nanstd(x, axis=0)), np.isnan(x).mean(0)], axis=1)

    features = dispersion(x)
    scale = features.std(0)
    distances = np.stack([np.linalg.norm((features - f) / scale, axis=1) for f in dispersion(a)])
    pools = np.argsort(distances, axis=1)[:, :100]
    rows = []
    seen = set()
    while len(rows) < 1999:
        ix = [int(rng.choice(pool)) for pool in pools]
        key = tuple(sorted(ix))
        if len(set(ix)) < 3 or key in seen:
            continue
        seen.add(key)
        v = x[:, ix]
        keep = np.isfinite(v).all(1)
        f = project(a[keep])[1]
        g = project(v[keep])[1]
        rows.append(
            dict(
                draw=len(rows) + 1,
                n=int(keep.sum()),
                shared=f[0],
                alternate=g[0],
                delta=f[0] - g[0],
                reference_sd=np.std(a[keep], axis=0).mean(),
                alternative_sd=np.std(v[keep], axis=0).mean(),
                reference_missing=0,
                alternative_missing=np.isnan(v).mean(),
            )
        )
    save(results / "comparator_trios.csv", rows)
    print("Comparator pool", x.shape, flush=True)


def blocks(derived, results):
    job = dict(
        response=(derived / "zurich.csv").read_text(),
        markers=(derived / "zurich_markers.csv").read_text(),
    )
    p, m, t, f = app.parsed(job)
    cfg = app.settings(
        p, m, dict(agents=AGENTS, anchor=ANCHOR, layer="Myeloma cells", alternate="CD138 cells")
    )
    d = assemble(p, m, cfg)
    y = project(d.y)[0]
    rows = []
    rng = np.random.default_rng(2207)
    n = len(d.ids)
    ix = rng.permuted(np.tile(np.arange(n), (9999, 1)), axis=1)
    b = rng.integers(n, size=(1999, n))
    for layer, data in [("Adjusted", d.x), ("CD138", d.alt)]:
        summary = []
        num = []
        for name, terms in SETS.items():
            inds = [
                j
                for j, g in enumerate(m.features)
                if g in terms and np.isfinite(data[:, j]).all() and np.ptp(data[:, j]) > 0
            ]
            X = zscore(rankdata(data[:, inds], axis=0))
            summary.append(X.mean(1))
            num.append(len(inds))
        S = np.column_stack(summary)
        t = zscore(rankdata(np.round(y, 12), axis=0))
        s = zscore(rankdata(np.round(S, 12), axis=0))
        r = s.T @ t / n
        per = np.einsum("ij,rik->rjk", s, t[ix], optimize=True) / n
        sr = zscore(rankdata(np.round(S[b], 12), axis=1), axis=1)
        yr = zscore(rankdata(np.round(y[b], 12), axis=1), axis=1)
        boot = (sr.transpose(0, 2, 1) @ yr) / n
        pv = (1 + (abs(per) >= abs(r) - 1e-12).sum(0)) / 10000
        holm = np.array(adjust(pv.flatten().tolist())).reshape(pv.shape)
        for i, name in enumerate(SETS):
            for j, axis in enumerate(AXES):
                lo, hi = band(boot[:, i, j])
                rows.append(
                    dict(
                        layer=layer,
                        block=name,
                        genes=num[i],
                        axis=axis,
                        n=n,
                        rho=r[i, j],
                        low=lo,
                        high=hi,
                        p=pv[i, j],
                        holm=holm[i, j],
                    )
                )
    save(results / "protein_blocks.csv", rows)


def peptide_check(src, derived, results):
    lookup = samples(src / "CCLE")
    multi = Counter(lookup.values())
    px = {k: plex for (plex, t), k in lookup.items() if multi[k] == 1}
    m = molecular((derived / "ccle_markers.csv").read_text())
    rng = np.random.default_rng(344)
    rows = []
    for q in (1, 2):
        for j, g in enumerate(m.features):
            groups = defaultdict(list)
            for k, p in px.items():
                if all(m.counts[v][k][j] >= q for v in ["Peptide half 1", "Peptide half 2"]):
                    groups[p].append([m.layers[v][k][j] for v in ["Peptide half 1", "Peptide half 2"]])
            good = []
            rr = []
            for p, row in groups.items():
                a = np.array(row)
                if len(a) >= 5 and np.all(np.ptp(a, 0) > 0):
                    z = zscore(rankdata(a, axis=0))
                    good.append(z)
                    rr.append((z[:, 0] * z[:, 1]).mean())
            if len(good) < 5:
                continue
            values = np.concatenate(good, axis=0)
            r = np.mean(values[:, 0] * values[:, 1])
            sims = []
            for z in good:
                perm = rng.permuted(np.tile(z[:, 1], (999, 1)), axis=1)
                sims.append(perm @ z[:, 0])
            null = np.sum(sims, axis=0) / len(values)
            num = np.array([len(z) for z in good])
            picks = rng.integers(len(good), size=(999, len(good)))
            samp = (num * np.array(rr))[picks].sum(1) / num[picks].sum(1)
            lo, hi = band(samp)
            rows.append(
                dict(
                    feature=g,
                    support=q,
                    plexes=len(good),
                    lines=len(values),
                    within_plex_rho=r,
                    low=lo,
                    high=hi,
                    null_median=np.median(null),
                    p=(1 + np.sum(abs(null) >= abs(r) - 1e-12)) / 1000,
                )
            )
    for q in (1, 2):
        part = [r for r in rows if r["support"] == q]
        for row, pv in zip(part, adjust([r["p"] for r in part])):
            row["holm"] = pv
    save(results / "peptide_agreement.csv", rows)


def main():
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("derived", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    s, d, a = args.source, args.derived, args.out
    a.mkdir(exist_ok=True, parents=True)
    validity(s, d, a)
    linkage(d, a)
    comparators(d, a)
    blocks(d, a)
    peptide_check(s, d, a)
    print("Finished all molecular and design checks")


if __name__ == "__main__":
    main()
