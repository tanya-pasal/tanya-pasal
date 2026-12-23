"""Pemecah dokumen peraturan menjadi BAB, Pasal, dan Ayat.

Alur pemecahan:

1. Pisahkan batang tubuh dari bagian PENJELASAN, karena keduanya memakai
   penomoran pasal yang sama dan tidak boleh saling menimpa saat upsert.
2. Buang perkakas halaman hasil `pdftotext -layout`: kepala halaman, nomor
   halaman, baris `SK No...`, dan catchword di ujung halaman.
3. Normalisasi galat OCR (lihat `normalisasi.py`).
4. Baca heading Pasal beserta perubahannya, lalu susun teks pasal dan ayat.

Parser tidak mengandalkan nomor pasal berurutan naik. Heading dikenali dari
barisnya sendiri, sehingga urutan yang melompat atau nomor yang muncul lagi
dengan arti berbeda tidak otomatis dianggap salah.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ingest.parser.normalisasi import SUFFIX_SAH, normalisasi_teks

_PENJELASAN = re.compile(r"^[ \t]*PENJELASAN[ \t]*$", re.MULTILINE)
_FOOTER_SK = re.compile(r"^[ \t]*SK[ \t]+No.*$")
_EKOR_CATCHWORD = re.compile(r"(?:\.\s*){2,}[,'\"]?[ \t]*$|\.\.\.?[,'\"]?[ \t]*$|[�…][ \t]*$")
# Rumus penutup pengundangan bukan bagian dari pasal terakhir.
_RUMUS_PENGUNDANGAN = re.compile(
    r"^[ \t]*Agar(?:[ \t]*$|[ \t]+.*mengetahuinya.*$)", re.MULTILINE | re.IGNORECASE
)

_BAB = re.compile(r"^BAB[ \t]+([IVXLCDMivxlcdm]+)$")
_BAGIAN = re.compile(r"^Bagian[ \t]+([A-Za-z]+)$")
_PARAGRAF = re.compile(r"^Paragraf[ \t]*(\d+)$")
_PASAL = re.compile(r"^Pasal[ \t]+(\d{1,3})([A-Za-z]?)(?:[ \t]+(.*))?$")
_AYAT_AWAL = re.compile(r"^\((\d+)\)[ \t]*(.*)$")
_ITEM_HURUF = re.compile(r"^[a-z][.,][ \t]*")
_ITEM_ANGKA = re.compile(r"^\d+\.[ \t]*")


@dataclass(frozen=True)
class Ayat:
    """Satu ayat bernomor di dalam pasal."""

    nomor: int
    teks: str


@dataclass(frozen=True)
class Pasal:
    """Satu pasal hasil pemecahan dokumen."""

    nomor: str
    bab: str | None
    bagian: str | None
    teks: str
    ayat: tuple[Ayat, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Rujukan:
    """Rujukan pasal yang ditemukan di dalam teks pasal lain."""

    nomor_pasal: str
    nomor_ayat: int | None = None
    huruf: str | None = None


def pisahkan_penjelasan(teks: str) -> tuple[str, str]:
    """Kembalikan (batang_tubuh, penjelasan) dari satu hasil ekstraksi PDF."""
    teks = teks.replace("\r\n", "\n").replace("\r", "\n")
    cocok = _PENJELASAN.search(teks)
    if not cocok:
        return teks, ""
    return teks[: cocok.start()], teks[cocok.start() :]


def _terlihat_nomor_halaman(baris: str) -> bool:
    """Kenali baris nomor halaman yang angkanya ikut rusak oleh OCR."""
    if len(baris) > 25 or not any(c.isdigit() for c in baris):
        return False
    if "-" not in baris and "_" not in baris:
        return False
    if sum(c.islower() for c in baris) > 3:
        return False
    return True


def _header_halaman(baris: str) -> bool:
    """Kenali kepala halaman yang lolos dari pemeriksaan nomor halaman."""
    if re.match(r"^PRES\S*$", baris):
        return True
    if re.match(r"^RE[PF]\S*\s+.*INDO", baris):
        return True
    if re.match(r"^\d{4},\s*No\.\s*\d+", baris):
        return True
    return _terlihat_nomor_halaman(baris)


def _inti_baris(baris: str) -> str:
    """Rangkaian alfanumerik huruf kecil sebuah baris, untuk membandingkan catchword."""
    return re.sub(r"[^0-9a-z]", "", baris.lower())


def _buang_perkakas_halaman(teks: str) -> str:
    """Buang kepala halaman, footer, nomor halaman, dan catchword per halaman."""
    halaman_halaman: list[list[str]] = []
    for halaman in teks.split("\f"):
        baris = halaman.split("\n")
        # Buang baris SK No... yang menjadi footer semua halaman UU 27/2026.
        baris = [b for b in baris if not _FOOTER_SK.match(b)]

        # Catchword ada di ujung halaman, setelah footer dibuang. Isinya
        # duplikat kata pertama halaman berikutnya dan selalu berakhiran titik.
        non_kosong = [i for i, b in enumerate(baris) if b.strip()]
        if non_kosong:
            terakhir = non_kosong[-1]
            if _EKOR_CATCHWORD.search(baris[terakhir].strip()):
                baris[terakhir] = ""

        # Kepala halaman ada di awal halaman, sebelum nomor halaman. Buang
        # semua baris sampai nomor halaman bila ditemukan dalam lima baris
        # pertama; kalau tidak, buang pola kepala yang dikenali saja.
        non_kosong = [i for i, b in enumerate(baris) if b.strip()]
        kepala = non_kosong[:5]
        idx_nomor = next((i for i in kepala if _terlihat_nomor_halaman(baris[i].strip())), None)
        if idx_nomor is not None:
            for i in kepala:
                if i <= idx_nomor:
                    baris[i] = ""
        else:
            for i in kepala:
                if _header_halaman(baris[i].strip()):
                    baris[i] = ""
                else:
                    break
        halaman_halaman.append(baris)

    # Catchword yang titiknya hilang oleh OCR tidak tertangkap aturan di atas.
    # Baris terakhir halaman yang menjadi awalan baris pertama halaman
    # berikutnya adalah catchword; kalimat yang wajar hanya bersambung, tidak
    # mengulang awalannya. Baris berakhiran tanda hubung dilewati karena itu
    # kata terpotong yang wajar, bukan catchword.
    for i in range(len(halaman_halaman) - 1):
        kiri, kanan = halaman_halaman[i], halaman_halaman[i + 1]
        idx_kiri = next((j for j in range(len(kiri) - 1, -1, -1) if kiri[j].strip()), None)
        idx_kanan = next((j for j in range(len(kanan)) if kanan[j].strip()), None)
        if idx_kiri is None or idx_kanan is None or kiri[idx_kiri].rstrip().endswith("-"):
            continue
        # Bandingkan setelah normalisasi supaya "(71 Ketentuan" yang
        # sebenarnya "(7) Ketentuan" tetap cocok dengan catchword "(7) ...".
        inti = _inti_baris(normalisasi_teks(kiri[idx_kiri]))
        inti_kanan = _inti_baris(normalisasi_teks(kanan[idx_kanan]))
        if 4 <= len(inti) <= 100 and (inti_kanan == inti or inti_kanan.startswith(inti)):
            kiri[idx_kiri] = ""

    return "\n".join("\n".join(h) for h in halaman_halaman)


def _baris_berisi(teks: str) -> list[tuple[int, str]]:
    """Kembalikan daftar (indentasi, teks) untuk semua baris yang berisi."""
    hasil: list[tuple[int, str]] = []
    for baris in teks.split("\n"):
        isi = baris.strip()
        if isi:
            indentasi = len(baris) - len(baris.lstrip(" \t"))
            hasil.append((indentasi, isi))
    return hasil


def _cocok_heading(indentasi: int, baris: str) -> tuple[str, str, str | None] | None:
    """Kenali satu baris heading; kembalikan (jenis, nilai, sisa_teks)."""
    cocok_bab = _BAB.match(baris)
    if cocok_bab:
        return ("bab", cocok_bab.group(1).upper(), None)
    if _BAGIAN.match(baris):
        return ("bagian", baris, None)
    if _PARAGRAF.match(baris):
        return ("paragraf", baris, None)

    cocok = _PASAL.match(baris)
    if not cocok:
        return None
    nomor, suffix, sisa = cocok.group(1), cocok.group(2), cocok.group(3)
    suffix = suffix.upper()
    if suffix and suffix not in SUFFIX_SAH:
        return None

    sisa = (sisa or "").strip()
    # Baris "Pasal N" murni adalah heading bila cukup masuk ke dalam halaman.
    # Baris rujukan di tengah paragraf biasanya berindentasi kecil.
    if not sisa:
        if indentasi < 12:
            return None
        return ("pasal", nomor + suffix, None)
    # Heading yang teksnya menempel di baris yang sama (misalnya Pasal 3
    # PP 35/2021) hanya diterima bila jelas terpusat, bukan rujukan paragraf.
    if indentasi < 30 or sisa.startswith(("ayat ", "huruf ", ";", ",")):
        return None
    return ("pasal", nomor + suffix, sisa)


def _judul_setelah_heading(
    baris: list[tuple[int, str]], indeks: int, jenis: str
) -> tuple[str, int]:
    """Ambil judul yang mengikuti heading section dan kembalikan indeks lanjut."""
    if indeks >= len(baris):
        return "", indeks
    if _cocok_heading(*baris[indeks]) is not None:
        return "", indeks
    calon = baris[indeks][1]

    if jenis == "bab":
        # Judul BAB umumnya huruf kapital dan bisa lebih dari satu baris.
        bagian: list[str] = []
        while indeks < len(baris) and len(bagian) < 3:
            _, calon = baris[indeks]
            if _cocok_heading(*baris[indeks]) is not None:
                break
            huruf = [c for c in calon if c.isalpha()]
            if not huruf or sum(c.isupper() for c in huruf) / len(huruf) < 0.6:
                break
            bagian.append(calon)
            indeks += 1
        return " ".join(bagian), indeks

    # Untuk Bagian dan Paragraf, baris berikutnya adalah judul singkat kecuali
    # langsung disusul heading lain.
    return calon, indeks + 1


def _gabung_paragraf(baris_isi: list[str]) -> list[str]:
    """Gabungkan baris-baris pembungkus menjadi paragraf logis."""
    paragraf: list[str] = []
    sekarang = ""
    for baris in baris_isi:
        awal_ayat = bool(_AYAT_AWAL.match(baris))
        # "(1)" di awal baris yang melanjutkan frasa "pada ayat" adalah
        # rujukan yang terpotong pembungkus baris, bukan penanda ayat baru.
        if awal_ayat and re.search(r"\bayat$", sekarang.rstrip()):
            awal_ayat = False
        if awal_ayat or _ITEM_HURUF.match(baris) or _ITEM_ANGKA.match(baris):
            if sekarang:
                paragraf.append(sekarang.strip())
            sekarang = baris
            continue
        if not sekarang:
            sekarang = baris
        elif sekarang.endswith("-") or re.match(r"^[,.;:)]", baris):
            sekarang += baris
        else:
            sekarang += " " + baris
    if sekarang:
        paragraf.append(sekarang.strip())
    return paragraf


def _susun_ayat(paragraf: list[str]) -> tuple[Ayat, ...]:
    """Pisahkan paragraf yang diawali penanda (N) menjadi daftar ayat."""
    nomor: list[int] = []
    isi: list[str] = []
    for p in paragraf:
        cocok = _AYAT_AWAL.match(p)
        if cocok:
            nomor.append(int(cocok.group(1)))
            isi.append(cocok.group(2).strip())
        elif nomor:
            isi[-1] = f"{isi[-1]}\n{p}"
    return tuple(Ayat(nomor=n, teks=t) for n, t in zip(nomor, isi, strict=True))


def _buat_pasal(nomor: str, bab: str | None, bagian: str | None, baris_isi: list[str]) -> Pasal:
    paragraf = _gabung_paragraf(baris_isi)
    return Pasal(
        nomor=nomor,
        bab=bab,
        bagian=bagian,
        teks="\n".join(paragraf),
        ayat=_susun_ayat(paragraf),
    )


def pecah_dokumen(teks: str) -> list[Pasal]:
    """Pecah hasil ekstraksi satu PDF menjadi daftar pasal batang tubuh."""
    batang_tubuh, _ = pisahkan_penjelasan(teks)
    bersih = _buang_perkakas_halaman(batang_tubuh)
    bersih = normalisasi_teks(bersih)
    tutup = _RUMUS_PENGUNDANGAN.search(bersih)
    if tutup:
        bersih = bersih[: tutup.start()]
    baris = _baris_berisi(bersih)

    # Lewati bagian menimbang/mengingat/menetapkan. Batang tubuh mulai di
    # BAB I; bila dokumen tidak memakai BAB, mulai dari heading pasal pertama.
    mulai = 0
    for i, (_, isi) in enumerate(baris):
        if re.match(r"^BAB[ \t]+I$", isi):
            mulai = i
            break
    else:
        for i, (_, _isi) in enumerate(baris):
            heading = _cocok_heading(*baris[i])
            if heading and heading[0] == "pasal":
                mulai = i
                break

    pasal_hasil: list[Pasal] = []
    bab: str | None = None
    bagian: str | None = None
    nomor_aktif: str | None = None
    isi_aktif: list[str] = []

    def tutup_pasal() -> None:
        nonlocal nomor_aktif, isi_aktif
        if nomor_aktif is not None:
            pasal_hasil.append(_buat_pasal(nomor_aktif, bab, bagian, isi_aktif))
        nomor_aktif = None
        isi_aktif = []

    i = mulai
    while i < len(baris):
        indentasi, isi = baris[i]
        heading = _cocok_heading(indentasi, isi)
        if heading is None:
            if nomor_aktif is not None:
                isi_aktif.append(isi)
            i += 1
            continue

        jenis, nilai, sisa = heading
        tutup_pasal()
        if jenis == "pasal":
            nomor_aktif = nilai
            isi_aktif = []
            if sisa:
                isi_aktif.append(sisa)
            i += 1
            continue

        judul, i = _judul_setelah_heading(baris, i + 1, jenis)
        if jenis == "bab":
            bab = f"BAB {nilai}" + (f" {judul}" if judul else "")
            bagian = None
        elif jenis == "bagian":
            bagian = f"{nilai}" + (f" {judul}" if judul else "")
        # Paragraf tidak punya kolom sendiri di skema; judulnya dilewati.

    tutup_pasal()
    return pasal_hasil


_RUJUKAN = re.compile(
    r"\bPasal[ \t]+(\d{1,3}[A-Za-z]?)"
    r"(?:[ \t]+ayat[ \t]+\((\d+)\))?"
    r"(?:[ \t]+huruf[ \t]+([a-z]))?"
)


def ekstrak_rujukan(teks: str) -> list[Rujukan]:
    """Ambil rujukan pasal dari teks yang sudah dinormalisasi, tanpa duplikat."""
    teks = normalisasi_teks(teks)
    hasil: list[Rujukan] = []
    terlihat: set[tuple[str, int | None, str | None]] = set()
    for cocok in _RUJUKAN.finditer(teks):
        nomor = cocok.group(1)
        if nomor[-1].isalpha():
            nomor = nomor[:-1] + nomor[-1].upper()
            if nomor[-1] not in SUFFIX_SAH:
                continue
        ayat = int(cocok.group(2)) if cocok.group(2) else None
        huruf = cocok.group(3)
        kunci = (nomor, ayat, huruf)
        if kunci in terlihat:
            continue
        terlihat.add(kunci)
        hasil.append(Rujukan(nomor_pasal=nomor, nomor_ayat=ayat, huruf=huruf))
    return hasil
