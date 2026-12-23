"""Penulisan vektor chunk ke koleksi Qdrant ``pasal``."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence

from qdrant_client import QdrantClient, models

from ingest.model import ChunkPasal, Peraturan

UKURAN_BATCH_UPSERT = 128
_NAMESPACE_TITIK = uuid.UUID("6b1f6d1e-2f2a-5c5d-9a3e-7d6c9f0a1b2c")


def id_titik(pasal_id: str) -> uuid.UUID:
    """UUID deterministik untuk satu ``pasal_id``, sehingga upsert idempoten."""
    return uuid.uuid5(_NAMESPACE_TITIK, pasal_id)


def payload_chunk(chunk: ChunkPasal, peraturan: Mapping[str, Peraturan]) -> dict[str, object]:
    """Payload yang disimpan bersama vektor di Qdrant."""
    p = peraturan[chunk.peraturan_id]
    return {
        "pasal_id": chunk.id,
        "peraturan_id": chunk.peraturan_id,
        "status": chunk.status,
        "tahun": p.tahun,
    }


def pastikan_koleksi(client: QdrantClient, nama: str, dimensi: int) -> None:
    """Buat koleksi cosine bila belum ada."""
    if client.collection_exists(nama):
        return
    client.create_collection(
        collection_name=nama,
        vectors_config=models.VectorParams(size=dimensi, distance=models.Distance.COSINE),
    )


def tulis_vektor(
    client: QdrantClient,
    nama_koleksi: str,
    dimensi: int,
    chunk: Sequence[ChunkPasal],
    embedding: Sequence[Sequence[float]],
    peraturan: Mapping[str, Peraturan],
) -> int:
    """Upsert vektor dan payload semua chunk; kembalikan jumlah titik ditulis."""
    if len(chunk) != len(embedding):
        raise ValueError(
            f"jumlah chunk {len(chunk)} tidak sama dengan jumlah embedding {len(embedding)}"
        )
    pastikan_koleksi(client, nama_koleksi, dimensi)
    titik = [
        models.PointStruct(
            id=id_titik(c.id),
            vector=[float(x) for x in vec],
            payload=payload_chunk(c, peraturan),
        )
        for c, vec in zip(chunk, embedding, strict=True)
    ]
    for mulai in range(0, len(titik), UKURAN_BATCH_UPSERT):
        client.upsert(
            collection_name=nama_koleksi,
            points=titik[mulai : mulai + UKURAN_BATCH_UPSERT],
            wait=True,
        )
    return len(titik)
