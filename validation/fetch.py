"""Retrieve the archived research files after consulting their source terms."""

import argparse
import csv
import hashlib
import time
import urllib.request
from pathlib import Path


def fingerprint(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(target, r):
    url = r["source_url"]
    size = int(r["bytes"])
    tmp = target.with_suffix(target.suffix + ".part")
    for attempt in range(6):
        try:
            start = tmp.stat().st_size if tmp.exists() else 0
            if start == size:
                break
            if start > size:
                raise ValueError("Incomplete file exceeds the reference size.")
            headers = {"User-Agent": "Yangsheng archive retrieval/1.0"}
            if start:
                headers["Range"] = f"bytes={start}-{size - 1}"
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=120
            ) as remote:
                if remote.status == 206:
                    if not remote.headers.get("Content-Range", "").startswith(
                        "bytes " + str(start) + "-"
                    ):
                        raise ValueError("The source does not support this resume offset.")
                elif remote.status == 200:
                    start = 0
                else:
                    raise OSError("Unexpected source status.")
                with tmp.open("ab" if start else "wb") as f:
                    while True:
                        chunk = remote.read(524288)
                        if not chunk:
                            break
                        if f.tell() + len(chunk) > size:
                            raise ValueError("The reference file has changed size.")
                        f.write(chunk)
            if tmp.stat().st_size == size:
                break
        except OSError:
            if attempt == 5:
                raise
            time.sleep(attempt + 2)
    if tmp.stat().st_size != size or fingerprint(tmp) != r["sha256"]:
        raise ValueError(f"{target.name} has changed. Compare with the archive metadata before use.")
    tmp.rename(target)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("directory", type=Path)
    a.add_argument(
        "--verify", action="store_true", help="Check existing files without downloading anything."
    )
    a.add_argument(
        "--only", choices=["zurich", "prism", "ccle", "geo"], help="Limit to one source group."
    )
    args = a.parse_args()
    with Path(__file__).with_name("sources.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    if args.only:
        prefix = {"zurich": "MYELOMICS/", "prism": "PRISM/", "ccle": "CCLE/", "geo": ("GSE", "Maps/")}[
            args.only
        ]
        rows = [r for r in rows if r["local_path"].startswith(prefix)]
    for r in rows:
        p = args.directory / r["local_path"]
        if not p.resolve().is_relative_to(args.directory.resolve()):
            raise ValueError("Invalid source path.")
        if not p.exists() and not args.verify:
            p.parent.mkdir(parents=True, exist_ok=True)
            fetch(p, r)
        if not p.is_file() or p.stat().st_size != int(r["bytes"]) or fingerprint(p) != r["sha256"]:
            raise ValueError(
                f"Local file missing or changed: {p.name}. Check the source and release date."
            )
        print("Verified", r["local_path"], flush=True)
    print("Files checked", len(rows))


if __name__ == "__main__":
    main()
