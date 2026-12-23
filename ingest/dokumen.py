"""Pemetaan hasil ekstraksi PDF menjadi chunk pasal siap ingest."""

from __future__ import annotations

import re

from ingest.model import ChunkPasal, Peraturan
from ingest.parser import (
    Pasal,
    pecah_dokumen,
    pecah_klaster_ketenagakerjaan,
)
from ingest.parser.pasal_id import bentuk_pasal_id

# Pasal di atas batas ini dipecah menjadi chunk per ayat bila punya >= 2 ayat.
# Pasal yang sangat panjang tanpa ayat tetap satu chunk karena tidak ada
# pemecah alami lain di dalam teksnya.
BATAS_PANJANG_PASAL = 1000

_TARGET_UU6 = "uu-13-2003"
_HURUF_PASAL_80 = re.compile(
    r"(?:^|(?<=[\s;:]))(?P<huruf>[a-d])[.,'\u2019]?[ \t]+(?=Undang-Undang\b)"
)


def _sasaran(target_peraturan_id: str, nomor_pasal: str) -> str:
    """Bentuk segmen sasaran, misalnya ``uu-13-2003`` + ``59`` -> ``uu13p59``."""
    bagian = target_peraturan_id.split("-")
    if len(bagian) < 3:
        raise ValueError(f"identitas peraturan sasaran tidak sah: {target_peraturan_id!r}")
    return f"{bagian[0]}{bagian[1]}p{nomor_pasal.lower()}"


def _chunk_pasal(
    pasal: Pasal,
    peraturan: Peraturan,
    *,
    badan: str | None = None,
    sasaran: str | None = None,
    induk_id: str | None = None,
    peraturan_rujukan: str | None = None,
    nomor_id: str | None = None,
) -> list[ChunkPasal]:
    """Ubah satu :class:`Pasal` menjadi satu chunk, atau beberapa chunk ayat.

    ``nomor_id`` dipakai untuk segmen ``p`` pada ``pasal_id`` bila berbeda
    dari nomor pasal isi. Untuk pasal hasil perubahan, segmen ``p`` menunjuk
    pasal perubahan induknya (Pasal 81) sedangkan ``sasaran`` menunjuk pasal
    yang diubah; ``nomor_pasal`` tetap nomor pasal sasaran.
    """
    nomor_segmen = nomor_id or pasal.nomor
    if len(pasal.teks) > BATAS_PANJANG_PASAL and len(pasal.ayat) >= 2:
        return [
            ChunkPasal(
                id=bentuk_pasal_id(
                    peraturan.id,
                    nomor_segmen,
                    badan=badan,
                    sasaran=sasaran,
                    ayat=ayat.nomor,
                ),
                peraturan_id=peraturan.id,
                induk_id=induk_id,
                bab=pasal.bab,
                bagian=pasal.bagian,
                nomor_pasal=pasal.nomor,
                nomor_ayat=ayat.nomor,
                huruf=None,
                teks=ayat.teks,
                peraturan_rujukan=peraturan_rujukan,
            )
            for ayat in pasal.ayat
        ]
    return [
        ChunkPasal(
            id=bentuk_pasal_id(
                peraturan.id,
                nomor_segmen,
                badan=badan,
                sasaran=sasaran,
            ),
            peraturan_id=peraturan.id,
            induk_id=induk_id,
            bab=pasal.bab,
            bagian=pasal.bagian,
            nomor_pasal=pasal.nomor,
            nomor_ayat=None,
            huruf=None,
            teks=pasal.teks,
            peraturan_rujukan=peraturan_rujukan,
        )
    ]


def _bersihkan_item_huruf(teks: str) -> str:
    """Buang pemisah antrahuruf di ujung potongan Pasal 80."""
    teks = teks.strip()
    teks = re.sub(r"(?:[;\s]+dan\b)?[;\s]*$", "", teks).strip()
    return teks


def _chunk_pasal_80(pasal: Pasal, peraturan: Peraturan) -> list[ChunkPasal]:
    """Pecah Pasal 80 menjadi chunk per huruf a-d agar status per huruf akurat."""
    cocok = list(_HURUF_PASAL_80.finditer(pasal.teks))
    huruf = [m.group("huruf") for m in cocok]
    if huruf != ["a", "b", "c", "d"]:
        raise ValueError(
            f"Pasal 80 {peraturan.id}: daftar huruf a-d tidak dikenali (ditemukan {huruf})"
        )

    hasil: list[ChunkPasal] = []
    for i, m in enumerate(cocok):
        awal = m.start()
        akhir = cocok[i + 1].start() if i + 1 < len(cocok) else len(pasal.teks)
        teks = _bersihkan_item_huruf(pasal.teks[awal:akhir])
        hasil.append(
            ChunkPasal(
                id=bentuk_pasal_id(peraturan.id, pasal.nomor, badan="lmp", huruf=m.group("huruf")),
                peraturan_id=peraturan.id,
                induk_id=None,
                bab=pasal.bab,
                bagian=pasal.bagian,
                nomor_pasal=pasal.nomor,
                nomor_ayat=None,
                huruf=m.group("huruf"),
                teks=teks,
            )
        )
    return hasil


def _chunk_klaster_ketenagakerjaan(peraturan: Peraturan, teks: str) -> list[ChunkPasal]:
    klaster = pecah_klaster_ketenagakerjaan(teks)
    hasil: list[ChunkPasal] = []
    hasil.extend(_chunk_pasal_80(klaster.pasal_80, peraturan))

    bagian_81 = "\n".join(
        bagian
        for bagian in (
            klaster.pasal_81.teks,
            *(item.teks for item in klaster.item if item.teks),
        )
        if bagian
    )
    induk_81 = ChunkPasal(
        id=bentuk_pasal_id(peraturan.id, klaster.pasal_81.nomor, badan="lmp"),
        peraturan_id=peraturan.id,
        induk_id=None,
        bab=klaster.pasal_81.bab,
        bagian=klaster.pasal_81.bagian,
        nomor_pasal=klaster.pasal_81.nomor,
        nomor_ayat=None,
        huruf=None,
        teks=bagian_81,
        peraturan_rujukan=_TARGET_UU6,
    )
    hasil.append(induk_81)

    for item in klaster.item:
        for pasal_baru in item.pasal_baru:
            sasaran = _sasaran(_TARGET_UU6, pasal_baru.nomor)
            hasil.extend(
                _chunk_pasal(
                    pasal_baru,
                    peraturan,
                    badan="lmp",
                    sasaran=sasaran,
                    induk_id=induk_81.id,
                    peraturan_rujukan=_TARGET_UU6,
                    nomor_id=klaster.pasal_81.nomor,
                )
            )
    return hasil


def parse_dokumen(peraturan: Peraturan, teks: str) -> list[ChunkPasal]:
    """Pecah teks ekstraksi satu peraturan menjadi daftar chunk pasal."""
    if peraturan.id == "uu-6-2023":
        return _chunk_klaster_ketenagakerjaan(peraturan, teks)

    pasal = pecah_dokumen(teks)
    if not pasal:
        raise ValueError(f"{peraturan.id}: tidak ada pasal yang dikenali")
    if peraturan.id == "uu-27-2026":
        nomor = {p.nomor for p in pasal}
        if len(pasal) != 313 or nomor != {str(i) for i in range(1, 314)}:
            raise ValueError(
                f"uu-27-2026: hasil parser {len(pasal)} pasal, "
                "seharusnya himpunan pasal 1-313 lengkap"
            )

    hasil: list[ChunkPasal] = []
    for p in pasal:
        hasil.extend(_chunk_pasal(p, peraturan))
    return hasil
