"""Build the full region dataset (provinsi -> kelurahan/desa).

The full Kemendagri list (~90k rows) is not bundled; it is fetched once from an
open-source mirror and stored in ``~/.alamat-id/wilayah.csv.gz``.

Supported inputs:
* ``.sql`` dumps with ``('11.01.01.2001','Nama Desa')`` tuples
  (e.g. https://github.com/cahyadsn/wilayah, MIT licence)
* ``.csv`` files with ``kode,nama`` columns
"""

from __future__ import annotations

import csv
import gzip
import re
import urllib.request
from pathlib import Path

DEFAULT_URL = "https://raw.githubusercontent.com/cahyadsn/wilayah/master/db/wilayah.sql"
TARGET = Path.home() / ".alamat-id" / "wilayah.csv.gz"
CODE_RE = re.compile(r"^\d{2}(\.\d{2}(\.\d{2}(\.\d{4})?)?)?$")
TUPLE_RE = re.compile(r"\(\s*'([\d.]+)'\s*,\s*'((?:[^'\\]|\\.|'')*)'")


def rows_from_text(text: str, filename: str = "") -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    if filename.endswith(".csv") or (text.lstrip().lower().startswith("kode") and "INSERT" not in text[:2000]):
        for r in csv.reader(text.splitlines()):
            if len(r) >= 2 and CODE_RE.match(r[0].strip()):
                rows.append((r[0].strip(), r[1].strip()))
        return rows
    for code, name in TUPLE_RE.findall(text):
        if CODE_RE.match(code):
            rows.append((code, name.replace("\\'", "'").replace("''", "'").strip()))
    return rows


def write(rows, target: Path = TARGET) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(set(rows), key=lambda r: [int(p) for p in r[0].split(".")])
    with gzip.open(target, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kode", "nama"])
        w.writerows(rows)
    return target


def import_file(path: str | Path, target: Path = TARGET) -> tuple[Path, int]:
    path = Path(path)
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    rows = rows_from_text(raw.decode("utf-8", errors="replace"), path.name.removesuffix(".gz"))
    if not rows:
        raise ValueError(f"no region rows found in {path}")
    return write(rows, target), len(rows)


def download(url: str = DEFAULT_URL, target: Path = TARGET) -> tuple[Path, int]:
    req = urllib.request.Request(url, headers={"User-Agent": "alamat-id"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        text = resp.read().decode("utf-8", errors="replace")
    rows = rows_from_text(text, url)
    if len(rows) < 1000:
        raise ValueError(f"only {len(rows)} rows parsed from {url}; is this the right file?")
    return write(rows, target), len(rows)
