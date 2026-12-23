"""Test penulisan PostgreSQL, orkestrasi rencana, dan ekstraksi PDF."""

from __future__ import annotations

import subprocess
from datetime import date
from pathlib import Path

import pytest

from ingest.ekstrak import ekstrak_pdf
from ingest.model import ChunkPasal, Peraturan, RelasiPeraturan
from ingest.pipeline import bangun_rencana
from ingest.simpan import SQL_PASAL, SQL_PERATURAN, SQL_RELASI, simpan_postgres

ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURE_UU6 = ROOT / "ingest" / "parser" / "testdata" / "uu-6-2023-klaster-ketenagakerjaan.txt"


class _FakeCursor:
    def __init__(self, penyimpan: list[tuple[str, list[tuple[object, ...]]]]) -> None:
        self.penyimpan = penyimpan

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def executemany(self, sql: str, rows: list[tuple[object, ...]]) -> None:
        self.penyimpan.append((sql, list(rows)))


class _FakeConn:
    def __init__(self) -> None:
        self.panggilan: list[tuple[str, list[tuple[object, ...]]]] = []

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self.panggilan)


def _peraturan(status: str = "berlaku") -> Peraturan:
    return Peraturan(
        id="uu-27-2026",
        jenis="UU",
        nomor=27,
        tahun=2026,
        judul="Pelindungan Ketenagakerjaan",
        status=status,
        tanggal_diundangkan=date(2026, 10, 28),
        sumber_ln="LN 2026 No. 179",
        url_sumber="https://contoh",
    )


def _chunk(
    pasal_id: str,
    *,
    induk_id: str | None = None,
    status: str = "berlaku",
    dirujuk: tuple[str, ...] = (),
) -> ChunkPasal:
    return ChunkPasal(
        id=pasal_id,
        peraturan_id="uu-27-2026",
        induk_id=induk_id,
        bab="BAB I",
        bagian=None,
        nomor_pasal="1",
        nomor_ayat=None,
        huruf=None,
        teks="isi",
        status=status,
        dirujuk=dirujuk,
    )


def test_simpan_postgres_upsert_dan_urutan_induk() -> None:
    conn = _FakeConn()
    peraturans = [_peraturan()]
    relasi = [
        RelasiPeraturan(
            "uu-27-2026",
            "uu-13-2003",
            "mencabut",
            ("uu-13-2003-p1",),
            "catatan",
        )
    ]
    chunks = [
        _chunk("uu-27-2026-p1-a2", induk_id="uu-27-2026-p1", status="dicabut", dirujuk=("x",)),
        _chunk("uu-27-2026-p1", status="dicabut"),
    ]
    jumlah = simpan_postgres(conn, peraturans, chunks, relasi)
    assert jumlah == (1, 2, 1)
    sql_terpakai = [sql for sql, _ in conn.panggilan]
    assert SQL_PERATURAN in sql_terpakai
    assert SQL_RELASI in sql_terpakai
    assert SQL_PASAL in sql_terpakai
    assert "ON CONFLICT (id) DO UPDATE" in SQL_PASAL

    baris_pasal = dict(conn.panggilan)[SQL_PASAL]
    # Induk harus mendahului anak untuk foreign key induk_id.
    assert [r[0] for r in baris_pasal] == ["uu-27-2026-p1", "uu-27-2026-p1-a2"]
    assert baris_pasal[0][9] == "dicabut"
    assert baris_pasal[1][10] == ["x"]
    baris_relasi = dict(conn.panggilan)[SQL_RELASI]
    assert baris_relasi == [("uu-27-2026", "uu-13-2003", "mencabut", ["uu-13-2003-p1"], "catatan")]


def test_simpan_postgres_menolak_status_kosong() -> None:
    conn = _FakeConn()
    chunk = ChunkPasal(
        id="uu-27-2026-p1",
        peraturan_id="uu-27-2026",
        induk_id=None,
        bab=None,
        bagian=None,
        nomor_pasal="1",
        nomor_ayat=None,
        huruf=None,
        teks="isi",
        status="",
    )
    with pytest.raises(ValueError, match="status pasal"):
        simpan_postgres(conn, [_peraturan()], [chunk], [])


