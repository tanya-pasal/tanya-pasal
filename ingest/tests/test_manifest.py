"""Test pembacaan dan validasi manifest korpus."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from ingest.manifest import baca_manifest

MANIFEST = Path(__file__).resolve().parent.parent.parent / "data" / "manifest.csv"
HEADER = (
    "id,jenis,nomor,tahun,judul,status,tanggal_diundangkan,sumber_ln,"
    "url_halaman,url_pdf,drive_url,catatan\n"
)
BARIS_SAH = (
    'uu-1-2020,UU,1,2020,"Judul Uji",berlaku,2020-01-02,'
    '"LN 2020 No. 1",https://contoh/halaman,https://contoh/pdf,,Catatan\n'
)


def test_baca_manifest_asli() -> None:
    baris = baca_manifest(MANIFEST)
    assert [p.id for p in baris] == [
        "uu-27-2026",
        "pp-35-2021",
        "uu-13-2003",
        "uu-6-2023",
    ]
    peta = {p.id: p for p in baris}
    assert peta["uu-27-2026"].status == "berlaku"
    assert peta["pp-35-2021"].status == "berlaku_bersyarat"
    assert peta["uu-13-2003"].status == "dicabut"
    assert peta["uu-6-2023"].status == "dicabut_sebagian"
    assert peta["uu-27-2026"].tanggal_diundangkan == date(2026, 10, 28)
    assert peta["uu-27-2026"].sumber_ln == "LN 2026 No. 179, TLN No. 7222"
    assert peta["uu-27-2026"].url_sumber.startswith("https://")


@pytest.mark.parametrize(
    ("isi_tambahan", "pesan"),
    [
        ('uu-2-2020,UU,2,2020,"Dua",tidak_ada,2020-01-02,"LN",https://x,https://y,,C\n', "status"),
        ('uu-2-2020,Perda,2,2020,"Dua",berlaku,2020-01-02,"LN",https://x,https://y,,C\n', "jenis"),
        ('uu-1-2020,UU,1,2020,"Ganda",berlaku,2020-01-02,"LN",https://x,https://y,,C\n', "ganda"),
        ('uu-2-2020,UU,bukan,2020,"Dua",berlaku,2020-01-02,"LN",https://x,https://y,,C\n', "nomor"),
        ('uu-2-2020,UU,0,2020,"Dua",berlaku,2020-01-02,"LN",https://x,https://y,,C\n', "positif"),
        ('uu-2-2020,UU,2,1800,"Dua",berlaku,1800-01-02,"LN",https://x,https://y,,C\n', "tahun"),
        ('uu-2-2020,UU,2,2020,"Dua",berlaku,2020-99-99,"LN",https://x,https://y,,C\n', "tanggal"),
    ],
)
def test_manifest_tidak_sah_ditolak(tmp_path: Path, isi_tambahan: str, pesan: str) -> None:
    path = tmp_path / "manifest.csv"
    path.write_text(HEADER + BARIS_SAH + isi_tambahan, encoding="utf-8")
    with pytest.raises(ValueError, match=pesan):
        baca_manifest(path)


def test_manifest_tanpa_kolom_wajib_ditolak(tmp_path: Path) -> None:
    path = tmp_path / "manifest.csv"
    path.write_text("id,judul\nuu-1-2020,Uji\n", encoding="utf-8")
    with pytest.raises(ValueError, match="kekurangan kolom"):
        baca_manifest(path)


def test_manifest_tidak_ada(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="tidak ditemukan"):
        baca_manifest(tmp_path / "hilang.csv")
