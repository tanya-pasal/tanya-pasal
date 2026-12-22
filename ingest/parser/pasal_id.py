"""Pembentukan dan validasi ``pasal_id``.

Format ``pasal_id`` adalah kontrak tetap antar komponen:

    <jenis>-<nomor>-<tahun> [-<badan>] -p<pasal><suffix> [-<sasaran>] [-a<ayat>] [-h<huruf>]

Semua huruf kecil, urutan segmen tetap, dan suffix pasal hanya menerima huruf
dari daftar putih korpus (lihat ``SUFFIX_SAH``). Validasi di sini adalah lapis
kedua setelah normalisasi teks: ``16O`` dan ``9O`` sudah menjadi ``160`` dan
``90``, sehingga ``p16o`` dan ``p9o`` tidak pernah lolos sebagai suffix.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ingest.parser.normalisasi import SUFFIX_SAH

BADAN_SAH = frozenset({"bt", "lmp"})

_PERATURAN = re.compile(r"^(?P<jenis>[a-z]+)-(?P<nomor>[1-9]\d*)-(?P<tahun>\d{4})$")
_PASAL = re.compile(r"^p(?P<nomor>[1-9]\d*)(?P<suffix>[a-z]?)$")
_SASARAN = re.compile(r"^[a-z]+\d+p(?P<nomor>[1-9]\d*)(?P<suffix>[a-z]?)$")
_AYAT = re.compile(r"^a(?P<nomor>[1-9]\d*)$")
_HURUF = re.compile(r"^h(?P<huruf>[a-z])$")
_PASAL_MASUKAN = re.compile(r"^(?P<nomor>[1-9]\d*)(?P<suffix>[A-Za-z]?)$")


@dataclass(frozen=True)
class RincianPasalId:
    """Komponen yang sudah diurai dari sebuah ``pasal_id``."""

    jenis: str
    nomor_peraturan: str
    tahun: str
    badan: str | None
    nomor_pasal: str
    suffix_pasal: str | None
    sasaran: str | None
    ayat: int | None
    huruf: str | None


def _periksa_suffix(suffix: str | None, konteks: str) -> None:
    if suffix and suffix.upper() not in SUFFIX_SAH:
        raise ValueError(f"suffix pasal {suffix!r} tidak ada di daftar putih ({konteks})")


def bentuk_pasal_id(
    peraturan: str,
    pasal: str,
    *,
    badan: str | None = None,
    sasaran: str | None = None,
    ayat: int | None = None,
    huruf: str | None = None,
) -> str:
    """Susun ``pasal_id`` dari komponennya lalu validasi hasilnya.

    ``peraturan`` berbentuk ``uu-27-2026``. ``pasal`` boleh menyertakan suffix
    huruf (``88C``), yang akan ditulis huruf kecil di hasil akhir. Segmen
    opsional ditulis sesuai urutan tetap: badan, sasaran, ayat, huruf.
    """
    peraturan = peraturan.strip().lower()
    if not _PERATURAN.fullmatch(peraturan):
        raise ValueError(f"identitas peraturan tidak sah: {peraturan!r}")

    if badan is not None:
        badan = badan.strip().lower()
        if badan not in BADAN_SAH:
            raise ValueError(f"badan tidak sah: {badan!r}")

    pasal_bersih = pasal.strip()
    cocok_pasal = _PASAL_MASUKAN.fullmatch(pasal_bersih)
    if not cocok_pasal:
        raise ValueError(f"nomor pasal tidak sah: {pasal!r}")
    suffix_pasal = cocok_pasal.group("suffix").lower() or None
    _periksa_suffix(suffix_pasal, f"pasal {pasal!r}")

    sasaran_bersih: str | None = None
    if sasaran is not None:
        sasaran_bersih = sasaran.strip().lower()
        cocok_sasaran = _SASARAN.fullmatch(sasaran_bersih)
        if not cocok_sasaran:
            raise ValueError(f"sasaran tidak sah: {sasaran!r}")
        _periksa_suffix(cocok_sasaran.group("suffix") or None, f"sasaran {sasaran!r}")

    if ayat is not None:
        if isinstance(ayat, bool) or not isinstance(ayat, int) or ayat < 1:
            raise ValueError(f"nomor ayat tidak sah: {ayat!r}")

    huruf_bersih: str | None = None
    if huruf is not None:
        huruf_bersih = huruf.strip().lower()
        if not re.fullmatch(r"[a-z]", huruf_bersih):
            raise ValueError(f"huruf tidak sah: {huruf!r}")

    segmen = [peraturan]
    if badan is not None:
        segmen.append(badan)
    segmen.append(f"p{cocok_pasal.group('nomor')}{suffix_pasal or ''}")
    if sasaran_bersih is not None:
        segmen.append(sasaran_bersih)
    if ayat is not None:
        segmen.append(f"a{ayat}")
    if huruf_bersih is not None:
        segmen.append(f"h{huruf_bersih}")

    hasil = "-".join(segmen)
    if not validasi_pasal_id(hasil):
        raise ValueError(f"pasal_id hasil susunan tidak sah: {hasil!r}")
    return hasil


def urai_pasal_id(pasal_id: str) -> RincianPasalId:
    """Urai ``pasal_id`` menjadi komponennya; lempar ``ValueError`` bila tidak sah."""
    if not isinstance(pasal_id, str) or not pasal_id:
        raise ValueError("pasal_id harus string yang tidak kosong")
    if pasal_id != pasal_id.lower() or pasal_id != pasal_id.strip():
        raise ValueError(f"pasal_id harus huruf kecil tanpa spasi: {pasal_id!r}")

    bagian = pasal_id.split("-")
    if len(bagian) < 4:
        raise ValueError(f"pasal_id kekurangan segmen: {pasal_id!r}")
    peraturan = "-".join(bagian[:3])
    cocok_peraturan = _PERATURAN.fullmatch(peraturan)
    if not cocok_peraturan:
        raise ValueError(f"identitas peraturan tidak sah pada pasal_id: {pasal_id!r}")

    sisa = bagian[3:]
    badan: str | None = None
    if sisa[0] in BADAN_SAH:
        badan = sisa.pop(0)
    if not sisa:
        raise ValueError(f"pasal_id tidak memuat segmen pasal: {pasal_id!r}")

    cocok_pasal = _PASAL.fullmatch(sisa.pop(0))
    if not cocok_pasal:
        raise ValueError(f"segmen pasal tidak sah pada pasal_id: {pasal_id!r}")
    suffix_pasal = cocok_pasal.group("suffix") or None
    _periksa_suffix(suffix_pasal, pasal_id)

    sasaran: str | None = None
    if sisa:
        cocok_sasaran = _SASARAN.fullmatch(sisa[0])
        if cocok_sasaran:
            sasaran = sisa.pop(0)
            _periksa_suffix(cocok_sasaran.group("suffix") or None, pasal_id)

    ayat: int | None = None
    if sisa:
        cocok_ayat = _AYAT.fullmatch(sisa[0])
        if cocok_ayat:
            ayat = int(cocok_ayat.group("nomor"))
            sisa.pop(0)

    huruf: str | None = None
    if sisa:
        cocok_huruf = _HURUF.fullmatch(sisa[0])
        if cocok_huruf:
            huruf = cocok_huruf.group("huruf")
            sisa.pop(0)

    if sisa:
        raise ValueError(f"segmen tambahan atau tidak sah pada pasal_id: {pasal_id!r}")

    return RincianPasalId(
        jenis=cocok_peraturan.group("jenis"),
        nomor_peraturan=cocok_peraturan.group("nomor"),
        tahun=cocok_peraturan.group("tahun"),
        badan=badan,
        nomor_pasal=cocok_pasal.group("nomor"),
        suffix_pasal=suffix_pasal,
        sasaran=sasaran,
        ayat=ayat,
        huruf=huruf,
    )


def validasi_pasal_id(pasal_id: str) -> bool:
    """Kembalikan ``True`` bila ``pasal_id`` mengikuti format dan daftar putih."""
    try:
        urai_pasal_id(pasal_id)
    except ValueError:
        return False
    return True
