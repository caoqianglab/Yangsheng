import os

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(key, "1")


def load_project(path):
    """Map a desktop Save project document or a flat batch job to one analysis request."""
    import json

    from .data import DataError

    doc = json.loads(path.read_bytes().decode("utf-8-sig"))
    if not isinstance(doc, dict):
        raise DataError("Open a saved Yangsheng project or a flat analysis job.")
    keys = ("response", "markers", "external", "model")
    if "format" not in doc and "tables" not in doc:
        return doc
    if doc.get("format") != "Yangsheng/1":
        raise DataError("Unrecognized project version. Open a Yangsheng/1 file.")
    if any(k in doc for k in keys):
        raise DataError("Keep all project inputs in the tables object.")
    tables, options = doc.get("tables"), doc.get("settings", {})
    if not isinstance(tables, dict) or not isinstance(options, dict):
        raise DataError("Check the project tables and analysis settings.")
    data = {k: tables[k] for k in keys if k in tables and tables[k] is not None and tables[k] != ""}
    if not data.get("response") and not data.get("model"):
        raise DataError("The project needs a response table or a frozen score.")
    return dict(data, settings=options)


def main():
    import argparse
    import json
    from pathlib import Path

    from . import __version__
    from .data import DataError

    p = argparse.ArgumentParser(prog="yangsheng", description="Yangsheng · peptide response studio")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument(
        "--no-open",
        action="store_true",
        help="Print a private local link instead of launching the browser.",
    )
    p.add_argument(
        "--demo", action="store_true", help="Run the synthetic teaching project with --out."
    )
    for flag in ("response", "markers", "external", "settings", "model", "project", "out"):
        p.add_argument("--" + flag, type=Path)
    p.add_argument(
        "--private",
        action="store_true",
        help="Include individual coordinates and fold-level predictions in the ZIP.",
    )
    args = p.parse_args()
    files = ("response", "markers", "external", "settings", "model")
    if any(getattr(args, k) for k in files) or args.demo or args.out or args.project or args.private:
        from .analysis import demo, run
        from .export import archive

        if not args.out:
            p.error("Use --out destination.zip for batch analysis.")
        if args.out.suffix.lower() != ".zip" or args.out.exists():
            p.error("Choose a new ZIP path.")
        if args.demo and args.project:
            p.error("Choose either the demo or a project.")
        try:
            job = demo() if args.demo else (load_project(args.project) if args.project else {})
            if not isinstance(job, dict):
                raise DataError("Invalid project.")
            for key in files:
                source = getattr(args, key)
                if not source:
                    continue
                text = source.read_bytes().decode("utf8")
                job[key] = json.loads(text.lstrip("\ufeff")) if key in ("settings", "model") else text
            result = run(job)
            payload = archive(result, args.private)
            with args.out.open("xb") as f:
                f.write(payload)
            print("Saved", args.out.name, "· run", result["id"])
        except (ValueError, OSError) as err:
            p.error(str(err))
    else:
        from .server import start

        start(args.no_open)


if __name__ == "__main__":
    main()
