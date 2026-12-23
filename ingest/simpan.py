"""Upsert rencana ingest ke PostgreSQL.

Semua penulisan memakai ``ON CONFLICT`` berdasarkan kunci alami sehingga
menjalankan ulang ingest untuk dokumen yang sama tidak membuat baris ganda.
Transaksi dikendalikan pemanggil (:mod:`ingest.pipeline`).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ingest.model import STATUS_PASAL, ChunkPasal, Peraturan, RelasiPeraturan

SQL_PERATURAN = """
INSERT INTO peraturan (
    id, jenis, nomor, tahun, judul, status,
    tanggal_diundangkan, sumber_ln, url_sumber
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (id) DO UPDATE SET
    jenis = EXCLUDED.jenis,
    nomor = EXCLUDED.nomor,
    tahun = EXCLUDED.tahun,
    judul = EXCLUDED.judul,
    status = EXCLUDED.status,
    tanggal_diundangkan = EXCLUDED.tanggal_diundangkan,
    sumber_ln = EXCLUDED.sumber_ln,
    url_sumber = EXCLUDED.url_sumber
"""

SQL_RELASI = """
INSERT INTO relasi_peraturan (sumber_id, target_id, jenis, pasal_terdampak, catatan)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (sumber_id, target_id, jenis) DO UPDATE SET
    pasal_terdampak = EXCLUDED.pasal_terdampak,
    catatan = EXCLUDED.catatan
"""

SQL_PASAL = """
INSERT INTO pasal (
    id, peraturan_id, induk_id, bab, bagian,
    nomor_pasal, nomor_ayat, huruf, teks, status, dirujuk
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (id) DO UPDATE SET
    peraturan_id = EXCLUDED.peraturan_id,
    induk_id = EXCLUDED.induk_id,
    bab = EXCLUDED.bab,
    bagian = EXCLUDED.bagian,
    nomor_pasal = EXCLUDED.nomor_pasal,
    nomor_ayat = EXCLUDED.nomor_ayat,
    huruf = EXCLUDED.huruf,
    teks = EXCLUDED.teks,
    status = EXCLUDED.status,
    dirujuk = EXCLUDED.dirujuk
"""


def _urutkan_induk_dulu(chunk: Sequence[ChunkPasal]) -> list[ChunkPasal]:
    """Urutkan chunk agar setiap induk mendahului semua turunannya."""
    peta = {c.id: c for c in chunk}
    hasil: list[ChunkPasal] = []
    selesai: set[str] = set()

    def kunjungi(c: ChunkPasal, jalur: set[str]) -> None:
        if c.id in selesai:
            return
        if c.id in jalur:
            raise ValueError(f"siklus induk_id terdeteksi pada {c.id}")
        jalur.add(c.id)
        if c.induk_id is not None:
            induk = peta.get(c.induk_id)
            if induk is None:
                raise ValueError(f"{c.id}: induk {c.induk_id!r} tidak ada di daftar chunk")
            kunjungi(induk, jalur)
        jalur.remove(c.id)
        selesai.add(c.id)
        hasil.append(c)

    for c in chunk:
        kunjungi(c, set())
    return hasil


def simpan_postgres(
    conn: Any,
    peraturan: Sequence[Peraturan],
    chunk: Sequence[ChunkPasal],
    relasi: Sequence[RelasiPeraturan],
) -> tuple[int, int, int]:
    """Upsert peraturan, relasi, lalu pasal; kembalikan jumlah baris."""
    for c in chunk:
        if c.status not in STATUS_PASAL:
            raise ValueError(f"{c.id}: status pasal belum dimaterialisasi: {c.status!r}")

    baris_peraturan = [
        (
            p.id,
            p.jenis,
            p.nomor,
            p.tahun,
            p.judul,
            p.status,
            p.tanggal_diundangkan,
            p.sumber_ln,
            p.url_sumber,
        )
        for p in peraturan
    ]
    baris_relasi = [
        (r.sumber_id, r.target_id, r.jenis, list(r.pasal_terdampak), r.catatan) for r in relasi
    ]
    # Induk harus sudah ada sebelum anak karena induk_id adalah foreign key.
    chunk_terurut = _urutkan_induk_dulu(chunk)
    baris_pasal = [
        (
            c.id,
            c.peraturan_id,
            c.induk_id,
            c.bab,
            c.bagian,
            c.nomor_pasal,
            c.nomor_ayat,
            c.huruf,
            c.teks,
            c.status,
            list(c.dirujuk),
        )
        for c in chunk_terurut
    ]

    with conn.cursor() as cur:
        if baris_peraturan:
            cur.executemany(SQL_PERATURAN, baris_peraturan)
        if baris_relasi:
            cur.executemany(SQL_RELASI, baris_relasi)
        if baris_pasal:
            cur.executemany(SQL_PASAL, baris_pasal)
    return len(baris_peraturan), len(baris_pasal), len(baris_relasi)
