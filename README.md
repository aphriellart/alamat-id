# alamat-id

**Parser & normalisasi alamat Indonesia.** Mengubah alamat yang ditulis sembarangan menjadi data terstruktur, lengkap dengan **kode wilayah resmi Kemendagri**.

```bash
pip install alamat-id
alamat data download        # sekali saja: data wilayah lengkap s.d. desa/kelurahan
alamat "jl merdeka no.10 rt02/rw05 dago coblong bdg 40135"
```
```
Jalan Merdeka No. 10, RT 002 / RW 005, Kel. Dago, Kec. Coblong, Kota Bandung, Jawa Barat 40135  [32.73.xx.xxxx]
```

> *English:* an address parser and normaliser for Indonesia. It splits free text into street / RT / RW / village / district / city / province / postal code and matches each part to official Kemendagri region codes.

## Kenapa?

Setiap e-commerce, logistik, fintech, dan tim data di Indonesia menghadapi alamat seperti ini:

```
jl mawar no 5 rt2/3 kel. sukamaju bdg
Perum Griya Asri Blok C-12 No 3A, Kab. Bandung
Jl Asia Afrika 8 Senayan, Kebayoran Baru, jaksel 10270
```

Library yang sudah ada umumnya **hanya daftar wilayah**. `alamat-id` adalah **parser**-nya.

## Fitur

- Memecah alamat jadi **jalan, nomor, blok, RT, RW, kelurahan/desa, kecamatan, kota/kabupaten, provinsi, kode pos**.
- Mengenali singkatan: `jl/jln`, `gg`, `komp`, `perum`, `kel/ds`, `kec`, `kab`, `prov`, `rt02/rw05`, `RT.002 RW.003`, dan sebagainya.
- Alias populer: `jaksel`, `bdg`, `jogja`, `jabar`, `sulsel`, `kepri`, `ntb`, dan lain-lain.
- **Mencocokkan ke data Kemendagri**: hasilnya kode wilayah (`32.73.01.1001`) dan nama resmi.
- **Toleran typo** (fuzzy match; lebih cepat jika `rapidfuzz` terpasang).
- **Tanpa koma pun bisa**: `dago coblong bdg` dipecah otomatis.
- **Membedakan Kota vs Kabupaten** (Bandung, Bogor, Bekasi, Malang, dan lain-lain) berdasarkan kelurahan/kecamatan yang disebut.
- Menandai hasil **ambigu** dan memberi alternatif kandidat.
- **Mode batch CSV** untuk ribuan alamat.
- Tanpa dependency wajib dan berjalan offline.

## Data wilayah

Paket ini hanya membawa **38 provinsi**. Data lengkap (sekitar 90 ribu baris, provinsi sampai desa) diunduh sekali dari mirror open source dataset Kemendagri ([cahyadsn/wilayah](https://github.com/cahyadsn/wilayah), MIT):

```bash
alamat data download              # simpan ke ~/.alamat-id/wilayah.csv.gz
alamat data import wilayah.sql    # atau dari file lokal (.sql / .csv kode,nama)
alamat data info
```

Atau tunjuk file sendiri dengan `--data file.csv` atau env `ALAMAT_ID_DATA`.

## Penggunaan

```bash
alamat "Gg. Melati 7, Kel. Dago, Bandung" --json
alamat -i pelanggan.csv -c alamat -o pelanggan_bersih.csv
```

Mode batch menambahkan kolom: `alamat_normal, jalan, nomor, rt, rw, kelurahan, kecamatan, kota, jenis_kota, provinsi, kode_pos, kode_wilayah, confidence`.

### Python

```python
import alamat

a = alamat.parse("jl mawar no 5 rt 2/3 kel. sukamaju kota bandung 40132")
a.jalan, a.nomor, a.rt, a.rw, a.kelurahan, a.kota, a.kode_pos
# ('Jalan Mawar', '5', '2', '3', 'Sukamaju', 'Bandung', '40132')

m = alamat.normalize("Desa Cimekar, Bandung")
m.kode            # '32.04.xx.xxxx'  -> Kabupaten Bandung, bukan Kota
m.address.format()
m.confidence, m.ambiguous, m.alternatives
```

## Cara kerja

1. **Parse** dengan aturan teks: kode pos, RT/RW, segmen berlabel (`kel.`, `kec.`, `kab.`), dan jalan/nomor/blok.
2. **Resolve** dengan pencarian hirarkis (provinsi → kota → kecamatan → kelurahan) atas semua kombinasi kandidat. Setiap kandidat harus konsisten secara kode (anak selalu diawali kode induknya). Kombinasi dengan skor tertinggi menang.
3. Kode wilayah mengandung hirarki, jadi cukup menemukan kelurahan untuk mengisi kecamatan, kota, dan provinsi sekaligus.

## Roadmap

- Data kode pos per kelurahan (untuk validasi dan pengisian otomatis).
- Paket npm (TypeScript) dengan data yang sama.
- Dataset uji alamat sungguhan yang dianonimkan. Kontribusi sangat diharapkan.

## Lisensi

MIT. Data wilayah mengikuti lisensi sumbernya.
