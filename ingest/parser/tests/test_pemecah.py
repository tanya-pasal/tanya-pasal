"""Test table-driven untuk pemecah dokumen jadi pasal dan ayat."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingest.parser.pemecah import (
    Ayat,
    Rujukan,
    _buang_perkakas_halaman,
    ekstrak_rujukan,
    pecah_dokumen,
    pisahkan_penjelasan,
)

TESTDATA = Path(__file__).resolve().parent.parent / "testdata"
INDUK = " " * 33


def _dokumen_pasal(baris_isi: list[str], nomor: str = "1") -> str:
    baris = [
        "                                 BAB I",
        "                           KETENTUAN UMUM",
        f"{INDUK}Pasal {nomor}",
        *baris_isi,
    ]
    return "\n".join(baris)


@pytest.mark.parametrize(
    ("masukan", "harapan"),
    [
        (
            "Batang tubuh.\n\nPENJELASAN\n\nIsi penjelasan.\n",
            ("Batang tubuh.\n\n", "PENJELASAN\n\nIsi penjelasan.\n"),
        ),
        (
            "  PENJELASAN  \r\nAwal penjelasan.",
            ("", "  PENJELASAN  \nAwal penjelasan."),
        ),
        ("Tidak ada penjelasan.", ("Tidak ada penjelasan.", "")),
    ],
)
def test_pisahkan_penjelasan(masukan: str, harapan: tuple[str, str]) -> None:
    assert pisahkan_penjelasan(masukan) == harapan


def test_dokumen_dengan_kepala_kaki_dan_catchword() -> None:
    dokumen = "\n".join(
        [
            f"{INDUK}Pasal 1",
            "(1) Ayat pertama.",
            f"{INDUK}Pasal 2. . .",
            "SK No 29286,4 A",
            "\f                                         PRESIDEN",
            "",
            "                             REPUBLIK INDONESIA",
            "                                  -32-",
            "",
            f"{INDUK}Pasal 2",
            "(1) Ayat kedua.",
        ]
    )
    pasal = pecah_dokumen(dokumen)
    assert [p.nomor for p in pasal] == ["1", "2"]
    assert "PRESIDEN" not in pasal[1].teks
    assert "SK No" not in pasal[0].teks
    assert "..." not in pasal[0].teks


@pytest.mark.parametrize(
    ("baris_heading", "nomor"),
    [
        (f"{INDUK}Pasal 1", "1"),
        (f"{INDUK}PasaJ22", "22"),
        (f"{INDUK}Pasd223", "223"),
        (f"{INDUK}PaseJ 227", "227"),
        (f"{INDUK}PasaT 274", "274"),
        (f"{INDUK}Pasa1222", "222"),
        (f"{INDUK}Pasal T4", "74"),
        (f"{INDUK}Pasal L72", "172"),
        (f"{INDUK}Pasal2O2", "202"),
        (f"{INDUK}Pasal2O7", "207"),
        (f"{INDUK}Pasal 1 1", "11"),
        (f"{INDUK}. Pasal 237", "237"),
        (f"{INDUK}Pasal 88C", "88C"),
    ],
)
def test_heading_pasal_tahan_ocr(baris_heading: str, nomor: str) -> None:
    dokumen = "\n".join(
        [
            "                                 BAB I",
            "                           KETENTUAN UMUM",
            baris_heading,
            "(1) Isi pasal.",
        ]
    )
    pasal = pecah_dokumen(dokumen)
    assert [p.nomor for p in pasal] == [nomor]


@pytest.mark.parametrize(
    ("penanda", "nomor"),
    [
        ("(1)", 1),
        ("(21", 2),
        ("l2l", 2),
        ("l2t", 2),
        ("(2t", 2),
        ("(41", 4),
        ("l7l", 7),
        ("(7t", 7),
        ("(l)", 1),
        ("(U", 1),
        ("(s)", 5),
        ("( 1)", 1),
        ("(i)", 1),
        ("1)", 1),
        ("2l", 2),
    ],
)
def test_penanda_ayat_tahan_ocr(penanda: str, nomor: int) -> None:
    dokumen = _dokumen_pasal([f"{penanda} Isi ayat."])
    pasal = pecah_dokumen(dokumen)[0]
    assert pasal.ayat == (Ayat(nomor=nomor, teks="Isi ayat."),)


def test_ayat_dan_item_huruf_tidak_tertukar() -> None:
    dokumen = _dokumen_pasal(
        [
            "(1) Pemberi Kerja wajib:",
            "     a. menyiapkan alat; dan",
            "     b. melaporkan hasilnya.",
            "(2) Ketentuan lebih lanjut diatur.",
        ]
    )
    pasal = pecah_dokumen(dokumen)[0]
    assert [a.nomor for a in pasal.ayat] == [1, 2]
    assert "a. menyiapkan alat" in pasal.ayat[0].teks
    assert "b. melaporkan hasilnya" in pasal.ayat[0].teks


def test_judul_bab_bagian_dan_paragraf() -> None:
    dokumen = "\n".join(
        [
            "                                 BAB I",
            "                         KETENTUAN UMUM",
            "                                 Bagian Kesatu",
            "                                  Umum",
            "                                 Paragraf 1",
            "                                 Ketentuan",
            f"{INDUK}Pasal 1",
            "(1) Isi pasal.",
        ]
    )
    pasal = pecah_dokumen(dokumen)[0]
    assert pasal.bab == "BAB I KETENTUAN UMUM"
    assert pasal.bagian == "Bagian Kesatu Umum"
    assert pasal.nomor == "1"


def test_heading_pasal_dengan_teks_di_baris_yang_sama() -> None:
    dokumen = "\n".join(
        [
            "                                 BAB I",
            "                           KETENTUAN UMUM",
            f"{INDUK}Pasal 3  dengan  ketentuan",
            "      PKWTT dilaksanakan sesuai",
            "      peraturan perundang-undangan.",
        ]
    )
    pasal = pecah_dokumen(dokumen)[0]
    assert pasal.nomor == "3"
    assert "PKWTT dilaksanakan sesuai" in pasal.teks


@pytest.mark.parametrize(
    ("teks", "harapan"),
    [
        ("Pasal 88C ayat (2) huruf c", (Rujukan("88C", 2, "c"),)),
        ("Pasal 71, Pasal 73 ayat (2), Pasal 71", (Rujukan("71"), Rujukan("73", 2))),
        (
            "sebagaimana dimaksud dalam Pasal 5 ayat (1) dan ayat (2)",
            (Rujukan("5", 1),),
        ),
        ("Pasal2lT ayat (3)", (Rujukan("217", 3),)),
        ("Pasal 16O dan Pasal 9O", (Rujukan("160"), Rujukan("90"))),
        ("Pasal 11 1", (Rujukan("111"),)),
        ("Pasal 12X", ()),
        ("tidak ada rujukan", ()),
    ],
)
def test_ekstrak_rujukan(teks: str, harapan: tuple[Rujukan, ...]) -> None:
    assert tuple(ekstrak_rujukan(teks)) == harapan


@pytest.mark.parametrize(
    ("halaman_1", "halaman_2", "terbuang"),
    [
        # Catchword tanpa titik: nomor item + awalan pasal yang dihapus.
        ("Pasal 1\n(1) Isi.\n37. Pasal 96", "37 Pasal 96 dihapus.", True),
        # Catchword nomor ayat yang titik dan tanda kurungnya rusak OCR.
        ("(1) Isi.\n(3) Maksimum .", "(3) Maksimum Upah\nditetapkan.", True),
        # Catchword berakhiran titik yang nomornya juga rusak OCR.
        (
            "(1) Isi.\n(3) Maksimum",
            "(3) Maksimum Upah\nditetapkan.",
            True,
        ),
        # Heading pasal yang diulang identik di puncak halaman berikutnya.
        (
            "Pasal 1\n(1) Isi.\nPasal 191A",
            "Pasal 191A\n(2) Lanjut.",
            True,
        ),
        # Catchword OCR \"Pasal 9OA\" cocok dengan heading \"Pasal 90A\"
        # setelah normalisasi.
        ("Pasal 1\n(1) Isi.\nPasal 9OA", "Pasal 90A\nteks.", True),
        # Kata pendek (< 4 karakter) bukan catchword.
        ("Kalimat awal\ndan", "dan seterusnya.", False),
        # Sambungan kalimat biasa tidak dihapus.
        ("Kalimat awal\nbagian ini", "peraturan pemerintah mengatur.", False),
        # Kata terpotong tanda hubung adalah sambungan wajar, bukan catchword.
        ("Kalimat awal\nUndang-", "Undang Nomor 13 Tahun 2003.", False),
    ],
)
def test_catchword_tanpa_titik_dan_guards(halaman_1: str, halaman_2: str, terbuang: bool) -> None:
    hasil = _buang_perkakas_halaman(f"{halaman_1}\f{halaman_2}")
    baris = hasil.split("\n")
    idx_kiri = len(halaman_1.split("\n")) - 1
    assert (baris[idx_kiri] == "") is terbuang
    assert "\n".join(baris[idx_kiri + 1 :]) == halaman_2


def test_ayat_lanjutan_frasa_pada_ayat_tidak_memecah_ayat() -> None:
    dokumen = _dokumen_pasal(
        [
            "(1) Upah minimum ditetapkan gubernur.",
            "(2) Penetapan Upah minimum kabupaten/kota dilakukan",
            "dalam hal hasil penghitungan lebih tinggi.",
            "(3) Upah minimum sebagaimana dimaksud pada ayat",
            "(2) dan ayat (1) ditetapkan berdasarkan kondisi",
            "ekonomi dan Ketenagakerjaan.",
            "(4) Kondisi ekonomi sebagaimana dimaksud pada ayat",
            "(2) menggunakan data statistik.",
        ]
    )
    pasal = pecah_dokumen(dokumen)[0]
    assert [a.nomor for a in pasal.ayat] == [1, 2, 3, 4]
    assert "ayat (2) dan ayat (1) ditetapkan" in pasal.ayat[2].teks
    assert "ayat (2) menggunakan data statistik" in pasal.ayat[3].teks


def test_golden_uu27_2026_lengkap_313_pasal() -> None:
    teks = (TESTDATA / "uu-27-2026-pdftotext.txt").read_text(encoding="utf-8")
    pasal = pecah_dokumen(teks)
    nomor = [p.nomor for p in pasal]

    assert len(nomor) == 313
    assert len(set(nomor)) == 313
    assert set(nomor) == {str(i) for i in range(1, 314)}

    peta = {p.nomor: p for p in pasal}
    assert peta["1"].bab == "BAB I KETENTUAN UMUM"
    assert peta["7"].bab == "BAB III KESEMPATAN DAN PERLAKUAN YANG SAMA"
    assert [a.nomor for a in peta["7"].ayat] == [1, 2, 3, 4]
    assert [a.nomor for a in peta["36"].ayat] == [1, 2, 3, 4, 5, 6]
    assert [a.nomor for a in peta["37"].ayat] == list(range(1, 11))
    assert [a.nomor for a in peta["142"].ayat] == [1, 2, 3]
    assert [a.nomor for a in peta["253"].ayat] == list(range(1, 8))

    for nomor_khusus in ["22", "72", "74", "77", "111", "172", "202", "207", "222", "270", "274"]:
        assert peta[nomor_khusus].teks.strip()

    assert "Agar setiap orang mengetahuinya" not in peta["313"].teks
    for p in pasal:
        assert "SK No" not in p.teks
        assert "PRESIDEN" not in p.teks
        assert "REPUBLIK INDONESIA" not in p.teks
        assert "\f" not in p.teks
