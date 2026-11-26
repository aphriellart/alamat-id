"""alamat-id: parse and normalise Indonesian addresses."""

from __future__ import annotations

from .gazetteer import Gazetteer, Match, default
from .parse import Address, parse

__version__ = "0.1.0"
__all__ = ["parse", "normalize", "Address", "Gazetteer", "Match", "__version__"]


def normalize(text: str, gazetteer: Gazetteer | None = None) -> Match:
    """Parse ``text`` and match it to official Kemendagri regions.

    >>> m = normalize("jl. mawar no 5 rt 2/3 kel sukamaju, bandung 40123")
    >>> m.address.format()            # doctest: +SKIP
    'Jalan Mawar No. 5, RT 002 / RW 003, Kel. Sukamaju, Kota Bandung, Jawa Barat 40123'
    """
    return (gazetteer or default()).resolve(parse(text))
