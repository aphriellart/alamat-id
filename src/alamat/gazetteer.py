"""Match address components against the official Kemendagri region list.

Region codes encode the hierarchy::

    32             provinsi   JAWA BARAT
    32.73          kota/kab   KOTA BANDUNG
    32.73.01       kecamatan
    32.73.01.1001  kelurahan / desa

so any matched node gives us all of its ancestors for free.
"""

from __future__ import annotations

import csv
import gzip
import io
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from importlib import resources
from pathlib import Path

from .parse import ALIASES, Address, parse, title

LEVELS = {1: "provinsi", 2: "kota", 3: "kecamatan", 4: "kelurahan"}
FIELD_LEVEL = {v: k for k, v in LEVELS.items()}

try:  # optional, much faster fuzzy matching on the full dataset
    from rapidfuzz import fuzz as _rf_fuzz
    from rapidfuzz import process as _rf_process
except ImportError:  # pragma: no cover
    _rf_fuzz = _rf_process = None


@dataclass
class Region:
    code: str
    name: str            # official name, e.g. "KOTA BANDUNG"
    level: int
    key: str             # normalised name used for matching, e.g. "bandung"
    jenis: str = ""      # level 2 only: "kota" | "kabupaten"

    @property
    def parent(self) -> str:
        return self.code.rsplit(".", 1)[0] if "." in self.code else ""

    @property
    def display(self) -> str:
        n = self.name
        if self.level == 2:
            n = re.sub(r"(?i)^(kabupaten|kab\.?|kota)\s+(adm\.?|administrasi)?\s*", "", n)
        n = re.sub(r"(?i)\bkep\.\s*", "Kepulauan ", n)
        return title(n)


