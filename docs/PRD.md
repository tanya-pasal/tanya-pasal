# PRD Asisten Regulasi Indonesia (RAG)

Dec 19, 2026 · @Hudza
Revisi 1 (19 Des 2026): cakupan dan infrastruktur dirombak setelah pemeriksaan dokumen sumber.
Revisi 2 (19 Des 2026): arsitektur evaluasi, tata bahasa `pasal_id`, dan cakupan Cipta Kerja difinalkan. Lihat "Catatan revisi".
Revisi 3 (22 Des 2026): proyek dikerjakan sendiri; jadwal dan review disesuaikan untuk kerja solo. Lihat "Catatan revisi".
Revisi 4 (22 Des 2026): eksperimen v2 dipangkas jadi 2 dan deploy cloud ditunda sampai gate v1 lulus. Lihat "Catatan revisi".

## Ringkasan

tanya-pasal adalah aplikasi tanya-jawab berbasis RAG yang menjawab pertanyaan tentang peraturan ketenagakerjaan Indonesia, dengan setiap jawaban merujuk ke pasal sumbernya. Proyek ini adalah portofolio yang dikerjakan sendiri, ditargetkan selesai dalam 8 minggu dan bisa didemokan lewat link.

Masalahnya: pekerja dan HR sering bertanya soal pesangon, PKWT, atau cuti, tetapi aturannya tersebar di UU, PP, dan Permenaker yang saling merujuk dan sebagian sudah diubah atau dicabut. Chatbot umum sering menjawab tanpa dasar pasal atau memakai versi aturan yang sudah tidak berlaku.

Masalah itu sekarang **jauh lebih tajam dari saat PRD ini pertama ditulis**. UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan (diundangkan 28 Oktober 2026) telah mencabut UU 13/2003 dan klaster ketenagakerjaan UU Cipta Kerja. Artinya hampir semua jawaban yang beredar di internet — blog HR, forum, dan chatbot umum — kini bersumber dari aturan yang sudah tidak berlaku. Inilah peluang demo terkuat proyek ini: pertanyaan yang sama dijawab chatbot umum dari aturan yang dicabut, dan dijawab tanya-pasal dari UU 27/2026 dengan sitasi yang bisa diklik.

**Keputusan awal (sudah difinalkan 19 Des 2026):**

- Domain: ketenagakerjaan, dengan **UU 27/2026 sebagai sumber utama yang berlaku**.
- Stack: backend online ditulis dalam Go; pipeline ingest dan evaluasi ditulis dalam Python 3.12 (dikelola `uv`).
- Bahasa antarmuka dan dokumen sumber: Bahasa Indonesia.
- Anggaran: **Rp0**. Semua pilihan infrastruktur harus muat di free tier.

## Tujuan dan non-tujuan

**Tujuan**

1. Menjawab pertanyaan ketenagakerjaan dengan sitasi pasal yang bisa diklik dan dicek.
2. Selalu memakai versi pasal yang berlaku, dan menyatakan dengan jelas bila pasal sudah dicabut atau hanya berlaku bersyarat.
3. Menolak menjawab bila tidak ada pasal yang relevan, alih-alih mengarang.
4. Membuktikan kualitas dengan angka: test set, metrik retrieval dan jawaban, serta perbandingan antarversi.
5. Menjadi portofolio yang bisa didemokan: **bisa dijalankan dengan satu perintah, README rapi berisi rekaman demo dan tabel evaluasi, dan kode bersih.**

**Non-tujuan**

- Bukan pengganti konsultasi hukum dan tidak memberi nasihat untuk kasus pribadi.
- Tidak mencakup seluruh regulasi Indonesia, hanya domain ketenagakerjaan.
- Tidak menyediakan akun pengguna, pembayaran, atau aplikasi mobile.
- Tidak melatih atau fine-tune model sendiri.
- **Tidak menjamin ketersediaan 24/7.** Demo hidup saat wawancara; di luar itu layanan boleh tidur.
- **Tidak memutuskan sendiri apakah suatu pasal bertentangan dengan UU 27/2026.** Untuk pasal berstatus berlaku bersyarat, sistem menyampaikan syaratnya, bukan kesimpulannya.
- **Tidak menyebut pasal pengganti yang spesifik** untuk pasal yang dicabut. Tidak ada tabel padanan pasal-per-pasal di sumber mana pun, jadi menyebut nomor pengganti berarti mengarang.

## Pengguna dan user stories

| Persona | Kebutuhan utama | Contoh pertanyaan |
| --- | --- | --- |
| Pekerja / karyawan | Memahami haknya tanpa membaca UU utuh | "Berapa pesangon kalau saya di-PHK setelah kerja 5 tahun?" |
| Staf HR / pemilik UMKM | Memastikan kebijakan perusahaan sesuai aturan | "Berapa lama maksimal kontrak PKWT?" |
| Mahasiswa hukum | Menelusuri pasal dan rujukan silangnya | "Pasal mana yang mengatur cuti melahirkan?" |
| Rekruter / interviewer | Menilai kualitas teknis proyek | Membaca README, mencoba demo, melihat tabel evaluasi |

