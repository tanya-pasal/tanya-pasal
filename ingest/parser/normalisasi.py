"""Normalisasi teks hasil ekstraksi PDF sebelum parsing dan pembentukan pasal_id.

Dua dari empat dokumen korpus adalah hasil pindai yang di-OCR, sehingga teksnya
membawa galat pengenalan huruf yang berulang: angka 0 jadi O, angka 1 jadi l
atau I, angka 7 jadi T, tanda tutup kurung ayat jadi angka 1, dan kata "Pasal"
ikut rusak. Normalisasi di sini hanya memperbaiki pola-pola itu; ia tidak
mengarang atau melengkapi isi pasal.
"""

from __future__ import annotations

import re

# Huruf yang di OCR sering terbaca sebagai angka di dalam deret angka.
_KONFUSI_ANGKA = str.maketrans(
    {
        "O": "0",
        "o": "0",
        "l": "1",
        "L": "1",
        "T": "7",
    }
)

# Daftar putih suffix pasal yang dipakai korpus. Huruf di luar daftar ini tidak
# dianggap suffix, sehingga "16O" tetap menjadi pasal 160, bukan pasal 16O.
SUFFIX_SAH = frozenset("ABCDEFGHIJ")

# "Pasal" yang terbaca sebagai PasaJ, Pasd, PaseJ, PasaT, Pasa1, dst., termasuk
# yang menempel langsung dengan nomornya ("Pasal226", "Pasa1222").
_KATA_PASAL = re.compile(r"\b(?:Pasal|Pasa[1lIJT7]|Pasd|Pase[Jj])[ \t]*(?=[0-9OoIlLTJ])")
_KATA_PASAL_REPLACEMENT = "Pasal "

# Token angka setelah kata kunci hukum yang angkanya mungkin tercemar OCR.
_KATA_KUNCI_ANGKA = re.compile(
    r"(?P<awal>\b(?:Pasal|ayat|Ayat|Tahun|tahun|Nomor|nomor|huruf|Huruf)[ \t]+)"
    r"(?P<token>[0-9OolLT]{1,4}[A-Za-z]?)(?![A-Za-z0-9])"
)

# Deret angka yang terpecah spasi, misalnya "Pasal 1 1" -> "Pasal 11" dan
# "Pasal 11 1" (hasil perbaikan "1l 1") -> "Pasal 111".
_PASAL_ANGKA_TERPISAH = re.compile(
    r"\bPasal[ \t]+(\d{1,2})[ \t]+(\d)(?=[ \t]*(?:[.,;)]|$))", re.MULTILINE
)

# Penanda ayat yang rusak: l2l -> (2), l2t -> (2), l4l -> (4), l7l -> (7).
_AYAT_L = re.compile(r"(?<![A-Za-z0-9])l([0-9Ool])[lItT](?![A-Za-z0-9])")

# Bentuk "ayat (21" atau "(21" di awal baris: tanda ")" terbaca "1".
# "(2t"/"(7t" adalah bentuk lain tanda ")" yang terbaca t.
# "ayat (211," muncul sekali sebagai "(2),".
_AYAT_TUTUP_JADI_SATU = re.compile(r"\(([1-9])[1tT](?=[ \t,.;:]|$)")
_AYAT_GANDA_SEBELAS = re.compile(r"\(([1-9])11(?=[ \t,.;:]|$)")
# "(s)" di awal baris adalah ayat (5); "(U" di awal baris adalah ayat (1).
_AYAT_KURUNG_S = re.compile(r"^[ \t]*\(s\)(?=[ \t])", re.MULTILINE)
_AYAT_KURUNG_U = re.compile(r"^[ \t]*\(U(?=[ \t])", re.MULTILINE)

# Spasi dan huruf pengganti di dalam tanda kurung ayat: "( 1)" -> "(1)",
# "(l)" -> "(1)", "(i)" -> "(1)".
_AYAT_KURUNG_SPASI = re.compile(r"\([ \t]*(\d+)[ \t]*\)")
_AYAT_HURUF_L = re.compile(r"\([lIi]\)")

