"""Independent raw-table checks, with no use of the input preparation routines."""

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from openpyxl import load_workbook
from scipy.stats import mannwhitneyu, rankdata, spearmanr, zscore

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from yangsheng import analysis
from yangsheng.learn import assemble


def from_source(a):
    r = zscore(rankdata(a, axis=0), axis=0, ddof=0)
    x, y, z = r.T
    D = np.stack([(x + y + z) / np.sqrt(3), (x + y - 2 * z) / np.sqrt(6), (x - y) / np.sqrt(2)], axis=1)
    return D, D.var(axis=0) / 3


def original_pc(data):
    def read(n):
        wb = load_workbook(next((data / "MYELOMICS").glob(f"*_{n}_*")), read_only=True, data_only=True)
        a = list(wb.active.values)
        wb.close()
        return a

    tab = read(6)
    link = {s: u for u, s, *_ in read(1)[1:]}
    drug = ["Bortezomib", "Ixazomib", "Carfilzomib"]
    result = defaultdict(lambda: defaultdict(list))
    for j, sp in enumerate(tab[0][2:], 2):
        records = {k[0]: k[j] for k in tab[1:]}
        for k, b in [
            ("Single agent", "{}"),
            ("Cyclophosphamide + Dexamethasone", "Dexamethasone+{}+Cyclophosphamide"),
            ("Dexamethasone + Lenalidomide", "Dexamethasone+{}+Lenalidomide"),
            ("Dexamethasone", "Dexamethasone+{}"),
        ]:
            vals = [records[b.format(a)] for a in drug]
            if all(type(v) in (float, int) for v in vals):
                result[k][link[sp]].append(vals)
                if k != "Single agent":
                    result["paired_" + k][link[sp]].append([records[g] for g in drug])
    return {k: {s: np.array(v).mean(0) for s, v in y.items()} for k, y in result.items()}


def original_pr(data):
    def met(n):
        return list(csv.DictReader(open(data / "PRISM" / f"{n}.csv", encoding="utf8")))

    lines = [
        t
        for t in met(20237718)
        if t["passed_str_profiling"] == "TRUE"
        and t["ccle_name"] not in ("", "NA")
        and t["row_name"] == t["depmap_id"]
    ]
    counts = Counter(t["ccle_name"] for t in lines)
    naming = {t["row_name"]: t["ccle_name"] for t in lines if counts[t["ccle_name"]] == 1}
    result = defaultdict(dict)
    for mat, info, screen in [(20237709, 20237715, "HTS"), (20237757, 20237763, "HTS002")]:
        with (data / "PRISM" / f"{mat}.csv").open(encoding="utf8") as f:
            reader = csv.reader(f)
            h = next(reader)
            meta = met(info)
            drugs = ["bortezomib", "ixazomib", "carfilzomib"]
            positions = [
                [
                    h.index(t["column_name"])
                    for t in sorted(meta, key=lambda x: float(x["dose"]))
                    if t["name"] == a and t["screen_id"] == screen
                ]
                for a in drugs
            ]
            A = []
            ids = []
            allvals = []
            for r in reader:
                v = np.array(
                    [[np.nan if r[j] in ("NA", "") else -float(r[j]) for j in g] for g in positions]
                )
                allvals.append(v)
                if r[0] in naming:
                    ids.append(naming[r[0]])
                    A.append(v)
            A = np.array(A)
            if screen == "HTS":
                take = {"Primary": [0]}
            else:
                freq = np.min(np.isfinite(allvals).mean(axis=0), axis=0)
                take = {
                    "Secondary 5-position": np.where(freq >= 0.75)[0],
                    "Secondary 7-position": np.where(freq > 0)[0],
                    "Secondary matched": [6],
                }
                assert list(take["Secondary 5-position"]) == [0, 1, 2, 6, 7] and list(
                    take["Secondary 7-position"]
                ) == [0, 1, 2, 3, 5, 6, 7]
            for label, ix in take.items():
                vv = A[:, :, ix].mean(axis=-1)
                result[label] = {sid: v for sid, v in zip(ids, vv) if np.isfinite(v).all()}
    return dict(result)


def ref_scale(A, B):
    x = []
    u = []
    for j in range(A.shape[1]):
        train = A[:, j]
        test = B[:, j]
        meas = train[np.isfinite(train)]
        if len(meas) < 0.70 * len(train) or np.ptp(meas) == 0:
            continue

        def ecdf(values):
            r = (
                0.5
                + np.sum(meas < values[:, None], axis=1)
                + 0.5 * np.sum(meas == values[:, None], axis=1)
            )
            ref = rankdata(meas)
            return np.where(np.isfinite(values), (r - ref.mean()) / ref.std(), 0.0)

        x.append(ecdf(train))
        u.append(ecdf(test))
    return np.asarray(x).T, np.asarray(u).T


