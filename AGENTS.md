# AGENTS.md — tanya-pasal

Panduan untuk agen AI coding (Claude Code, Codex, Cursor, dan lainnya) saat bekerja di repo ini. Baca seluruh file ini sebelum mengubah kode.

## Ringkasan proyek

**tanya-pasal** adalah aplikasi tanya-jawab berbasis RAG untuk peraturan **ketenagakerjaan** Indonesia (UU Cipta Kerja klaster ketenagakerjaan, PP, dan Permenaker turunannya). Setiap jawaban wajib merujuk ke pasal sumber. Proyek ini adalah portofolio dua orang, jadi kualitas kode, keterbacaan, dan hasil evaluasi sama pentingnya dengan fitur.

- Spesifikasi produk lengkap: `docs/PRD.md` (hasil ekspor PRD). Kalau ada konflik, PRD yang benar; tanyakan dulu sebelum menyimpang.
- Versi saat ini: **v1** (alur lurus: hybrid search → generate → jawaban). Fitur v2 (rewrite, cek relevansi, rujukan silang, status pasal, validasi sitasi) jangan dikerjakan sebelum diminta.

## Arsitektur

- `backend/` — **Go**. Melayani semua permintaan online: HTTP API, alur query, hybrid search, panggilan LLM.
- `ingest/` — **Python**. Offline: PDF → parser pasal/ayat → metadata → embedding → PostgreSQL + Qdrant.
- `eval/` — **Python**. Offline: menjalankan test set lewat `POST /api/chat`, menghitung metrik, menyimpan hasil.
- `frontend/` — **Next.js + TypeScript**. Chat dengan chip sitasi dan panel teks pasal.
- Data: **PostgreSQL** (teks pasal, metadata, relasi peraturan, full-text search, log) dan **Qdrant** (koleksi `pasal`).

Go dan Python tidak saling import. Keduanya hanya berbagi database dan kontrak HTTP API.

## Struktur repo

```
backend/
  cmd/server/          main.go
  internal/api/        handler HTTP, SSE, rate limit
  internal/query/      alur query (v1 lurus; v2 state machine)
  internal/retrieval/  BM25 (Postgres), vektor (Qdrant), RRF
  internal/llm/        klien LLM, prompt, parser sitasi
  internal/store/      akses PostgreSQL (pgx)
ingest/
  parser/              pemecah BAB/Pasal/Ayat
  pipeline.py          entry point ingest
eval/
  testset/             pertanyaan + pasal acuan (JSONL)
  results/             hasil per run, nama file bertanggal
  run_eval.py
frontend/
db/migrations/         migrasi SQL (sumber kebenaran skema)
docs/                  PRD, catatan arsitektur, hasil eksperimen
docker-compose.yml
Makefile
```

## Perintah

Semua perintah dijalankan dari root repo lewat `make`. Kalau target belum ada, buat di `Makefile`, jangan menjalankan perintah panjang secara manual.

```
make up            # docker compose up: postgres, qdrant, inference server, backend
make migrate       # jalankan migrasi db/migrations
make ingest        # jalankan pipeline ingest untuk semua PDF di data/raw
make test          # go test ./... + pytest
make lint          # golangci-lint + ruff
make eval          # jalankan test set, tulis ke eval/results/
make dev-frontend  # next dev```

Sebelum menyatakan tugas selesai: jalankan `make lint` dan `make test`, dan pastikan keduanya lulus.

## Aturan domain (wajib)

1. **Jangan pernah mengarang isi pasal.** Teks pasal hanya berasal dari database. Di test, gunakan fixture di `ingest/parser/testdata/` atau `backend/internal/**/testdata/`.
2. **Format sitasi** di output LLM: `[[pasal:<pasal_id>]]`, misalnya `[[pasal:uu-6-2023-p156-a2]]`. Backend mem-parse format ini dan hanya mengizinkan `pasal_id` yang ada di konteks retrieval. Sitasi ke id di luar konteks dibuang dan dicatat sebagai error.
3. **Tolak bila tidak ada dasar.** Bila skor retrieval tertinggi di bawah ambang (`RETRIEVAL_MIN_SCORE`), jawab bahwa aturannya tidak ditemukan. Jangan biarkan LLM menjawab dari pengetahuannya sendiri.
4. **Bukan nasihat hukum.** Prompt sistem melarang saran untuk kasus pribadi. Disclaimer di frontend tidak boleh dihapus.
5. **Format `pasal_id`:** `<jenis>-<nomor>-<tahun>-p<pasal>[-a<ayat>]`, huruf kecil, contoh `pp-35-2021-p15`. Id ini stabil dan dipakai di Postgres, Qdrant, test set, dan sitasi.
6. **Status pasal** diambil dari tabel `relasi_peraturan`, bukan ditebak dari teks.

