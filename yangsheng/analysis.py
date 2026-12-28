"""Single entry point for CLI, desktop and headless verification."""

from __future__ import annotations

import collections
import csv
import json

import numpy as np

from . import __version__
from .data import DataError, digest, molecular, responses, write_csv
from .geometry import panels
from .learn import assemble, cv
from .lenses import pair_lens, peptide_table, stability, substitutions
from .transfer import evaluate, normalized_score

DEFAULT = dict(
    sign=1,
    mode="rank",
    controls=[],
    first=False,
    repeats=199,
    seed=1729,
    minimum=0,
    coverage=0.7,
    penalty=1.0,
    cycles=3,
    permutations=99,
    alternate="",
    fit=True,
)
FILE_KEYS = ("response", "markers", "external")


def canonical(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def marker_file(text):
    try:
        line = text.lstrip("\ufeff\r\n").split("\n", 1)[0]
        header = next(csv.reader([line], delimiter="\t" if "\t" in line else ","))
    except (csv.Error, StopIteration):
        raise DataError("Check the marker file header.") from None
    if "peptide" in [s.strip().casefold() for s in header] and "layer" not in [
        s.strip().casefold() for s in header
    ]:
        return peptide_table(text)
    return molecular(text)


def parsed(job):
    if not isinstance(job, dict):
        raise DataError("Open a valid Yangsheng project.")
    for k in FILE_KEYS:
        if not isinstance(job.get(k, ""), str):
            raise DataError("Tables must be UTF-8 text.")
    p = responses(job["response"]) if job.get("response") else None
    m = marker_file(job["markers"]) if job.get("markers") else None
    t = molecular(job["external"], True) if job.get("external") else None
    model = job.get("model")
    if model is not None:
        model = normalized_score(model)
        if p or m:
            raise DataError(
                "Open a frozen score in a separate project, without response or training files."
            )
    if not p and not model:
        raise DataError("Load a response table or a frozen score.")
    return p, m, t, model


def suggest(p, m):
    opts = {**DEFAULT, "controls": []}
    if p:
        order = collections.defaultdict(list)
        for (b, a), d in p.measures.items():
            order[b].append((len(d), a))
        for v in order.values():
            v.sort(key=lambda x: (-x[0], x[1]))
        best = max(
            order,
            key=lambda k: (
                len(order[k]) >= 3,
                k.casefold() in ("single agent", "primary", "reference"),
                sum(t[0] for t in order[k][:3]),
            ),
        )
        if len(order[best]) < 3:
            raise DataError("No background has three registered agents.")
        agents = [v[1] for v in order[best]]
        pi = ["Bortezomib", "Ixazomib", "Carfilzomib"]
        chosen = pi if all(a in agents for a in pi) else agents[:3]
        opts.update(anchor=best, background_fit=best, agents=chosen)
    if m:
        opts["layer"] = next(iter(m.layers))
    return opts


def inspect(job):
    p, m, t, model = parsed(job)
    return dict(
        panel=p.overview() if p else None,
        matrix=m.overview() if m else None,
        external=t.overview() if t else None,
        model=len(model["features"]) if model else None,
        defaults=suggest(p, m),
        settings=settings(p, m, job.get("settings", {}), model),
    )


def integer(n, a, b, label):
    if type(n) not in (int, float) or not a <= n <= b or int(n) != n:
        raise DataError(f"{label} must be a whole number from {a} to {b}.")
    return int(n)


def settings(p, m, user, frozen=None):
    cfg = suggest(p, m)
    if frozen:
        cfg["coverage"] = frozen.get("coverage", DEFAULT["coverage"])
    if not isinstance(user, dict) or set(user) - set(cfg):
        raise DataError("Check the saved analysis settings.")
    cfg.update(user)
    if "anchor" in user and "background_fit" not in user:
        cfg["background_fit"] = cfg["anchor"]
    for k, a, b in [
        ("repeats", 49, 9999),
        ("permutations", 19, 4999),
        ("seed", 0, 2147483647),
        ("cycles", 1, 20),
        ("minimum", 0, 50000),
    ]:
        cfg[k] = integer(cfg[k], a, b, k.capitalize())
    for k, a, b in [("coverage", 0.3, 1.0), ("penalty", 0.001, 1000)]:
        if type(cfg[k]) not in (int, float) or not a <= cfg[k] <= b:
            raise DataError(f"Choose {k} between {a} and {b}.")
        cfg[k] = float(cfg[k])
    for k in ("first", "fit"):
        if type(cfg[k]) is not bool:
            raise DataError("Toggle the processing options again.")
    cfg["sign"] = integer(cfg["sign"], -1, 1, "Response direction")
    if cfg["mode"] not in ("rank", "z") or cfg["sign"] == 0:
        raise DataError("Select a valid response scale and direction.")
    if not m and cfg["alternate"] != "":
        raise DataError("A second view requires molecular measurements.")
    if not p:
        if cfg["controls"] != []:
            raise DataError("A frozen score does not use reference control agents.")
        return cfg
    for name in ["anchor", "background_fit"]:
        if cfg[name] not in p.backgrounds:
            raise DataError("Choose a listed reference background.")
    for key in ["agents", "controls"]:
        arr = cfg[key]
        if (
            not isinstance(arr, list)
            or any(not isinstance(a, str) or a not in p.agents for a in arr)
            or len(set(arr)) != len(arr)
        ):
            raise DataError("Use distinct, recognized agent names.")
    if len(cfg["agents"]) != 3 or set(cfg["agents"]) & set(cfg["controls"]):
        raise DataError("Choose three distinct agents and separate reference controls.")
    if m:
        if not all(isinstance(cfg.get(k), str) for k in ("layer", "alternate")):
            raise DataError("Choose a marker layer.")
        if (
            cfg["layer"] not in m.layers
            or cfg["alternate"]
            and cfg["alternate"] not in m.layers
            or cfg["layer"] == cfg["alternate"]
        ):
            raise DataError("Choose a training layer and a different optional test view.")
    return cfg


def run(job, desktop=False):
    p, m, t, frozen = parsed(job)
    cfg = settings(p, m, job.get("settings", {}), frozen)
    signatures = {k: digest(job[k]) for k in FILE_KEYS if job.get(k)}
    if frozen:
        signatures["model"] = digest(canonical(frozen))
    out = dict(version=__version__, settings=cfg, hashes=signatures)
    out["id"] = digest(canonical(out))[:16]
    if t and not (frozen or (m and cfg["fit"])):
        raise DataError("For external evaluation, provide a score or fit a marker model first.")
    if t and sum(map(len, t.layers.values())) * cfg["repeats"] > 5000000 and desktop:
        raise DataError(
            "Use fewer external rows or bootstrap draws. Larger runs are available from the CLI."
        )
    if p:
        if desktop and len(p.subjects) * len(p.backgrounds) * cfg["repeats"] > 10500000:
            raise DataError(
                "Reduce the number of contexts or draws for interactive analysis. Use the CLI for larger runs."
            )
        mdata = assemble(p, m, cfg) if m and cfg["fit"] else None
        if (
            mdata
            and desktop
            and (len(mdata.ids) ** 2) * cfg["cycles"] * cfg["permutations"] > 250000000
        ):
            raise DataError("Choose fewer model cycles or permutations. Use the CLI for larger runs.")
        base, res = panels(p, cfg)
        out.update(
            panel=p.overview(),
            response=res,
            pairs=pair_lens(p, cfg),
            substitutions=substitutions(p, cfg),
            sensitivity=stability(base, cfg["mode"]),
        )
        if mdata:
            out["model"] = cv(mdata, m.features, cfg)
            frozen = out["model"]["frozen"]
    elif not t:
        raise DataError("Add a matching external table to test your frozen score.")
    if t:
        out["transfer"] = evaluate(frozen, t, cfg["repeats"], cfg["seed"], cfg["coverage"])
    if frozen:
        out["frozen"] = frozen
    return out


def demo():
    """A synthetic example, generated on request and unrelated to clinical data."""
    rng = np.random.default_rng(1047)
    panel = [["subject", "specimen", "background", "agent", "response"]]
    markers = [["specimen", "layer"] + [f"Protein {k:02d}" for k in range(1, 19)]]
    external = [["subject", "cohort", "outcome"] + markers[0][2:]]
    drugs = ["Aster", "Birch", "Cedar"]
    for i in range(90):
        sid = f"U{i + 1:03d}"
        z = rng.normal(size=18)
        for j in range(1 + int(i % 5 == 0)):
            v = z + rng.normal(size=18) * 0.25
            sp = f"{sid}-{j + 1}"
            f = v[0] + 0.6 * v[1] + rng.normal() * 0.5
            g = v[2] * 0.48 + rng.normal() * 0.3
            h = rng.normal() * 0.43
            for k, name in enumerate(["Reference", "Background I", "Background II", "Partial pair"]):
                if k == 2 and i % 4 == 0:
                    continue
                u = f * (1 - 0.22 * k) + rng.normal() * 0.54
                t = g + rng.normal() * (0.14 + 0.21 * k)
                w = h + rng.normal() * (0.18 + 0.34 * k)
                for l, (a, x) in enumerate(zip(drugs, [u + t + w, u + t - w, u - 2 * t])):
                    if k == 3 and l == 1:
                        continue
                    panel.append([sid, sp, name, a, round(x, 5)])
            panel.append([sid, sp, "Reference", "Willow", round(rng.normal() + f * 0.21, 5)])
            for label in ["Peptide half 1", "Peptide half 2"]:
                markers.append(
                    [sp, label]
                    + [
                        f"{x:.5f}|{rng.integers(1, 9)}" if rng.random() > 0.04 else ""
                        for x in v + rng.normal(size=len(v)) * 0.39
                    ]
                )
    for c, atten in [("Independent panel", 0.90), ("Alternate readout", 0.25)]:
        for i in range(65):
            z = rng.normal(size=18)
            y = atten * (z[0] + 0.6 * z[1]) + rng.normal()
            external.append(
                [f"E{i + 1:03d}", c, int(y > 0.1)]
                + [round(v, 5) if c == "Independent panel" or j % 5 else "" for j, v in enumerate(z)]
            )
    return dict(
        response=write_csv(panel),
        markers=write_csv(markers),
        external=write_csv(external),
        settings=dict(
            agents=drugs, alternate="Peptide half 2", anchor="Reference", layer="Peptide half 1"
        ),
    )
