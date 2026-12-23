"""Validasi test set yang tersimpan di repo."""

from __future__ import annotations

from eval.run_eval import TESTSET_DIR, muat_testset


def test_testset_repo_terbaca_dan_mencakup_semua_kategori() -> None:
    butir = muat_testset(TESTSET_DIR)
    assert len(butir) >= 25
    assert {b.kategori for b in butir} == {
        "biasa",
        "rujukan_silang",
        "dicabut",
        "di_luar_cakupan",
    }
    for b in butir:
        assert b.pertanyaan.strip()
        assert b.jawaban_acuan.strip()
