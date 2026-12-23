"""Validasi test set yang tersimpan di repo."""

from __future__ import annotations

from eval.run_eval import TESTSET_DIR, muat_testset

CALIBRATION_DIR = TESTSET_DIR.parent / "calibration"


def test_testset_repo_terbaca_dan_mencakup_semua_kategori() -> None:
    butir = muat_testset(TESTSET_DIR)
    assert len(butir) >= 100
    assert {b.kategori for b in butir} == {
        "biasa",
        "rujukan_silang",
        "dicabut",
        "di_luar_cakupan",
    }
    assert len({b.pertanyaan for b in butir}) == len(butir)
    for b in butir:
        assert b.pertanyaan.strip()
        assert b.jawaban_acuan.strip()


def test_kalibrasi_terpisah_dari_testset_dan_valid() -> None:
    testset = muat_testset(TESTSET_DIR)
    kalibrasi = muat_testset(CALIBRATION_DIR)
    assert len(kalibrasi) >= 18
    assert {b.kategori for b in kalibrasi} == {
        "biasa",
        "dicabut",
        "di_luar_cakupan",
    }
    assert {b.id for b in kalibrasi}.isdisjoint({b.id for b in testset})
    assert {b.pertanyaan for b in kalibrasi}.isdisjoint({b.pertanyaan for b in testset})
    for b in kalibrasi:
        assert b.pertanyaan.strip()
        assert b.jawaban_acuan.strip()
