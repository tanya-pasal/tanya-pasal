"""Resolusi rujukan ``Pasal N`` menjadi ``pasal_id`` yang benar-benar ada."""

from __future__ import annotations

from dataclasses import replace

from ingest.model import ChunkPasal
from ingest.parser import Rujukan, ekstrak_rujukan


def _kunci(nomor_pasal: str) -> str:
    return nomor_pasal.strip().upper()


def lengkapi_rujukan(chunk: list[ChunkPasal]) -> list[ChunkPasal]:
    """Isi kolom ``dirujuk`` berdasarkan rujukan yang bisa diselesaikan.

    Rujukan ke pasal yang tidak ada di korpus dibuang; daftar ini dipakai
    untuk menelusuri pasal terkait, bukan untuk memvalidasi teks sumber.
    Chunk hasil perubahan (``peraturan_rujukan`` terisi) mencari pasal di
    peraturan sasaran, misalnya Pasal 81 UU 6/2023 merujuk UU 13/2003.
    """
    indeks: dict[tuple[str, str], list[ChunkPasal]] = {}
    for c in chunk:
        indeks.setdefault((c.peraturan_id, _kunci(c.nomor_pasal)), []).append(c)

    def selesaikan(asal: ChunkPasal, rujukan: Rujukan) -> list[str]:
        target = asal.peraturan_rujukan or asal.peraturan_id
        kandidat = indeks.get((target, _kunci(rujukan.nomor_pasal)), [])
        if not kandidat:
            return []

        if rujukan.huruf is not None:
            cocok_huruf = [c for c in kandidat if c.huruf == rujukan.huruf]
            if cocok_huruf:
                terpilih = cocok_huruf
            else:
                terpilih = [c for c in kandidat if c.nomor_ayat is None and c.huruf is None]
        elif rujukan.nomor_ayat is not None:
            cocok_ayat = [c for c in kandidat if c.nomor_ayat == rujukan.nomor_ayat]
            if cocok_ayat:
                terpilih = cocok_ayat
            else:
                terpilih = [c for c in kandidat if c.nomor_ayat is None]
        else:
            pasal_utuh = [c for c in kandidat if c.nomor_ayat is None]
            terpilih = pasal_utuh if pasal_utuh else kandidat

        return [c.id for c in terpilih if c.id != asal.id]

    hasil: list[ChunkPasal] = []
    for c in chunk:
        terlihat: set[str] = set()
        dirujuk: list[str] = []
        for r in ekstrak_rujukan(c.teks):
            for pasal_id in selesaikan(c, r):
                if pasal_id in terlihat:
                    continue
                terlihat.add(pasal_id)
                dirujuk.append(pasal_id)
        hasil.append(replace(c, dirujuk=tuple(dirujuk)))
    return hasil
