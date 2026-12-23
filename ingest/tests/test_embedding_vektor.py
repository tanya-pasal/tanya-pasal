"""Test klien embedding HTTP, konfigurasi, dan penulisan Qdrant."""

from __future__ import annotations

import json
import os
import uuid
from datetime import date
from pathlib import Path

import httpx
import pytest
from qdrant_client import models

from ingest.config import Konfigurasi, muat_file_env
from ingest.embedding import EmbeddingClient
from ingest.model import ChunkPasal, Peraturan
from ingest.vektor import id_titik, payload_chunk, tulis_vektor


def _client_embed(
    handler: httpx.MockTransport, *, dimensi: int = 3, ukuran_batch: int = 2
) -> EmbeddingClient:
    http = httpx.Client(transport=handler)
    return EmbeddingClient(
        "http://embedding.test/embed",
        dimensi,
        10.0,
        ukuran_batch=ukuran_batch,
        client=http,
    )


def test_embedding_batch_dan_urutan() -> None:
    permintaan: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://embedding.test/embed"
        body = json.loads(request.content)
        permintaan.append(body)
        teks = body["texts"]
        return httpx.Response(
            200,
            json={"embeddings": [[float(len(t)), 0.5, 1.0] for t in teks]},
        )

    klien = _client_embed(httpx.MockTransport(handler), dimensi=3, ukuran_batch=2)
    hasil = klien.embed(["a", "bb", "ccc"])
    assert permintaan == [{"texts": ["a", "bb"]}, {"texts": ["ccc"]}]
    assert hasil == [[1.0, 0.5, 1.0], [2.0, 0.5, 1.0], [3.0, 0.5, 1.0]]


