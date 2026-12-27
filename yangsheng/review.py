"""Optional, opt-in, aggregate-only review of the current statistical results."""

from __future__ import annotations

import http.client
import json
import re
import ssl

from .analysis import canonical
from .data import DataError

PROVIDERS = {
    "deepseek": ("api.deepseek.com", "/chat/completions", None),
    "openai": ("api.openai.com", "/v1/chat/completions", None),
    "ollama": ("127.0.0.1", "/v1/chat/completions", 11434),
    "studio": ("127.0.0.1", "/v1/chat/completions", 1234),
}
QUESTIONS = {
    "persistence": "Which evidence separates population-level agreement from the persistence of individual ranks?",
    "measurement": "Which findings depend on peptide support or the measurement view?",
    "transfer": "How should a reader distinguish internal prediction from transport of a frozen score?",
}
SYSTEM = (
    "Act as a methods editor examining retrospective response summaries. The three axes in order are the shared response, "
    "the first pair versus the third and the within-pair difference. Shares partition variance. Overlap is one minus total variation "
    "between two three-component share profiles. Rank denotes Spearman correlation on the same units. C is order concordance. "
    "Every observation is aggregate and each is assigned an id. Return a JSON object with a single field called notes. Its value is a list "
    "of up to four objects with fields id, reading and check. Select existing ids. Write one concise English sentence per field. "
    "Explain a pattern and give a concrete statistical check. Use no numbers, no code, no new data, and no laboratory or clinical advice. "
    "Keep each field under two hundred characters. Do not claim a causal, treatment-selection or diagnostic effect."
)


def few(n):
    return None if n is None else round(float(n), 4)


def evidence(r):
    rows = []
    if "response" in r:
        a = r["response"]
        rows.append(dict(id="A", units=int(a["n"]), shares=[few(k["share"]) for k in a["axes"]]))
        for i, b in enumerate(a["contexts"]):
            if b["n"] < 8 or "metrics" not in b:
                continue
            rows.append(
                dict(
                    id=f"B{i + 1}",
                    units=int(b["n"]),
                    overlap=few(b["overlap"]),
                    rank=[few(x["rho"]) for x in b["metrics"]],
                )
            )
    if "model" in r:
        m = r["model"]
        for j, v in enumerate(m["metrics"]):
            row = dict(
                id=f"M{j + 1}",
                units=int(m["n"]),
                axis=j + 1,
                ridge_C=few(v["ridge"]["c"]),
                single_C=few(v["single"]["c"]),
                permutation_Holm=few(v["ridge"]["holm"]),
            )
            if "alternate" in v:
                row["second_view_C"] = few(v["alternate"]["c"])
            rows.append(row)
    if "transfer" in r:
        for i, a in enumerate(r["transfer"]):
            if "metrics" not in a or min(x["n"] for x in a["metrics"]) < 8:
                continue
            rows.append(
                dict(
                    id=f"T{i + 1}",
                    mapped=int(a["mapped"]),
                    available=int(a["total_features"]),
                    units=[int(x["n"]) for x in a["metrics"]],
                    external_C=[few(x["c"]) for x in a["metrics"]],
                )
            )
    return rows


def prompt(rows, focus):
    if not rows:
        raise DataError("No aggregate meets the eight-unit review threshold.")
    if not isinstance(focus, str) or focus not in QUESTIONS:
        raise DataError("Choose a review question.")
    return [
        dict(role="system", content=SYSTEM),
        dict(role="user", content=QUESTIONS[focus] + "\n" + canonical(rows)),
    ]


def read_notes(raw, rows):
    ids = {r["id"] for r in rows}
    try:
        raw = raw.strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
        notes = json.loads(raw)["notes"]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        notes = None
    clean = []
    if isinstance(notes, list):
        for v in notes:
            if not isinstance(v, dict) or not isinstance(v.get("id"), str) or v["id"] not in ids:
                continue
            if not all(
                isinstance(v.get(k), str)
                and 1 <= len(v[k].strip()) <= 300
                and not re.search(r"[\d<>]|https?://|[\x00-\x1f]", v[k])
                for k in ("reading", "check")
            ):
                continue
            clean.append({k: v[k].strip() for k in ("id", "reading", "check")})
            ids.remove(v["id"])
    if not clean:
        raise DataError(
            "The reply did not contain usable, evidence-linked JSON. Select a different model or retry."
        )
    return clean[:4]


def review(job, rows):
    if job.get("consent") is not True:
        raise DataError("Preview and authorize the aggregate message first.")
    name = job.get("provider")
    model = job.get("engine")
    key = job.get("key", "")
    if not isinstance(name, str) or name not in PROVIDERS:
        raise DataError("Choose a supported provider.")
    host, path, port = PROVIDERS[name]
    if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./:@\-]{0,119}", model):
        raise DataError("Enter the model identifier supplied by the provider.")
    if not isinstance(key, str) or (not port and not re.fullmatch(r"[\x21-\x7e]{8,512}", key)):
        raise DataError("Enter an API key without spaces.")
    if port and key:
        raise DataError("Remove remote credentials for a local model.")
    body = canonical(dict(model=model, messages=prompt(rows, job.get("focus")), stream=False))
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if not port:
        headers["Authorization"] = "Bearer " + key
    conn = (
        http.client.HTTPConnection(host, port, timeout=55)
        if port
        else http.client.HTTPSConnection(host, timeout=55, context=ssl.create_default_context())
    )
    try:
        conn.request("POST", path, body=body.encode("utf8"), headers=headers)
        resp = conn.getresponse()
        if resp.status != 200:
            if resp.status in (401, 403):
                raise DataError("The provider rejected authorization. Check the key and account.")
            if resp.status == 429:
                raise DataError("Provider rate or usage limit reached. Retry later.")
            raise DataError(
                f"Provider returned HTTP {int(resp.status)}. Check the selected model and its availability."
            )
        raw = resp.read(500001)
        if len(raw) > 500000:
            raise DataError("The reply exceeded the response limit.")
        try:
            content = json.loads(raw)["choices"][0]["message"]["content"]
        except (ValueError, TypeError, KeyError, IndexError, RecursionError):
            raise DataError("The provider did not return a chat completion.") from None
        if isinstance(content, str) and key and key in content:
            raise DataError("Reply suppressed because it contains a credential.")
        return dict(notes=read_notes(content, rows))
    except (OSError, http.client.HTTPException):
        raise DataError(
            "Could not reach the selected model. Check connectivity or the local service."
        ) from None
    finally:
        conn.close()
