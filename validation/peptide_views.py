"""Build disjoint protein measurement views from the archived CCLE reporter table.
No sequence information is included in any output.
"""

import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict

import numpy as np
from markers import MARKERS
from openpyxl import load_workbook


def samples(src):
    book = load_workbook(src / "Table_S1_Sample_Information.xlsx", read_only=True, data_only=True)
    lookup = {
        (f"TenPx{int(t):02d}", str(tag)): line
        for _, line, _, t, tag, notes in list(book["Sample_Information"].values)[1:]
        if t and not notes
    }
    book.close()
    if len(lookup) != 378:
        raise ValueError("Check plex annotations.")
    return lookup


def proteins(src):
    with gzip.open(src / "protein_quant_current_normalized.csv.gz", "rt", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        header = next(r)
        rows = [a for a in r if a[1] in MARKERS]
    unique = Counter(a[1] for a in rows)
    prot = {a[1]: a[0] for a in rows if unique[a[1]] == 1}
    return rows, prot, header


def build(src, out):
    src = src / "CCLE"
    out.mkdir(exist_ok=True, parents=True)
    lookup = samples(src)
    rows, prot, header = proteins(src)
    normal = defaultdict(list)
    nms = defaultdict(list)
    for j, k in enumerate(header[48:], 48):
        name, px = k.rsplit("_", 1)
        if name not in lookup.values() or not any(
            a == px and line == name for (a, b), line in lookup.items()
        ):
            raise ValueError("Unmatched CCLE sample annotation.")
        nms[name].append(px)
        for row in rows:
            if row[1] in prot and row[j] not in ("", "NA", "NaN", "nan"):
                q = int(row[header.index(px + "_Peptides")])
                if q > 0:
                    normal[name, row[1]].append((float(row[j]), q))
    records = defaultdict(list)
    universe = defaultdict(set)
    state = Counter()
    with gzip.open(src / "ccle_protein_quant_with_peptides_14745.tsv.gz", "rb") as f:
        h = f.readline().decode().rstrip().split("\t")
        tags = [s.split("_")[1] for s in h[11:20]]
        assert h[20] == "rq_131_sn" and len(tags) == 9
        wanted = {k.encode() for k in prot}
        for line in f:
            state["archive_rows"] += 1
            if line.split(b"\t", 2)[1] not in wanted:
                continue
            row = line.split(b"\t", 20)
            g = row[1].decode()
            if row[0].decode() != prot[g]:
                continue
            state["panel_rows"] += 1
            if row[8] != b"U":
                continue
            state["unique_rows"] += 1
            key = row[9].split(b".")
            if len(key) != 3:
                raise ValueError("Unexpected peptide identifier.")
            k = hashlib.sha256(re.sub(b"[^A-Z]", b"", key[1].upper())).digest()
            plex = row[4].decode()
            try:
                arr = np.array([float(v) for v in row[11:20]])
            except ValueError:
                continue
            if not np.all(np.isfinite(arr) & (arr > 0)):
                continue
            state["complete_rows"] += 1
            records[plex, g, k].append(np.log2(arr))
            universe[g].add(k)
    half = {(g, k): j % 2 for g, keys in universe.items() for j, k in enumerate(sorted(keys))}
    grouped = defaultdict(list)
    for (px, g, k), vs in records.items():
        vals = np.median(vs, axis=0)
        grouped[px, half[g, k]].append((g, vals - np.median(vals)))
    agg = defaultdict(list)
    supports = []
    for (px, side), measure in sorted(grouped.items()):
        offset = np.median(np.vstack([v for g, v in measure]), axis=0)
        for g in sorted(set(a for a, b in measure)):
            arr = [v - offset for name, v in measure if name == g]
            q = len(arr)
            v = np.median(arr, axis=0)
            supports.append([px, g, side + 1, q])
            for tag, num in zip(tags, v):
                agg[lookup[px, tag], g, side].append((num, q))

    def cell(pairs):
        if not pairs:
            return ""
        # The minimum is a conservative support floor for repeated lines.
        return f"{np.mean([v for v, q in pairs]):.12g}|{min(q for v, q in pairs)}"

    with (out / "ccle_markers.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["specimen", "layer"] + MARKERS)
        for line in sorted(nms):
            w.writerow([line, "Published protein"] + [cell(normal[line, g]) for g in MARKERS])
            for j in (0, 1):
                w.writerow([line, f"Peptide half {j + 1}"] + [cell(agg[line, g, j]) for g in MARKERS])
    with (out / "plex_counts.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["plex", "gene", "half", "keys"])
        w.writerows(supports)
    state.update(
        {
            "proteins": len(prot),
            "lines": len(nms),
            "plexes": len(grouped) // 2,
            "unique_keys": len(half),
            "plex_keys": len(records),
            "genes_quantified": len(universe),
            "both_halves": sum(len(k) >= 2 for k in universe.values()),
        }
    )
    (out / "peptide_counts.json").write_text(json.dumps(dict(state), indent=2), encoding="utf8")
    print("CCLE", dict(state), flush=True)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    build(Path(sys.argv[1]), Path(sys.argv[2]))