@pytest.mark.parametrize(
    ("status", "body", "pesan"),
    [
        (200, {"embeddings": [[1.0, 2.0]]}, "berdimensi 2"),
        (200, {"embeddings": []}, "jumlah embedding"),
        (200, {"data": [[1.0, 2.0, 3.0]]}, "embeddings"),
        (200, {"embeddings": [[1.0, "x", 3.0]]}, "bukan angka"),
        (500, {"error": "meledak"}, "HTTP 500"),
    ],
)
def test_embedding_respons_tidak_sah(status: int, body: dict[str, object], pesan: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    klien = _client_embed(httpx.MockTransport(handler), dimensi=3, ukuran_batch=5)
    with pytest.raises(RuntimeError, match=pesan):
        klien.embed(["satu"])


def test_embedding_gagal_koneksi() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("ditolak", request=request)

    klien = _client_embed(httpx.MockTransport(handler), dimensi=3)
    with pytest.raises(RuntimeError, match="menghubungi"):
        klien.embed(["satu"])


def test_embedding_daftar_kosong_tanpa_request() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("tidak boleh memanggil HTTP")

    klien = _client_embed(httpx.MockTransport(handler))
    assert klien.embed([]) == []


def test_konfigurasi_default_dan_parsing_durasi(monkeypatch: pytest.MonkeyPatch) -> None:
    for kunci in (
        "DATABASE_URL",
        "QDRANT_URL",
        "QDRANT_API_KEY",
        "QDRANT_COLLECTION",
        "EMBEDDING_URL",
        "EMBEDDING_DIM",
        "EMBEDDING_TIMEOUT",
    ):
        monkeypatch.delenv(kunci, raising=False)
    konf = Konfigurasi.dari_env()
    assert konf.qdrant_collection == "pasal"
    assert konf.embedding_dim == 1024
    assert konf.embedding_timeout == 90.0
    assert konf.qdrant_api_key is None

    monkeypatch.setenv("EMBEDDING_TIMEOUT", "1500ms")
    monkeypatch.setenv("QDRANT_API_KEY", "rahasia")
    monkeypatch.setenv("EMBEDDING_DIM", "3")
    konf = Konfigurasi.dari_env()
    assert konf.embedding_timeout == 1.5
    assert konf.qdrant_api_key == "rahasia"
    assert konf.embedding_dim == 3

    monkeypatch.setenv("EMBEDDING_DIM", "nol")
    with pytest.raises(ValueError, match="EMBEDDING_DIM"):
        Konfigurasi.dari_env()


def test_muat_file_env_tanpa_menimpa_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / ".env"
    path.write_text(
        "# komentar\nexport TEST_A='dari_file'\nTEST_B=\"dua\"\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TEST_A", "dari_env")
    monkeypatch.delenv("TEST_B", raising=False)
    muat_file_env(path)
    assert os.environ["TEST_A"] == "dari_env"
    assert os.environ["TEST_B"] == "dua"


def _chunk(pasal_id: str, *, status: str = "berlaku") -> ChunkPasal:
    return ChunkPasal(
        id=pasal_id,
        peraturan_id="uu-27-2026",
        induk_id=None,
        bab=None,
        bagian=None,
        nomor_pasal="156",
        nomor_ayat=None,
        huruf=None,
        teks="isi",
        status=status,
    )


def _peraturan_map() -> dict[str, Peraturan]:
    return {
        "uu-27-2026": Peraturan(
            id="uu-27-2026",
            jenis="UU",
            nomor=27,
            tahun=2026,
            judul="Judul",
            status="berlaku",
            tanggal_diundangkan=date(2026, 10, 28),
            sumber_ln="LN",
            url_sumber="https://contoh",
        )
    }


class _FakeQdrant:
    def __init__(self) -> None:
        self.dibuat: list[tuple[str, models.VectorParams]] = []
        self.di_upsert: list[tuple[str, list[models.PointStruct], bool]] = []
        self.ada = False

    def collection_exists(self, nama: str) -> bool:
        return self.ada

    def create_collection(self, collection_name: str, vectors_config: models.VectorParams) -> bool:
        self.dibuat.append((collection_name, vectors_config))
        self.ada = True
        return True

    def upsert(
        self,
        collection_name: str,
        points: list[models.PointStruct],
        wait: bool = True,
    ) -> None:
        self.di_upsert.append((collection_name, points, wait))


def test_tulis_vektor_membuat_koleksi_dan_upsert_idempoten() -> None:
    klien = _FakeQdrant()
    chunk = [_chunk("uu-27-2026-p156-a2", status="dicabut"), _chunk("uu-27-2026-p157")]
    embedding = [[0.1, 0.2], [0.3, 0.4]]
    jumlah = tulis_vektor(klien, "pasal", 2, chunk, embedding, _peraturan_map())
    assert jumlah == 2
    assert len(klien.dibuat) == 1
    nama, params = klien.dibuat[0]
    assert nama == "pasal"
    assert params.size == 2
    assert params.distance == models.Distance.COSINE

    _, titik, wait = klien.di_upsert[0]
    assert wait is True
    assert [p.id for p in titik] == [id_titik(c.id) for c in chunk]
    assert isinstance(id_titik("uu-27-2026-p156-a2"), uuid.UUID)
    assert id_titik("uu-27-2026-p156-a2") == id_titik("uu-27-2026-p156-a2")
    assert titik[0].payload == {
        "pasal_id": "uu-27-2026-p156-a2",
        "peraturan_id": "uu-27-2026",
        "status": "dicabut",
        "tahun": 2026,
    }

    # Upsert ulang memakai UUID yang sama sehingga titik tidak bertambah.
    tulis_vektor(klien, "pasal", 2, chunk, embedding, _peraturan_map())
    assert [p.id for p in klien.di_upsert[1][1]] == [p.id for p in titik]
    assert len(klien.dibuat) == 1


def test_tulis_vektor_menolak_jumlah_tidak_cocok() -> None:
    klien = _FakeQdrant()
    with pytest.raises(ValueError, match="tidak sama"):
        tulis_vektor(klien, "pasal", 2, [_chunk("uu-27-2026-p1")], [], _peraturan_map())


def test_payload_chunk() -> None:
    c = _chunk("uu-27-2026-p156-a2", status="berlaku_bersyarat")
    assert payload_chunk(c, _peraturan_map())["status"] == "berlaku_bersyarat"