**User stories**

- Sebagai pekerja, saya ingin bertanya dengan bahasa sehari-hari dan mendapat jawaban singkat beserta pasal dasarnya, supaya saya tahu hak saya.
- Sebagai staf HR, saya ingin mengklik sitasi dan membaca teks pasal aslinya, supaya bisa memverifikasi jawaban.
- Sebagai pengguna, saya ingin diberi tahu bila pasal yang dikutip sudah dicabut, supaya saya tidak memakai aturan lama yang masih banyak beredar.
- Sebagai pengguna, saya ingin sistem jujur berkata tidak tahu bila aturannya tidak ada di basis data.
- Sebagai pengembang, saya ingin menjalankan satu perintah untuk mengukur skor evaluasi, supaya setiap perubahan bisa dibandingkan.

## Cakupan dokumen

Empat dokumen masuk cakupan v1, dengan status berbeda-beda. Yang sudah dicabut tetap di-ingest supaya sistem bisa menjelaskan aturan lama dan menyatakan bahwa aturan itu tidak berlaku lagi — tanpa itu, fitur status tidak punya apa pun untuk ditampilkan dan sistem diam saja ketika ditanya hal yang paling sering ditanyakan orang.

Daftar lengkap beserta URL resmi, nomor Lembaran Negara, dan tanggal pengundangan ada di `data/manifest.csv`, yang jadi sumber kebenaran untuk metadata peraturan.

| Dokumen | Isi | Status | Catatan ingest |
| --- | --- | --- | --- |
| UU 27/2026 | Pelindungan Ketenagakerjaan, 313 pasal, 176 hal | **berlaku** | Sumber utama. Teks OCR, diverifikasi manual |
| PP 35/2021 | PKWT, alih daya, waktu kerja, PHK, 57 hal | **berlaku bersyarat** | Pasal 310 UU 27/2026. Teks bersih |
| UU 13/2003 | Ketenagakerjaan | **dicabut** | Pasal 311 huruf a. Pakai salinan BPK (teks bersih, penjelasan menyatu) |
| UU 6/2023 | Cipta Kerja, 1127 hal | klaster ketenagakerjaan **dicabut** | Pasal 311 huruf b. **Hanya Pasal 80 dan 81** yang di-ingest |

Dasar hukum statusnya dikutip langsung:

> **Pasal 311.** Pada saat Undang-Undang ini mulai berlaku: a. Undang-Undang Nomor 13 Tahun 2003 tentang Ketenagakerjaan; b. Bab IV Bagian Kesatu Pasal 80 huruf a dan Bagian Kedua Pasal 81 dalam lampiran Undang-Undang Nomor 6 Tahun 2023 … Cipta Kerja …, **dicabut dan dinyatakan tidak berlaku.**

> **Pasal 310.** Pada saat Undang-Undang ini mulai berlaku, semua peraturan perundang-undangan yang merupakan peraturan pelaksanaan dari UU 13/2003 dan UU 6/2023 **dinyatakan masih tetap berlaku sepanjang tidak bertentangan** dengan ketentuan dalam Undang-Undang ini.

Status melekat **per pasal, bukan per peraturan**; pada Pasal 80 UU 6/2023 bahkan hanya huruf a yang dicabut. Akibat dari cakupan di atas, satu-satunya isi berstatus `berlaku` di korpus adalah UU 27/2026 beserta Pasal 80 UU 6/2023 selain huruf a; PP 35/2021 berlaku bersyarat; sisanya dicabut.

**Pasal 82–84 UU 6/2023 sengaja dipotong.** Ketiganya masih berlaku, tetapi masing-masing mengubah UU 40/2004 (SJSN), UU 24/2011 (BPJS), dan UU 18/2017 (Pekerja Migran) — ketiga undang-undang induk itu di luar korpus, sehingga chunk-nya akan jadi potongan hukum tanpa undang-undang induknya. Itu versi ringan dari kegagalan yang proyek ini ada untuk mencegahnya.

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
| **Status pasal (berlaku/bersyarat/dicabut)** | **Ya — inti v1, ditampilkan dan wajib dinyatakan di jawaban** | Dipakai juga untuk memilih versi dan memfilter retrieval |
| Validasi sitasi + tolak menjawab | Tolak bila skor retrieval rendah | Validasi penuh |
| Streaming jawaban | Ya | Ya |
| Test set + evaluasi otomatis | Baseline | Perbandingan v1 vs v2 |
| Demo publik | Ya (saat wawancara) | Ya (saat wawancara) |

Status pasal naik jadi fitur v1 karena korpusnya memang campur status. Sistem yang mengabaikan status akan menjawab pertanyaan pesangon dari UU 13/2003 yang sudah dicabut — yaitu kegagalan yang proyek ini ada untuk mencegahnya.

## Kebutuhan fungsional

**Ingest (offline, Python)**

