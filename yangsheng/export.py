"""Reproducible, UTF-8 exports. No model credentials or review prose."""

import html
import io
import json
import zipfile

from .data import write_csv
from .geometry import AXES, LABELS


def tables(result, private=False):
    out = {}

    def put(name, header, rows):
        out[name + ".csv"] = write_csv([header, *rows])

    if "response" in result:
        r = result["response"]
        put(
            "response_shares",
            ["axis", "share", "low", "high", "null_median", "p", "valid_bootstraps"],
            [[x["axis"], x["share"], *x["ci"], x["null50"], x["p"], x["valid"]] for x in r["axes"]],
        )
        put(
            "backgrounds",
            ["background", "units", "specimens", "overlap", "overlap_low", "overlap_high", "reason"],
            [
                [
                    x["background"],
                    x["n"],
                    x["specimens"],
                    x.get("overlap"),
                    *x.get("interval", [None, None]),
                    x.get("reason"),
                ]
                for x in r["contexts"]
            ],
        )
        put(
            "persistence",
            [
                "background",
                "units",
                "axis",
                "reference_share",
                "other_share",
                "rho",
                "low",
                "high",
                "p",
                "holm",
            ],
            [
                [
                    b["background"],
                    b["n"],
                    x["axis"],
                    x["anchor_share"],
                    x["other_share"],
                    x["rho"],
                    *x["ci"],
                    x["p"],
                    x["holm"],
                ]
                for b in r["contexts"]
                for x in b.get("metrics", [])
            ],
        )
        put(
            "persistence_gaps",
            ["background", "units", "shared_minus", "gap", "low", "high"],
            [
                [b["background"], b["n"], x["axis"], x["gap"], *x["ci"]]
                for b in r["contexts"]
                for x in b.get("gaps", [])
            ],
        )
        put(
            "two_agent_contrasts",
            ["background", "first", "second", "units", "rho", "low", "high", "p", "holm"],
            [
                [x["background"], *x["agents"], x["n"], x["rho"], *x["ci"], x["p"], x["holm"]]
                for x in result["pairs"]
            ],
        )
        put(
            "substitutions",
            ["incoming", "replaced", "units", "baseline", "share", "delta"],
            [
                [x[k] for k in ("incoming", "replaced", "n", "baseline", "share", "delta")]
                for x in result["substitutions"]
            ],
        )
        put(
            "rotations",
            ["A", "B", "C", *AXES],
            [
                [*[result["settings"]["agents"][j] for j in z["order"]], *z["shares"]]
                for z in result["sensitivity"]["rotations"]
            ],
        )
        if private:
            put(
                "coordinates",
                ["subject", "visits", "A", "B", "C", *AXES],
                [[v["subject"], v["replicates"], *v["raw"], *v["scores"]] for v in r["units"]],
            )
            put(
                "influence",
                ["subject", *AXES],
                [[v["subject"], *v["changes"]] for v in result["sensitivity"]["influence"]],
            )
    if "model" in result:
        m = result["model"]
        put(
            "held_out",
            [
                "axis",
                "method",
                "comparison_events",
                "concordance",
                "null_low",
                "null_high",
                "p",
                "holm_ridge",
            ],
            [
                [
                    v["axis"],
                    name,
                    v["pairs"],
                    v[name]["c"],
                    *v[name]["null"],
                    v[name]["p"],
                    v[name].get("holm"),
                ]
                for v in m["metrics"]
                for name in ("ridge", "single", "alternate")
                if name in v
            ],
        )
        put(
            "marker_support",
            [
                "feature",
                "observed",
                "median_peptides",
                "observed_second",
                "overlap",
                "agreement",
                "retained_folds",
                *["sign_sum_" + a for a in AXES],
                *["picked_" + a for a in AXES],
                *["weight_" + a for a in AXES],
                *["marginal_rho_" + a for a in AXES],
            ],
            [
                [
                    v["feature"],
                    v["n"],
                    v["peptides"],
                    v.get("alternate"),
                    v.get("both"),
                    v.get("agreement"),
                    v["retained"],
                    *v["sign_sum"],
                    *v["picked"],
                    *(v["coefficients"] or [None, None, None]),
                    *v["association"],
                ]
                for v in m["features"]
            ],
        )
        put(
            "folds",
            ["cycle", "fold", "train", "test", "features", *AXES],
            [
                [v["repeat"], v["fold"], v["train"], v["test"], v["features"], *v["ridge"]]
                for v in m["folds"]
            ],
        )
        if private:
            put(
                "predictions",
                ["subject", "cycle", "fold", "axis", "observed", "ridge", "single", "alternate"],
                [
                    [
                        v["subject"],
                        v["repeat"],
                        v["fold"],
                        k,
                        v["observed"][j],
                        v["ridge"][j],
                        v["single"][j],
                        v.get("alternate", [None] * 3)[j],
                    ]
                    for v in m["assignments"]
                    for j, k in enumerate(AXES)
                ],
            )
    if "transfer" in result:
        t = result["transfer"]
        put(
            "cohorts",
            ["cohort", "input", "labelled", "mapped", "total_features", "reason"],
            [
                [
                    x["cohort"],
                    x["available"],
                    x["labelled"],
                    x["mapped"],
                    x["total_features"],
                    x.get("reason"),
                ]
                for x in t
            ],
        )
        put(
            "external",
            [
                "cohort",
                "axis",
                "units",
                "levels",
                "pairs",
                "coefficient_energy",
                "concordance",
                "low",
                "high",
                "p",
                "holm",
            ],
            [
                [
                    v["cohort"],
                    x["axis"],
                    x["n"],
                    x["levels"],
                    x["pairs"],
                    x["retention"],
                    x["c"],
                    *x["ci"],
                    x["p"],
                    x["holm"],
                ]
                for v in t
                for x in v.get("metrics", [])
            ],
        )
        if private:
            put(
                "external_scores",
                ["cohort", "subject", "outcome", *AXES],
                [
                    [v["cohort"], x["subject"], x["outcome"], *x["scores"]]
                    for v in t
                    for x in v.get("units", [])
                ],
            )
    return out


