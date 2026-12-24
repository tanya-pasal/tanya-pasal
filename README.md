# tanya-pasal

Asisten tanya-jawab berbasis RAG untuk peraturan ketenagakerjaan Indonesia. Setiap jawaban merujuk ke pasal sumbernya lewat sitasi yang bisa diklik dan dibaca teks aslinya.

> **Bukan nasihat hukum.** Proyek ini tidak memberi saran untuk kasus pribadi.

## Status

Tahap awal: pipeline ingest, backend Go, frontend Next.js, dan harness evaluasi (`eval-cepat` + `eval-penuh`) sudah tersedia. Spesifikasi lengkap ada di [docs/PRD.md](docs/PRD.md).

## Cakupan korpus

Empat dokumen, dengan status berbeda-beda. Daftar resmi beserta URL dan metadata ada di [data/manifest.csv](data/manifest.csv).

| Dokumen | Status | Catatan |
| --- | --- | --- |
| UU 27/2026 tentang Pelindungan Ketenagakerjaan | berlaku | Sumber utama, 313 pasal |
| PP 35/2021 | berlaku bersyarat | Masih berlaku sepanjang tidak bertentangan dengan UU 27/2026 |
| UU 13/2003 | dicabut | Tetap di-ingest agar sistem bisa menyatakan aturan lama tidak berlaku |
| UU 6/2023 (klaster ketenagakerjaan) | dicabut sebagian | Hanya Pasal 80–81 yang di-ingest |

## Arsitektur

- `backend/` — Go: HTTP API, alur query, hybrid search (BM25 + vektor, RRF), klien LLM.
- `ingest/` — Python: PDF → normalisasi → parser pasal/ayat → metadata → embedding → PostgreSQL + Qdrant.
- `eval/` — Python: test set dan perhitungan metrik.
- `frontend/` — Next.js + TypeScript: chat dengan chip sitasi dan panel teks pasal.
- `db/migrations/` — skema PostgreSQL (sumber kebenaran skema).

Data disimpan di PostgreSQL (teks pasal, full-text search, relasi, log) dan Qdrant (koleksi `pasal`, 1024 dimensi cosine). Model embedding bge-m3 dipanggil lewat HTTP (`EMBEDDING_URL`).

## Menjalankan lokal

Prasyarat: Docker, GNU Make, [uv](https://docs.astral.sh/uv/), Go, Node.js.

```sh
make help            # daftar target
make up              # nyalakan postgres + qdrant
make migrate         # jalankan migrasi db/migrations
make fetch-data      # unduh PDF korpus ke data/raw
make down            # matikan stack; volume data tetap ada
```

Konfigurasi menyalin `.env.example` ke `.env` terlebih dahulu.

Menjalankan demo lokal:

```sh
make up                 # postgres + qdrant
make dev-backend        # backend Go di http://localhost:8000
make install-frontend   # npm ci untuk frontend (sekali saja)
make dev-frontend       # Next.js di http://localhost:3000
```

Frontend memanggil `/api/*` di origin yang sama dan Next.js memproksikannya ke `BACKEND_URL` (default `http://127.0.0.1:8000`), jadi tidak perlu konfigurasi CORS di backend. Panel teks pasal dan chip sitasi menampilkan status pasal (`berlaku`, `berlaku_bersyarat`, `dicabut`) secara visual; klik chip untuk membaca teks aslinya.

## Evaluasi

Test set berisi 100 pertanyaan: 84 dalam cakupan (termasuk rujukan silang dan pasal dicabut) dan 16 di luar cakupan. `make eval-cepat` hanya mengukur retrieval lewat `/api/retrieve` tanpa LLM; `make eval-penuh` menambah 4 metrik jawaban lewat `/api/chat` dan LLM judge. Hasil lengkap tersimpan di [eval/results/eval-penuh-20261224T082041Z.json](eval/results/eval-penuh-20261224T082041Z.json).

| Metrik | Mode | Hasil | Target v2 |
| --- | --- | --- | --- |
| Recall@5 | `eval-cepat` | 0,8333 | >= 0,85 |
| MRR | `eval-cepat` | 0,6181 | >= 0,70 |
| Akurasi penolakan | `eval-cepat` | 0,4375 | >= 0,90 |
| Akurasi status retrieval | `eval-cepat` | 0,8333 | >= 0,90 |
| Faithfulness | `eval-penuh` | 0,9851 | >= 0,90 |
| Answer relevancy | `eval-penuh` | 0,9643 | >= 0,85 |
| Akurasi sitasi | `eval-penuh` | 0,9673 | >= 0,90 |
| Akurasi pernyataan status | `eval-penuh` | 0,9762 | >= 0,80 |

Target di atas adalah target gate v2; angka ini adalah baseline v1 yang diukur apa adanya. Metrik `eval-penuh` hanya menjumlahkan 84 butir dalam cakupan; pertanyaan di luar cakupan sudah dinilai lewat akurasi penolakan.

Panduan kerja untuk kontributor dan agen AI ada di [AGENTS.md](AGENTS.md).

## Lisensi

[MIT](LICENSE)