- FR-01: Sistem mengunduh atau menerima PDF peraturan dan menyimpan file aslinya beserta URL sumbernya di `data/manifest.csv`.
- FR-02: Parser memecah dokumen menjadi BAB → Pasal → Ayat; satu chunk = satu pasal, atau satu ayat bila pasalnya panjang.
- FR-03: Setiap chunk menyimpan metadata: jenis, nomor, tahun, judul peraturan, nomor pasal/ayat, status, dan daftar pasal yang dirujuk.
- FR-04: Relasi "mengubah" dan "mencabut" antarperaturan dicatat di tabel terpisah, pada tingkat pasal. Isinya disemai dari blok "STATUS PERATURAN" di halaman detail BPK, bukan dibaca manual dari PDF.
- FR-05: Ingest bersifat idempoten; menjalankan ulang untuk dokumen yang sama tidak membuat data ganda. Ingest juga harus bisa menarget database mana pun lewat env var, karena pemulihan dari free tier yang mati adalah menjalankan ulang ingest, bukan memulihkan backup.
- **FR-16: Normalisasi teks sebelum parsing dan sebelum pembentukan id.** Dua dari empat dokumen adalah hasil pindai yang di-OCR (UU 6/2023: 323 ayat rusak, 527 digit-O, 78 pasal terbelah; UU 27/2026: 62 ayat rusak, 89 digit-O). Dua lainnya lahir digital dan bersih. Sudah dipastikan tidak ada salinan resmi yang lebih bersih untuk keduanya. Karena galat OCR tidak deterministik, penanganannya dibedakan: **UU 27/2026 diverifikasi manual** dan dikunci sebagai fixture karena semua jawaban benar berasal darinya, sedangkan **UU 6/2023 diterima apa adanya dengan parsing yang boleh lossy** karena hanya dipakai untuk fitur status dan demo pembanding. Normalisasi wajib punya test table-driven sendiri. Korupsi yang sama juga mengenai ekstraksi `dirujuk` di FR-03.
- **FR-17: Pisahkan batang tubuh dari PENJELASAN.** Satu PDF berisi dua dokumen dengan penomoran pasal yang sama. Tanpa pemisahan, upsert akan menimpa isi pasal dengan teks penjelasan. Hitungan emas untuk UU 27/2026 adalah himpunan nomor pasal 1–313 lengkap, bukan jumlah baris heading — jumlah heading tidak bisa dipakai karena korupsi menghilangkan sebagiannya.
- **FR-18: Tangani pasal bersarang di dalam pasal perubahan.** Pasal 81 UU 6/2023 berisi ±40 perintah perubahan atas UU 13/2003 dengan tiga operasi berbeda: `diubah sehingga berbunyi`, `dihapus`, dan `disisipkan`. Teks hasil perubahan bersarang di dalamnya dan jadi chunk tersendiri. Parser tidak boleh mengandalkan nomor pasal yang berurutan naik.
- **FR-19: Tata bahasa `pasal_id`.** Enam segmen berurutan, huruf kecil: `<jenis>-<nomor>-<tahun> [-<badan>] -p<pasal><suffix> [-<sasaran>] [-a<ayat>] [-h<huruf>]`. Segmen `badan` (`bt`/`lmp`) mencegah tabrakan `Pasal 1`, yang di UU 6/2023 muncul sebagai heading tingkat atas belasan kali. Segmen `sasaran` (`uu13p59`) menandai pasal hasil perubahan. Suffix huruf hanya diterima dari daftar putih, karena OCR mengubah `Pasal 160` jadi `Pasal 16O`. Definisi lengkap dan contohnya ada di aturan 5 `AGENTS.md`.
- **FR-20: Potong UU 6/2023 ke Pasal 80 dan 81 saja.** Pasal 82–84 dikecualikan (lihat "Cakupan dokumen").

**Query (online, Go)**

- FR-06: Endpoint `POST /api/chat` menerima pertanyaan dan mengembalikan jawaban secara streaming (SSE).
- FR-07: Retrieval menggabungkan BM25 dan pencarian vektor dengan Reciprocal Rank Fusion.
- FR-08: Setiap klaim dalam jawaban merujuk ke chunk tertentu dengan format sitasi yang bisa di-parse frontend.
- FR-09: Bila tidak ada chunk di atas ambang relevansi, sistem menjawab bahwa aturannya tidak ditemukan. **Ambang dipasang pada skor mentah per jalur** (cosine Qdrant dan `ts_rank` Postgres), bukan pada skor RRF — skor RRF adalah `1/(k+rank)` sehingga hit teratas bernilai sama entah cocok sempurna atau sampah. Kalibrasi ambang memakai subset terpisah, bukan 15 pertanyaan di luar cakupan yang dipakai menilai.
- FR-10: Endpoint `GET /api/pasal/{id}` mengembalikan teks pasal asli dan metadatanya untuk panel sitasi.
- **FR-21: Jawaban wajib menyatakan status pasal yang dikutip.** Bila hanya pasal `dicabut` yang ditemukan, jawaban menyatakan aturan itu tidak berlaku lagi dan menunjuk UU 27/2026 sebagai penggantinya **secara umum, tanpa menyebut nomor pasal pengganti**. Pasal `berlaku_bersyarat` disampaikan dengan syaratnya, tanpa sistem menyimpulkan apakah bertentangan.
- **FR-23: Endpoint `POST /api/retrieve`** mengembalikan daftar `pasal_id` berperingkat, skor mentah per jalur, dan keputusan tolak, tanpa memanggil LLM. Ini penambahan kontrak, bukan perubahan endpoint yang sudah ada, dan dipakai oleh `make eval-cepat`. Frontend tidak memakainya.
- FR-11 (v2): Alur query mengikuti diagram: rewrite → hybrid search → rerank → cek relevansi (loop) → rujukan silang → status pasal → generate → validasi sitasi.

