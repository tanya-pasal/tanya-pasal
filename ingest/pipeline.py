"""Entry point pipeline ingest: PDF -> PostgreSQL + Qdrant.

Dijalankan lewat ``make ingest`` (``uv run python -m ingest.pipeline``).
Pipeline bersifat idempoten: peraturan, relasi, pasal, dan titik Qdrant
di-upsert dengan kunci tetap sehingga menjalankan ulang dokumen yang sama
tidak membuat data ganda.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

from ingest.config import Konfigurasi, muat_file_env
from ingest.dokumen import parse_dokumen
from ingest.ekstrak import ekstrak_pdf
from ingest.embedding import EmbeddingClient
from ingest.manifest import baca_manifest
from ingest.model import RencanaIngest
from ingest.relasi import RELASI_PERATURAN
from ingest.rujukan import lengkapi_rujukan
from ingest.simpan import simpan_postgres
from ingest.status import materialisasikan_status
from ingest.vektor import tulis_vektor

ROOT = Path(__file__).resolve().parent.parent


def bangun_rencana(
    manifest_path: Path = ROOT / "data" / "manifest.csv",
    raw_dir: Path = ROOT / "data" / "raw",
    extractor: Callable[[Path], str] = ekstrak_pdf,
) -> RencanaIngest:
    """Baca semua PDF sesuai manifest dan hasilkan rencana ingest lengkap."""
    peraturan = baca_manifest(manifest_path)
    chunk = []
    for p in peraturan:
        pdf = raw_dir / f"{p.id}.pdf"
        teks = extractor(pdf)
        chunk.extend(parse_dokumen(p, teks))

    chunk = materialisasikan_status(chunk, peraturan, RELASI_PERATURAN)
    chunk = lengkapi_rujukan(chunk)
    return RencanaIngest(
        peraturan=tuple(peraturan),
        chunk=tuple(chunk),
        relasi=RELASI_PERATURAN,
    )


def _tulis_postgres(konfigurasi: Konfigurasi, rencana: RencanaIngest) -> tuple[int, int, int]:
    import psycopg

    with psycopg.connect(konfigurasi.database_url) as conn:
        with conn.transaction():
            return simpan_postgres(conn, rencana.peraturan, rencana.chunk, rencana.relasi)


def _tulis_qdrant(
    konfigurasi: Konfigurasi,
    rencana: RencanaIngest,
    embedding: list[list[float]],
) -> int:
    from qdrant_client import QdrantClient

    peta_peraturan = {p.id: p for p in rencana.peraturan}
    klien = QdrantClient(
        url=konfigurasi.qdrant_url,
        api_key=konfigurasi.qdrant_api_key,
    )
    try:
        return tulis_vektor(
            klien,
            konfigurasi.qdrant_collection,
            konfigurasi.embedding_dim,
            rencana.chunk,
            embedding,
            peta_peraturan,
        )
    finally:
        klien.close()


def jalankan_ingest(konfigurasi: Konfigurasi, rencana: RencanaIngest) -> dict[str, int]:
    """Embedding, lalu upsert ke PostgreSQL dan Qdrant."""
    teks = [c.teks for c in rencana.chunk]
    with EmbeddingClient(
        konfigurasi.embedding_url,
        konfigurasi.embedding_dim,
        konfigurasi.embedding_timeout,
    ) as klien_embedding:
        embedding = klien_embedding.embed(teks)

    jumlah_peraturan, jumlah_pasal, jumlah_relasi = _tulis_postgres(konfigurasi, rencana)
    jumlah_titik = _tulis_qdrant(konfigurasi, rencana, embedding)
    return {
        "peraturan": jumlah_peraturan,
        "relasi": jumlah_relasi,
        "pasal": jumlah_pasal,
        "vektor": jumlah_titik,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "data" / "manifest.csv",
        help="lokasi manifest korpus",
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=ROOT / "data" / "raw",
        help="direktori PDF bernama <id>.pdf",
    )
    argumen = parser.parse_args(argv)

    try:
        muat_file_env(ROOT / ".env")
        konfigurasi = Konfigurasi.dari_env()
        rencana = bangun_rencana(argumen.manifest, argumen.raw_dir)
        ringkasan = jalankan_ingest(konfigurasi, rencana)
    except Exception as exc:  # noqa: BLE001 - CLI harus gagal dengan pesan jelas
        raise SystemExit(f"GAGAL: {exc}") from exc

    print(
        "ingest selesai: "
        f"{ringkasan['peraturan']} peraturan, "
        f"{ringkasan['relasi']} relasi, "
        f"{ringkasan['pasal']} pasal, "
        f"{ringkasan['vektor']} vektor"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
