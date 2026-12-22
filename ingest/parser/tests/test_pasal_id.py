"""Test table-driven untuk pembentukan dan validasi ``pasal_id``."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingest.parser.normalisasi import SUFFIX_SAH
from ingest.parser.pasal_id import (
    bentuk_pasal_id,
    urai_pasal_id,
    validasi_pasal_id,
)

TESTDATA = Path(__file__).resolve().parent.parent / "testdata"


def test_daftar_putih_suffix_sama_dengan_fixture() -> None:
    isi_fixture = (TESTDATA / "suffix_pasal.txt").read_text(encoding="utf-8")
    suffix_fixture = {baris.strip() for baris in isi_fixture.splitlines() if baris.strip()}
    assert set(SUFFIX_SAH) == suffix_fixture


@pytest.mark.parametrize(
    ("kwargs", "harapan"),
    [
        ({"peraturan": "uu-27-2026", "pasal": "156", "ayat": 2}, "uu-27-2026-p156-a2"),
        ({"peraturan": "pp-35-2021", "pasal": "15"}, "pp-35-2021-p15"),
        ({"peraturan": "uu-13-2003", "pasal": "59", "ayat": 2}, "uu-13-2003-p59-a2"),
        (
            {
                "peraturan": "uu-6-2023",
                "badan": "lmp",
                "pasal": "81",
                "sasaran": "uu13p59",
                "ayat": 2,
            },
            "uu-6-2023-lmp-p81-uu13p59-a2",
        ),
        (
            {"peraturan": "uu-6-2023", "badan": "lmp", "pasal": "81", "sasaran": "uu13p88c"},
            "uu-6-2023-lmp-p81-uu13p88c",
        ),
        (
            {"peraturan": "uu-6-2023", "badan": "lmp", "pasal": "80", "huruf": "a"},
            "uu-6-2023-lmp-p80-ha",
        ),
        ({"peraturan": "uu-6-2023", "badan": "bt", "pasal": "1"}, "uu-6-2023-bt-p1"),
        ({"peraturan": "UU-27-2026", "pasal": "88C"}, "uu-27-2026-p88c"),
    ],
)
def test_bentuk_pasal_id(kwargs: dict[str, object], harapan: str) -> None:
    assert bentuk_pasal_id(**kwargs) == harapan
    assert validasi_pasal_id(harapan)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"peraturan": "uu-27", "pasal": "1"},
        {"peraturan": "uu-27-2026", "pasal": "0"},
        {"peraturan": "uu-27-2026", "pasal": "16O"},
        {"peraturan": "uu-27-2026", "pasal": "9O"},
        {"peraturan": "uu-27-2026", "pasal": "1", "badan": "lain"},
        {"peraturan": "uu-27-2026", "pasal": "1", "ayat": 0},
        {"peraturan": "uu-27-2026", "pasal": "1", "huruf": "ab"},
        {"peraturan": "uu-27-2026", "pasal": "1", "sasaran": "uu13p8o"},
        {"peraturan": "uu-27-2026", "pasal": "1", "sasaran": "uu-13-p88c"},
    ],
)
def test_bentuk_pasal_id_menolak_masukan_tidak_sah(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        bentuk_pasal_id(**kwargs)


@pytest.mark.parametrize(
    ("pasal_id", "harapan"),
    [
        (
            "uu-6-2023-lmp-p81-uu13p59-a2",
            ("uu", "6", "2023", "lmp", "81", None, "uu13p59", 2, None),
        ),
        (
            "uu-6-2023-lmp-p80-ha",
            ("uu", "6", "2023", "lmp", "80", None, None, None, "a"),
        ),
        (
            "uu-27-2026-p88c-a2-hb",
            ("uu", "27", "2026", None, "88", "c", None, 2, "b"),
        ),
    ],
)
def test_urai_pasal_id(pasal_id: str, harapan: tuple[object, ...]) -> None:
    rincian = urai_pasal_id(pasal_id)
    assert (
        rincian.jenis,
        rincian.nomor_peraturan,
        rincian.tahun,
        rincian.badan,
        rincian.nomor_pasal,
        rincian.suffix_pasal,
        rincian.sasaran,
        rincian.ayat,
        rincian.huruf,
    ) == harapan


@pytest.mark.parametrize(
    "pasal_id",
    [
        "",
        "UU-27-2026-p156",
        "uu-27-2026-P156",
        " uu-27-2026-p156",
        "uu-27-2026-p16o",
        "uu-27-2026-p9o",
        "uu-27-2026-p0",
        "uu-27-2026-p156-a0",
        "uu-27-2026-p156-a2-hA",
        "uu-27-2026-p156-a2-extra",
        "uu-27-2026-bt-lmp-p1",
        "uu-27-2026-p156-a2-hb-hc",
        "uu-27-2026-lain-p1",
        "uu-27-p1",
    ],
)
def test_validasi_pasal_id_menolak_format_salah(pasal_id: str) -> None:
    assert not validasi_pasal_id(pasal_id)
    with pytest.raises(ValueError):
        urai_pasal_id(pasal_id)
