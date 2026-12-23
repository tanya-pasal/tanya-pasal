"""Klaster ketenagakerjaan UU 6/2023: Pasal 80 dan 81 lampiran (FR-18, FR-20).

UU 6/2023 masuk korpus hanya sebatas dua pasal lampirannya: Pasal 80 berisi
daftar undang-undang yang diubah, dan Pasal 81 berisi 71 perintah perubahan
atas UU 13/2003 dengan operasi ``diubah``, ``dihapus``, dan ``disisipkan``,
ditambah satu perubahan judul paragraf. Sisanya dipotong karena di luar
korpus (FR-20).

Dokumen ini pindai-OCR dan diterima apa adanya (FR-16), jadi parsing boleh
lossy. Nomor pasal sasaran selalu diambil dari heading pasal bersarang,
bukan dari teks intro item, karena kerusakan OCR di intro ("Pasal 9OA",
"Pasal 908") tidak menimpa heading. ``PENJELASAN`` tidak dipakai sebagai
batas atas dokumen karena di UU 6/2023 baris itu muncul lebih dulu sebagai
kepala kolom pada bagian menimbang.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ingest.parser.normalisasi import SUFFIX_SAH, normalisasi_teks
from ingest.parser.pemecah import (
    Pasal,
    _baris_berisi,
    _buang_perkakas_halaman,
    _buat_pasal,
    _cocok_heading,
    _judul_setelah_heading,
)

_BAB_KLASTER = re.compile(r"^BAB[ \t]+IV$")
_JUDUL_KLASTER = "KETENAGAKERJAAN"
_BATAS_AKHIR = re.compile(r"^Bagian[ \t]+Ketiga$")

# Nomor item perubahan: "1." / "1 " / "31 ." / OCR "L7." untuk 17.
_NOMOR_ITEM = r"(?P<nomor>[1-9lL][0-9lLOo]?)(?:[ \t]*[.,][ \t]*|[ \t]+)"
_KONFUSI_NOMOR_ITEM = str.maketrans({"l": "1", "L": "1", "O": "0", "o": "0"})

_ITEM_SISIP = re.compile(
    _NOMOR_ITEM
    + r"Di[ \t]+antara[ \t]+Pasal[ \t]+(?P<sebelum>\d{1,3}[A-Za-z]?)\b"
    + r"[ \t]*dan[ \t]*Pasal[ \t]+(?P<sesudah>\d{1,3}[A-Za-z]?)\b"
)
_ITEM_UBAH = re.compile(
    _NOMOR_ITEM + r"Ketentuan[ \t]+Pasal[ \t]+(?P<target>\d{1,3}[A-Za-z]?)\b.*\bdiubah\b"
)
_ITEM_HAPUS = re.compile(
    _NOMOR_ITEM + r"(?:Ketentuan[ \t]+)?Pasal[ \t]+(?P<target>\d{1,3}[A-Za-z]?)\b.*\bdihapus\b"
)
_ITEM_JUDUL = re.compile(_NOMOR_ITEM + r"Judul\b.*\bdiubah\b")
_URUTAN_POLA = (
    ("disisipkan", _ITEM_SISIP),
    ("diubah", _ITEM_UBAH),
    ("dihapus", _ITEM_HAPUS),
    ("judul_paragraf", _ITEM_JUDUL),
)
_PASAL_BERSARANG = re.compile(r"^Pasal[ \t]+(\d{1,3})([A-Za-z]?)\.?[ \t]*$")


@dataclass(frozen=True)
class ItemPerubahan:
    """Satu perintah perubahan bernomor di dalam Pasal 81."""

    nomor: int
    jenis: str
    sasaran: tuple[str, ...] = ()
    antara: tuple[str, str] | None = None
    teks: str = ""
    pasal_baru: tuple[Pasal, ...] = ()


@dataclass(frozen=True)
class KlasterKetenagakerjaan:
    """Hasil pemecahan klaster ketenagakerjaan UU 6/2023."""

    pasal_80: Pasal
    pasal_81: Pasal
    item: tuple[ItemPerubahan, ...]


def potong_klaster_ketenagakerjaan(teks: str) -> str:
    """Ambil region klaster ketenagakerjaan dari hasil ekstraksi penuh UU 6/2023.

    Region dimulai di heading ``BAB IV`` berjudul ``KETENAGAKERJAAN`` dan
    berakhir tepat sebelum ``Bagian Ketiga``. Bila batas akhir tidak ada,
    region berlanjut sampai ujung teks sehingga fungsi tetap idempoten pada
    teks yang sudah dipotong.
    """
    teks = teks.replace("\r\n", "\n").replace("\r", "\n")
    baris = teks.split("\n")
    mulai: int | None = None
    for i, isi in enumerate(baris):
        if not _BAB_KLASTER.fullmatch(isi.strip()):
            continue
        judul = next((b.strip() for b in baris[i + 1 :] if b.strip()), "")
        if judul == _JUDUL_KLASTER:
            mulai = i
            break
    if mulai is None:
        raise ValueError("penanda klaster ketenagakerjaan (BAB IV KETENAGAKERJAAN) tidak ditemukan")

    for j in range(mulai + 1, len(baris)):
        if _BATAS_AKHIR.fullmatch(baris[j].strip()):
            return "\n".join(baris[mulai:j])
    return "\n".join(baris[mulai:])


def _klasifikasi_item(isi: str) -> tuple[int, str, re.Match[str]] | None:
    """Kenali baris pembuka item perubahan; kembalikan (nomor, jenis, cocok)."""
    for jenis, pola in _URUTAN_POLA:
        cocok = pola.match(isi)
        if cocok is None:
            continue
        nomor = int(cocok.group("nomor").translate(_KONFUSI_NOMOR_ITEM))
        if not 1 <= nomor <= 99:
            return None
        return nomor, jenis, cocok
    return None


def _susun_item(
    segmen: list[tuple[int, str]], nomor: int, jenis: str, cocok: re.Match[str]
) -> ItemPerubahan:
    """Susun satu item dari baris-barisnya, termasuk pasal bersarang."""
    teks_intro: list[str] = []
    pasal_baru: list[Pasal] = []
    nomor_aktif: str | None = None
    isi_aktif: list[str] = []

    def tutup_pasal() -> None:
        nonlocal nomor_aktif, isi_aktif
        if nomor_aktif is not None:
            pasal_baru.append(_buat_pasal(nomor_aktif, None, None, isi_aktif))
        nomor_aktif = None
        isi_aktif = []

    for _, isi in segmen:
        cocok_pasal = _PASAL_BERSARANG.fullmatch(isi)
        suffix = cocok_pasal.group(2) if cocok_pasal else ""
        if cocok_pasal and (not suffix or suffix.upper() in SUFFIX_SAH):
            tutup_pasal()
            nomor_aktif = cocok_pasal.group(1) + suffix.upper()
            continue
        if nomor_aktif is not None:
            isi_aktif.append(isi)
        else:
            teks_intro.append(isi)
    tutup_pasal()

    sasaran: tuple[str, ...] = ()
    antara: tuple[str, str] | None = None
    if jenis == "diubah":
        sasaran = tuple(p.nomor for p in pasal_baru) or (cocok.group("target"),)
    elif jenis == "dihapus":
        sasaran = (cocok.group("target"),)
    elif jenis == "disisipkan":
        antara = (cocok.group("sebelum"), cocok.group("sesudah"))
        sasaran = tuple(p.nomor for p in pasal_baru)

    return ItemPerubahan(
        nomor=nomor,
        jenis=jenis,
        sasaran=sasaran,
        antara=antara,
        teks=" ".join(teks_intro),
        pasal_baru=tuple(pasal_baru),
    )


def pecah_klaster_ketenagakerjaan(teks: str) -> KlasterKetenagakerjaan:
    """Pecah klaster ketenagakerjaan UU 6/2023 menjadi Pasal 80, 81, dan item."""
    region = potong_klaster_ketenagakerjaan(teks)
    bersih = normalisasi_teks(_buang_perkakas_halaman(region))
    baris = _baris_berisi(bersih)

    bab: str | None = None
    bagian: str | None = None
    bagian_80: str | None = None
    bagian_81: str | None = None
    isi_80: list[str] = []
    intro_81: list[str] = []
    nomor_aktif: str | None = None

    i = 0
    while i < len(baris):
        heading = _cocok_heading(*baris[i])
        if heading is None:
            if nomor_aktif == "80":
                isi_80.append(baris[i][1])
            elif nomor_aktif == "81":
                if _klasifikasi_item(baris[i][1]) is not None:
                    break
                intro_81.append(baris[i][1])
            i += 1
            continue

        jenis, nilai, sisa = heading
        nomor_aktif = None
        if jenis == "pasal":
            nomor_aktif = nilai
            if nilai == "80":
                bagian_80 = bagian
            elif nilai == "81":
                bagian_81 = bagian
            if sisa:
                (isi_80 if nilai == "80" else intro_81).append(sisa)
            i += 1
            continue

        judul, i = _judul_setelah_heading(baris, i + 1, jenis)
        if jenis == "bab":
            bab = f"BAB {nilai}" + (f" {judul}" if judul else "")
        elif jenis == "bagian":
            bagian = f"{nilai}" + (f" {judul}" if judul else "")
        # Paragraf tidak punya kolom sendiri di skema; judulnya dilewati.

    if not isi_80 or nomor_aktif != "81" or not intro_81:
        raise ValueError("struktur klaster tidak dikenali: Pasal 80/81 tidak ditemukan")

    klasifikasi = [_klasifikasi_item(isi) for _, isi in baris]
    item: list[ItemPerubahan] = []
    while i < len(baris):
        klas = klasifikasi[i]
        if klas is None:
            i += 1
            continue
        j = i + 1
        while j < len(baris) and klasifikasi[j] is None:
            j += 1
        nomor, jenis_item, cocok = klas
        item.append(_susun_item(baris[i:j], nomor, jenis_item, cocok))
        i = j

    return KlasterKetenagakerjaan(
        pasal_80=_buat_pasal("80", bab, bagian_80, isi_80),
        pasal_81=Pasal(nomor="81", bab=bab, bagian=bagian_81, teks=" ".join(intro_81)),
        item=tuple(item),
    )