**Frontend**

- FR-12: Antarmuka chat dengan sitasi berupa chip yang bisa diklik untuk membuka panel teks pasal.
- FR-13: Disclaimer "bukan nasihat hukum" selalu terlihat.
- FR-14: Contoh pertanyaan di layar awal supaya pengunjung bisa langsung mencoba.
- **FR-22: Chip sitasi menampilkan status pasal secara visual.** Pasal `dicabut` dan `berlaku_bersyarat` harus terlihat berbeda dari `berlaku`, bukan hanya tertulis di teks jawaban.

**Evaluasi (offline, Python)**

- FR-15: Satu perintah menjalankan seluruh test set dan menyimpan skor ke file hasil bertanggal. **Dua mode:** `make eval-cepat` (4 metrik deterministik lewat `/api/retrieve`, tanpa LLM) dan `make eval-penuh` (tambah 4 metrik berbasis jawaban lewat `/api/chat`).

## Kebutuhan non-fungsional

Angka di tabel ini adalah target awal tim, bukan hasil ukur; sesuaikan setelah baseline v1 keluar.

| Aspek | Target |
| --- | --- |
| Latensi token pertama (p50) | < 3 detik di v1, < 5 detik di v2, **tidak termasuk cold start** |
| Latensi retrieval saja (p95) | < 500 ms, diukur saat server embedding sudah panas |
| Biaya LLM | **Rp0.** Batas sebenarnya adalah kuota free tier penyedia, bukan uang |
| Ketersediaan | Demo hidup saat wawancara. Di luar itu boleh tidur. Wajib ada ritual pemanasan sebelum demo: buka aplikasi, kirim satu pertanyaan, baru mulai presentasi |
| Keamanan | API key hanya di environment variable; rate limit per IP di `/api/chat` |
| Privasi | Pertanyaan pengguna dicatat tanpa data identitas; tidak ada login. **Input ke free tier penyedia LLM dipakai untuk melatih model mereka — ini dinyatakan terbuka di README** |
| Reproducibility | `make eval-cepat` menghasilkan skor identik untuk data yang sama, karena tidak melibatkan LLM sama sekali. `make ingest` membangun ulang Postgres dan Qdrant dari nol |
| Keterbatasan perangkat | Laptop pengembangan RAM 8 GB tanpa GPU, terbagi dua kantong: perkakas Windows memakai RAM host langsung, sedangkan container (Postgres, Qdrant, server embedding) dibatasi VM WSL2 Docker Desktop yang secara default dapat separuh RAM host — terukur 3.783 MB. Dengan jatah itu Postgres + Qdrant + bge-m3 tidak muat bersamaan; ingest dijalankan saat layanan lain dimatikan |
| Kualitas kode | Test unit untuk normalisasi teks, parser, retrieval, dan parser sitasi; CI menjalankan lint + test di setiap PR |
| Kepatuhan | Hanya memakai dokumen peraturan publik; menghormati robots.txt dan ketentuan situs sumber |

## Arsitektur dan tech stack

Backend Go menangani semua permintaan pengguna; Python hanya berjalan offline untuk mengisi database dan mengukur kualitas. Keduanya terhubung lewat PostgreSQL, Qdrant, dan HTTP API.

Hybrid search mengambil BM25 dari PostgreSQL dan vektor dari Qdrant, lalu menggabungkannya. `make eval-penuh` memanggil `/api/chat` yang sama dengan yang dipakai pengguna, jadi skornya mencerminkan sistem yang di-deploy; `make eval-cepat` memanggil `/api/retrieve` supaya bisa mengukur retrieval tanpa kuota LLM.

**Prinsip infrastruktur: laptop adalah sumber kebenaran, cloud sekadar pajangan yang bisa dibuang.** Dengan anggaran Rp0, risikonya bukan tagihan membengkak melainkan free tier yang diam-diam mati, tidur, atau kedaluwarsa. Karena itu Postgres dan Qdrant di cloud harus bisa dibangun ulang sepenuhnya dengan satu `make ingest` dari PDF di `data/raw`.