def snapshot(r):
    def text(v):
        return html.escape(str(v)) if v is not None else "—"

    def val(v):
        return "—" if v is None else f"{v:.3f}"

    def ci(v):
        return " to ".join(map(val, v)) if v[0] is not None else "—"

    h = [
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Yangsheng | Research summary</title>
    <style>body{background:white;color:#132c2c;margin:5% auto;width:90%;max-width:1020px;font:16px/1.6 system-ui}h1,h2{font:normal 2.1em Georgia,serif}h2{font-size:1.55em;margin:1.7em 0 .5em}td,th{padding:.55em;text-align:left;border-bottom:1px solid #b5ccc5;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;font-size:.9em}thead{border-top:2px solid}small{letter-spacing:.1em}p{max-width:80ch;overflow-wrap:anywhere}tr{break-inside:avoid}h2{break-after:avoid} @media print{body{width:100%;font-size:10pt}}</style>
    <body><small>YANGSHENG &nbsp; / &nbsp; RESPONSE STUDIO</small><h1>Response and marker analysis</h1>"""
    ]

    def tbl(title, heads, rows):
        if not rows:
            return
        h.append(
            "<h2>"
            + title
            + "</h2><table><thead><tr>"
            + "".join("<th>" + text(k) + "</th>" for k in heads)
            + "</tr></thead><tbody>"
        )
        for row in rows:
            h.append("<tr>" + "".join("<td>" + text(k) + "</td>" for k in row) + "</tr>")
        h.append("</tbody></table>")

    s = r["settings"]
    h.append(
        "<p>Run "
        + text(r["id"])
        + " · version "
        + text(r["version"])
        + " · seed "
        + text(s["seed"])
        + "</p>"
    )
    if "response" in r:
        a = r["response"]
        h.append(
            f"<p>{a['n']} independent units from {a['specimens']} matched specimens. Reference background is {text(s['anchor'])}. Agents A, B and C are {', '.join(map(text, s['agents']))}, in that order. Scale uses "
            + (
                "standardized midranks."
                if s["mode"] == "rank"
                else "standardized continuous measurements."
            )
            + "</p>"
        )
        tbl(
            "Response composition",
            ["Coordinate", "Share", "95% interval", "Shuffle P"],
            [[l, val(x["share"]), ci(x["ci"]), val(x["p"])] for l, x in zip(LABELS, a["axes"])],
        )
        tbl(
            "Background transfer",
            [
                "Background",
                "Units",
                "Profile overlap",
                "Coordinate",
                "Rank correlation",
                "95% interval",
            ],
            [
                [b["background"], b["n"], val(b["overlap"]), l, val(x["rho"]), ci(x["ci"])]
                for b in a["contexts"]
                for l, x in zip(LABELS, b.get("metrics", []))
            ],
        )
        for b in a["contexts"]:
            if "reason" in b:
                h.append("<p>" + text(b["background"]) + " — " + text(b["reason"]) + "</p>")
        h.append(
            "<p>The shared coordinate is proportional to A + B + C. The contrasts are A + B − 2C and A − B. Profile overlap measures similarity of the three variance shares. Rank correlation tracks the same units between backgrounds.</p>"
        )
    if "model" in r:
        m = r["model"]
        tbl(
            "Held-out order concordance",
            ["Coordinate", "Ridge", "One marker", "Second view", "Ridge Holm P"],
            [
                [
                    l,
                    val(v["ridge"]["c"]),
                    val(v["single"]["c"]),
                    val(v.get("alternate", {}).get("c")),
                    val(v["ridge"]["holm"]),
                ]
                for l, v in zip(LABELS, m["metrics"])
            ],
        )
        h.append(
            f"<p>Five test folds across {s['cycles']} cycles on {m['n']} units. Response profiles were permuted {s['permutations']} times. Each pair is compared within a test fold. Repeated comparisons do not increase the number of independent units.</p>"
        )
    if "transfer" in r:
        tbl(
            "External measurements",
            ["Cohort", "Coordinate", "Units", "Mapped", "Concordance", "95% interval"],
            [
                [
                    b["cohort"],
                    l,
                    x["n"],
                    str(b["mapped"]) + "/" + str(b["total_features"]),
                    val(x["c"]),
                    ci(x["ci"]),
                ]
                for b in r["transfer"]
                for l, x in zip(LABELS, b.get("metrics", []))
            ],
        )
        for b in r["transfer"]:
            if "reason" in b:
                h.append("<p>" + text(b["cohort"]) + " — " + text(b["reason"]) + "</p>")
        h.append(
            "<p>The scoring direction is fixed. Intervals condition on the fitted model and cohort scaling. External scores describe group-level associations with recorded outcomes.</p>"
        )
    h.append(
        "<h2>Interpretation</h2><p>All intervals use percentile resampling of independent units. Dashes indicate unavailable estimates. Assay responses and molecular scores support retrospective research. They do not identify clinical benefit or determine treatment.</p></body></html>"
    )
    return "".join(h)


def archive(result, private=False):
    buf = io.BytesIO()
    files = tables(result, private)
    meta = {k: result[k] for k in ["version", "settings", "hashes", "id"]}
    files["analysis.json"] = json.dumps(meta, ensure_ascii=False, indent=2, allow_nan=False)
    if "frozen" in result:
        files["frozen.json"] = json.dumps(
            result["frozen"], ensure_ascii=False, indent=2, allow_nan=False
        )
    if private:
        files["results.json"] = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    files["summary.html"] = snapshot(result)
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path, txt in files.items():
            z.writestr(
                zipfile.ZipInfo(path, date_time=(2020, 1, 1, 0, 0, 0)),
                (("\ufeff" if path.endswith(".csv") else "") + txt).encode("utf8"),
                compress_type=zipfile.ZIP_DEFLATED,
            )
    return buf.getvalue()