def normalize(name: str) -> str:
    s = name.lower()
    s = re.sub(r"\bkep\.\s*", "kepulauan ", s)
    s = re.sub(r"^(kabupaten|kab\.?)\s+(adm\.?|administrasi)?\s*", "", s)
    s = re.sub(r"^kota\s+(adm\.?|administrasi)?\s*", "", s)
    s = s.replace("'", "").replace("`", "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class Match:
    address: Address
    codes: dict[str, str] = field(default_factory=dict)
    confidence: float = 0.0
    ambiguous: bool = False
    alternatives: list[dict] = field(default_factory=list)

    @property
    def kode(self) -> str:
        """Most specific region code found."""
        for f in ("kelurahan", "kecamatan", "kota", "provinsi"):
            if f in self.codes:
                return self.codes[f]
        return ""

    def to_dict(self) -> dict:
        return {
            **self.address.to_dict(),
            "kode_wilayah": self.kode,
            "kode": self.codes,
            "confidence": round(self.confidence, 3),
            "ambiguous": self.ambiguous,
            "alternatives": self.alternatives,
            "formatted": self.address.format(),
        }


class Gazetteer:
    def __init__(self, rows):
        self.by_code: dict[str, Region] = {}
        self.children: dict[str, list[Region]] = defaultdict(list)
        self.by_level: dict[int, list[Region]] = defaultdict(list)
        self.by_key: dict[tuple[int, str], list[Region]] = defaultdict(list)
        for code, name in rows:
            code, name = code.strip(), name.strip()
            if not code or not name or code.startswith("#") or code == "kode":
                continue
            level = code.count(".") + 1
            jenis = ""
            if level == 2:
                jenis = "kota" if name.lower().startswith("kota") else "kabupaten"
            r = Region(code, name, level, normalize(name), jenis)
            self.by_code[code] = r
            self.children[r.parent].append(r)
            self.by_level[level].append(r)
            self.by_key[(level, r.key)].append(r)

    # ------------------------------------------------------------------ #
    @classmethod
    def load(cls, path: str | Path | None = None) -> "Gazetteer":
        """Load region data.

        Order: explicit ``path`` -> ``$ALAMAT_ID_DATA`` -> ``~/.alamat-id/wilayah.csv.gz``
        (created by ``alamat-data download``) -> built-in province list.
        """
        candidates = [path, os.environ.get("ALAMAT_ID_DATA"),
                      Path.home() / ".alamat-id" / "wilayah.csv.gz"]
        for c in candidates:
            if c and Path(c).exists():
                return cls(_read_csv(Path(c)))
        text = resources.files("alamat.data").joinpath("wilayah.csv").read_text(encoding="utf-8")
        return cls(csv.reader(io.StringIO(text)))

    @property
    def is_full(self) -> bool:
        return bool(self.by_level.get(4))

    def stats(self) -> dict[str, int]:
        return {LEVELS[k]: len(v) for k, v in sorted(self.by_level.items())}

    def descendants(self, prefix: str, level: int) -> list[Region]:
        if not prefix:
            return self.by_level.get(level, [])
        out = [r for r in self.children.get(prefix, [])]
        while out and out[0].level < level:
            out = [c for r in out for c in self.children.get(r.code, [])]
        return [r for r in out if r.level == level]

    def find(self, level: int, text: str, within: str = "", limit: int = 8,
             cutoff: float = 0.82) -> list[tuple[Region, float]]:
        """Candidate regions for ``text`` at ``level`` (optionally under ``within``)."""
        key = normalize(ALIASES.get(text.lower().strip(), text))
        if not key:
            return []
        alias = ALIASES.get(key)
        keys = {key, normalize(alias)} if alias else {key}
        exact = []
        for k in keys:
            for r in self.by_key.get((level, k), []):
                if not within or r.code.startswith(within + "."):
                    exact.append((r, 1.0))
        if exact:
            return exact[:limit * 4]
        pool = self.descendants(within, level)
        if not pool:
            return []
        if _rf_process is not None:
            res = _rf_process.extract(key, [r.key for r in pool], scorer=_rf_fuzz.ratio,
                                      limit=limit, score_cutoff=cutoff * 100)
            return [(pool[i], s / 100) for _, s, i in res]
        scored = []
        for r in pool:
            sm = SequenceMatcher(None, key, r.key)
            if sm.real_quick_ratio() >= cutoff and sm.quick_ratio() >= cutoff:
                s = sm.ratio()
                if s >= cutoff:
                    scored.append((r, s))
        scored.sort(key=lambda x: -x[1])
        return scored[:limit]

    # ------------------------------------------------------------------ #
    def resolve(self, addr: Address | str) -> Match:
        """Match an :class:`Address` (or raw text) to official regions."""
        if isinstance(addr, str):
            addr = parse(addr)
        labelled = {lvl: getattr(addr, LEVELS[lvl]) for lvl in LEVELS
                    if getattr(addr, LEVELS[lvl])}
        free = [part for seg in addr.lainnya for part in self._split_known(seg)]
        # "desa cimekar bandung" (no commas): the labelled value swallowed the next
        # region name. If the whole value is unknown, split off trailing words.
        for lvl, value in list(labelled.items()):
            words = value.split()
            if len(words) < 2 or self.find(lvl, value):
                continue
            for k in range(len(words) - 1, 0, -1):
                head, rest = " ".join(words[:k]), " ".join(words[k:])
                if self.find(lvl, head):
                    labelled[lvl] = head
                    free.append(rest)
                    break

        best: list[tuple[float, list[Region], set[int]]] = []

        def dfs(level: int, prefix: str, used: frozenset, score: float, chain: list):
            if level > 4:
                best.append((score, chain, set(used)))
                return
            sources = []
            if level in labelled:
                sources.append((None, labelled[level]))
            else:
                sources += [(i, seg) for i, seg in enumerate(free) if i not in used]
            any_hit = False
            for idx, text in sources:
                for region, s in self.find(level, text, prefix):
                    any_hit = True
                    bonus = 0.0
                    if level == 2 and addr.jenis_kota:
                        bonus = 0.25 if region.jenis == addr.jenis_kota else -0.4
                    elif level == 2 and not addr.jenis_kota and region.jenis == "kota":
                        bonus = 0.01      # tie-breaker: unprefixed name usually means the city
                    nu = used | {idx} if idx is not None else used
                    dfs(level + 1, region.code, nu, score + s + bonus, chain + [region])
            # skip this level (penalised when the user explicitly labelled it)
            penalty = 0.6 if (level in labelled and not any_hit) else (0.3 if level in labelled else 0.0)
            dfs(level + 1, prefix, used, score - penalty, chain)

        dfs(1, "", frozenset(), 0.0, [])
        best.sort(key=lambda x: (-x[0], -len(x[1])))
        m = Match(address=addr)
        if not best or not best[0][1]:
            return m
        score, chain, used = best[0]
        deepest = chain[-1]
        # ambiguity: another chain with the same score ending somewhere else
        alts = [b for b in best[1:] if score - b[0] <= 0.05 and b[1]
                and b[1][-1].code != deepest.code]
        m.ambiguous = bool(alts)
        seen = set()
        for b in alts[:5]:
            c = b[1][-1].code
            if c not in seen:
                seen.add(c)
                m.alternatives.append({"kode": c, "nama": self._path_name(c)})

        # Fill the address from the deepest node and all its ancestors
        code = deepest.code
        while code:
            r = self.by_code[code]
            fld = LEVELS[r.level]
            m.codes[fld] = r.code
            setattr(addr, fld, r.display)
            if r.level == 2:
                addr.jenis_kota = r.jenis
            code = r.parent
        addr.lainnya = [seg for i, seg in enumerate(free) if i not in used]
        # "Jl. Asia Afrika 8 Senayan, Kebayoran Baru": village name glued to the street
        if "kelurahan" not in m.codes and "kecamatan" in m.codes and addr.jalan:
            words = addr.jalan.split()
            for n in (3, 2, 1):
                if len(words) <= n:
                    continue
                hit = [r for r, s in self.find(4, " ".join(words[-n:]), m.codes["kecamatan"])
                       if s >= 0.95]
                if len(hit) == 1:
                    r = hit[0]
                    m.codes["kelurahan"] = r.code
                    addr.kelurahan = r.display
                    addr.jalan = " ".join(words[:-n])
                    nm = re.search(r"\s(\d+[A-Za-z]?)$", addr.jalan)
                    if nm and not addr.nomor:
                        addr.nomor, addr.jalan = nm[1], addr.jalan[: nm.start()]
                    break
        n_inputs = len(labelled) + len(free)
        m.confidence = max(0.0, min(1.0, score / max(1, n_inputs))) if n_inputs else 0.0
        if m.ambiguous:
            m.confidence *= 0.6
        return m

    def _known(self, text: str) -> bool:
        key = normalize(ALIASES.get(text.lower(), text))
        alias = ALIASES.get(key)
        keys = {key} | ({normalize(alias)} if alias else set())
        return any((lvl, k) in self.by_key for lvl in LEVELS for k in keys)

    def _split_known(self, seg: str) -> list[str]:
        """'Dago Coblong Bdg' -> ['Dago', 'Coblong', 'Bdg'] when each part is a known name."""
        words = seg.split()
        if len(words) < 2 or self._known(seg):
            return [seg]
        parts: list[str] = []
        while words:
            for k in range(len(words), 0, -1):
                cand = " ".join(words[-k:])
                if self._known(cand):
                    parts.insert(0, cand)
                    words = words[:-k]
                    break
            else:
                parts.insert(0, " ".join(words))
                break
        return parts

    def _path_name(self, code: str) -> str:
        names = []
        while code:
            r = self.by_code[code]
            names.append(r.name.title())
            code = r.parent
        return ", ".join(names)


def _read_csv(path: Path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        yield from csv.reader(f)


_default: Gazetteer | None = None


def default() -> Gazetteer:
    global _default
    if _default is None:
        _default = Gazetteer.load()
    return _default
