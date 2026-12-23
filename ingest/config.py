"""Konfigurasi pipeline ingest dari environment variable (dan file .env)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

_BARIS_ENV = re.compile(r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*(.*)$")
_DURASI = re.compile(r"^([0-9]+(?:\.[0-9]+)?)(ms|s|m)?$")


def muat_file_env(path: Path) -> None:
    """Muat pasangan KEY=VALUE dari file .env tanpa menimpa env yang sudah ada."""
    if not path.exists():
        return
    for baris in path.read_text(encoding="utf-8").splitlines():
        isi = baris.strip()
        if not isi or isi.startswith("#"):
            continue
        cocok = _BARIS_ENV.match(baris)
        if not cocok:
            continue
        kunci, nilai = cocok.group(1), cocok.group(2).strip()
        if len(nilai) >= 2 and nilai[0] == nilai[-1] and nilai[0] in ("'", '"'):
            nilai = nilai[1:-1]
        if kunci not in os.environ:
            os.environ[kunci] = nilai


def _durasi_detik(nilai: str) -> float:
    cocok = _DURASI.fullmatch(nilai.strip())
    if not cocok:
        raise ValueError(f"format durasi tidak sah: {nilai!r}")
    angka = float(cocok.group(1))
    satuan = cocok.group(2) or "s"
    if satuan == "ms":
        return angka / 1000.0
    if satuan == "m":
        return angka * 60.0
    return angka


@dataclass(frozen=True)
class Konfigurasi:
    database_url: str
    qdrant_url: str
    qdrant_api_key: str | None
    qdrant_collection: str
    embedding_url: str
    embedding_dim: int
    embedding_timeout: float

    @classmethod
    def dari_env(cls) -> Konfigurasi:
        database_url = os.environ.get(
            "DATABASE_URL",
            "postgres://tanyapasal:tanyapasal@localhost:5432/tanyapasal?sslmode=disable",
        ).strip()
        qdrant_url = os.environ.get("QDRANT_URL", "http://localhost:6333").strip()
        qdrant_api_key = os.environ.get("QDRANT_API_KEY", "").strip() or None
        collection = os.environ.get("QDRANT_COLLECTION", "pasal").strip() or "pasal"
        embedding_url = os.environ.get("EMBEDDING_URL", "http://localhost:8080/embed").strip()
        try:
            embedding_dim = int(os.environ.get("EMBEDDING_DIM", "1024"))
        except ValueError as exc:
            raise ValueError("EMBEDDING_DIM harus bilangan bulat positif") from exc
        if embedding_dim <= 0:
            raise ValueError("EMBEDDING_DIM harus bilangan bulat positif")
        embedding_timeout = _durasi_detik(os.environ.get("EMBEDDING_TIMEOUT", "90s"))
        if not database_url or not qdrant_url or not embedding_url:
            raise ValueError("DATABASE_URL, QDRANT_URL, dan EMBEDDING_URL tidak boleh kosong")
        return cls(
            database_url=database_url,
            qdrant_url=qdrant_url,
            qdrant_api_key=qdrant_api_key,
            qdrant_collection=collection,
            embedding_url=embedding_url,
            embedding_dim=embedding_dim,
            embedding_timeout=embedding_timeout,
        )
