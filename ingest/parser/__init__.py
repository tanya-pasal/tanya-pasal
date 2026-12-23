"""Parser dokumen peraturan: normalisasi teks dan pemecahan pasal/ayat."""

from ingest.parser.normalisasi import SUFFIX_SAH, normalisasi_teks
from ingest.parser.pasal_id import (
    BADAN_SAH,
    RincianPasalId,
    bentuk_pasal_id,
    urai_pasal_id,
    validasi_pasal_id,
)
from ingest.parser.pemecah import (
    Ayat,
    Pasal,
    Rujukan,
    ekstrak_rujukan,
    pecah_dokumen,
    pisahkan_penjelasan,
)
from ingest.parser.perubahan import (
    ItemPerubahan,
    KlasterKetenagakerjaan,
    pecah_klaster_ketenagakerjaan,
    potong_klaster_ketenagakerjaan,
)

__all__ = [
    "BADAN_SAH",
    "SUFFIX_SAH",
    "Ayat",
    "ItemPerubahan",
    "KlasterKetenagakerjaan",
    "Pasal",
    "RincianPasalId",
    "Rujukan",
    "bentuk_pasal_id",
    "ekstrak_rujukan",
    "normalisasi_teks",
    "pecah_dokumen",
    "pecah_klaster_ketenagakerjaan",
    "pisahkan_penjelasan",
    "potong_klaster_ketenagakerjaan",
    "urai_pasal_id",
    "validasi_pasal_id",
]
