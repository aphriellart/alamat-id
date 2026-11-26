"""``alamat`` command line tool."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from . import __version__, normalize
from .gazetteer import Gazetteer


def _batch(a, gz: Gazetteer) -> int:
    src = Path(a.input)
    with src.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if a.column not in (reader.fieldnames or []):
            print(f"alamat: column {a.column!r} not found; columns: {reader.fieldnames}", file=sys.stderr)
            return 2
        rows = list(reader)
        extra = ["alamat_normal", "jalan", "nomor", "rt", "rw", "kelurahan", "kecamatan",
                 "kota", "jenis_kota", "provinsi", "kode_pos", "kode_wilayah", "confidence"]
        out = open(a.output, "w", encoding="utf-8", newline="") if a.output else sys.stdout
        w = csv.DictWriter(out, fieldnames=list(reader.fieldnames) + extra, lineterminator="\n")
        w.writeheader()
        for row in rows:
            m = normalize(row.get(a.column) or "", gz)
            d = m.to_dict()
            row.update({k: d.get(k, "") for k in extra if k in d})
            row["alamat_normal"] = d["formatted"]
            w.writerow(row)
        if a.output:
            out.close()
    print(f"alamat: {len(rows)} rows", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["data"]:
        return data_main(argv[1:])

    p = argparse.ArgumentParser(prog="alamat",
                                description="Parse & normalisasi alamat Indonesia.")
    p.add_argument("text", nargs="*", help="alamat (bisa lebih dari satu)")
    p.add_argument("-i", "--input", help="CSV input untuk mode batch")
    p.add_argument("-c", "--column", default="alamat", help="nama kolom alamat (default: alamat)")
    p.add_argument("-o", "--output", help="CSV output (default stdout)")
    p.add_argument("--json", action="store_true", help="output JSON lengkap")
    p.add_argument("--data", help="file data wilayah (.csv / .csv.gz)")
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    a = p.parse_args(argv)

    gz = Gazetteer.load(a.data)
    if a.input:
        return _batch(a, gz)
    texts = a.text or [line for line in sys.stdin.read().splitlines() if line.strip()]
    if not gz.is_full:
        print("alamat: catatan: hanya data provinsi yang terpasang. "
              "Jalankan `alamat data download` untuk kecocokan sampai kelurahan.", file=sys.stderr)
    results = [normalize(t, gz).to_dict() for t in texts]
    if a.json:
        print(json.dumps(results[0] if len(results) == 1 else results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            print(r["formatted"] + (f"  [{r['kode_wilayah']}]" if r["kode_wilayah"] else ""))
    return 0


def data_main(argv: list[str]) -> int:
    from . import data_tools

    p = argparse.ArgumentParser(prog="alamat data", description="Kelola data wilayah Kemendagri.")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download", help="unduh data lengkap (provinsi s.d. desa)")
    d.add_argument("--url", default=data_tools.DEFAULT_URL)
    i = sub.add_parser("import", help="impor dari file .sql / .csv lokal")
    i.add_argument("file")
    sub.add_parser("info", help="tampilkan data yang terpasang")
    a = p.parse_args(argv)
    if a.cmd == "download":
        path, n = data_tools.download(a.url)
        print(f"{n} wilayah disimpan ke {path}")
    elif a.cmd == "import":
        path, n = data_tools.import_file(a.file)
        print(f"{n} wilayah disimpan ke {path}")
    else:
        gz = Gazetteer.load()
        print(json.dumps(gz.stats(), indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
