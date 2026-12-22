# AGENTS.md — tanya-pasal

Panduan untuk agen AI coding (Claude Code, Codex, Cursor, dan lainnya) saat bekerja di repo ini. Baca seluruh file ini sebelum mengubah kode.

## Ringkasan proyek

**tanya-pasal** adalah aplikasi tanya-jawab berbasis RAG untuk peraturan **ketenagakerjaan** Indonesia. Setiap jawaban wajib merujuk ke pasal sumber. Proyek ini adalah portofolio yang dikerjakan sendiri, jadi kualitas kode, keterbacaan, dan hasil evaluasi sama pentingnya dengan fitur.

Sumber utama yang berlaku adalah **UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan** (313 pasal, diundangkan 28 Oktober 2026). UU 13/2003 dan klaster ketenagakerjaan UU 6/2023 (Cipta Kerja) **sudah dicabut** oleh Pasal 311 UU 27/2026, tetapi tetap di-ingest dengan status `dicabut` supaya sistem bisa menjelaskan aturan lama dan menyatakan bahwa aturan itu tidak berlaku lagi. PP 35/2021 berstatus `berlaku_bersyarat` berdasarkan Pasal 310 UU 27/2026.

- Spesifikasi produk lengkap: `docs/PRD.md`. Kalau ada konflik, PRD yang benar; tanyakan dulu sebelum menyimpang.
- Daftar dokumen korpus beserta sumber resminya: `data/manifest.csv`. Ini sumber kebenaran untuk URL, nomor Lembaran Negara, tanggal pengundangan, dan status tingkat peraturan.
- Versi saat ini: **v1** (alur lurus: hybrid search → generate → jawaban). Fitur v2 (rewrite, cek relevansi, rujukan silang, reranker, validasi sitasi penuh) jangan dikerjakan sebelum diminta.
- **Status pasal adalah inti v1, bukan hiasan.** Korpus v1 berisi campuran pasal yang berlaku, berlaku bersyarat, dan dicabut, jadi sistem tidak bisa benar tanpa menangani status.

## Arsitektur

- `backend/` — **Go**. Melayani semua permintaan online: HTTP API, alur query, hybrid search, panggilan LLM.
- `ingest/` — **Python**. Offline: PDF → normalisasi → parser pasal/ayat → metadata → embedding → PostgreSQL + Qdrant.
- `eval/` — **Python**. Offline: menjalankan test set, menghitung metrik, menyimpan hasil.
- `frontend/` — **Next.js + TypeScript**. Chat dengan chip sitasi dan panel teks pasal.
- Data: **PostgreSQL** (teks pasal, metadata, relasi peraturan, full-text search, log) dan **Qdrant** (koleksi `pasal`).

Go dan Python tidak saling import. Keduanya hanya berbagi database dan kontrak HTTP API.

Model embedding (**bge-m3**, dense head saja, 1024 dimensi cosine) tidak di-embed ke dalam proses Go. Backend memanggilnya lewat HTTP ke alamat yang diatur env var (`EMBEDDING_URL`), jadi endpoint yang sama bisa berupa `localhost` saat demo atau Hugging Face Space saat dipajang publik. Reranker v2 nanti menempel sebagai endpoint kedua, bukan arsitektur baru.

## Kontrak API

| Endpoint | Guna |
| --- | --- |
| `POST /api/chat` | Pertanyaan → jawaban streaming (SSE) dengan sitasi |
| `GET /api/pasal/{id}` | Teks pasal asli + metadata untuk panel sitasi |
| `POST /api/retrieve` | Daftar `pasal_id` berperingkat, skor mentah per jalur, dan keputusan tolak — **tanpa memanggil LLM** |

`/api/retrieve` ada supaya `make eval-cepat` bisa mengukur retrieval tanpa menghabiskan kuota LLM dan tanpa kehilangan determinisme. Jangan menjadikannya jalur yang dipakai frontend.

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
  parser/              normalisasi teks, pemecah BAB/Pasal/Ayat
  pipeline.py          entry point ingest
