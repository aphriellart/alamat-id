"""Split a free-text Indonesian address into its components."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

# Keyword -> field. Longest keywords first so "kecamatan" wins over "kec".
KEYWORDS = [
    (r"kelurahan|kel\b\.?|kel\.|desa|ds\b\.?|ds\.|kampung|kp\b\.?|nagari|gampong", "kelurahan"),
    (r"kecamatan|kec\b\.?|kec\.|distrik", "kecamatan"),
    (r"kabupaten|kab\b\.?|kab\.", "kabupaten"),
    (r"kota\s+administrasi|kota\s+adm\.?|kotamadya|kodya|kota|kot\.", "kota"),
    (r"provinsi|propinsi|prov\b\.?|prov\.|prop\b\.?|prop\.", "provinsi"),
]
KW_RE = re.compile(r"(?<![\w.])(" + "|".join(k for k, _ in KEYWORDS) + r")(?=[\s.:,]|$)\s*[:.]?\s*",
                   re.IGNORECASE)

STREET_ABBR = [
    (r"\bjl\b\.?|\bjln\b\.?|\bjalan\b", "Jalan"),
    (r"\bgg\b\.?|\bgang\b", "Gang"),
    (r"\bkomp\b\.?|\bkompleks\b|\bkomplek\b", "Komplek"),
    (r"\bperum\b\.?|\bperumahan\b", "Perumahan"),
    (r"\bapt\b\.?|\bapartemen\b|\bapartment\b", "Apartemen"),
    (r"\bps\b\.?|\bpasar\b", "Pasar"),
    (r"\bpondok\b|\bpdk\b\.?", "Pondok"),
]

ALIASES = {
    # provinces
    "dki": "dki jakarta", "jakarta": "dki jakarta", "jkt": "dki jakarta",
    "jabar": "jawa barat", "jateng": "jawa tengah", "jatim": "jawa timur",
    "diy": "daerah istimewa yogyakarta", "di yogyakarta": "daerah istimewa yogyakarta",
    "yogyakarta": "daerah istimewa yogyakarta", "jogja": "daerah istimewa yogyakarta",
    "jogjakarta": "daerah istimewa yogyakarta", "yogya": "daerah istimewa yogyakarta",
    "sumut": "sumatera utara", "sumbar": "sumatera barat", "sumsel": "sumatera selatan",
    "sumatra utara": "sumatera utara", "sumatra barat": "sumatera barat",
    "sumatra selatan": "sumatera selatan", "babel": "kepulauan bangka belitung",
    "bangka belitung": "kepulauan bangka belitung", "kepri": "kepulauan riau",
    "ntb": "nusa tenggara barat", "ntt": "nusa tenggara timur",
    "kalbar": "kalimantan barat", "kalteng": "kalimantan tengah",
    "kalsel": "kalimantan selatan", "kaltim": "kalimantan timur", "kaltara": "kalimantan utara",
    "sulut": "sulawesi utara", "sulteng": "sulawesi tengah", "sulsel": "sulawesi selatan",
    "sultra": "sulawesi tenggara", "sulbar": "sulawesi barat", "malut": "maluku utara",
    "pabar": "papua barat", "papua barat daya": "papua barat daya", "nad": "aceh",
    "nanggroe aceh darussalam": "aceh",
    # cities (common shorthand)
    "bdg": "bandung", "sby": "surabaya", "smg": "semarang", "mdn": "medan",
    "mks": "makassar", "ujung pandang": "makassar", "jaksel": "jakarta selatan",
    "jakbar": "jakarta barat", "jaktim": "jakarta timur", "jakut": "jakarta utara",
    "jakpus": "jakarta pusat", "tangsel": "tangerang selatan", "bks": "bekasi",
    "dpk": "depok", "bgr": "bogor", "tgr": "tangerang", "jogja kota": "yogyakarta",
}


@dataclass
class Address:
    jalan: str = ""
    nomor: str = ""
    blok: str = ""
    rt: str = ""
    rw: str = ""
    kelurahan: str = ""
    kecamatan: str = ""
    kota: str = ""              # kota *or* kabupaten name
    jenis_kota: str = ""        # "kota" | "kabupaten" | "" (unknown)
    provinsi: str = ""
    kode_pos: str = ""
    lainnya: list[str] = field(default_factory=list)
    raw: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("raw")
        return d

    def format(self) -> str:
        """Standard one-line form: Jalan ... No. x, RT 001/RW 002, Kel. ..., ..."""
        parts = []
        street = self.jalan
        if self.nomor:
            street = f"{street} No. {self.nomor}".strip()
        if self.blok:
            street = f"{street} Blok {self.blok}".strip()
        if street:
            parts.append(street)
        parts += self.lainnya
        if self.rt or self.rw:
            parts.append(" / ".join(p for p in (
                f"RT {int(self.rt):03d}" if self.rt.isdigit() else "",
                f"RW {int(self.rw):03d}" if self.rw.isdigit() else "") if p))
        if self.kelurahan:
            parts.append(f"Kel. {self.kelurahan}")
        if self.kecamatan:
            parts.append(f"Kec. {self.kecamatan}")
        if self.kota:
            prefix = {"kota": "Kota ", "kabupaten": "Kab. "}.get(self.jenis_kota, "")
            parts.append(prefix + self.kota)
        if self.provinsi:
            parts.append(self.provinsi)
        out = ", ".join(parts)
        return f"{out} {self.kode_pos}".strip() if self.kode_pos else out


def title(s: str) -> str:
    """Title-case, keeping short all-caps tokens (DKI, RT, PT) and roman numerals."""
    keep = {"dki", "diy", "rt", "rw", "pt", "cv", "ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii"}
    words = []
    for w in s.split():
        lw = w.lower()
        words.append(w.upper() if lw in keep else (w[:1].upper() + w[1:].lower()))
    return " ".join(words)


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip(" ,.;:-/\t\n")).strip()


def parse(text: str) -> Address:
    """Parse a free-text address. Pure text rules, no gazetteer needed."""
    a = Address(raw=text)
    s = " " + re.sub(r"[\r\n]+", ", ", text) + " "
    s = re.sub(r"\s+", " ", s)

    # Postal code: last standalone 5-digit number
    m = None
    for m in re.finditer(r"(?<![\d/.\-])(\d{5})(?![\d/.\-])", s):
        pass
    if m:
        a.kode_pos = m[1]
        s = s[: m.start()] + " " + s[m.end():]

    # RT / RW
    m = re.search(r"(?i)\brt(?![a-z])\s*[.:]?\s*0*(\d{1,3})\s*(?:[/\\\-,]\s*(?:rw(?![a-z])\s*[.:]?\s*)?|\s+rw(?![a-z])\s*[.:]?\s*)0*(\d{1,3})", s)
    if m:
        a.rt, a.rw = m[1], m[2]
        s = s[: m.start()] + ", " + s[m.end():]
    else:
        for key in ("rt", "rw"):
            m = re.search(rf"(?i)\b{key}(?![a-z])\s*[.:]?\s*0*(\d{{1,3}})\b", s)
            if m:
                setattr(a, key, m[1])
                s = s[: m.start()] + ", " + s[m.end():]

    # Keyword-tagged segments ("kel. x", "kec y", "kab z", ...)
    spans = []
    for km in KW_RE.finditer(s):
        word = km[1].lower().rstrip(".")
        fld = next(f for pat, f in KEYWORDS if re.fullmatch(pat, km[1], re.IGNORECASE))
        spans.append((km.start(), km.end(), fld, word))
    tagged: dict[str, str] = {}
    cut = len(s)
    for i, (st, en, fld, word) in enumerate(spans):
        nxt = spans[i + 1][0] if i + 1 < len(spans) else len(s)
        value = s[en:nxt]
        value = value.split(",")[0]
        value = clean(value)
        if value and fld not in tagged:
            if fld in ("kabupaten", "kota"):
                a.jenis_kota = fld
                tagged["kota"] = value
            else:
                tagged[fld] = value
        cut = min(cut, st)

    head, tail = s[:cut], s[cut:]
    # Anything after the tagged area that was not consumed: comma separated leftovers
    leftovers_tail = []
    if spans:
        consumed = re.sub(KW_RE, ",", tail)
        for seg in consumed.split(","):
            seg = clean(seg)
            if seg and not any(seg.lower() == v.lower() for v in tagged.values()):
                leftovers_tail.append(seg)

    segments = [clean(x) for x in head.split(",") if clean(x)]
    # Untagged trailing segments are probably city / province (e.g. "..., Bandung, Jawa Barat")
    trailing = segments[1:] + leftovers_tail if segments else leftovers_tail
    street_seg = segments[0] if segments else ""
    # "Sukamaju, Bandung": a first part with no street hint is a region name, not a street
    if street_seg and (trailing or spans) and not _looks_like_street(street_seg):
        trailing.insert(0, street_seg)
        street_seg = ""

    # Street, number, block
    if street_seg:
        mb = re.search(r"(?i)\bblok\b\.?\s*([\w\-/]+)", street_seg)
        if mb:
            a.blok = mb[1].upper()
            street_seg = clean(street_seg[: mb.start()] + " " + street_seg[mb.end():])
        mn = re.search(r"(?i)\b(?:no|nomor|nmr|#)\b\.?\s*([\w\-/]+)", street_seg)
        if mn:
            a.nomor = mn[1].upper()
            street_seg = clean(street_seg[: mn.start()] + " " + street_seg[mn.end():])
        street = street_seg
        for pat, rep in STREET_ABBR:
            street = re.sub(pat, rep, street, flags=re.IGNORECASE)
        a.jalan = title(clean(street))

    a.kelurahan = title(tagged.get("kelurahan", ""))
    a.kecamatan = title(tagged.get("kecamatan", ""))
    a.kota = title(expand(tagged.get("kota", "")))
    a.provinsi = title(expand(tagged.get("provinsi", "")))

    # Unlabelled trailing parts: right-most -> provinsi/kota, then kecamatan, kelurahan
    rest = []
    for seg in trailing:
        seg = re.sub(r"(?i)\bindonesia\b", "", seg).strip()
        if seg:
            rest.append(seg)
    a.lainnya = [title(x) for x in rest]   # resolved later by the gazetteer if available
    return a


_STREET_HINT = re.compile(
    r"(?i)\d|\b(jl|jln|jalan|gg|gang|komp|komplek|kompleks|perum|perumahan|blok|no|nomor|"
    r"apt|apartemen|ruko|rukan|gedung|gd|tower|lantai|lt|kav|kavling|cluster|residence|"
    r"griya|villa|taman|bukit|pondok|wisma|asrama|pasar|ps|lorong|lr|dusun|dsn)\b")


def _looks_like_street(s: str) -> bool:
    return bool(_STREET_HINT.search(s))


def expand(s: str) -> str:
    k = re.sub(r"\s+", " ", s.lower().strip(" .,"))
    return ALIASES.get(k, s)
