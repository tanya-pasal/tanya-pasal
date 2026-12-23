"""Materialisasi status pasal dari ``relasi_peraturan`` dan induknya.

Status melekat per pasal. Peraturan berstatus ``dicabut_sebagian`` tidak
menurunkan nilai itu ke pasal; pasal-pasalnya mulai dari ``berlaku`` lalu
relasi ``mencabut`` menandai pasal tertentu. Chunk hasil perubahan bersarang
mewarisi status induknya lewat ``induk_id``.
"""

from __future__ import annotations

from dataclasses import replace

from ingest.model import (
    STATUS_PASAL,
    ChunkPasal,
    Peraturan,
    RelasiPeraturan,
)


def _gabung_status(a: str, b: str) -> str:
    """Pilih status yang lebih ketat di antara dua status pasal."""
    if "dicabut" in (a, b):
        return "dicabut"
    if a == "berlaku_bersyarat" or b == "berlaku_bersyarat":
        return "berlaku_bersyarat"
    return "berlaku"


def _status_dasar(status_peraturan: str) -> str:
    if status_peraturan == "dicabut_sebagian":
        return "berlaku"
    if status_peraturan not in STATUS_PASAL:
        raise ValueError(
            f"status peraturan tidak bisa dipakai di tingkat pasal: {status_peraturan!r}"
        )
    return status_peraturan


def materialisasikan_status(
    chunk: list[ChunkPasal],
    peraturan: list[Peraturan],
    relasi: tuple[RelasiPeraturan, ...],
) -> list[ChunkPasal]:
    """Hitung status final setiap chunk berdasarkan relasi dan induknya."""
    status_peraturan = {p.id: p.status for p in peraturan}
    per_id = {c.id: c for c in chunk}
    if len(per_id) != len(chunk):
        ganda = sorted({c.id for c in chunk if sum(x.id == c.id for x in chunk) > 1})
        raise ValueError(f"id pasal ganda sebelum ingest: {', '.join(ganda)}")

    status: dict[str, str] = {}
    for c in chunk:
        if c.peraturan_id not in status_peraturan:
            raise ValueError(f"{c.id}: peraturan {c.peraturan_id!r} tidak dikenal")
        if c.induk_id is not None and c.induk_id not in per_id:
            raise ValueError(f"{c.id}: induk {c.induk_id!r} tidak ada di daftar chunk")
        status[c.id] = _status_dasar(status_peraturan[c.peraturan_id])

    anak: dict[str, list[str]] = {}
    for c in chunk:
        if c.induk_id is not None:
            anak.setdefault(c.induk_id, []).append(c.id)

    def tandai_dicabut(akar: str) -> None:
        if akar not in per_id:
            raise ValueError(f"relasi mencabut menunjuk pasal yang tidak ada: {akar!r}")
        tumpukan = [akar]
        terlihat: set[str] = set()
        while tumpukan:
            sekarang = tumpukan.pop()
            if sekarang in terlihat:
                continue
            terlihat.add(sekarang)
            status[sekarang] = "dicabut"
            tumpukan.extend(anak.get(sekarang, []))

    for r in relasi:
        if r.sumber_id not in status_peraturan or r.target_id not in status_peraturan:
            raise ValueError(
                f"relasi {r.sumber_id}->{r.target_id} menunjuk peraturan yang tidak ada"
            )
        if r.jenis != "mencabut":
            continue
        if not r.pasal_terdampak:
            for c in chunk:
                if c.peraturan_id == r.target_id:
                    status[c.id] = "dicabut"
        else:
            for pasal_id in r.pasal_terdampak:
                tandai_dicabut(pasal_id)

    # Warisi status induk ke seluruh turunannya.
    memo: dict[str, str] = {}
    sedang: set[str] = set()

    def status_efektif(pasal_id: str) -> str:
        if pasal_id in memo:
            return memo[pasal_id]
        if pasal_id in sedang:
            raise ValueError(f"siklus induk_id terdeteksi pada {pasal_id}")
        sedang.add(pasal_id)
        c = per_id[pasal_id]
        hasil = status[pasal_id]
        if c.induk_id is not None:
            hasil = _gabung_status(hasil, status_efektif(c.induk_id))
        sedang.remove(pasal_id)
        memo[pasal_id] = hasil
        return hasil

    hasil_chunk: list[ChunkPasal] = []
    for c in chunk:
        final = status_efektif(c.id)
        if final not in STATUS_PASAL:
            raise ValueError(f"{c.id}: status pasal tidak sah: {final!r}")
        hasil_chunk.append(replace(c, status=final))
    return hasil_chunk
