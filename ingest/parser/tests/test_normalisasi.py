"""Test table-driven untuk normalisasi galat OCR."""

from __future__ import annotations

import pytest

from ingest.parser.normalisasi import normalisasi_teks


@pytest.mark.parametrize(
    ("masukan", "harapan"),
    [
        # Penanda ayat yang tanda kurungnya rusak.
        ("ayat (21", "ayat (2)"),
        ("ayat (21, Pasal 71", "ayat (2), Pasal 71"),
        ("ayat (41 ", "ayat (4) "),
        ("ayat (71 ", "ayat (7) "),
        ("ayat (211,", "ayat (2),"),
        ("ayat l4l", "ayat (4)"),
        ("l2l Ketentuan", "(2) Ketentuan"),
        ("l7l Ketentuan", "(7) Ketentuan"),
        ("(l) Perluasan", "(1) Perluasan"),
        ("(i) Pekerja", "(1) Pekerja"),
        ("( 1) Ketentuan", "(1) Ketentuan"),
        ("1) Perjanjian", "(1) Perjanjian"),
        ("2l Perjanjian", "(2) Perjanjian"),
        ("l2t Perjanjian", "(2) Perjanjian"),
        ("(U Dalam", "(1) Dalam"),
        ("(2t Dalam", "(2) Dalam"),
        ("(7t Ketentuan", "(7) Ketentuan"),
        ("(s) Ketentuan", "(5) Ketentuan"),
        # Huruf dan kata yang ikut rusak.
        ("Tahun 2OO3", "Tahun 2003"),
        ("Pasal 8O", "Pasal 80"),
        ("Pasal 9O", "Pasal 90"),
        ("Pasal 16O", "Pasal 160"),
        ("Pasal L72", "Pasal 172"),
        ("Pasal T4", "Pasal 74"),
        ("Pasal 1 1", "Pasal 11"),
        ("Pasal 1l 1", "Pasal 111"),
        ("PasaJ22", "Pasal 22"),
        ("Pasd223", "Pasal 223"),
        ("PaseJ 227", "Pasal 227"),
        ("PasaT 274", "Pasal 274"),
        ("Pasa1222", "Pasal 222"),
        ("Pasal2lT ayat (3)", "Pasal 217 ayat (3)"),
        ("Pasal2O7", "Pasal 207"),
        ("PasaJL27", "Pasal 127"),
        ("Bagran Kesatu", "Bagian Kesatu"),
        ("Bogian Kesatu", "Bagian Kesatu"),
        ("BagianKedua", "Bagian Kedua"),
        ("Paragral 2", "Paragraf 2"),
        ("Paragraf2", "Paragraf 2"),
        ("Da1am hal", "Dalam hal"),
        (
            "                                 . Pasal 237",
            "                                 Pasal 237",
        ),
        # Masukan bersih tidak berubah.
        ("Pasal 160", "Pasal 160"),
        ("Pasal 28D", "Pasal 28D"),
        ("Pasal 88C ayat (2)", "Pasal 88C ayat (2)"),
        ("(1) Ketentuan umum.", "(1) Ketentuan umum."),
    ],
)
def test_pola_normalisasi(masukan: str, harapan: str) -> None:
    assert normalisasi_teks(masukan) == harapan


@pytest.mark.parametrize(
    "masukan",
    [
        "ayat (21",
        "l2l Ketentuan",
        "Pasal2lT ayat (3)",
        "BagianKedua",
        "Tahun 2OO3",
        "                                 . Pasal 237",
    ],
)
def test_normalisasi_idempoten(masukan: str) -> None:
    sekali = normalisasi_teks(masukan)
    assert normalisasi_teks(sekali) == sekali
