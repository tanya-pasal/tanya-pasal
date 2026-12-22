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

__all__ = [
    "BADAN_SAH",
    "SUFFIX_SAH",
    "Ayat",
    "Pasal",
    "RincianPasalId",
    "Rujukan",
    "bentuk_pasal_id",
    "ekstrak_rujukan",
    "normalisasi_teks",
    "pecah_dokumen",
    "pisahkan_penjelasan",
    "urai_pasal_id",
    "validasi_pasal_id",
]
