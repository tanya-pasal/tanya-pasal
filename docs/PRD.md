# PRD Asisten Regulasi Indonesia (RAG)

Dec 19, 2026 · @Hudza

## Ringkasan

tanya-pasal adalah aplikasi tanya-jawab berbasis RAG yang menjawab pertanyaan tentang peraturan ketenagakerjaan Indonesia, dengan setiap jawaban merujuk ke pasal sumbernya. Proyek ini adalah portofolio dua orang fresh graduate, ditargetkan selesai dalam 8 minggu dan bisa dicoba publik lewat link.

Masalahnya: pekerja dan HR sering bertanya soal pesangon, PKWT, atau cuti, tetapi aturannya tersebar di UU, PP, dan Permenaker yang saling merujuk dan sebagian sudah diubah. Chatbot umum sering menjawab tanpa dasar pasal atau memakai versi aturan yang sudah tidak berlaku.

**Keputusan awal (bisa diubah):**

- Domain: ketenagakerjaan (UU Cipta Kerja klaster ketenagakerjaan beserta PP dan Permenaker turunannya).
- Stack: backend online ditulis dalam Go; pipeline ingest dan evaluasi ditulis dalam Python.
- Bahasa antarmuka dan dokumen sumber: Bahasa Indonesia.

## Tujuan dan non-tujuan

**Tujuan**

1. Menjawab pertanyaan ketenagakerjaan dengan sitasi pasal yang bisa diklik dan dicek.
2. Selalu memakai versi pasal yang berlaku, dan memberi tahu bila pasal sudah diubah.
3. Menolak menjawab bila tidak ada pasal yang relevan, alih-alih mengarang.
4. Membuktikan kualitas dengan angka: test set, metrik retrieval dan jawaban, serta perbandingan antarversi.
5. Menjadi portofolio yang bisa didemokan: ter-deploy, README rapi, dan kode bersih.

**Non-tujuan**

- Bukan pengganti konsultasi hukum dan tidak memberi nasihat untuk kasus pribadi.
- Tidak mencakup seluruh regulasi Indonesia, hanya domain ketenagakerjaan.
- Tidak menyediakan akun pengguna, pembayaran, atau aplikasi mobile.
- Tidak melatih atau fine-tune model sendiri.

## Pengguna dan user stories

| Persona | Kebutuhan utama | Contoh pertanyaan |
| --- | --- | --- |
| Pekerja / karyawan | Memahami haknya tanpa membaca UU utuh | “Berapa pesangon kalau saya di-PHK setelah kerja 5 tahun?” |
| Staf HR / pemilik UMKM | Memastikan kebijakan perusahaan sesuai aturan | “Berapa lama maksimal kontrak PKWT?” |
| Mahasiswa hukum | Menelusuri pasal dan rujukan silangnya | “Pasal mana yang mengatur cuti melahirkan?” |
| Rekruter / interviewer | Menilai kualitas teknis proyek | Membaca README, mencoba demo, melihat tabel evaluasi |

**User stories**

- Sebagai pekerja, saya ingin bertanya dengan bahasa sehari-hari dan mendapat jawaban singkat beserta pasal dasarnya, supaya saya tahu hak saya.
- Sebagai staf HR, saya ingin mengklik sitasi dan membaca teks pasal aslinya, supaya bisa memverifikasi jawaban.
- Sebagai pengguna, saya ingin diberi tahu bila pasal yang dikutip sudah diubah oleh aturan lain, supaya tidak memakai aturan lama.
- Sebagai pengguna, saya ingin sistem jujur berkata tidak tahu bila aturannya tidak ada di basis data.
- Sebagai pengembang, saya ingin menjalankan satu perintah untuk mengukur skor evaluasi, supaya setiap perubahan bisa dibandingkan.

## Ruang lingkup: v1 dan v2

Versi 1 membuktikan pipeline berjalan end-to-end dan menghasilkan skor baseline; versi 2 menambah langkah-langkah yang membuat jawaban akurat untuk teks hukum.

| Fitur | v1 (MVP, minggu 1–4) | v2 (minggu 5–8) |
| --- | --- | --- |
| Ingest PDF, parser per pasal/ayat, metadata | Ya | Ya |
| Hybrid search (BM25 + vektor) | Ya | Ya |
| Reranker cross-encoder | Tidak | Ya |
| Jawaban dengan sitasi pasal | Ya | Ya |
| Panel sitasi berisi teks pasal asli | Ya | Ya |
| Query rewriting | Tidak | Ya |
| Cek relevansi + ulangi pencarian (maks. 2x) | Tidak | Ya |
| Mengikuti rujukan silang antarpasal | Tidak | Ya |
| Cek status pasal (berlaku/diubah/dicabut) | Status ditampilkan saja | Dipakai untuk memilih versi |
| Validasi sitasi + tolak menjawab | Tolak bila skor retrieval rendah | Validasi penuh |
| Streaming jawaban | Ya | Ya |
| Test set + evaluasi otomatis | Baseline | Perbandingan v1 vs v2 |
| Deploy publik | Ya | Ya |

