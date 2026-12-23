"""Model data untuk pipeline ingest.

Tipe di sini sengaja bisu terhadap PostgreSQL, Qdrant, dan HTTP supaya
pemetaan dokumen serta materialisasi status bisa diuji tanpa layanan luar.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

STATUS_PERATURAN = frozenset({"berlaku", "berlaku_bersyarat", "dicabut", "dicabut_sebagian"})
STATUS_PASAL = frozenset({"berlaku", "berlaku_bersyarat", "dicabut"})
JENIS_PERATURAN = frozenset({"UU", "Perppu", "PP", "Perpres", "Permenaker"})


@dataclass(frozen=True)
class Peraturan:
    """Satu baris tabel ``peraturan``, bersumber dari ``data/manifest.csv``."""

    id: str
    jenis: str
    nomor: int
    tahun: int
    judul: str
    status: str
    tanggal_diundangkan: date
    sumber_ln: str
    url_sumber: str


@dataclass(frozen=True)
class ChunkPasal:
    """Satu chunk yang akan masuk tabel ``pasal`` dan koleksi Qdrant."""

    id: str
    peraturan_id: str
    induk_id: str | None
    bab: str | None
    bagian: str | None
    nomor_pasal: str
    nomor_ayat: int | None
    huruf: str | None
    teks: str
    status: str = ""
    dirujuk: tuple[str, ...] = ()
    # Hanya untuk resolusi rujukan di memori; tidak disimpan ke database.
    peraturan_rujukan: str | None = None


@dataclass(frozen=True)
class RelasiPeraturan:
    """Satu baris tabel ``relasi_peraturan``."""

    sumber_id: str
    target_id: str
    jenis: str
    pasal_terdampak: tuple[str, ...] = ()
    catatan: str | None = None


@dataclass(frozen=True)
class RencanaIngest:
    """Hasil lengkap parsing semua dokumen sebelum menyentuh layanan luar."""

    peraturan: tuple[Peraturan, ...]
    chunk: tuple[ChunkPasal, ...]
    relasi: tuple[RelasiPeraturan, ...]
