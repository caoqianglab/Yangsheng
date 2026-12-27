"""Run the predeclared response and prediction analyses using the desktop engine.

Full JSON outputs contain unit identifiers. Keep them in local research storage.
"""

# Set BLAS limits before importing NumPy or spawning parallel workers.
# ruff: noqa: E402
import os

for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"
import argparse
import csv
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from markers import AGENTS, ANCHOR

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from yangsheng.analysis import canonical, run
from yangsheng.export import archive

SCENARIOS = {
    "patients": ("zurich", "Myeloma cells", "CD138 cells", 0),
    "lines": ("prism", "Published protein", "", 0),
    "split": ("prism", "Peptide half 1", "Peptide half 2", 1),
    "split_two": ("prism", "Peptide half 1", "Peptide half 2", 2),
    "split_reverse": ("prism", "Peptide half 2", "Peptide half 1", 1),
}


def compute(task):
    name, root, out, quick = task
    t = time.perf_counter()
    source, layer, alternate, q = SCENARIOS[name]
    settings = dict(
        agents=AGENTS,
        seed=1729,
        mode="rank",
        sign=1,
        minimum=q,
        coverage=0.70,
        penalty=1.0,
        anchor=ANCHOR if source == "zurich" else "Primary",
        layer=layer,
        alternate=alternate,
        repeats=99 if quick else 1999,
        cycles=1 if quick else 5,
        permutations=19 if quick else 999,
    )
    job = dict(
        response=(root / (source + ".csv")).read_bytes().decode("utf8"),
        settings=settings,
        markers=(root / ("zurich_markers.csv" if source == "zurich" else "ccle_markers.csv"))
        .read_bytes()
        .decode("utf8"),
    )
    if source == "zurich":
        job["external"] = (root / "external.csv").read_bytes().decode("utf8")
    r = run(job)
    (out / (name + ".json")).write_text(canonical(r), encoding="utf8")
    (out / (name + ".zip")).write_bytes(archive(r))
    (out / (name + "-settings.json")).write_text(json.dumps(r["settings"], indent=2), encoding="utf8")
    m = r["model"]
    print(
        name,
        r["id"],
        m["n"],
        len(m["frozen"]["features"]),
        [round(k["ridge"]["c"], 4) for k in m["metrics"]],
        round(time.perf_counter() - t, 1),
        "s",
        flush=True,
    )
    return [
        name,
        r["id"],
        r["response"]["n"],
        m["n"],
        len(m["frozen"]["features"]),
        settings["repeats"],
        settings["permutations"],
        settings["cycles"],
    ]


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("derived", type=Path)
    cmd.add_argument("results", type=Path)
    cmd.add_argument(
        "--quick", action="store_true", help="Smoke run only. Not for reported uncertainty."
    )
    cmd.add_argument("--workers", type=int, default=2, choices=[1, 2, 3, 4, 5])
    args = cmd.parse_args()
    args.results.mkdir(parents=True, exist_ok=True)
    jobs = [(name, args.derived, args.results, args.quick) for name in SCENARIOS]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(compute, jobs))
    with (args.results / "analyses.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "analysis",
                "id",
                "response_units",
                "model_units",
                "final_features",
                "resamples",
                "shuffles",
                "cycles",
            ]
        )
        w.writerows(rows)


if __name__ == "__main__":
    main()
