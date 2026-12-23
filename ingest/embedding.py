"""Klien HTTP untuk server embedding bge-m3 (dense head).

Kontrak endpoint ``EMBEDDING_URL`` sengaja sederhana dan sama dengan yang
dipakai backend Go nanti:

    POST {"texts": ["...", ...]}
    200  {"embeddings": [[...1024 angka...], ...]}

Urutan dan jumlah vektor harus sama dengan urutan dan jumlah teks masukan.
"""

from __future__ import annotations

import httpx

UKURAN_BATCH = 32


class EmbeddingClient:
    """Panggil endpoint embedding secara batch."""

    def __init__(
        self,
        url: str,
        dimensi: int,
        timeout: float,
        *,
        ukuran_batch: int = UKURAN_BATCH,
        client: httpx.Client | None = None,
    ) -> None:
        if dimensi <= 0:
            raise ValueError("dimensi embedding harus positif")
        if ukuran_batch <= 0:
            raise ValueError("ukuran batch harus positif")
        self.url = url
        self.dimensi = dimensi
        self._ukuran_batch = ukuran_batch
        self._client = client or httpx.Client(timeout=timeout)
        self._milik_sendiri = client is None

    def tutup(self) -> None:
        if self._milik_sendiri:
            self._client.close()

    def __enter__(self) -> EmbeddingClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.tutup()

    def _embed_batch(self, teks: list[str]) -> list[list[float]]:
        try:
            respons = self._client.post(self.url, json={"texts": teks})
        except httpx.HTTPError as exc:
            raise RuntimeError(f"gagal menghubungi server embedding {self.url}: {exc}") from exc
        if respons.status_code >= 400:
            potongan = respons.text[:300].replace("\n", " ")
            raise RuntimeError(
                f"server embedding mengembalikan HTTP {respons.status_code}: {potongan}"
            )
        try:
            data = respons.json()
        except ValueError as exc:
            raise RuntimeError("respons server embedding bukan JSON yang sah") from exc
        if not isinstance(data, dict) or not isinstance(data.get("embeddings"), list):
            raise RuntimeError("respons server embedding tidak memuat daftar 'embeddings'")
        vektor = data["embeddings"]
        if len(vektor) != len(teks):
            raise RuntimeError(
                f"jumlah embedding {len(vektor)} tidak sama dengan jumlah teks {len(teks)}"
            )
        hasil: list[list[float]] = []
        for i, nilai in enumerate(vektor):
            if not isinstance(nilai, list) or len(nilai) != self.dimensi:
                ukuran = len(nilai) if isinstance(nilai, list) else type(nilai).__name__
                raise RuntimeError(
                    f"embedding ke-{i} berdimensi {ukuran}, seharusnya {self.dimensi}"
                )
            try:
                hasil.append([float(x) for x in nilai])
            except (TypeError, ValueError) as exc:
                raise RuntimeError(f"embedding ke-{i} memuat nilai bukan angka") from exc
        return hasil

    def embed(self, teks: list[str]) -> list[list[float]]:
        """Kembalikan satu vektor untuk setiap teks, sesuai urutan masukan."""
        hasil: list[list[float]] = []
        for mulai in range(0, len(teks), self._ukuran_batch):
            hasil.extend(self._embed_batch(teks[mulai : mulai + self._ukuran_batch]))
        return hasil