def test_simpan_postgres_urutan_induk_bertingkat_dan_menolak_siklus() -> None:
    conn = _FakeConn()
    akar = _chunk("uu-27-2026-p1")
    tengah = _chunk("uu-27-2026-p1-a1", induk_id=akar.id)
    daun = _chunk("uu-27-2026-p1-a2", induk_id=tengah.id)
    simpan_postgres(conn, [_peraturan()], [daun, akar, tengah], [])
    baris_pasal = dict(conn.panggilan)[SQL_PASAL]
    assert [r[0] for r in baris_pasal] == [akar.id, tengah.id, daun.id]

    # siklus dua arah
    a = _chunk("uu-27-2026-p2", induk_id="uu-27-2026-p3")
    b = _chunk("uu-27-2026-p3", induk_id="uu-27-2026-p2")
    with pytest.raises(ValueError, match="siklus"):
        simpan_postgres(conn, [_peraturan()], [a, b], [])


def test_bangun_rencana_uu6_dari_fixture(tmp_path: Path) -> None:
    teks_uu6 = FIXTURE_UU6.read_text(encoding="utf-8")
    induk = " " * 33
    teks_uu27 = "BAB I\nKETENTUAN UMUM\n" + "\n".join(
        f"{induk}Pasal {i}\n(1) Isi pasal {i}." for i in range(1, 314)
    )
    teks_pendek = f"BAB I\nKETENTUAN UMUM\n{induk}Pasal 1\n(1) Isi."

    def ekstraktor_palsu(path: Path) -> str:
        if path.name == "uu-6-2023.pdf":
            return teks_uu6
        if path.name == "uu-27-2026.pdf":
            return teks_uu27
        return teks_pendek

    rencana = bangun_rencana(
        ROOT / "data" / "manifest.csv",
        tmp_path / "raw",
        extractor=ekstraktor_palsu,
    )
    assert [p.id for p in rencana.peraturan] == [
        "uu-27-2026",
        "pp-35-2021",
        "uu-13-2003",
        "uu-6-2023",
    ]
    u6 = [c for c in rencana.chunk if c.peraturan_id == "uu-6-2023"]
    assert len(u6) == 93
    peta = {c.id: c for c in rencana.chunk}
    assert peta["uu-6-2023-lmp-p80-ha"].status == "dicabut"
    assert peta["uu-6-2023-lmp-p80-hb"].status == "berlaku"
    assert peta["uu-6-2023-lmp-p81"].status == "dicabut"
    assert peta["uu-6-2023-lmp-p81-uu13p59-a2"].status == "dicabut"
    assert len(peta) == len(rencana.chunk)
    assert all(c.status for c in rencana.chunk)
    assert any(c.peraturan_id == "uu-27-2026" and c.status == "berlaku" for c in rencana.chunk)
    assert any(
        c.peraturan_id == "pp-35-2021" and c.status == "berlaku_bersyarat" for c in rencana.chunk
    )
    assert any(c.peraturan_id == "uu-13-2003" and c.status == "dicabut" for c in rencana.chunk)


def test_ekstrak_pdf_memanggil_pdftotext_layout_utf8(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf = tmp_path / "dok.pdf"
    pdf.write_bytes(b"%PDF-1.7")
    panggilan: list[list[str]] = []

    def palsu(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        panggilan.append(args)
        return subprocess.CompletedProcess(args, 0, b"isi teks", b"")

    monkeypatch.setattr("ingest.ekstrak.shutil.which", lambda _: None)
    monkeypatch.setattr("ingest.ekstrak.subprocess.run", palsu)
    assert ekstrak_pdf(pdf, executable="pdftotext-uji") == "isi teks"
    assert panggilan == [["pdftotext-uji", "-layout", "-enc", "UTF-8", str(pdf), "-"]]


def test_ekstrak_pdf_gagal_dan_tidak_ada(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(FileNotFoundError):
        ekstrak_pdf(tmp_path / "hilang.pdf")

    pdf = tmp_path / "rusak.pdf"
    pdf.write_bytes(b"bukan pdf")

    def palsu(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(args, 1, b"", b"syntax error")

    monkeypatch.setattr("ingest.ekstrak.shutil.which", lambda _: None)
    monkeypatch.setattr("ingest.ekstrak.subprocess.run", palsu)
    with pytest.raises(RuntimeError, match="syntax error"):
        ekstrak_pdf(pdf)
