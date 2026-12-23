"""Test pemetaan dokumen menjadi chunk pasal."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from ingest.dokumen import parse_dokumen
from ingest.model import Peraturan

TESTDATA = Path(__file__).resolve().parent.parent / "parser" / "testdata"
FIXTURE_UU6 = TESTDATA / "uu-6-2023-klaster-ketenagakerjaan.txt"
INDUK = " " * 33


def _peraturan(
    peraturan_id: str = "uu-1-2020",
    *,
    status: str = "berlaku",
    jenis: str = "UU",
    nomor: int = 1,
    tahun: int = 2020,
) -> Peraturan:
    return Peraturan(
        id=peraturan_id,
        jenis=jenis,
        nomor=nomor,
        tahun=tahun,
        judul="Judul Uji",
        status=status,
        tanggal_diundangkan=date(tahun, 1, 1),
        sumber_ln="LN Uji",
        url_sumber="https://contoh/halaman",
    )


def test_uu6_klaster_menjadi_chunk_pasal_80_dan_81() -> None:
    teks = FIXTURE_UU6.read_text(encoding="utf-8")
    chunk = parse_dokumen(_peraturan("uu-6-2023", status="dicabut_sebagian"), teks)
    peta = {c.id: c for c in chunk}

    assert len(chunk) == 93
    assert [c.id for c in chunk if c.id.startswith("uu-6-2023-lmp-p80")] == [
        "uu-6-2023-lmp-p80-ha",
        "uu-6-2023-lmp-p80-hb",
        "uu-6-2023-lmp-p80-hc",
        "uu-6-2023-lmp-p80-hd",
    ]
    assert peta["uu-6-2023-lmp-p80-ha"].huruf == "a"
    assert peta["uu-6-2023-lmp-p80-ha"].teks.startswith("a. Undang-Undang Nomor 13 Tahun 2003")
    assert peta["uu-6-2023-lmp-p80-hb"].huruf == "b"
    assert "Nomor 40 Tahun 2004" in peta["uu-6-2023-lmp-p80-hb"].teks
    assert peta["uu-6-2023-lmp-p80-hc"].huruf == "c"
    assert "Nomor 24 Tahun 2011" in peta["uu-6-2023-lmp-p80-hc"].teks
    assert peta["uu-6-2023-lmp-p80-hd"].huruf == "d"
    assert "Nomor 18 Tahun 2017" in peta["uu-6-2023-lmp-p80-hd"].teks
    for c in chunk:
        if c.id.startswith("uu-6-2023-lmp-p80"):
            assert c.huruf in {"a", "b", "c", "d"}
            assert c.nomor_pasal == "80"
            assert c.bab == "BAB IV KETENAGAKERJAAN"
            assert c.bagian == "Bagian Kesatu Umum"
            assert not c.teks.endswith(";")
            assert not c.teks.endswith(" dan")

    induk = peta["uu-6-2023-lmp-p81"]
    assert induk.induk_id is None
    assert induk.nomor_pasal == "81"
    assert "Undang-Undang Nomor 13 Tahun 2003" in induk.teks
    assert "Ketentuan Pasal 13 diubah" in induk.teks
    assert "Penyandang Disabilitas" in induk.teks

    nested = [c for c in chunk if c.induk_id is not None]
    assert len(nested) == 88
    assert all(c.induk_id == "uu-6-2023-lmp-p81" for c in nested)
    assert all(c.peraturan_rujukan == "uu-13-2003" for c in nested)
    assert all(c.peraturan_id == "uu-6-2023" for c in nested)

    # Contoh dari AGENTS.md: pasal 59 hasil perubahan dipecah per ayat.
    assert [c.id for c in chunk if "-uu13p59-" in c.id] == [
        "uu-6-2023-lmp-p81-uu13p59-a1",
        "uu-6-2023-lmp-p81-uu13p59-a2",
        "uu-6-2023-lmp-p81-uu13p59-a3",
        "uu-6-2023-lmp-p81-uu13p59-a4",
    ]
    p59 = [c for c in chunk if "-uu13p59-" in c.id or c.id.endswith("-uu13p59")]
    assert all(c.nomor_pasal == "59" for c in p59)
    # Pasal sisipan memakai segmen p81 + sasaran uu13p61a.
    assert "uu-6-2023-lmp-p81-uu13p61a" in peta
    assert peta["uu-6-2023-lmp-p81-uu13p61a"].nomor_pasal == "61A"


def test_pasal_panjang_dipecah_per_ayat_dan_pendek_tidak() -> None:
    teks = "\n".join(
        [
            "BAB I",
            "KETENTUAN UMUM",
            f"{INDUK}Pasal 1",
            f"(1) {'a' * 600}",
            f"(2) {'b' * 600}",
            f"{INDUK}Pasal 2",
            "(1) Pasal pendek.",
            f"{INDUK}Pasal 3",
            f"{'c' * 1500}",
        ]
    )
    chunk = parse_dokumen(_peraturan("uu-9-2020", nomor=9), teks)
    assert [c.id for c in chunk] == [
        "uu-9-2020-p1-a1",
        "uu-9-2020-p1-a2",
        "uu-9-2020-p2",
        "uu-9-2020-p3",
    ]
    assert [c.nomor_ayat for c in chunk] == [1, 2, None, None]
    assert [c.nomor_pasal for c in chunk] == ["1", "1", "2", "3"]
    assert chunk[0].teks == "a" * 600
    assert chunk[1].teks == "b" * 600
    assert chunk[2].teks.startswith("(1) Pasal pendek.")


def test_dokumen_tanpa_pasal_ditolak() -> None:
    with pytest.raises(ValueError, match="tidak ada pasal"):
        parse_dokumen(_peraturan("uu-9-2020"), "hanya teks tanpa pasal\n")


def test_uu27_wajib_lengkap_313_pasal() -> None:
    teks = "BAB I\nKETENTUAN UMUM\n" + (f"{INDUK}Pasal 1\n") + f"(1) {'x' * 50}\n"
    with pytest.raises(ValueError, match="1-313"):
        parse_dokumen(_peraturan("uu-27-2026", nomor=27, tahun=2026), teks)
