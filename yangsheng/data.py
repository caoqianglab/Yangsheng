"""Strict readers for deidentified quantitative response and molecular tables."""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
import unicodedata
from dataclasses import dataclass

import numpy as np


class DataError(ValueError):
    """An actionable, non-sensitive correction to an input table."""


EMPTY = {"", "na", "n/a", "nan", "null", ".", "—"}
MAX_FEATURES = 1500
MAX_CELLS = 2500000


def clean(s):
    return unicodedata.normalize("NFC", str(s).strip())


def ident(s, label="identifier"):
    v = clean(s)
    if not v or len(v) > 104 or any(unicodedata.category(c).startswith("C") for c in v):
        raise DataError(f"Each {label} must have 1–104 visible characters.")
    return v


def numeric(s, row, optional=True):
    s = clean(s)
    if s.casefold() in EMPTY and optional:
        return math.nan
    if not re.fullmatch(r"[+\-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+\-]?[0-9]+)?", s):
        raise DataError(f"Row {row} needs a number. Use a decimal point and leave missing cells blank.")
    v = float(s)
    if (
        not math.isfinite(v)
        or abs(v) > 1e25
        or 0 < abs(v) < 1e-25
        or (v == 0 and re.search("[1-9]", s.lower().split("e")[0]))
    ):
        raise DataError(f"Row {row} has a value outside the supported range. Rescale the input.")
    return v


def table(text, fixed, extra, title):
    if not isinstance(text, str) or not text.strip():
        raise DataError(f"Load a {title} table to continue.")
    if len(text) > 40000000 or "\0" in text:
        raise DataError(f"The {title} file is too large or not plain UTF-8 text.")
    src = io.StringIO(text.lstrip("\ufeff").strip("\r\n"), newline="")
    sep = "\t" if "\t" in src.getvalue().split("\n", 1)[0] else ","
    reader = csv.reader(src, delimiter=sep, strict=True)
    try:
        header = [ident(t, "column title") for t in next(reader)]
    except (StopIteration, csv.Error):
        raise DataError(f"Check the first line of the {title} table.") from None
    canon = [c.casefold() for c in header]
    missing = set(fixed) - set(canon)
    if missing:
        raise DataError(f"{title.capitalize()} needs columns {', '.join(sorted(missing))}.")
    if len(set(canon)) != len(canon):
        raise DataError(f"The {title} table contains duplicate column titles.")
    order = [canon.index(k) for k in fixed]
    cols = [i for i in range(len(header)) if i not in order]
    if not extra and cols:
        if title == "peptide":
            raise DataError("Peptide columns must be specimen, protein, peptide and value.")
        raise DataError("Response columns must be subject, specimen, background, agent and response.")
    if extra and not 1 <= len(cols) <= MAX_FEATURES:
        raise DataError(f"Provide 1–{MAX_FEATURES:,} molecular features after the identifying columns.")

    def rows():
        seen = 0
        try:
            for values in reader:
                k = reader.line_num
                if not values or all(not v.strip() for v in values):
                    continue
                if len(values) != len(header):
                    raise DataError(
                        f"Row {k} of the {title} table has {len(values)} fields. Expected {len(header)}."
                    )
                seen += 1
                if seen * len(header) > MAX_CELLS:
                    raise DataError(f"The {title} table exceeds {MAX_CELLS:,} cells.")
                yield k, [values[i] for i in order], [values[i] for i in cols]
        except csv.Error:
            raise DataError(
                f"Review the quoting around row {reader.line_num} in the {title} file."
            ) from None
        if not seen:
            raise DataError(f"The {title} table has no data rows.")

    return [header[i] for i in cols], rows()


@dataclass
class Panel:
    measures: dict
    subjects: dict
    agents: list
    backgrounds: list
    rows: int
    missing: int

    def overview(self):
        return dict(
            units=len(set(self.subjects.values())),
            specimens=len(self.subjects),
            agents=self.agents,
            backgrounds=self.backgrounds,
            rows=self.rows,
            missing=self.missing,
            design=[
                dict(background=b, agent=a, n=len(m)) for (b, a), m in sorted(self.measures.items())
            ],
        )


