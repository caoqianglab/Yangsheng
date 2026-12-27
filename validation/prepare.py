"""Convert unmodified, locally obtained archives into keyed quantitative tables."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import peptide_views
from markers import AGENTS, ANCHOR, MARKERS
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from yangsheng.geometry import rank

HEADER = ["subject", "specimen", "background", "agent", "response"]


def save(path, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        csv.writer(f).writerows(rows)


def num(x):
    try:
        y = float(x)
    except (ValueError, TypeError):
        return None
    return y if math.isfinite(y) else None


def zurich(src, out):
    def get(t):
        return load_workbook(next((src / "MYELOMICS").glob(f"*_{t}_*")), data_only=True, read_only=True)

    tab = get(1)
    ids = {s: str(u) for u, s, *_ in list(tab.active.values)[1:] if s}
    tab.close()
    tab = get(10)
    inc = {row[0]: row[6:8] for row in list(tab.active.values)[1:] if row[0]}
    tab.close()
    tab = get(6)
    it = tab.active.values
    samples = list(next(it)[2:])
    assert len(set(samples)) == len(samples)
    assert {s for s, f in inc.items() if f[0] == 1} == set(samples)
    ctrl = []
    rows = [HEADER]
    ctx = defaultdict(set)
    for label, cls, *vals in it:
        drugs = label.split("+")
        names = [x for x in drugs if x in AGENTS]
        if len(drugs) == 1:
            drug = drugs[0]
            b = ANCHOR
            if not names:
                if any(num(v) is None for v in vals):
                    continue
                ctrl.append(drug)
        elif len(names) == 1:
            drug = names[0]
            b = " + ".join(sorted(set(drugs) - set(names)))
        else:
            continue
        ctx[b].add(drug)
        for s, v in zip(samples, vals):
            if num(v) is not None:
                rows.append([ids[s], s, b, drug, num(v)])
    tab.close()
    responses = [r for r in rows[1:] if len(ctx[r[2]]) >= 2]
    save(out / "zurich.csv", [HEADER] + responses)
    assert len(ctrl) == 14
    tab = get(3)
    p = [["specimen", "layer"] + MARKERS]
    counts = {}
    for sh in tab:
        it = sh.values
        sp = next(it)[2:]
        assert {s for s, f in inc.items() if f[1] == 1} == set(sp)
        genes = [v for v in it if v[0] in MARKERS]
        uniq = Counter(a[0] for a in genes)
        clean = {g: vals for g, uniprot, *vals in genes if uniq[g] == 1 and ";" not in uniprot}
        counts[sh.title] = len(clean)
        for i, s in enumerate(sp):
            p.append([s, sh.title] + [num(clean[g][i]) if g in clean else None for g in MARKERS])
    tab.close()
    save(out / "zurich_markers.csv", p)
    return dict(
        subjects=len({ids[s] for s in samples}),
        specimens=len(samples),
        matched=len(set(sp) & set(samples)),
        measured=counts,
        controls=ctrl,
        paired_only=[b for b in ctx if len(ctx[b]) == 2],
    )


def prism(src, out):
    here = src / "PRISM"

    def info(i):
        with (here / f"{i}.csv").open(encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    meta = [
        r
        for r in info(20237718)
        if r["passed_str_profiling"] == "TRUE"
        and r["ccle_name"] not in ("", "NA")
        and r["row_name"] == r["depmap_id"]
    ]
    cnt = Counter(r["ccle_name"] for r in meta)
    ids = {r["row_name"]: r["ccle_name"] for r in meta if cnt[r["ccle_name"]] == 1}
    tt = {r["ccle_name"]: r["primary_tissue"] for r in meta if r["row_name"] in ids}
    save(out / "tissues.csv", [["specimen", "tissue"]] + [list(k) for k in sorted(tt.items())])
    extra = ["Ixazomib-citrate", "Oprozomib"]
    stand = AGENTS + extra
    primary = info(20237715)
    allnames = Counter(v["name"] for v in primary if v["screen_id"] == "HTS")
    usable = {
        v["column_name"]: v["name"].capitalize()
        for v in primary
        if v["screen_id"] == "HTS"
        and "proteasome" not in v["moa"].lower()
        and "zomib" not in v["name"].lower()
        and v["name"] not in ("NA", "")
        and allnames[v["name"]] == 1
        and float(v["dose"]) == 2.5
    }
    rows = [HEADER]
    back = []
    keys = []
    for matrix, ann, screen in [(20237709, 20237715, "HTS"), (20237757, 20237763, "HTS002")]:
        meta = [v for v in info(ann) if v["screen_id"] == screen]
        with (here / f"{matrix}.csv").open(encoding="utf8") as f:
            reader = csv.reader(f)
            h = next(reader)
            d = {k: i for i, k in enumerate(h)}
            m = {
                k: [
                    d[r["column_name"]]
                    for r in sorted(meta, key=lambda v: float(v["dose"]))
                    if r["name"].capitalize() == k
                ]
                for k in stand
            }
            assert all(len(m[k]) == (1 if screen == "HTS" else 8) for k in stand)
            if screen == "HTS002":
                assert all(
                    [
                        float(r["dose"])
                        for r in sorted(meta, key=lambda v: float(v["dose"]))
                        if r["name"].capitalize() == k
                    ][6]
                    == 2.5
                    for k in stand
                )
            single = [d[u] for u in usable] if screen == "HTS" else []
            for row in reader:
                if row[0] not in ids:
                    continue
                sid = ids[row[0]]
                if screen == "HTS":
                    v = [num(row[j]) for j in single]
                    x = [-t if t is not None else None for t in v]
                    back.append(x)
                    keys.append(sid)
                    if sum(t is not None for t in x) >= len(single) * 0.5:
                        rows.append(
                            [
                                sid,
                                sid,
                                "Primary",
                                "Background median",
                                np.median([t for t in x if t is not None]),
                            ]
                        )
                for k, js in m.items():
                    vals = [num(row[j]) for j in js]
                    if screen == "HTS":
                        if vals[0] is not None:
                            rows.append([sid, sid, "Primary", k, -vals[0]])
                    else:
                        if k == "Bortezomib" and vals[4] is not None:
                            raise ValueError("Review updated secondary coverage.")
                        for name, grid in [
                            ("Secondary 5-position", [0, 1, 2, 6, 7]),
                            ("Secondary 7-position", [0, 1, 2, 3, 5, 6, 7]),
                        ]:
                            subset = [vals[i] for i in grid]
                            if None not in subset:
                                rows.append([sid, sid, name, k, -np.mean(subset)])
                        if vals[6] is not None:
                            rows.append([sid, sid, "Secondary matched", k, -vals[6]])
    save(out / "prism.csv", rows)
    np.savez_compressed(
        out / "comparators.npz",
        data=np.asarray(back, float),
        ids=np.array(keys),
        names=np.array(list(usable.values())),
    )
    return dict(accepted=len(ids), primary_lines=len(keys), other_drugs=len(usable))


def clinical(src, out):
    result = [["subject", "cohort", "outcome"] + MARKERS]
    counts = {}
    for gse, gpl in [("GSE9782", "GPL96"), ("GSE68871", "GPL570")]:
        with gzip.open(src / "Maps" / f"{gpl}.annot.gz", "rt", encoding="latin1") as f:
            next(x for x in f if x.startswith("ID\tGene title\tGene symbol"))
            genes = set(MARKERS)
            annot = {r[0]: r[2] for r in csv.reader(f, delimiter="\t") if len(r) > 2 and r[2] in genes}
        fn = next((src / gse).glob(f"*{gpl}*.gz" if gpl == "GPL96" else "*matrix*.gz"))
        with gzip.open(fn, "rt", encoding="latin1") as f:
            it = csv.reader(f, delimiter="\t")
            attrs = []
            for row in it:
                if row[0:1] == ["!Sample_characteristics_ch1"]:
                    attrs.append(row[1:])
                if row[0:1] == ["!Sample_title"]:
                    titles = row[1:]
                if row[0:1] == ["ID_REF"]:
                    samples = row[1:]
                    break
            assert len(samples) == len(set(titles)) == len(titles) == len(set(samples))
            feat = defaultdict(list)
            for r in it:
                if r and r[0] in annot:
                    a = np.array([num(t) for t in r[1:]], float)
                    if len(a) == len(samples) and np.all(np.isfinite(a)):
                        feat[annot[r[0]]].append(a)
        groups = defaultdict(list)
        excluded = 0
        for i, fields in enumerate(zip(*attrs)):
            if gpl == "GPL96":
                m = dict(v.split(" = ", 1) for v in fields if " = " in v)
                if m["PGx_Responder"] == "IE":
                    excluded += 1
                    continue
                y = {"R": 1, "NR": 0}[m["PGx_Responder"]]
                label = (
                    "Study "
                    + m["studyCode"]
                    + " "
                    + {"Dex": "dexamethasone", "PS341": "bortezomib"}[m["treatment"]]
                )
            else:
                value = next(
                    x.split(": ", 1)[1]
                    for x in fields
                    if x.lower().startswith("response to vtd therapy: ")
                )
                y = ["SD", "PR", "VGPR", "nCR", "CR"].index(value)
                label = "GSE68871 VTD"
            groups[label].append((i, y))
        for label, arr in sorted(groups.items()):
            indices = [j for j, _ in arr]
            measures = {g: np.mean(rank(np.array(xx)[:, indices]), axis=0) for g, xx in feat.items()}
            for k, (j, y) in enumerate(arr):
                result.append(
                    [samples[j], label, y]
                    + [measures[g][k] if g in measures else None for g in MARKERS]
                )
        counts[gse] = dict(
            total=len(samples),
            excluded=excluded,
            genes=len(feat),
            probes=sum(map(len, feat.values())),
            cohorts={k: len(a) for k, a in groups.items()},
        )
    save(out / "external.csv", result)
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--reuse-peptides", action="store_true")
    args = ap.parse_args()
    src, out = args.source, args.out
    out.mkdir(parents=True, exist_ok=True)
    result = {}
    for name, f in [("zurich", zurich), ("prism", prism), ("clinical", clinical)]:
        result[name] = f(src, out)
        print(name, result[name], flush=True)
    if not args.reuse_peptides:
        peptide_views.build(src, out)
    result["peptides"] = json.loads((out / "peptide_counts.json").read_text())
    (out / "counts.json").write_text(json.dumps(result, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