# Penanda ayat tanpa kurung buka / dengan kurung tutup jadi huruf l.
_AYAT_TANPA_KURUNG_BUKA = re.compile(r"^[ \t]*(\d+)\)[ \t]+", re.MULTILINE)
_AYAT_TANPA_KURUNG_TUTUP = re.compile(r"^[ \t]*(\d+)l[ \t]+", re.MULTILINE)

# Kata yang ikut rusak karena OCR.
_DA1AM = re.compile(r"\bDa1am\b")
_BAGRAN = re.compile(r"\bBagran\b")
_BOGIAN = re.compile(r"\bBogian\b")
_BAGIANMENEMPEL = re.compile(r"\bBagian([A-Z][a-z]+)")
_PARAGRAL = re.compile(r"\bParagral\b")
_PARAGRAF_MENEMPEL = re.compile(r"\bParagraf(?=[0-9])")
# Tanda baca nyasar di depan heading, misalnya ". Pasal 237" di UU 27/2026.
_TANDA_DEPAN_PASAL = re.compile(r"^([ \t]*)[.,·•]+[ \t]+(?=Pasal[ \t])", re.MULTILINE)


def _perbaiki_token(token: str) -> str:
    """Terjemahkan huruf mirip angka di bagian angka token, sisakan suffix sah."""
    if len(token) >= 2 and token[-1] in SUFFIX_SAH:
        inti, suffix = token[:-1], token[-1]
        # Hanya anggap suffix bila bagian depannya memang berupa angka/konfusi
        # angka, bukan huruf biasa.
        if re.fullmatch(r"[0-9OolLT]+", inti):
            return inti.translate(_KONFUSI_ANGKA) + suffix
    return token.translate(_KONFUSI_ANGKA)


def _ganti_token(match: re.Match[str]) -> str:
    return match.group("awal") + _perbaiki_token(match.group("token"))


def normalisasi_teks(teks: str) -> str:
    """Perbaiki galat OCR yang berulang pada teks hasil ekstraksi PDF.

    Fungsi ini murni deterministik dan idempoten untuk pola yang ditangani:
    masukan yang sudah bersih tidak berubah bentuknya (selain spasi ganda di
    beberapa tempat yang tidak bermakna).
    """
    teks = teks.replace("\r\n", "\n").replace("\r", "\n")

    # 1. Penanda ayat yang tanda kurungnya rusak lebih dulu, supaya "ayat l2l"
    #    tidak sempat ditafsirkan sebagai angka 121.
    teks = _AYAT_L.sub(
        lambda m: f"({m.group(1).translate(_KONFUSI_ANGKA)})",
        teks,
    )
    teks = _AYAT_GANDA_SEBELAS.sub(r"(\1)", teks)
    teks = _AYAT_TUTUP_JADI_SATU.sub(r"(\1)", teks)
    teks = _AYAT_KURUNG_S.sub("(5)", teks)
    teks = _AYAT_KURUNG_U.sub("(1)", teks)
    teks = _AYAT_KURUNG_SPASI.sub(r"(\1)", teks)
    teks = _AYAT_HURUF_L.sub("(1)", teks)
    teks = _AYAT_TANPA_KURUNG_BUKA.sub(r"(\1) ", teks)
    teks = _AYAT_TANPA_KURUNG_TUTUP.sub(r"(\1) ", teks)

    # 2. Kata rusak yang terdokumentasi di AGENTS.md.
    teks = _DA1AM.sub("Dalam", teks)
    teks = _BAGRAN.sub("Bagian", teks)
    teks = _BOGIAN.sub("Bagian", teks)
    teks = _BAGIANMENEMPEL.sub(r"Bagian \1", teks)
    teks = _PARAGRAL.sub("Paragraf", teks)
    teks = _PARAGRAF_MENEMPEL.sub("Paragraf ", teks)

    # 3. Kata "Pasal" yang rusak atau menempel ke nomornya.
    teks = _TANDA_DEPAN_PASAL.sub(r"\1", teks)
    teks = _KATA_PASAL.sub(_KATA_PASAL_REPLACEMENT, teks)

    # 4. Deret angka yang tercemar OCR di konteks rujukan hukum.
    teks = _KATA_KUNCI_ANGKA.sub(_ganti_token, teks)
    teks = _PASAL_ANGKA_TERPISAH.sub(r"Pasal \1\2", teks)

    return teks