## Kebutuhan fungsional

**Ingest (offline, Python)**

- FR-01: Sistem mengunduh atau menerima PDF peraturan dan menyimpan file aslinya beserta URL sumbernya.
- FR-02: Parser memecah dokumen menjadi BAB → Pasal → Ayat; satu chunk = satu pasal, atau satu ayat bila pasalnya panjang.
- FR-03: Setiap chunk menyimpan metadata: jenis, nomor, tahun, judul peraturan, nomor pasal/ayat, status, dan daftar pasal yang dirujuk.
- FR-04: Relasi “mengubah” dan “mencabut” antarperaturan dicatat di tabel terpisah.
- FR-05: Ingest bersifat idempoten; menjalankan ulang untuk dokumen yang sama tidak membuat data ganda.

**Query (online, Go)**

- FR-06: Endpoint `POST /api/chat` menerima pertanyaan dan mengembalikan jawaban secara streaming (SSE).
- FR-07: Retrieval menggabungkan BM25 dan pencarian vektor dengan Reciprocal Rank Fusion.
- FR-08: Setiap klaim dalam jawaban merujuk ke chunk tertentu dengan format sitasi yang bisa di-parse frontend.
- FR-09: Bila tidak ada chunk di atas ambang relevansi, sistem menjawab bahwa aturannya tidak ditemukan.
- FR-10: Endpoint `GET /api/pasal/{id}` mengembalikan teks pasal asli dan metadatanya untuk panel sitasi.
- FR-11 (v2): Alur query mengikuti diagram: rewrite → hybrid search → rerank → cek relevansi (loop) → rujukan silang → status pasal → generate → validasi sitasi.

**Frontend**

- FR-12: Antarmuka chat dengan sitasi berupa chip yang bisa diklik untuk membuka panel teks pasal.
- FR-13: Disclaimer “bukan nasihat hukum” selalu terlihat.
- FR-14: Contoh pertanyaan di layar awal supaya pengunjung bisa langsung mencoba.

**Evaluasi (offline, Python)**

- FR-15: Satu perintah menjalankan seluruh test set lewat `/api/chat` dan menyimpan skor ke file hasil bertanggal.

## Kebutuhan non-fungsional

Angka di tabel ini adalah target awal tim, bukan hasil ukur; sesuaikan setelah baseline v1 keluar.

| Aspek | Target |
| --- | --- |
| Latensi token pertama (p50) | < 3 detik di v1, < 5 detik di v2 |
| Latensi retrieval saja (p95) | < 500 ms |
| Biaya LLM | < Rp150.000 per bulan pada pemakaian demo |
| Ketersediaan | Demo bisa diakses saat wawancara; downtime singkat dapat diterima |
| Keamanan | API key hanya di environment variable; rate limit per IP di `/api/chat` |
| Privasi | Pertanyaan pengguna dicatat tanpa data identitas; tidak ada login |
| Reproducibility | `docker compose up` menjalankan seluruh stack lokal; `make eval` menghasilkan skor yang sama untuk data yang sama |
| Kualitas kode | Test unit untuk parser dan retrieval; CI menjalankan lint + test di setiap PR |
| Kepatuhan | Hanya memakai dokumen peraturan publik; menghormati robots.txt dan ketentuan situs sumber |

## Arsitektur dan tech stack

Backend Go menangani semua permintaan pengguna; Python hanya berjalan offline untuk mengisi database dan mengukur kualitas. Keduanya terhubung lewat PostgreSQL, Qdrant, dan HTTP API.

*Diagram: Go melayani chat online, Python mengisi data dan mengukur kualitas (arsitektur sistem · online (Go) dan offline (Python))*

Hybrid search mengambil BM25 dari PostgreSQL dan vektor dari Qdrant, lalu menggabungkannya. Evaluasi memanggil `/api/chat` yang sama dengan yang dipakai pengguna, jadi skornya mencerminkan sistem yang di-deploy.

| Lapisan | Pilihan | Catatan |
| --- | --- | --- |
| Frontend | Next.js + TypeScript | Deploy di Vercel |
| Backend | Go + router `chi`, SSE untuk streaming | SDK resmi penyedia LLM, `pgx`, client Qdrant untuk Go |
| Orkestrasi v2 | Kode Go biasa (state machine) | Opsi: Eino bila butuh graf; LangGraph tidak tersedia di Go |
| Vector DB | Qdrant | Satu koleksi `pasal` |
| Database | PostgreSQL | Teks pasal, metadata, relasi, full-text search, log |
| Embedding | bge-m3 lewat server inference, atau API embedding | Multibahasa, cocok untuk Bahasa Indonesia |
| Reranker (v2) | bge-reranker-v2-m3 lewat server inference | Dipanggil Go lewat HTTP |
| Ingest | Python 3.12, pdfplumber / PyMuPDF | Script CLI, idempoten |
| Evaluasi | Python, RAGAS | Hasil di `eval/results/` |
| Infra | Docker Compose, GitHub Actions, satu VPS | `docker compose up` untuk lokal |

