-- Skema inti tanya-pasal. Lihat docs/PRD.md bagian "Skema data inti" dan
-- AGENTS.md aturan 5 (tata bahasa pasal_id) serta aturan 6 (status pasal).
--
-- Catatan desain:
--   * Status dipakai dengan DUA kosakata yang berbeda dan keduanya benar:
--     empat nilai di tingkat peraturan (mengikuti kosakata BPK) dan tiga di
--     tingkat pasal. Pencabutan sebagian diungkapkan dengan memberi status
--     berbeda pada pasal-pasal di dalamnya, bukan dengan nilai keempat.
--   * Dipakai CHECK constraint, bukan tipe ENUM. ENUM merepotkan diubah lewat
--     migrasi, dan AGENTS.md melarang mengedit migrasi yang sudah di-merge —
--     jadi ENUM akan menyakitkan persis saat kosakatanya perlu berubah.
--   * Primary key bertipe text, bukan serial. Id-nya memang bermakna
--     (uu-27-2026-p156-a2) dan dipakai lintas Postgres, Qdrant, test set,
--     dan sitasi di jawaban LLM.

CREATE TABLE peraturan (
    id                  text PRIMARY KEY,
    jenis               text NOT NULL
                            CHECK (jenis IN ('UU', 'Perppu', 'PP', 'Perpres', 'Permenaker')),
    nomor               integer NOT NULL CHECK (nomor > 0),
    tahun               integer NOT NULL CHECK (tahun BETWEEN 1945 AND 2100),
    judul               text NOT NULL,
    -- Empat nilai: tingkat peraturan, mengikuti kosakata BPK.
    status              text NOT NULL
                            CHECK (status IN ('berlaku', 'berlaku_bersyarat', 'dicabut', 'dicabut_sebagian')),
    tanggal_diundangkan date,
    sumber_ln           text,
    url_sumber          text,
    UNIQUE (jenis, nomor, tahun)
);

COMMENT ON TABLE peraturan IS 'Satu baris per peraturan. Sumber kebenarannya data/manifest.csv.';

CREATE TABLE pasal (
    id           text PRIMARY KEY,
    peraturan_id text NOT NULL REFERENCES peraturan (id) ON DELETE CASCADE,
    -- Diisi untuk pasal hasil perubahan yang bersarang di dalam pasal lain,
    -- misalnya teks Pasal 59 UU 13/2003 yang hidup di dalam Pasal 81 UU 6/2023.
    -- Chunk seperti ini mewarisi status induknya.
    induk_id     text REFERENCES pasal (id) ON DELETE CASCADE,
    bab          text,
    bagian       text,
    -- Bertipe text, bukan integer, karena ada pasal sisipan bersuffix huruf
    -- seperti '88C' dan '153A'.
    nomor_pasal  text NOT NULL,
    nomor_ayat   integer CHECK (nomor_ayat IS NULL OR nomor_ayat > 0),
    -- Hanya diisi bila hukumnya memang menunjuk huruf, misalnya Pasal 80
    -- huruf a UU 6/2023 yang dicabut sementara huruf lainnya tetap berlaku.
    huruf        text,
    teks         text NOT NULL,
    -- Tiga nilai: tingkat pasal. Tidak ada 'dicabut_sebagian' di sini.
    status       text NOT NULL
                     CHECK (status IN ('berlaku', 'berlaku_bersyarat', 'dicabut')),
    -- Daftar pasal_id yang dirujuk pasal ini.
    dirujuk      text[] NOT NULL DEFAULT '{}',
    -- Konfigurasi 'indonesian' sudah diverifikasi ada di postgres:17-alpine,
    -- dan stemmer-nya mengupas imbuhan dengan benar: 'mengundurkan' -> 'undur',
    -- 'penggantian' -> 'ganti'. Bentuk dua argumen dengan nama konfigurasi
    -- eksplisit bersifat IMMUTABLE, jadi boleh dipakai di generated column.
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector('indonesian', teks)) STORED
);

COMMENT ON TABLE pasal IS 'Satu baris per chunk: satu pasal, atau satu ayat bila pasalnya panjang.';

CREATE INDEX pasal_tsv_idx       ON pasal USING GIN (tsv);
CREATE INDEX pasal_dirujuk_idx   ON pasal USING GIN (dirujuk);
CREATE INDEX pasal_peraturan_idx ON pasal (peraturan_id);
CREATE INDEX pasal_status_idx    ON pasal (status);
CREATE INDEX pasal_induk_idx     ON pasal (induk_id);

CREATE TABLE relasi_peraturan (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sumber_id       text NOT NULL REFERENCES peraturan (id) ON DELETE CASCADE,
    target_id       text NOT NULL REFERENCES peraturan (id) ON DELETE CASCADE,
    jenis           text NOT NULL CHECK (jenis IN ('mengubah', 'mencabut')),
    -- Daftar pasal yang terdampak. Kosong berarti seluruh peraturan target.
    pasal_terdampak text[] NOT NULL DEFAULT '{}',
    catatan         text,
    CHECK (sumber_id <> target_id),
    UNIQUE (sumber_id, target_id, jenis)
);

COMMENT ON TABLE relasi_peraturan IS 'Sumber kebenaran status pasal. Disemai dari blok "STATUS PERATURAN" di halaman detail BPK.';

CREATE TABLE chat_log (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    waktu      timestamptz NOT NULL DEFAULT now(),
    pertanyaan text NOT NULL,
    chunk_ids  text[] NOT NULL DEFAULT '{}',
    jawaban    text,
    latensi_ms integer
);

COMMENT ON TABLE chat_log IS 'Log pertanyaan tanpa data identitas. Tidak ada login, tidak ada IP.';

CREATE INDEX chat_log_waktu_idx ON chat_log (waktu DESC);