Konsekuensi praktisnya di `docker-compose.yml`: **data Postgres dan Qdrant disimpan di named volume Docker, bukan bind mount ke direktori repo.** Repo ada di filesystem Windows dan container ada di VM WSL2, jadi bind mount menembus batas VM dan jauh lebih lambat (terukur 34 MB/s lewat `/mnt/c` versus 637 MB/s di dalam VM). Named volume juga lebih jujur terhadap prinsip di atas: datanya memang boleh hilang.

| Lapisan | Pilihan | Catatan |
| --- | --- | --- |
| Frontend | Next.js + TypeScript | Vercel free tier |
| Backend | Go + SSE untuk streaming | SDK resmi penyedia LLM, `pgx`, client Qdrant untuk Go. Router: `net/http` bawaan cukup untuk tiga endpoint |
| Orkestrasi v2 | Kode Go biasa (state machine) | Tanpa framework pihak ketiga |
| Vector DB | Qdrant Cloud free tier | Satu koleksi `pasal`, 1024 dimensi cosine. Free cluster ±1 GB RAM / 4 GB disk |
| Database | PostgreSQL di Neon free tier | Teks pasal, metadata, relasi, full-text search, log. Scale-to-zero saat nganggur |
| Embedding | **bge-m3 self-host, dense head saja**, lewat HTTP (`EMBEDDING_URL`) | Dipakai identik di ingest dan di query. Bisa `localhost` saat demo, Hugging Face Space free CPU saat dipajang publik. Sparse head ditunda karena tumpang tindih dengan jalur BM25 Postgres |
| Reranker (v2) | bge-reranker-v2-m3 | Endpoint kedua di tempat yang sama. **Tidak bisa self-host di laptop saat online** — target p95 500 ms tidak akan tercapai |
| LLM generate | API penyedia (condong Gemini via AI Studio) | **Belum ada API key per 19 Des 2026.** Batas free tier hanya bisa dipastikan dari konsol proyek sendiri |
| LLM judge | Model termurah penyedia yang sama | Satu API key, satu SDK |
| Ingest | Python 3.12 via `uv`, poppler `pdftotext -layout` | Script CLI, idempoten |
| Evaluasi | Python, RAGAS (hanya mode penuh) | Hasil di `eval/results/` |
| Infra | Docker Compose lokal, GitHub Actions, tunnel sementara untuk link demo | **Bukan VPS** |

**Yang sengaja ditolak:** Oracle Cloud Always Free. Oracle menarik kembali instance yang dianggap nganggur (p95 CPU di bawah 20% selama 7 hari), dan demo yang hanya hidup saat wawancara menurut definisi nganggur — server bisa hilang tepat sebelum dibutuhkan. Alokasi ARM-nya juga dilaporkan sudah dipangkas dari 4 OCPU/24 GB jadi 2 OCPU/12 GB. Render Postgres juga ditolak karena free tier-nya kedaluwarsa 30 hari, lebih pendek dari proyeknya sendiri. Jangan dicoba lagi tanpa alasan baru.

**Konfigurasi demo yang dilatih sejak minggu 1:** laptop + tunnel. Buffering SSE lewat tunnel **wajib diuji di minggu 1** — kalau stream-nya di-buffer, target "<3 detik token pertama" dan seluruh demo streaming gugur diam-diam, dan itu tidak boleh ditemukan di minggu 8.

**Skema data inti (PostgreSQL)**

| Tabel | Kolom penting |
| --- | --- |
| `peraturan` | `id`, `jenis` (UU/PP/Permen), `nomor`, `tahun`, `judul`, `url_sumber`, `status` (4 nilai, termasuk `dicabut_sebagian`) |
| `pasal` | `id`, `peraturan_id`, `bab`, `nomor_pasal`, `nomor_ayat`, `teks`, `tsv` (full-text), `dirujuk` (array id pasal), `status` (3 nilai), `induk_id` (diisi untuk pasal hasil perubahan) |
| `relasi_peraturan` | `sumber_id`, `target_id`, `jenis` (mengubah/mencabut), `pasal_terdampak` |
| `chat_log` | `id`, `waktu`, `pertanyaan`, `chunk_ids`, `jawaban`, `latensi_ms` |

Ada **dua kosakata status yang berbeda dan keduanya benar**: tingkat peraturan memakai empat nilai mengikuti kosakata BPK (`berlaku`, `berlaku_bersyarat`, `dicabut`, `dicabut_sebagian`), tingkat pasal memakai tiga (`berlaku`, `berlaku_bersyarat`, `dicabut`). Tidak ada `dicabut_sebagian` di tingkat pasal, karena pencabutan sebagian justru diungkapkan dengan memberi status berbeda pada pasal-pasal di dalamnya. Status pasal dimaterialisasi saat ingest, dan chunk hasil perubahan mewarisi status induknya lewat `induk_id`.

Koleksi Qdrant `pasal` menyimpan vektor per chunk dengan payload `pasal_id`, `peraturan_id`, `status`, dan `tahun`, sehingga filter status bisa dilakukan saat pencarian di v2.

