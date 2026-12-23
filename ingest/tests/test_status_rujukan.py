"""Test materialisasi status pasal dan resolusi rujukan."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from ingest.dokumen import parse_dokumen
from ingest.model import ChunkPasal, Peraturan, RelasiPeraturan
from ingest.relasi import RELASI_PERATURAN
from ingest.rujukan import lengkapi_rujukan
from ingest.status import materialisasikan_status

FIXTURE_UU6 = (
    Path(__file__).resolve().parent.parent
    / "parser"
    / "testdata"
    / "uu-6-2023-klaster-ketenagakerjaan.txt"
)


def _peraturan(
    peraturan_id: str,
    *,
    status: str,
    nomor: int = 1,
    tahun: int = 2020,
) -> Peraturan:
    return Peraturan(
        id=peraturan_id,
        jenis="UU",
        nomor=nomor,
        tahun=tahun,
        judul="Judul Uji",
        status=status,
        tanggal_diundangkan=date(tahun, 1, 1),
        sumber_ln="LN Uji",
        url_sumber="https://contoh/halaman",
    )


def _chunk(
    pasal_id: str,
    *,
    peraturan_id: str | None = None,
    induk_id: str | None = None,
    nomor_pasal: str = "1",
    nomor_ayat: int | None = None,
    huruf: str | None = None,
    teks: str = "isi",
    peraturan_rujukan: str | None = None,
) -> ChunkPasal:
    return ChunkPasal(
        id=pasal_id,
        peraturan_id=peraturan_id or _peraturan_id(pasal_id),
        induk_id=induk_id,
        bab=None,
        bagian=None,
        nomor_pasal=nomor_pasal,
        nomor_ayat=nomor_ayat,
        huruf=huruf,
        teks=teks,
        peraturan_rujukan=peraturan_rujukan,
    )


def _peraturan_id(pasal_id: str) -> str:
    bagian = pasal_id.split("-")
    return "-".join(bagian[:3])


def test_status_uu6_pasal_80_per_huruf_dan_p81_turunan_dicabut() -> None:
    p_uu6 = _peraturan("uu-6-2023", status="dicabut_sebagian", nomor=6, tahun=2023)
    peraturans = [
        _peraturan("uu-27-2026", status="berlaku", nomor=27, tahun=2026),
        _peraturan("uu-13-2003", status="dicabut", nomor=13, tahun=2003),
        p_uu6,
    ]
    chunk = parse_dokumen(p_uu6, FIXTURE_UU6.read_text(encoding="utf-8"))
    hasil = materialisasikan_status(chunk, peraturans, RELASI_PERATURAN)
    peta = {c.id: c for c in hasil}

    assert peta["uu-6-2023-lmp-p80-ha"].status == "dicabut"
    assert peta["uu-6-2023-lmp-p80-hb"].status == "berlaku"
    assert peta["uu-6-2023-lmp-p80-hc"].status == "berlaku"
    assert peta["uu-6-2023-lmp-p80-hd"].status == "berlaku"
    assert peta["uu-6-2023-lmp-p81"].status == "dicabut"
    assert peta["uu-6-2023-lmp-p81-uu13p59-a2"].status == "dicabut"
    assert all(c.status == "dicabut" for c in hasil if c.induk_id is not None)


@pytest.mark.parametrize(
    ("status_peraturan", "relasi", "harapan"),
    [
        ("berlaku", (), "berlaku"),
        ("berlaku_bersyarat", (), "berlaku_bersyarat"),
        ("dicabut", (), "dicabut"),
        ("dicabut_sebagian", (), "berlaku"),
        (
            "dicabut_sebagian",
            (RelasiPeraturan("uu-27-2026", "uu-9-2020", "mencabut", ("uu-9-2020-p1-ha",)),),
            None,
        ),
        (
            "dicabut_sebagian",
            (RelasiPeraturan("uu-27-2026", "uu-9-2020", "mencabut", ()),),
            "dicabut",
        ),
    ],
)
def test_materialisasi_status_table_driven(
    status_peraturan: str,
    relasi: tuple[RelasiPeraturan, ...],
    harapan: str | None,
) -> None:
    peraturans = [
        _peraturan("uu-27-2026", status="berlaku", nomor=27, tahun=2026),
        _peraturan("uu-9-2020", status=status_peraturan, nomor=9, tahun=2020),
    ]
    chunk = [
        _chunk("uu-9-2020-p1-ha", peraturan_id="uu-9-2020", nomor_pasal="1", huruf="a"),
        _chunk("uu-9-2020-p1-hb", peraturan_id="uu-9-2020", nomor_pasal="1", huruf="b"),
    ]
    hasil = {c.id: c.status for c in materialisasikan_status(chunk, peraturans, relasi)}
    if harapan is None:
        assert hasil["uu-9-2020-p1-ha"] == "dicabut"
        assert hasil["uu-9-2020-p1-hb"] == "berlaku"
    else:
        assert hasil == {
            "uu-9-2020-p1-ha": harapan,
            "uu-9-2020-p1-hb": harapan,
        }


def test_status_anak_mewarisi_induk() -> None:
    peraturans = [
        _peraturan("uu-27-2026", status="berlaku", nomor=27, tahun=2026),
        _peraturan("uu-6-2023", status="dicabut_sebagian", nomor=6, tahun=2023),
    ]
    chunk = [
        _chunk("uu-6-2023-lmp-p81", peraturan_id="uu-6-2023", nomor_pasal="81"),
        _chunk(
            "uu-6-2023-lmp-p81-uu13p59",
            peraturan_id="uu-6-2023",
            induk_id="uu-6-2023-lmp-p81",
            nomor_pasal="59",
        ),
    ]
    relasi = (RelasiPeraturan("uu-27-2026", "uu-6-2023", "mencabut", ("uu-6-2023-lmp-p81",)),)
    hasil = {c.id: c.status for c in materialisasikan_status(chunk, peraturans, relasi)}
    assert hasil["uu-6-2023-lmp-p81"] == "dicabut"
    assert hasil["uu-6-2023-lmp-p81-uu13p59"] == "dicabut"


def test_status_menolak_induk_dan_relasi_tidak_ada() -> None:
    peraturans = [
        _peraturan("uu-27-2026", status="berlaku", nomor=27, tahun=2026),
        _peraturan("uu-9-2020", status="berlaku", nomor=9, tahun=2020),
    ]
    with pytest.raises(ValueError, match="induk"):
        materialisasikan_status([_chunk("uu-27-2026-p1", induk_id="uu-27-2026-p0")], peraturans, ())
    with pytest.raises(ValueError, match="tidak ada"):
        materialisasikan_status(
            [_chunk("uu-27-2026-p1")],
            peraturans,
            (RelasiPeraturan("uu-27-2026", "uu-9-2020", "mencabut", ("uu-9-2020-p9",)),),
        )


def test_status_menolak_id_ganda() -> None:
    peraturans = [_peraturan("uu-27-2026", status="berlaku", nomor=27, tahun=2026)]
    chunk = [_chunk("uu-27-2026-p1"), _chunk("uu-27-2026-p1")]
    with pytest.raises(ValueError, match="ganda"):
        materialisasikan_status(chunk, peraturans, ())


def test_rujukan_resolve_pasal_utuh_ayat_dan_tidak_ada() -> None:
    chunk = [
        _chunk(
            "uu-27-2026-p1",
            teks="Lihat Pasal 2 ayat (1), Pasal 3, Pasal 99, dan Pasal 1 sendiri.",
            nomor_pasal="1",
        ),
        _chunk("uu-27-2026-p2", nomor_pasal="2"),
        _chunk("uu-27-2026-p3-a1", nomor_pasal="3", nomor_ayat=1),
        _chunk("uu-27-2026-p3-a2", nomor_pasal="3", nomor_ayat=2),
    ]
    peta = {c.id: c for c in lengkapi_rujukan(chunk)}
    assert peta["uu-27-2026-p1"].dirujuk == (
        "uu-27-2026-p2",
        "uu-27-2026-p3-a1",
        "uu-27-2026-p3-a2",
    )


def test_rujukan_hasil_perubahan_mencari_peraturan_sasaran() -> None:
    chunk = [
        _chunk(
            "uu-6-2023-lmp-p81-uu13p59",
            peraturan_id="uu-6-2023",
            nomor_pasal="59",
            teks="Sebagaimana dimaksud dalam Pasal 61 ayat (2).",
            peraturan_rujukan="uu-13-2003",
        ),
        _chunk("uu-13-2003-p61-a1", peraturan_id="uu-13-2003", nomor_pasal="61", nomor_ayat=1),
        _chunk("uu-13-2003-p61-a2", peraturan_id="uu-13-2003", nomor_pasal="61", nomor_ayat=2),
        _chunk(
            "uu-6-2023-lmp-p80-ha",
            peraturan_id="uu-6-2023",
            nomor_pasal="80",
            huruf="a",
        ),
        _chunk(
            "uu-6-2023-lmp-p80-hb",
            peraturan_id="uu-6-2023",
            nomor_pasal="80",
            huruf="b",
        ),
        _chunk(
            "uu-6-2023-lmp-p81",
            peraturan_id="uu-6-2023",
            nomor_pasal="81",
            teks="Pasal 80 huruf b dan Pasal 80 huruf a.",
        ),
    ]
    peta = {c.id: c for c in lengkapi_rujukan(chunk)}
    assert peta["uu-6-2023-lmp-p81-uu13p59"].dirujuk == ("uu-13-2003-p61-a2",)
    assert peta["uu-6-2023-lmp-p81"].dirujuk == (
        "uu-6-2023-lmp-p80-hb",
        "uu-6-2023-lmp-p80-ha",
    )
