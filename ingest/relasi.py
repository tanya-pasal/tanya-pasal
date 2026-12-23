"""Benih tabel ``relasi_peraturan``.

Isinya disalin dari blok STATUS PERATURAN pada halaman detail BPK dan dari
dasar hukum di batang tubuh UU 27/2026 (Pasal 311). Hanya relasi yang
menyentuh korpus yang dicatat; jumlahnya kecil dan sengaja eksplisit supaya
tidak perlu diekstrak otomatis dari PDF.
"""

from __future__ import annotations

from ingest.model import RelasiPeraturan

RELASI_PERATURAN: tuple[RelasiPeraturan, ...] = (
    RelasiPeraturan(
        sumber_id="uu-27-2026",
        target_id="uu-13-2003",
        jenis="mencabut",
        pasal_terdampak=(),
        catatan="Pasal 311 huruf a UU 27/2026: dicabut dan dinyatakan tidak berlaku.",
    ),
    RelasiPeraturan(
        sumber_id="uu-27-2026",
        target_id="uu-6-2023",
        jenis="mencabut",
        pasal_terdampak=(
            "uu-6-2023-lmp-p80-ha",
            "uu-6-2023-lmp-p81",
        ),
        catatan=(
            "Pasal 311 huruf b UU 27/2026: Bab IV Bagian Kesatu Pasal 80 huruf a "
            "dan Bagian Kedua Pasal 81 Lampiran UU 6/2023 dicabut."
        ),
    ),
    RelasiPeraturan(
        sumber_id="uu-6-2023",
        target_id="uu-13-2003",
        jenis="mengubah",
        pasal_terdampak=(),
        catatan="Pasal 80 huruf a dan Pasal 81 Lampiran UU 6/2023 mengubah UU 13/2003.",
    ),
)