eval/
  testset/             pertanyaan + pasal acuan (JSONL)
  results/             hasil per run, nama file bertanggal
  run_eval.py
frontend/
db/migrations/         migrasi SQL (sumber kebenaran skema)
docs/                  PRD, catatan arsitektur, hasil eksperimen
scripts/               perkakas sekali-jalan yang dipanggil Makefile
data/manifest.csv      daftar dokumen korpus + sumber resmi
data/raw/              PDF peraturan mentah, dinamai `<id>.pdf` mengikuti kolom
                       `id` di manifest, bukan nama asli dari server (di-ignore git)
docker-compose.yml
Makefile
.env.example
```

## Perintah

Semua perintah dijalankan dari root repo lewat `make`. Kalau target belum ada, buat di `Makefile`, jangan menjalankan perintah panjang secara manual.

```
make help            # daftar target; ini target default
make up              # nyalakan postgres + qdrant di latar belakang
make down            # matikan stack; volume data tetap ada
make logs            # ikuti log semua service
make ps              # status container
make psql            # buka shell psql ke database lokal
make migrate         # jalankan migrasi db/migrations
make migrate-down    # mundur satu migrasi
make migrate-version # versi skema saat ini
make fetch-data      # unduh PDF korpus dari data/manifest.csv ke data/raw
make ingest          # jalankan pipeline ingest untuk semua PDF di data/raw
make test            # go test ./... + pytest
make lint            # golangci-lint + ruff
make eval-cepat      # 4 metrik deterministik lewat /api/retrieve, tanpa LLM
make eval-penuh      # eval-cepat + 4 metrik berbasis jawaban lewat /api/chat
make dev-frontend    # next dev
```

`test` dan `lint` masing-masing terbagi dua, `test-go`/`test-py` dan `lint-go`/`lint-py`, supaya satu sisi bisa dijalankan sendiri saat mengerjakan satu bahasa saja. Yang wajib lulus sebelum menyatakan tugas selesai tetap `make lint` dan `make test` yang utuh.

Backend Go belum ada di `make up` karena kodenya belum ditulis. Server embedding sengaja tidak pernah ikut — lihat catatan RAM di bawah.

**Target yang belum ada implementasinya sengaja GAGAL dengan exit 2**, bukan lolos diam-diam. Hari ini itu berlaku untuk `test`, `lint`, `ingest`, `eval-cepat`, `eval-penuh`, dan `dev-frontend`, masing-masing dengan pesan `GAGAL: <file> belum ada`. Target yang hijau padahal tidak menguji apa pun lebih berbahaya daripada target yang merah. Jangan "memperbaiki" ini dengan membuatnya lolos; pengecekannya memakai `$(wildcard ...)` sehingga tiap target menyala sendiri begitu file yang dicari muncul.

**Resep di `Makefile` ditulis satu perintah per baris, tanpa builtin shell** — tanpa `if`, `&&`, pipe, glob, atau substitusi. GNU Make memakai `cmd.exe` di Windows ketika `sh.exe` tidak ada di PATH, dan `/bin/sh` di tempat lain; satu perintah per baris jalan di keduanya. Pengecekan keberadaan file dilakukan dengan `$(wildcard ...)` milik Make, bukan `test`/`if` milik shell, dengan alasan yang sama.

**`make migrate` jalan lewat service compose `migrate` di profile `tools`**, bukan `docker run` langsung. Path container dan URL database ditulis di `docker-compose.yml`, bukan sebagai argumen `make`, supaya Git Bash tidak mengubah `-path=/migrations` menjadi path Windows. Profile `tools` membuatnya tidak ikut menyala saat `make up` — ini perkakas sekali-jalan, bukan layanan. Untuk menarget Neon, override `MIGRATE_DATABASE_URL`.

**GNU Make tidak terpasang bawaan di Windows.** Pasang `ezwinports.make` (`winget install ezwinports.make`), bukan `GnuWin32.Make` yang masih versi 3.81 dari 2006.

Sebelum menyatakan tugas selesai: jalankan `make lint` dan `make test`, dan pastikan keduanya lulus. Selama `backend/` dan proyek Python belum ada, keduanya memang gagal — laporkan apa adanya, jangan membuatnya lolos dan jangan mengklaim lulus.

**Catatan RAM.** Laptop pengembangan punya RAM 8 GB, tetapi terbagi **dua kantong terpisah**, bukan satu kolam 8 GB:

- **Perkakas Windows** (Go, Node, Python, `next dev`) memakai RAM host langsung. Pengembangan dilakukan dari PowerShell atau Git Bash di Windows, bukan dari dalam WSL.
- **Container** (Postgres, Qdrant, server embedding) jalan di dalam VM WSL2 milik Docker Desktop, yang secara default dibatasi separuh RAM host — terukur **3.783 MB**.

Semua distro WSL2 berbagi satu VM dengan satu batas memori, jadi distro yang tidak dipakai sebaiknya dimatikan (`wsl --shutdown`) supaya jatahnya tidak terbagi dengan Docker. Jatahnya bisa dinaikkan lewat `.wslconfig`, tapi itu mengurangi sisa untuk Windows dan VS Code — coba dulu, jangan diasumsikan.

Dengan 3,7 GB, Postgres + Qdrant + bge-m3 **tidak muat bersamaan**. `make ingest` dijalankan saat layanan lain dimatikan, dan `make up` tidak menyalakan server embedding.

**Data Postgres dan Qdrant pakai named volume Docker, bukan bind mount ke direktori repo.** Named volume disimpan di disk VM WSL sehingga jauh lebih cepat daripada menembus `/mnt/c`, dan ini sejalan dengan prinsip bahwa database boleh hilang: pemulihannya `make ingest`, bukan backup.

**`make ingest` wajib bisa menarget database mana pun lewat env var** (`DATABASE_URL`, `QDRANT_URL`), bukan hanya localhost. Postgres dan Qdrant diperlakukan sebagai data yang boleh hilang: kalau free tier mati, tidur, atau kedaluwarsa, pemulihannya adalah menjalankan ulang ingest dari `data/raw`, bukan memulihkan backup. Itu sebabnya idempotensi ingest adalah syarat pemulihan, bukan sekadar kerapian.

**Belum ada API key penyedia LLM per 19 Des 2026.** Sampai key tersedia, jalur LLM di-stub dan `make eval-cepat` jadi satu-satunya alat ukur. Ini tidak memblokir apa pun di minggu 1–2, tapi `make eval-penuh` di gate minggu 4 bergantung padanya.

## Aturan domain (wajib)

1. **Jangan pernah mengarang isi pasal.** Teks pasal hanya berasal dari database. Di test, gunakan fixture di `ingest/parser/testdata/` atau `backend/internal/**/testdata/`.

2. **Format sitasi** di output LLM: `[[pasal:<pasal_id>]]`, misalnya `[[pasal:uu-27-2026-p156-a2]]`. Backend mem-parse format ini dan hanya mengizinkan `pasal_id` yang ada di konteks retrieval. Sitasi ke id di luar konteks dibuang dan dicatat sebagai error. **Ini invarian yang ditegakkan kode dan diuji di unit test, bukan metrik evaluasi.**

3. **Tolak bila tidak ada dasar.** Bila tidak ada kandidat yang melampaui ambang jalurnya masing-masing (`RETRIEVAL_MIN_SCORE_VECTOR` untuk cosine Qdrant, `RETRIEVAL_MIN_SCORE_BM25` untuk `ts_rank` Postgres), jawab bahwa aturannya tidak ditemukan. Jangan biarkan LLM menjawab dari pengetahuannya sendiri.

   **Ambang dipasang pada skor mentah per jalur** (cosine Qdrant dan `ts_rank` Postgres), **bukan pada skor RRF**. Skor RRF adalah `1/(k+rank)` — hit teratas nilainya sama saja entah cocok sempurna atau sampah, jadi tidak bisa mendeteksi ketiadaan pasal relevan. Ambangnya dikalibrasi dengan subset terpisah, bukan dengan 15 pertanyaan di luar cakupan yang dipakai menilai; menyetel ambang ke test set adalah bentuk lain dari mengubah test set untuk menaikkan skor.

4. **Bukan nasihat hukum.** Prompt sistem melarang saran untuk kasus pribadi. Disclaimer di frontend tidak boleh dihapus.

5. **Format `pasal_id`.** Enam segmen, urutannya tetap, semua huruf kecil:

   ```
   <jenis>-<nomor>-<tahun> [-<badan>] -p<pasal><suffix> [-<sasaran>] [-a<ayat>] [-h<huruf>]
   ```

   | Segmen | Kapan dipakai | Contoh |
   | --- | --- | --- |
   | peraturan | selalu | `uu-27-2026`, `pp-35-2021` |
   | badan | hanya bila satu peraturan punya dua ruang penomoran | `bt` (batang tubuh), `lmp` (lampiran) |
   | pasal | selalu; suffix huruf untuk pasal sisipan | `p156`, `p88c` |
   | sasaran | hanya untuk pasal hasil perubahan yang bersarang | `uu13p59` |
   | ayat | bila chunk-nya per ayat | `a2` |
   | huruf | hanya bila hukumnya memang menunjuk huruf | `ha` |

   ```
   uu-27-2026-p156-a2              pasal biasa dengan ayat
   pp-35-2021-p15                  pasal biasa
   uu-13-2003-p59-a2               teks asli, sebelum diubah
   uu-6-2023-lmp-p81-uu13p59-a2    teks Pasal 59 UU 13/2003 hasil perubahan
   uu-6-2023-lmp-p81-uu13p88c      Pasal 88C, sisipan baru
   uu-6-2023-lmp-p80-ha            Pasal 80 huruf a — bagian yang dicabut
   uu-6-2023-bt-p1                 Pasal 1 batang tubuh, beda dari lampiran
   ```

   Segmen `badan` mencegah tabrakan `Pasal 1`, yang di UU 6/2023 muncul sebagai heading tingkat atas belasan kali karena setiap pasal perubahan mengutip `Pasal 1` undang-undang yang diubahnya. Segmen `sasaran` sengaja dipadatkan (tanpa tahun, tanpa tanda hubung) supaya id tetap pendek — LLM harus menuliskannya ulang persis di `[[pasal:...]]`, dan id panjang lebih sering dikacaukan. Bentuknya tetap bisa dibedakan dari segmen pasal lewat pola `^[a-z]+\d+p\d+[a-z]?$`.

   **Suffix huruf hanya diterima dari daftar putih**, bukan dari apa pun yang berbentuk angka-lalu-huruf. OCR mengubah `Pasal 160` jadi `Pasal 16O` dan `Pasal 90` jadi `Pasal 9O`; tanpa daftar putih keduanya jadi pasal hantu `p16o` dan `p9o`. Daftar putih diambil dari korpus dan dikunci sebagai fixture. Normalisasi jalan lebih dulu, daftar putih lapis kedua.

   Penjelasan tidak mendapat id di v1 — dipisahkan dan dibuang. Kalau nanti diperlukan, dia dapat segmen badan `pjl`.

6. **Status pasal** diambil dari tabel `relasi_peraturan`, bukan ditebak dari teks. Ada **dua kosakata yang berbeda dan keduanya benar**:

   - **Tingkat peraturan** (di `data/manifest.csv`), empat nilai mengikuti kosakata BPK: `berlaku`, `berlaku_bersyarat`, `dicabut`, `dicabut_sebagian`.
   - **Tingkat pasal** (kolom `pasal.status`), tiga nilai: `berlaku`, `berlaku_bersyarat`, `dicabut`. Tidak ada `dicabut_sebagian` di tingkat pasal, karena pencabutan sebagian justru diungkapkan dengan memberi status berbeda pada pasal-pasal di dalamnya.

   Status melekat **per pasal, bukan per peraturan** — satu peraturan bisa berisi pasal dengan status berbeda-beda. Status dimaterialisasi saat ingest, dan chunk hasil perubahan mewarisi status induknya lewat `induk_id`.

   Isi `relasi_peraturan` **disemai dari halaman detail BPK**, yang menyajikan blok "STATUS PERATURAN" berisi "Mencabut :" dan "Mencabut sebagian :" beserta teks hukumnya. Itu jauh lebih kecil risiko salah ketiknya daripada membaca PDF satu per satu.

7. **Jangan pernah menjawab dari pasal berstatus `dicabut` tanpa menyatakan statusnya.** Kalau retrieval hanya menemukan pasal yang sudah dicabut, jawaban wajib bilang bahwa aturan itu tidak berlaku lagi dan menunjuk UU 27/2026 sebagai aturan yang menggantikannya. **Jangan menyebut pasal pengganti yang spesifik** — tidak ada tabel padanan pasal-per-pasal di sumber mana pun, jadi menyebut nomor pasal pengganti berarti mengarang. Pasal berstatus `berlaku_bersyarat` disampaikan apa adanya: masih berlaku sepanjang tidak bertentangan dengan UU 27/2026, dan sistem tidak memutuskan sendiri apakah bertentangan.

## Konvensi kode

**Go**
- Go versi terbaru yang stabil, `gofmt` + `golangci-lint`.
- Error dibungkus dengan konteks: `fmt.Errorf("retrieval bm25: %w", err)`. Tidak ada `panic` di jalur request.
- `context.Context` diteruskan ke semua I/O. Timeout untuk panggilan LLM dan server embedding diatur lewat config.
- Konfigurasi hanya dari environment variable (lihat `.env.example`). Tidak ada nilai rahasia di kode.
- Tidak memakai framework LLM pihak ketiga di v1; panggil API lewat SDK resmi penyedia. Router: `net/http` bawaan cukup untuk tiga endpoint. Diskusikan dulu sebelum menambah dependency baru.
- Test berbentuk table-driven; retrieval dan parser sitasi wajib punya test.

**Python**
- Python 3.12, dikelola dengan **`uv`** (`uv python install 3.12`, `uv run`, `uv sync`). Versi Python dipasang per proyek, jangan mengandalkan Python sistem (yang di laptop ini 3.11.4).
- `ruff` untuk lint dan format, type hints di semua fungsi publik.
- Ingest harus idempoten: upsert berdasarkan `pasal_id`, tidak pernah duplikat.
- Parser punya test per pola dokumen (pasal biasa, pasal dengan ayat, pasal yang diubah, pasal yang dihapus, pasal yang disisipkan, lampiran).

**Ingest: sifat PDF sumber dan akibatnya**

Dua dari empat dokumen adalah **hasil pindai yang di-OCR**; dua lainnya lahir digital dan bersih. Ini bukan kerusakan pemetaan font, melainkan galat pengenalan bentuk huruf, jadi tidak bisa diperbaiki tuntas dengan tabel pengganti.

| Dokumen | Asal | ayat rusak | digit-O | pasal terbelah |
| --- | --- | --- | --- | --- |
| UU 6/2023 | pindai + OCR | 323 | 527 | 78 |
| UU 27/2026 | pindai + OCR | 62 | 89 | 0 |
| UU 13/2003 (BPK) | digital | 0 | 0 | 0 |
| PP 35/2021 | digital | 0 | 0 | 0 |

Sudah dipastikan 19 Des 2026 bahwa **tidak ada salinan resmi yang lebih bersih** untuk kedua dokumen pindai: salinan BPK dan Kemnaker untuk UU 27/2026 identik byte-per-byte, dan salinan Kemnaker untuk UU 6/2023 membawa lapisan teks OCR yang sama persis. Jangan mengulangi pencarian ini tanpa alasan baru.

Karena itu penanganannya dibedakan menurut seberapa penting dokumennya harus benar:

- **UU 27/2026 diverifikasi manual.** Ini satu-satunya sumber yang berlaku dan semua jawaban benar berasal dari sini, jadi wajib akurat. Kerusakannya terbatas (62 penanda ayat, 89 digit-O di 313 pasal) dan diperbaiki tangan dengan daftar periksa, lalu dikunci sebagai fixture.
- **UU 6/2023 diterima apa adanya; parsing boleh lossy.** Dokumen ini hanya ada untuk fitur status dan demo pembanding, tidak pernah jadi sumber jawaban yang benar.
- **Ekstraksi wajib `pdftotext -layout`.** Mode default mengacak urutan karakter sampai teksnya tidak terbaca.
- **Normalisasi jalan sebelum pembentukan `pasal_id`**, dan wajib punya test table-driven sendiri. Pola yang sudah teridentifikasi: `ayat (21` untuk `ayat (2)`, `2OO3`, `8O`, `Bagran`, `Pasal 1 1`, `( 1)`, `l2l`, `Pasal2lT`, `BagianKedua`, `Da1am`.
- Korupsi yang sama juga mengenai ekstraksi `dirujuk`, karena rujukan silang ditulis dalam bentuk yang ikut rusak (`Pasal2lT ayat (3)`).
- **Pisahkan batang tubuh dari PENJELASAN.** Satu PDF berisi dua dokumen dengan penomoran pasal yang sama. Tanpa pemisahan, upsert akan menimpa isi pasal dengan teks penjelasan.
- **Hitungan emas parser = himpunan nomor pasal 1–313 lengkap untuk UU 27/2026**, bukan jumlah baris heading. Jumlah heading tidak bisa dipakai karena korupsi menghilangkan sebagiannya.
- Parser tidak boleh mengandalkan nomor pasal yang berurutan naik: ada heading `Bagian` yang muncul di luar urutan, dan nomor pasal yang sama muncul berkali-kali dengan arti berbeda.
- **Dari UU 6/2023 hanya Pasal 80 dan Pasal 81 yang di-ingest.** Pasal 82–84 dipotong karena masing-masing mengubah UU 40/2004 (SJSN), UU 24/2011 (BPJS), dan UU 18/2017 (Pekerja Migran) — ketiganya di luar korpus, sehingga chunk-nya akan jadi potongan tanpa undang-undang induk.

**SQL**
- Perubahan skema hanya lewat file migrasi baru di `db/migrations/`. Jangan mengedit migrasi yang sudah di-merge.

**Frontend**
- TypeScript strict. Chip sitasi merender `[[pasal:...]]` menjadi tombol yang membuka panel `GET /api/pasal/{id}`.
- Chip menampilkan status pasal. Pasal `dicabut` dan `berlaku_bersyarat` harus terlihat berbeda dari pasal `berlaku`, bukan hanya tertulis di teks jawaban.

## Evaluasi

- Test set ada di `eval/testset/*.jsonl` dengan field `id`, `pertanyaan`, `pasal_acuan` (list), `jawaban_acuan`, `status_acuan`, `kategori` (`biasa` | `rujukan_silang` | `dicabut` | `di_luar_cakupan`).
- **`jawaban_acuan` wajib dibaca dari UU 27/2026**, bukan dari ingatan, blog HR, atau forum konsultasi. Angka pesangon dan aturan PKWT yang beredar di internet masih versi UU 13/2003 atau Cipta Kerja, yang sudah dicabut. Setiap `jawaban_acuan` harus bisa ditunjuk ke pasal sumbernya di korpus.
- **Jangan mengubah test set** untuk menaikkan skor. Perubahan test set dilakukan di PR terpisah dengan alasan yang jelas.
- Setiap perubahan pada retrieval, chunking, atau prompt harus disertai `make eval-cepat` dan ringkasan perubahan metrik di deskripsi PR.
- Metrik dipisah menurut lapisan yang diujinya:

  | Mode | Metrik | Jalur | Butuh LLM |
  | --- | --- | --- | --- |
  | `eval-cepat` | Recall@5, MRR, akurasi penolakan, akurasi status retrieval | `/api/retrieve` | Tidak |
  | `eval-penuh` | faithfulness, answer relevancy, akurasi sitasi, akurasi pernyataan status | `/api/chat` | Ya |
  | unit test | sitasi hanya menunjuk id yang ada di konteks | — | Tidak |

  `eval-cepat` dijalankan sesering mungkin; hasilnya identik untuk data yang sama karena tidak melibatkan LLM sama sekali. `eval-penuh` hanya di gate v1 dan gate v2 serta pada 2 eksperimen yang dilaporkan (vektor saja vs hybrid; tanpa vs dengan reranker), karena itulah yang menghabiskan kuota free tier.

## Alur kerja Git

- Branch dari `main`: `feat/...`, `fix/...`, `exp/...` (untuk eksperimen).
- Satu PR = satu perubahan yang bisa direview. Karena proyek dikerjakan sendiri, PR di-self-review dan wajib lolos CI (`make lint` dan `make test`) sebelum merge; tidak ada reviewer kedua.
- Jangan commit `.env`, file PDF mentah berukuran besar, atau model weights. Data mentah ada di `data/raw/` (di-ignore). `data/manifest.csv` **ikut di-commit**.

**Format pesan commit**
- **Bahasa Inggris**, meskipun seluruh dokumentasi proyek ini berbahasa Indonesia.
- **Satu baris saja, tanpa badan pesan.** Sebesar apa pun perubahannya, jangan menulis badan berparagraf atau berbutir kecuali diminta. Penjelasan panjang tempatnya di deskripsi PR, bukan di pesan commit.
- Conventional Commits: `type(scope): subject`. Huruf kecil setelah titik dua, tanpa titik di akhir. `scope` opsional.
- Tipe yang dipakai: `feat`, `fix`, `docs`, `chore`, `test`, `refactor`.
- Contoh:
  ```
  feat(retrieval): add RRF for hybrid search
  fix(parser): handle nested amended articles
  docs: revise scope to UU 27/2026
  chore(ci): run ruff on pull requests
  ```
- Deskripsi PR boleh panjang dan memang harus memuat ringkasan perubahan metrik (lihat bagian Evaluasi). Aturan satu baris hanya berlaku untuk pesan commit.

**Tanpa atribusi agen**
- Pesan commit dan deskripsi PR ditulis atas nama pemilik proyek saja. Jangan menambahkan nama agen atau model AI dalam bentuk apa pun.
- Dilarang: trailer `Co-Authored-By:` untuk agen/AI mana pun (Claude, Codex, Copilot, Cursor, Gemini, dan lainnya), baris "Generated with ..." / "Generated by ...", trailer `Claude-Session:`, link sesi agen, dan emoji 🤖.
- Trailer `Co-Authored-By:` untuk kolaborator manusia tetap boleh.

## Yang perlu ditanyakan dulu, jangan langsung dikerjakan

- Menambah dependency atau layanan baru.
- Mengubah kontrak API (`/api/chat`, `/api/pasal/{id}`, `/api/retrieve`) atau format `pasal_id` / sitasi, termasuk tata bahasa segmen di aturan 5.
- Mengubah kosakata status pasal atau cara status ditentukan.
- Mengerjakan fitur v2 sebelum gate v1 lulus.
- Menghapus data di database atau koleksi Qdrant.
- Menambah atau mengubah dokumen di `data/raw` dan `data/manifest.csv`.