**Skema data inti (PostgreSQL)**

| Tabel | Kolom penting |
| --- | --- |
| `peraturan` | `id`, `jenis` (UU/PP/Permen), `nomor`, `tahun`, `judul`, `status`, `url_sumber` |
| `pasal` | `id`, `peraturan_id`, `bab`, `nomor_pasal`, `nomor_ayat`, `teks`, `tsv` (full-text), `dirujuk` (array id pasal) |
| `relasi_peraturan` | `sumber_id`, `target_id`, `jenis` (mengubah/mencabut), `pasal_terdampak` |
| `chat_log` | `id`, `waktu`, `pertanyaan`, `chunk_ids`, `jawaban`, `latensi_ms` |

Koleksi Qdrant `pasal` menyimpan vektor per chunk dengan payload `pasal_id`, `peraturan_id`, `status`, dan `tahun`, sehingga filter status bisa dilakukan saat pencarian.

## Metrik keberhasilan dan evaluasi

Proyek dianggap berhasil bila v2 mengalahkan v1 secara terukur pada test set yang sama, dan hasilnya tertulis di README.

**Test set:** 100 pertanyaan ketenagakerjaan, masing-masing dengan pasal acuan yang benar dan jawaban acuan singkat. Isinya 70 pertanyaan biasa, 15 yang butuh rujukan silang atau pasal yang sudah diubah, dan 15 yang sengaja di luar cakupan (sistem harus menolak). Pertanyaan ditulis sendiri; forum konsultasi hukum hanya dipakai sebagai inspirasi topik.

| Metrik | Mengukur | Target v2 |
| --- | --- | --- |
| Recall@5 | Pasal acuan ada di 5 hasil teratas | ≥ 0,85 |
| MRR | Seberapa tinggi peringkat pasal acuan | ≥ 0,70 |
| Faithfulness (RAGAS) | Jawaban didukung chunk yang diambil | ≥ 0,90 |
| Answer relevancy (RAGAS) | Jawaban menjawab pertanyaan | ≥ 0,85 |
| Akurasi sitasi | Pasal yang dikutip memang mendukung klaimnya | ≥ 0,90 |
| Akurasi penolakan | Pertanyaan di luar cakupan ditolak | ≥ 0,90 |
| Akurasi status | Pasal yang sudah diubah dikenali | ≥ 0,80 |

**Eksperimen yang dilaporkan:** chunk ukuran tetap vs per pasal; vektor saja vs hybrid; tanpa vs dengan reranker; v1 vs v2. Setiap eksperimen memakai test set dan model yang sama, dan hasilnya disimpan di `eval/results/`.

## Timeline dan pembagian kerja

Orang A memegang data dan retrieval, orang B memegang aplikasi dan evaluasi; v1 harus lolos gate di akhir minggu 4 sebelum fitur v2 dimulai.

*Diagram: v1 dikunci di akhir minggu 4, v2 rilis di akhir minggu 8 (rencana 8 minggu · 2 orang, 2 gate)*

Di minggu 1, keduanya menyepakati kontrak API (`/api/chat`, `/api/pasal/{id}`) dan skema database supaya bisa bekerja paralel. Setiap PR di-review oleh orang yang lain.

## Risiko dan pertanyaan terbuka

| Risiko | Dampak | Mitigasi |
| --- | --- | --- |
| PDF hasil scan atau format pasal tidak konsisten | Parser gagal, chunk rusak | Mulai dari PDF berbasis teks; siapkan OCR sebagai cadangan; uji parser per dokumen |
| Relasi “mengubah/mencabut” sulit diekstrak otomatis | Status pasal salah | Isi relasi secara manual untuk domain ini; jumlahnya masih terkelola |
| Jawaban terdengar seperti nasihat hukum | Risiko etis dan reputasi | Disclaimer permanen; prompt melarang saran kasus pribadi; tolak bila tidak ada dasar |
| Biaya LLM membengkak karena demo publik | Kartu kredit terkuras | Rate limit per IP, batas token per jawaban, model murah untuk langkah penilai |
| Library LLM di Go kurang matang | Waktu habis untuk integrasi | Panggil API LLM langsung lewat SDK resmi; hindari framework yang tidak aktif |
| Scope creep | Proyek tidak selesai | v1 dikunci di minggu 4; fitur baru masuk backlog v2 atau v3 |
| Pembagian kerja tidak seimbang | Satu orang menunggu yang lain | Kontrak API dan skema DB disepakati di minggu 1; review PR bergantian |

**Pertanyaan terbuka**

- [ ] LLM mana yang dipakai untuk generate, dan mana untuk langkah penilai yang lebih murah?
- [ ] Embedding dijalankan sendiri (bge-m3 lewat server inference) atau lewat API?
- [ ] Di mana deploy: satu VPS dengan Docker Compose, atau layanan terkelola?
- [ ] Berapa dokumen yang masuk cakupan v1 (daftar UU, PP, Permenaker final)?
- [ ] Apakah perlu halaman “tentang” yang menjelaskan arsitektur dan hasil evaluasi untuk rekruter?
