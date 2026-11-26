from pathlib import Path

import pytest

from alamat import Gazetteer, normalize, parse
from alamat.cli import main
from alamat.data_tools import rows_from_text

HERE = Path(__file__).parent


@pytest.fixture(scope="module")
def gz():
    return Gazetteer.load(HERE / "sample_wilayah.csv")


def test_parse_components():
    a = parse("jl mawar no 5 rt 2/3 kel. sukamaju kec coblong kota bandung 40132")
    assert a.jalan == "Jalan Mawar"
    assert a.nomor == "5"
    assert (a.rt, a.rw) == ("2", "3")
    assert a.kelurahan == "Sukamaju"
    assert a.kecamatan == "Coblong"
    assert a.kota == "Bandung" and a.jenis_kota == "kota"
    assert a.kode_pos == "40132"


@pytest.mark.parametrize("text,rt,rw", [
    ("Jl. A RT.002 RW.003", "2", "3"),
    ("Jl. A rt02/rw03", "2", "3"),
    ("Jl. A RT 2 RW 3", "2", "3"),
    ("Jl. A, RT 005, RW 011", "5", "11"),
    ("Jl. A RT 7", "7", ""),
])
def test_rt_rw(text, rt, rw):
    a = parse(text)
    assert (a.rt, a.rw) == (rt, rw)


def test_street_abbreviations_and_block():
    a = parse("Perum Griya Asri Blok C-12 No. 3A, Kab. Bandung")
    assert a.jalan == "Perumahan Griya Asri"
    assert a.blok == "C-12"
    assert a.nomor == "3A"
    assert a.jenis_kota == "kabupaten"


def test_postal_code_not_confused_with_house_number():
    a = parse("Gg. Melati No. 12345/7, Jakarta Selatan 12190")
    assert a.kode_pos == "12190"


def test_format():
    a = parse("jl mawar no 5 rt 2/3 kel. dago kec coblong kota bandung 40132")
    assert a.format() == ("Jalan Mawar No. 5, RT 002 / RW 003, Kel. Dago, Kec. Coblong, "
                          "Kota Bandung 40132")


def test_province_builtin():
    m = normalize("Jl. Malioboro, Jogja")
    assert m.codes["provinsi"] == "34"
    assert m.address.provinsi == "Daerah Istimewa Yogyakarta"


def test_resolve_full_chain(gz):
    m = normalize("jl mawar no 5 kel dago kec coblong bandung", gz)
    assert m.kode == "32.73.99.1001"
    assert m.address.kota == "Bandung" and m.address.jenis_kota == "kota"
    assert m.address.provinsi == "Jawa Barat"
    assert not m.ambiguous


def test_kab_vs_kota_disambiguated_by_child(gz):
    m = normalize("Desa Cimekar, Bandung", gz)
    assert m.codes["kota"] == "32.04"
    assert m.address.jenis_kota == "kabupaten"
    assert m.address.kecamatan == "Cileunyi"   # inferred from the code


def test_explicit_kab(gz):
    m = normalize("Jl. Raya, Kab. Bandung", gz)
    assert m.codes["kota"] == "32.04"


def test_ambiguous_village(gz):
    m = normalize("Sukamaju, Bandung", gz)
    assert m.ambiguous
    assert m.alternatives


def test_unlabelled_segments(gz):
    m = normalize("Jl. Asia Afrika 8, Senayan, Kebayoran Baru, Jakarta Selatan, DKI Jakarta 10270", gz)
    assert m.kode == "31.74.97.1001"
    assert m.address.kota == "Jakarta Selatan"
    assert m.address.lainnya == []
    assert m.address.kode_pos == "10270"


def test_typo_fuzzy(gz):
    m = normalize("kel. dagoo kec. coblongg kota bandung", gz)
    assert m.kode == "32.73.99.1001"


def test_alias(gz):
    m = normalize("Jl. X, Jaksel", gz)
    assert m.codes["kota"] == "31.74"


def test_sql_import_parser():
    sql = "INSERT INTO wilayah VALUES ('11','Aceh'),('11.01','Kab. Aceh Selatan'),('11.01.01.2001','Keude Bakongan');"
    assert rows_from_text(sql) == [("11", "Aceh"), ("11.01", "Kab. Aceh Selatan"),
                                   ("11.01.01.2001", "Keude Bakongan")]


def test_cli_batch(tmp_path):
    src = tmp_path / "in.csv"
    src.write_text("id,alamat\n1,\"jl mawar 5, kel dago, kec coblong, kota bandung\"\n", encoding="utf-8")
    out = tmp_path / "out.csv"
    assert main(["-i", str(src), "-o", str(out), "--data", str(HERE / "sample_wilayah.csv")]) == 0
    text = out.read_text(encoding="utf-8")
    assert "32.73.99.1001" in text
    assert "Kel. Dago" in text


def test_no_commas(gz):
    m = normalize("desa cimekar bandung", gz)
    assert m.kode == "32.04.98.2002"


def test_village_glued_to_street(gz):
    m = normalize("Jl Asia Afrika 8 Senayan, Kebayoran Baru, jaksel 10270", gz)
    assert m.kode == "31.74.97.1001"
    assert m.address.jalan == "Jalan Asia Afrika"
    assert m.address.nomor == "8"


def test_region_words_without_commas(gz):
    m = normalize("jl merdeka no.10 rt02/rw05 dago coblong bdg", gz)
    assert m.kode == "32.73.99.1001"
    assert m.address.format() == ("Jalan Merdeka No. 10, RT 002 / RW 005, Kel. Dago, "
                                  "Kec. Coblong, Kota Bandung, Jawa Barat")