## Metrik keberhasilan dan evaluasi

Proyek dianggap berhasil bila v2 mengalahkan v1 secara terukur pada test set yang sama, dan hasilnya tertulis di README.

**Test set:** 100 pertanyaan ketenagakerjaan, masing-masing dengan pasal acuan yang benar, jawaban acuan singkat, dan status acuan. Isinya 70 pertanyaan biasa, 15 yang butuh rujukan silang atau menyentuh pasal yang sudah dicabut, dan 15 yang sengaja di luar cakupan (sistem harus menolak). Pertanyaan ditulis sendiri; forum konsultasi hukum hanya dipakai sebagai inspirasi topik.

**Peringatan penting:** `jawaban_acuan` wajib dibaca langsung dari UU 27/2026, bukan dari ingatan, blog HR, atau forum. Angka pesangon dan aturan PKWT yang beredar di internet masih versi UU 13/2003 atau Cipta Kerja, yang sudah dicabut. Test set yang ditulis dari sumber-sumber itu akan mengukur sistem terhadap jawaban yang salah.

Metrik dipisah menurut lapisan yang diujinya, bukan sekadar menurut biaya:

| Metrik | Mengukur | Mode | Target v2 |
| --- | --- | --- | --- |
| Recall@5 | Pasal acuan ada di 5 hasil teratas | `eval-cepat` | ≥ 0,85 |
| MRR | Seberapa tinggi peringkat pasal acuan | `eval-cepat` | ≥ 0,70 |
| Akurasi penolakan | Pertanyaan di luar cakupan ditolak di lapisan retrieval | `eval-cepat` | ≥ 0,90 |
| Akurasi status retrieval | Pasal yang diambil membawa metadata status yang benar | `eval-cepat` | ≥ 0,90 |
| Faithfulness (RAGAS) | Jawaban didukung chunk yang diambil | `eval-penuh` | ≥ 0,90 |
| Answer relevancy (RAGAS) | Jawaban menjawab pertanyaan | `eval-penuh` | ≥ 0,85 |
| Akurasi sitasi | Pasal yang dikutip memang mendukung klaimnya | `eval-penuh` | ≥ 0,90 |
| Akurasi pernyataan status | Jawaban menyatakan status pasal dengan benar | `eval-penuh` | ≥ 0,80 |

Catatan penting soal perbandingan: "sitasi hanya menunjuk id yang ada di konteks retrieval" **bukan metrik** — itu invarian yang ditegakkan kode dan diuji di unit test. Akibatnya target ≥ 0,90 untuk akurasi sitasi kini berarti hal yang lebih sempit daripada di PRD versi awal, dan angkanya tidak bisa dibandingkan dengan tafsir lama. Karena belum ada baseline, ini tidak merugikan apa pun.

`eval-cepat` dijalankan sesering mungkin; hasilnya identik untuk data yang sama. `eval-penuh` hanya di gate v1 dan gate v2 serta pada 2 eksperimen yang dilaporkan.

**Eksperimen yang dilaporkan:** vektor saja vs hybrid; tanpa vs dengan reranker. Perbandingan v1 vs v2 dilaporkan dari hasil gate, bukan dihitung sebagai eksperimen tambahan. Setiap eksperimen memakai test set dan model yang sama, dan hasilnya disimpan di `eval/results/`.

## Timeline dan pengerjaan solo

Proyek dikerjakan sendiri. Kontrak API (`/api/chat`, `/api/pasal/{id}`, `/api/retrieve`), skema database, dan tata bahasa `pasal_id` termasuk daftar putih suffix sudah dibekukan di repo. Karena waktu yang tersedia tiap minggu tidak menentu, progres diukur dengan gate/deliverable, bukan minggu kalender; target 8 minggu tetap dipertahankan sebagai arah, bukan kontrak. Gate v1 harus lulus sebelum fitur v2 dimulai.

Pekerjaan besar yang tadinya bisa dibagi ke dua orang kini dikerjakan berurutan, dengan satu penghematan penting:

- **Satu lintasan baca UU 27/2026** dipakai untuk verifikasi manual teks (62 penanda ayat dan 89 digit-O, dikunci sebagai fixture) sekaligus bahan penulisan `jawaban_acuan` test set. Keduanya tidak diulang dua kali.
- **Test set ditulis bertahap:** 25–30 pertanyaan lebih dulu supaya baseline `eval-cepat` bisa diukur, lalu dilengkapi sampai 100. Test set akhirnya tetap 100 pertanyaan; ini urutan pengerjaan, bukan pengurangan cakupan, dan tetap tidak boleh diubah untuk menaikkan skor.
- **Pembuatan API key penyedia LLM sedini mungkin (target minggu 1).** Belum ada per 19 Des 2026. Jalur LLM di-stub sampai key tersedia; `make eval-penuh` di gate v1 bergantung padanya.

Urutan gate:

