"""Test table-driven untuk klaster ketenagakerjaan UU 6/2023 (Pasal 80 dan 81)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from ingest.parser.pasal_id import bentuk_pasal_id
from ingest.parser.perubahan import (
    KlasterKetenagakerjaan,
    pecah_klaster_ketenagakerjaan,
    potong_klaster_ketenagakerjaan,
)

TESTDATA = Path(__file__).resolve().parent.parent / "testdata"
FIXTURE = TESTDATA / "uu-6-2023-klaster-ketenagakerjaan.txt"
INDUK = " " * 33
PERKAKAS = ("SK No", "PRESIDEN", "REPUBLIK INDONESIA", "\f")


@pytest.fixture(scope="module")
def klaster() -> KlasterKetenagakerjaan:
    return pecah_klaster_ketenagakerjaan(FIXTURE.read_text(encoding="utf-8"))


def test_potong_klaster_mengabaikan_penanda_lain() -> None:
    dokumen = "\n".join(
        [
            "SALINAN",
            "PENJELASAN",  # kepala kolom MENIMBANG, bukan batas penjelasan
            "Pasal 1",
            "batang tubuh",
            "LAMPIRAN",
            "Bagian Ketiga",  # milik klaster lain sebelum klaster ini
            "isi klaster lain",
            "BAB IV",
            "KEPRAJURITAN",  # umpan BAB IV lain
            "Pasal 5",
            "isi lain",
            "BAB IV",
            "KETENAGAKERJAAN",
            "Bagian Kesatu",
            "Umum",
            f"{INDUK}Pasal 80",
            "isi pasal 80",
            "Bagian Kedua",
            "Ketenagakerjaan",
            f"{INDUK}Pasal 81",
            "1. Ketentuan Pasal 13 diubah sehingga berbunyi sebagai berikut:",
            "Bagian Ketiga",
            "isi bagian ketiga",
            "PENJELASAN",
            "isi penjelasan",
        ]
    )
    region = potong_klaster_ketenagakerjaan(dokumen)
    assert region.startswith("BAB IV\nKETENAGAKERJAAN\n")
    assert "isi pasal 80" in region
    assert "1. Ketentuan Pasal 13 diubah" in region
    for terlarang in (
        "KEPRAJURITAN",
        "isi lain",
        "isi klaster lain",
        "isi bagian ketiga",
        "isi penjelasan",
        "Bagian Ketiga",
    ):
        assert terlarang not in region


def test_potong_klaster_tanpa_penanda_menolak() -> None:
    with pytest.raises(ValueError):
        potong_klaster_ketenagakerjaan("BAB I\nKETENTUAN UMUM\nPasal 1\nisi\n")


def test_potong_klaster_idempoten_pada_region() -> None:
    teks = FIXTURE.read_text(encoding="utf-8")
    region = potong_klaster_ketenagakerjaan(teks)
    assert potong_klaster_ketenagakerjaan(region) == region


def test_pasal_80(klaster: KlasterKetenagakerjaan) -> None:
    pasal = klaster.pasal_80
    assert pasal.nomor == "80"
    assert pasal.bab == "BAB IV KETENAGAKERJAAN"
    assert pasal.bagian == "Bagian Kesatu Umum"
    assert pasal.ayat == ()
    assert "Undang-Undang Nomor 13 Tahun 2003" in pasal.teks
    assert "Undang-Undang Nomor 18 Tahun 2017" in pasal.teks
    for terlarang in PERKAKAS:
        assert terlarang not in pasal.teks


def test_pasal_81(klaster: KlasterKetenagakerjaan) -> None:
    pasal = klaster.pasal_81
    assert pasal.nomor == "81"
    assert pasal.bab == "BAB IV KETENAGAKERJAAN"
    assert pasal.bagian == "Bagian Kedua Ketenagakerjaan"
    assert "Undang-Undang Nomor 13 Tahun 2003" in pasal.teks
    assert "Nomor 4279" in pasal.teks
    assert "diubah sebagai berikut" in pasal.teks


def test_golden_71_item_lengkap(klaster: KlasterKetenagakerjaan) -> None:
    assert [it.nomor for it in klaster.item] == list(range(1, 72))
    assert Counter(it.jenis for it in klaster.item) == Counter(
        {"diubah": 34, "dihapus": 28, "disisipkan": 8, "judul_paragraf": 1}
    )


@pytest.mark.parametrize(
    ("nomor", "jenis", "sasaran", "antara"),
    [
        (1, "diubah", ("13",), None),
        (5, "dihapus", ("43",), None),
        (17, "disisipkan", ("61A",), ("61", "62")),
        (21, "judul_paragraf", (), None),
        (28, "disisipkan", ("88A", "88B", "88C", "88D", "88E", "88F"), ("88", "89")),
        (31, "disisipkan", ("90A", "90B"), ("90", "91")),
        (37, "dihapus", ("96",), None),
        (50, "dihapus", ("158",), None),
        (52, "diubah", ("160",), None),
        (71, "disisipkan", ("191A",), ("191", "192")),
    ],
)
def test_pola_item(
    klaster: KlasterKetenagakerjaan,
    nomor: int,
    jenis: str,
    sasaran: tuple[str, ...],
    antara: tuple[str, str] | None,
) -> None:
    item = next(it for it in klaster.item if it.nomor == nomor)
    assert (item.jenis, item.sasaran, item.antara) == (jenis, sasaran, antara)


def test_pasal_diubah_beserta_ayat(klaster: KlasterKetenagakerjaan) -> None:
    item = next(it for it in klaster.item if it.nomor == 1)
    assert [p.nomor for p in item.pasal_baru] == ["13"]
    pasal = item.pasal_baru[0]
    assert [a.nomor for a in pasal.ayat] == [1, 2, 3, 4]
    assert "Pelatihan Kerja diselenggarakan oleh" in pasal.ayat[0].teks
    assert "Lembaga Pelatihan Kerja pemerintah" in pasal.ayat[3].teks


def test_dihapus_tanpa_teks_baru(klaster: KlasterKetenagakerjaan) -> None:
    for nomor in (5, 37, 50, 65):
        item = next(it for it in klaster.item if it.nomor == nomor)
        assert item.jenis == "dihapus"
        assert item.pasal_baru == ()
        assert len(item.sasaran) == 1


def test_sisipan_enam_pasal_dan_ayat_berurutan(klaster: KlasterKetenagakerjaan) -> None:
    item = next(it for it in klaster.item if it.nomor == 28)
    assert [p.nomor for p in item.pasal_baru] == ["88A", "88B", "88C", "88D", "88E", "88F"]
    peta = {p.nomor: p for p in item.pasal_baru}
    assert [a.nomor for a in peta["88C"].ayat] == list(range(1, 8))
    assert peta["88F"].ayat == ()
    assert "formula penghitungan Upah minimum" in peta["88F"].teks


def test_sisipan_ocr_nomor_dari_heading(klaster: KlasterKetenagakerjaan) -> None:
    item = next(it for it in klaster.item if it.nomor == 31)
    # Intro OCR: "Pasal 9OA dan Pasal 908"; heading bersarang yang menentukan.
    assert "Pasal 90A dan Pasal 908" in item.teks
    assert [p.nomor for p in item.pasal_baru] == ["90A", "90B"]
    assert item.sasaran == ("90A", "90B")
    assert [a.nomor for a in item.pasal_baru[1].ayat] == [1, 2, 3, 4]


def test_judul_paragraf_bukan_pasal(klaster: KlasterKetenagakerjaan) -> None:
    item = next(it for it in klaster.item if it.nomor == 21)
    assert item.jenis == "judul_paragraf"
    assert item.sasaran == ()
    assert item.pasal_baru == ()
    assert "Penyandang Disabilitas" in item.teks


def test_nomor_item_dan_pasal_rusak_ocr_tetap_dikenali(
    klaster: KlasterKetenagakerjaan,
) -> None:
    # Nomor item 17 terbaca "L7."; pengenalan item tetap nomor 17.
    item_17 = next(it for it in klaster.item if it.nomor == 17)
    assert item_17.jenis == "disisipkan"
    assert item_17.sasaran == ("61A",)
    assert item_17.antara == ("61", "62")

    # Intro item 52 terbaca "Pasal 16O"; normalisasi jadi "Pasal 160".
    item_52 = next(it for it in klaster.item if it.nomor == 52)
    assert item_52.jenis == "diubah"
    assert item_52.sasaran == ("160",)
    assert "Pasal 160" in item_52.teks
    assert [p.nomor for p in item_52.pasal_baru] == ["160"]


def test_semua_pasal_baru_punya_teks_tanpa_perkakas(klaster: KlasterKetenagakerjaan) -> None:
    pasal_baru = [p for it in klaster.item for p in it.pasal_baru]
    assert len(pasal_baru) == 48
    for pasal in pasal_baru:
        assert pasal.teks.strip()
        for terlarang in PERKAKAS:
            assert terlarang not in pasal.teks


def test_pasal_baru_menyusun_pasal_id_kontrak(klaster: KlasterKetenagakerjaan) -> None:
    item = next(it for it in klaster.item if it.nomor == 15)
    pasal = item.pasal_baru[0]
    assert pasal.nomor == "59"
    assert [a.nomor for a in pasal.ayat] == [1, 2, 3, 4]
    assert (
        bentuk_pasal_id("uu-6-2023", "81", badan="lmp", sasaran="uu13p59", ayat=2)
        == "uu-6-2023-lmp-p81-uu13p59-a2"
    )