def responses(text):
    _, it = table(text, ["subject", "specimen", "background", "agent", "response"], False, "response")
    seen = set()
    sub = {}
    measures = {}
    agents = set()
    ctx = set()
    missing = 0
    names = {}
    for row, f, _ in it:
        sid, sp, b, a = (ident(v) for v in f[:4])
        for kind, v in [("agent", a), ("background", b)]:
            if names.setdefault((kind, v.casefold()), v) != v:
                raise DataError(f"Inconsistent capitalization of a {kind} at row {row}.")
        if sub.setdefault(sp, sid) != sid:
            raise DataError(f"Specimen at row {row} maps to more than one subject.")
        key = (sp, b, a)
        if key in seen:
            raise DataError(
                f"Duplicate specimen, background and agent at row {row}. Resolve technical replicates first."
            )
        seen.add(key)
        agents.add(a)
        ctx.add(b)
        if len(agents) > 128 or len(ctx) > 70 or len(sub) > 12000 or len(measures) > 1500:
            raise DataError(
                "Limit input to 128 agents, 70 backgrounds, 1,500 observed combinations and 12,000 specimens."
            )
        v = numeric(f[4], row)
        m = measures.setdefault((b, a), {})
        if len(measures) > 1500:
            raise DataError("Limit the dataset to 1,500 observed combinations.")
        if math.isfinite(v):
            m[sp] = v
        else:
            missing += 1
    if len(agents) < 3:
        raise DataError("This analysis requires three agents measured in a shared background.")
    if len(set(sub.values())) > 5000:
        raise DataError("This edition accepts up to 5,000 independent units per panel.")
    return Panel(measures, sub, sorted(agents), sorted(ctx), len(seen), missing)


def featurecell(value, row):
    parts = value.strip().split("|")
    if len(parts) > 2 or (len(parts) == 2 and not re.fullmatch(r"[0-9]{1,7}", parts[1].strip())):
        raise DataError(
            f"Row {row} needs a number or a value followed by | and a nonnegative peptide count."
        )
    v = numeric(parts[0], row)
    if len(parts) == 1:
        return v, -1
    q = int(parts[1])
    if q == 0 and math.isfinite(v):
        raise DataError(
            f"Row {row} has a finite measurement with zero supporting peptides. Mark it missing."
        )
    return v, q


@dataclass
class Matrix:
    features: list
    layers: dict
    counts: dict
    labels: dict

    def overview(self):
        return dict(
            features=len(self.features),
            layers=[
                dict(name=k, n=len(v), supported=any(np.any(q > 0) for q in self.counts[k].values()))
                for k, v in self.layers.items()
            ],
        )


def molecular(text, external=False):
    keys = ["subject", "cohort", "outcome"] if external else ["specimen", "layer"]
    cols, rows = table(text, keys, True, "external" if external else "marker")
    banned = {
        "subject",
        "specimen",
        "response",
        "background",
        "agent",
        "layer",
        "cohort",
        "outcome",
        "patient",
        "name",
        "email",
        "patientid",
        "age_at_randomization",
        "treatment",
    }
    if any(c.casefold() in banned for c in cols):
        raise DataError(
            "Remove reserved identity, treatment or response columns from the molecular features."
        )
    layers = {}
    counts = {}
    labels = {}
    names = {}
    for k, meta, values in rows:
        unit, group = map(ident, meta[:2])
        if names.setdefault(group.casefold(), group) != group:
            raise DataError(f"Inconsistent layer or cohort capitalization in row {k}.")
        if unit in layers.setdefault(group, {}):
            raise DataError(
                f"Duplicate {'subject and cohort' if external else 'specimen and layer'} at row {k}."
            )
        if len(layers) > 24 or len(layers[group]) >= 12000:
            raise DataError("Use up to 24 layers or cohorts and 12,000 rows per group.")
        x, q = zip(*(featurecell(v, k) for v in values))
        layers[group][unit] = np.array(x, float)
        counts.setdefault(group, {})[unit] = np.array(q, int)
        if external:
            labels.setdefault(group, {})[unit] = numeric(meta[2], k)
    return Matrix(cols, layers, counts, labels)


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def write_csv(rows, delimiter=","):
    stream = io.StringIO(newline="")
    w = csv.writer(stream, delimiter=delimiter, lineterminator="\r\n")

    def safe(v):
        if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
            if not re.fullmatch(
                r"[+\-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+\-]?[0-9]+)?(?:\|[0-9]+)?", v
            ):
                return "'" + v
        return "" if v is None else v

    for row in rows:
        w.writerow([safe(v) for v in row])
    return stream.getvalue()