## Konvensi kode

**Go**
- Go versi terbaru yang stabil, `gofmt` + `golangci-lint`.
- Error dibungkus dengan konteks: `fmt.Errorf("retrieval bm25: %w", err)`. Tidak ada `panic` di jalur request.
- `context.Context` diteruskan ke semua I/O. Timeout untuk panggilan LLM dan inference server diatur lewat config.
- Konfigurasi hanya dari environment variable (lihat `.env.example`). Tidak ada nilai rahasia di kode.
- Tidak memakai framework LLM pihak ketiga di v1; panggil API lewat SDK resmi penyedia. Diskusikan dulu sebelum menambah dependency baru.
- Test berbentuk table-driven; retrieval dan parser sitasi wajib punya test.

**Python**
- Python 3.12, `ruff` untuk lint dan format, type hints di semua fungsi publik.
- Ingest harus idempoten: upsert berdasarkan `pasal_id`, tidak pernah duplikat.
- Parser punya test per pola dokumen (pasal biasa, pasal dengan ayat, pasal yang diubah, lampiran).

**SQL**
- Perubahan skema hanya lewat file migrasi baru di `db/migrations/`. Jangan mengedit migrasi yang sudah di-merge.

**Frontend**
- TypeScript strict. Chip sitasi merender `[[pasal:...]]` menjadi tombol yang membuka panel `GET /api/pasal/{id}`.

## Evaluasi

- Test set ada di `eval/testset/*.jsonl` dengan field `id`, `pertanyaan`, `pasal_acuan` (list), `jawaban_acuan`, `kategori` (`biasa` | `rujukan_silang` | `diubah` | `di_luar_cakupan`).
- **Jangan mengubah test set** untuk menaikkan skor. Perubahan test set dilakukan di PR terpisah dengan alasan yang jelas.
- Setiap perubahan pada retrieval, chunking, atau prompt harus disertai `make eval` dan ringkasan perubahan metrik di deskripsi PR.
- Metrik: Recall@5, MRR, faithfulness, answer relevancy, akurasi sitasi, akurasi penolakan, akurasi status.

## Alur kerja Git

- Branch dari `main`: `feat/...`, `fix/...`, `exp/...` (untuk eksperimen).
- Satu PR = satu perubahan yang bisa direview. PR di-review oleh anggota tim yang lain sebelum merge.
- Jangan commit `.env`, file PDF mentah berukuran besar, atau model weights. Data mentah ada di `data/raw/` (di-ignore).

**Pesan commit dan PR tanpa atribusi agen**
- Pesan commit dan deskripsi PR ditulis atas nama anggota tim saja. Jangan menambahkan nama agen atau model AI dalam bentuk apa pun.
- Dilarang: trailer `Co-Authored-By:` untuk agen/AI mana pun (Claude, Codex, Copilot, Cursor, Gemini, dan lainnya), baris "Generated with ..." / "Generated by ...", trailer `Claude-Session:`, link sesi agen, dan emoji 🤖.
- Trailer `Co-Authored-By:` untuk anggota tim manusia tetap boleh.
- Format pesan: Conventional Commits, contoh `feat(retrieval): tambah RRF untuk hybrid search`.
## Yang perlu ditanyakan dulu, jangan langsung dikerjakan

- Menambah dependency atau layanan baru.
- Mengubah kontrak API (`/api/chat`, `/api/pasal/{id}`) atau format `pasal_id` / sitasi.
- Mengerjakan fitur v2 sebelum gate v1 lulus.
- Menghapus data di database atau koleksi Qdrant.