1. Parser + normalisasi UU 27/2026: himpunan nomor pasal 1–313 lengkap dan fixture terkunci.
2. Ingest + retrieval + `/api/retrieve` + `make eval-cepat`: baseline keluar angka.
3. Gate v1: `/api/chat` streaming dengan sitasi dan pernyataan status, frontend bisa didemokan, `eval-cepat` dan `eval-penuh` terukur.
4. v2 dimulai hanya setelah gate v1 lulus.

Review PR berpasangan diganti self-review dan CI (`make lint` dan `make test`) sebagai gerbang wajib sebelum merge.

## Risiko dan pertanyaan terbuka

| Risiko | Dampak | Mitigasi |
| --- | --- | --- |
| ~~PDF hasil scan~~ | — | **Sudah teratasi sebagian.** Keempat PDF punya lapisan teks; OCR ulang tidak diperlukan, tapi dua di antaranya adalah OCR dengan galat |
| **Galat OCR di dua dokumen** | `pasal_id` salah, sitasi menunjuk pasal keliru, pasal hantu `p16o` | Normalisasi + daftar putih suffix (FR-16, FR-19). UU 27/2026 diverifikasi manual; UU 6/2023 diterima lossy. **Sudah dipastikan tidak ada salinan resmi yang lebih bersih** — jangan ulangi pencarian |
| **Penjelasan menimpa batang tubuh** | Isi pasal tergantikan teks "Cukup jelas." | Pemisahan wajib (FR-17); uji himpunan nomor pasal 1–313 lengkap |
| **Tabrakan id pasal** | Satu id, dua teks berbeda; upsert menimpa diam-diam | Segmen `badan` dan `sasaran` pada id (FR-19), dibekukan minggu 1 |
| Relasi "mengubah/mencabut" sulit diekstrak otomatis | Status pasal salah | Disemai dari blok "STATUS PERATURAN" di halaman detail BPK; jumlahnya kecil dan terkendali |
| Jawaban terdengar seperti nasihat hukum | Risiko etis dan reputasi | Disclaimer permanen; prompt melarang saran kasus pribadi; tolak bila tidak ada dasar |
| **Free tier mati, tidur, atau kedaluwarsa** | Demo hilang sebelum wawancara | Laptop sebagai sumber kebenaran; pemulihan lewat `make ingest`. Render Postgres dan Oracle Cloud ditolak beserta alasannya |
| **Kuota LLM judge habis** | Eksperimen tidak bisa dilaporkan | Eval dipisah dua mode; judge hanya di gate dan 2 eksperimen |
| **Cold start HF Space saat demo** | Query pertama 30–60 detik di depan pewawancara | Ritual pemanasan sebelum presentasi; saat wawancara jalankan bge-m3 di laptop lewat `EMBEDDING_URL` |
| **SSE di-buffer oleh tunnel atau free tier** | Target token pertama dan demo streaming gugur diam-diam | Diuji di minggu 1, bukan ditemukan di minggu 8 |
| **Test set ditulis dari aturan yang sudah dicabut** | Sistem diukur terhadap jawaban yang salah | `jawaban_acuan` wajib ditelusuri ke pasal di UU 27/2026 |
| Scope creep | Proyek tidak selesai | v1 dikunci di minggu 4; fitur baru masuk backlog v2 atau v3 |
| **Waktu pengerjaan tidak menentu** (proyek solo) | Progres tersendat tanpa terlihat | Progres diukur per gate/deliverable, bukan kalender; test set bertahap agar baseline cepat terukur; v2 dipangkas lebih dulu bila waktu mepet |

**Pertanyaan terbuka — semuanya sudah dijawab 19 Des 2026**

- [x] **LLM mana untuk generate dan mana untuk judge?** API penyedia, condong Gemini via AI Studio: satu penyedia menyediakan dua kelas model sekaligus, satu API key, satu SDK resmi. Batas free tier harus dipastikan dari konsol proyek sendiri — laporan pihak ketiga saling bertentangan dan tidak bisa dipakai. Key belum dibuat.
- [x] **Embedding self-host atau API?** Self-host bge-m3 dense head, dipanggil lewat HTTP dari env var. Konsekuensi yang diterima: cold start pada query pertama setelah idle.
- [x] **Di mana deploy?** Bukan VPS. Target akhirnya Vercel + Neon + Qdrant Cloud + HF Space + container gratis, dengan laptop sebagai sumber kebenaran. **Ditunda sampai gate v1 lulus** (Revisi 4); selama pengembangan dan demo awal cukup laptop + tunnel.
- [x] **Berapa dokumen yang masuk cakupan v1?** Empat, lihat "Cakupan dokumen". UU 6/2023 dipotong ke Pasal 80–81.
- [x] **Perlu halaman "tentang"?** Tidak. README yang mengurus bagian ini: rekaman demo, tabel evaluasi, diagram arsitektur, dan perbandingan dengan chatbot umum.

## Catatan revisi

