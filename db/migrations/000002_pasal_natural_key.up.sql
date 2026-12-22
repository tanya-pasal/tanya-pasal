-- Natural key untuk pasal: satu kombinasi (peraturan, nomor pasal, ayat, huruf)
-- hanya boleh muncul sekali. Pasal_id tetap primary key, tetapi tanpa constraint
-- ini perubahan kecil pada derivasi id parser akan menghasilkan duplikat diam-diam
-- alih-alih gagal saat ingest.
--
-- NULLS NOT DISTINCT dipakai karena nomor_ayat dan huruf memang sering NULL
-- (pasal tanpa ayat atau tanpa rujukan huruf). Perilaku default UNIQUE
-- menganggap setiap NULL berbeda, sehingga constraint ini tidak akan menolak
-- apa pun untuk baris-baris tersebut.

ALTER TABLE pasal
    ADD CONSTRAINT pasal_natural_key
    UNIQUE NULLS NOT DISTINCT (peraturan_id, nomor_pasal, nomor_ayat, huruf);