def ref_fit(data, model):
    errors = []
    group = defaultdict(list)
    for r in model["assignments"]:
        group[(r["repeat"], r["fold"])].append(r)
    for rows in group.values():
        te = [data.ids.index(x["subject"]) for x in rows]
        tr = [i for i in range(len(data.ids)) if i not in te]
        X, Z = ref_scale(data.x[tr], data.x[te])
        x, y = ref_scale(data.y[tr], data.y[te])

        def target(R):
            a, b, c = R.T
            return np.array(
                [(a + b + c) / math.sqrt(3), (a + b - 2 * c) / math.sqrt(6), (a - b) / math.sqrt(2)]
            ).T

        Y = target(x)
        coefs = np.linalg.lstsq(
            np.r_[X, np.eye(X.shape[1]) * np.sqrt(len(tr))],
            np.r_[Y, np.zeros((X.shape[1], 3))],
            rcond=None,
        )[0]
        for key, vals in [("ridge", Z @ coefs), ("observed", target(y))]:
            errors.append(float(np.max(np.abs(vals - [k[key] for k in rows]))))
    return max(errors)


def audit(src, out):
    tests = {}
    errs = []
    for filename, anchor, func in [
        ("zurich", "Single agent", original_pc),
        ("prism", "Primary", original_pr),
    ]:
        D = func(src)
        markers = "zurich_markers.csv" if filename == "zurich" else "ccle_markers.csv"
        job = dict(
            response=(out / f"{filename}.csv").read_text(),
            markers=(out / markers).read_text(),
            settings=dict(
                repeats=49,
                permutations=19,
                cycles=2,
                layer="Myeloma cells" if filename == "zurich" else "Published protein",
            ),
        )
        if filename == "zurich":
            job["external"] = (out / "external.csv").read_text()
        result = analysis.run(job)
        data = result["response"]
        keys = [u["subject"] for u in data["units"]]
        assert keys == sorted(D[anchor])
        comp, sh = from_source([D[anchor][k] for k in keys])
        e = {
            "units": len(keys),
            "max_share_error": float(np.max(abs(sh - [x["share"] for x in data["axes"]]))),
            "max_coordinate_error": float(np.max(abs(comp - [x["scores"] for x in data["units"]]))),
        }
        for row in data["contexts"]:
            b = row["background"]
            if b not in D:
                assert row["n"] == 0
                continue
            ss = sorted(set(D[b]) & set(keys))
            assert len(ss) == row["n"]
            refset = D.get("paired_" + b, D[anchor])
            a, p = from_source([refset[i] for i in ss])
            z, q = from_source([D[b][i] for i in ss])
            if "paired_" + b in D:
                naive, r = from_source([D[anchor][i] for i in ss])
                e[b + "_early_averaging_delta"] = float(
                    max(
                        abs(
                            spearmanr(np.round(x, 12), np.round(y, 12)).statistic
                            - spearmanr(np.round(w, 12), np.round(y, 12)).statistic
                        )
                        for x, w, y in zip(naive.T, a.T, z.T)
                    )
                )
            ref = np.array(
                [spearmanr(x, y).statistic for x, y in zip(np.round(a.T, 12), np.round(z.T, 12))]
            )
            e[b + "_rho_error"] = float(np.max(abs(ref - [x["rho"] for x in row["metrics"]])))
            e[b + "_overlap_error"] = abs(float(1 - np.sum(np.abs(p - q)) / 2) - row["overlap"])
        p, m, t, _ = analysis.parsed(job)
        fit = assemble(p, m, result["settings"])
        e["heldout_units"] = len(fit.ids)
        e["out_of_fold_error"] = ref_fit(fit, result["model"])
        if filename == "zurich":
            for b in result["transfer"]:
                y = np.array([r["outcome"] for r in b["units"]])
                if len(np.unique(y)) != 2:
                    continue
                for j, x in enumerate(b["metrics"]):
                    val = np.array([r["scores"][j] for r in b["units"]])
                    ref = mannwhitneyu(val[y == 1], val[y == 0]).statistic
                    e[b["cohort"] + "_" + x["axis"] + "_auc_error"] = float(
                        abs(ref / (sum(y == 1) * sum(y == 0)) - x["c"])
                    )
        tests[filename] = e
        errs.extend(x for k, x in e.items() if k.endswith("error"))
    return dict(metrics=tests, numerical_tests=len(errs), max_absolute_error=max(errs))


if __name__ == "__main__":
    a = audit(Path(sys.argv[1]), Path(sys.argv[2]))
    Path(sys.argv[3]).write_text(json.dumps(a, indent=2), encoding="utf8")
    print(a["numerical_tests"], a["max_absolute_error"])
    assert a["max_absolute_error"] < 1.0e-10