**Revisi 1 (19 Des 2026)** — dipicu pemeriksaan empat PDF di `data/raw` dan pengecekan ketersediaan free tier:

1. **Premis domain diganti.** PRD awal mendefinisikan domain sebagai "UU Cipta Kerja klaster ketenagakerjaan beserta turunannya". Klaster itu sudah dicabut Pasal 311 UU 27/2026.
2. **Status pasal naik dari fitur v2 jadi inti v1.**
3. **Lima FR baru untuk parser** dari temuan nyata di PDF sumber.
4. **Format `pasal_id` dapat segmen induk.**
5. **Infrastruktur dirombak** dari "satu VPS" jadi kumpulan free tier.
6. **Anggaran LLM Rp150.000/bulan diganti Rp0**, evaluasi dipecah dua mode.
7. **Tujuan "ter-deploy" diturunkan** jadi "bisa dijalankan dan didemokan".
8. **Kolom `status` pindah** dari tabel `peraturan` ke tabel `pasal`.

**Revisi 2 (19 Des 2026)** — hasil pemeriksaan silang oleh pembaca independen atas Revisi 1, plus pengujian salinan alternatif dokumen sumber:

1. **Metrik dipindah antarmode karena salah kamar, bukan karena biaya.** Akurasi penolakan ternyata deterministik (keputusannya diambil di lapisan retrieval sebelum ada panggilan LLM) dan pindah ke `eval-cepat`. Akurasi sitasi ternyata dua hal yang tertukar: "sitasi hanya menunjuk id dalam konteks" adalah invarian kode yang tempatnya di unit test, sedangkan "sitasi mendukung klaimnya" butuh judge dan pindah ke `eval-penuh`.
2. **Endpoint `/api/retrieve` ditambahkan** (FR-23) supaya `eval-cepat` bisa deterministik tanpa kuota LLM.
3. **Tata bahasa `pasal_id` difinalkan** (FR-19) dengan segmen `badan` dan `huruf`, plus daftar putih suffix. Tanpa segmen `badan`, belasan `Pasal 1` di UU 6/2023 bertabrakan; tanpa daftar putih, OCR melahirkan pasal hantu `p16o` dan `p9o`.
4. **FR-21 dilemahkan.** Kewajiban menyebut pasal pengganti dihapus karena tidak ada tabel padanan pasal-per-pasal di sumber mana pun. Jawaban cukup menunjuk UU 27/2026 secara umum.
5. **FR-20 dipersempit ke Pasal 80–81.** Pasal 82–84 dipotong karena mengubah tiga undang-undang di luar korpus.
6. **Diagnosis teks dikoreksi:** penyebabnya OCR, bukan pemetaan font yang rusak. Korupsi hanya di dua dari empat dokumen. Penanganan dibedakan: UU 27/2026 diverifikasi manual, UU 6/2023 diterima lossy.
7. **Salinan UU 13/2003 diganti ke versi BPK** (+32% teks, nol korupsi, penjelasan menyatu). Dipastikan tidak ada salinan lebih bersih untuk UU 27/2026 (identik byte-per-byte antar sumber) maupun UU 6/2023.
8. **Dua kosakata status diakui berbeda:** empat nilai di tingkat peraturan mengikuti BPK, tiga nilai di tingkat pasal.
9. **Ambang penolakan dipindah ke skor mentah per jalur**, bukan skor RRF, plus kalibrasi dengan subset terpisah.
10. **Tiga pekerjaan diberi tempat di jadwal**: penulisan test set, verifikasi manual UU 27/2026, dan pembuatan API key.

**Revisi 3 (22 Des 2026)** — proyek dikerjakan sendiri, bukan oleh dua orang:

1. **Pembagian Orang A/B dihapus**; bagian "Timeline dan pembagian kerja" diganti "Timeline dan pengerjaan solo".
2. **Jadwal berbasis gate/deliverable**, bukan minggu kalender, karena waktu pengerjaan tidak menentu. Target 8 minggu tetap sebagai arah.
3. **Verifikasi teks UU 27/2026 dan penulisan `jawaban_acuan` test set digabung dalam satu lintasan baca** supaya pekerjaan baca yang tadinya dipegang dua orang tidak diulang.
4. **Test set ditulis bertahap** (25–30 pertanyaan dulu untuk baseline, lalu dilengkapi sampai 100). Jumlah akhir tetap 100; ini urutan pengerjaan, bukan pengurangan cakupan.
5. **Review PR berpasangan diganti self-review + CI wajib lolos** sebelum merge.

**Revisi 4 (22 Des 2026)** — penyesuaian scope untuk pengerjaan solo:

1. **Eksperimen yang dilaporkan dipangkas dari 4 jadi 2:** vektor saja vs hybrid, dan tanpa vs dengan reranker. Perbandingan v1 vs v2 tetap dilaporkan dari hasil gate.
2. **Deploy cloud ditunda sampai gate v1 lulus.** Selama pengembangan dan demo awal cukup laptop + tunnel; target deploy akhir tidak berubah.
