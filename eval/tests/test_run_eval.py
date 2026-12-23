"""Test harness evaluasi: pemuatan test set, klien HTTP, dan metrik."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from eval.run_eval import (
    ButirTes,
    HasilRetrieve,
    evaluasi_butir,
    hitung_metrik,
    jalankan_cepat,
    main,
    muat_testset,
    panggil_retrieve,
    simpan_hasil,
)


def _tulis_jsonl(path: Path, baris: list[dict[str, object]]) -> None:
    path.write_text(
        "".join(json.dumps(b, ensure_ascii=False) + "\n" for b in baris),
        encoding="utf-8",
    )


def _butir(
    butir_id: str,
    *,
    kategori: str = "biasa",
    pasal: tuple[str, ...] = ("uu-27-2026-p1",),
    status: tuple[str, ...] = ("berlaku",),
) -> ButirTes:
    return ButirTes(
        id=butir_id,
        pertanyaan="Pertanyaan uji?",
        pasal_acuan=pasal,
        jawaban_acuan="Jawaban uji.",
        status_acuan=status,
        kategori=kategori,
    )


def test_muat_testset_membaca_semua_jsonl_berurut(tmp_path: Path) -> None:
    baris = {
        "id": "q1",
        "pertanyaan": "Apa itu PKWT?",
        "pasal_acuan": ["uu-27-2026-p1"],
        "jawaban_acuan": "Jawaban.",
        "status_acuan": ["berlaku"],
        "kategori": "biasa",
    }
    _tulis_jsonl(tmp_path / "b.jsonl", [{**baris, "id": "q2"}])
    _tulis_jsonl(tmp_path / "a.jsonl", [baris])
    butir = muat_testset(tmp_path)
    assert [b.id for b in butir] == ["q1", "q2"]


@pytest.mark.parametrize(
    ("datang", "pesan"),
    [
        (
            {
                "id": "q1",
                "pertanyaan": "x",
                "pasal_acuan": [],
                "jawaban_acuan": "y",
                "status_acuan": [],
                "kategori": "biasa",
            },
            "wajib punya pasal_acuan",
        ),
        (
            {
                "id": "q1",
                "pertanyaan": "x",
                "pasal_acuan": ["uu-27-2026-p1"],
                "jawaban_acuan": "y",
                "status_acuan": [],
                "kategori": "biasa",
            },
            "sepanjang",
        ),
        (
            {
                "id": "q1",
                "pertanyaan": "x",
                "pasal_acuan": ["uu-27-2026-p1"],
                "jawaban_acuan": "y",
                "status_acuan": ["hilang"],
                "kategori": "biasa",
            },
            "status tidak sah",
        ),
        (
            {
                "id": "q1",
                "pertanyaan": "x",
                "pasal_acuan": [],
                "jawaban_acuan": "y",
                "status_acuan": [],
                "kategori": "aneh",
            },
            "kategori tidak sah",
        ),
        (
            {
                "id": "q1",
                "pertanyaan": "x",
                "pasal_acuan": ["uu-27-2026-p1"],
                "jawaban_acuan": "y",
                "status_acuan": ["berlaku"],
                "kategori": "di_luar_cakupan",
            },
            "tidak boleh punya pasal_acuan",
        ),
        (
            {
                "id": "q1",
                "pertanyaan": "x",
                "jawaban_acuan": "y",
                "status_acuan": [],
                "kategori": "di_luar_cakupan",
            },
            "pasal_acuan",
        ),
    ],
)
def test_muat_testset_menolak_data_tidak_sah(tmp_path: Path, datang: dict, pesan: str) -> None:
    _tulis_jsonl(tmp_path / "a.jsonl", [datang])
    with pytest.raises(ValueError, match=pesan):
        muat_testset(tmp_path)


def test_muat_testset_menolak_id_ganda_dan_json_rusak(tmp_path: Path) -> None:
    baris = {
        "id": "q1",
        "pertanyaan": "x",
        "pasal_acuan": ["uu-27-2026-p1"],
        "jawaban_acuan": "y",
        "status_acuan": ["berlaku"],
        "kategori": "biasa",
    }
    _tulis_jsonl(tmp_path / "a.jsonl", [baris, baris])
    with pytest.raises(ValueError, match="ganda"):
        muat_testset(tmp_path)

    (tmp_path / "a.jsonl").write_text("{rusak\n", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON tidak sah"):
        muat_testset(tmp_path)


def test_panggil_retrieve_dan_validasi_respons() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://api.test/api/retrieve"
        assert json.loads(request.content) == {"query": "pesangon"}
        return httpx.Response(
            200,
            json={
                "query": "pesangon",
                "ditolak": False,
                "hasil": [
                    {"pasal_id": "uu-27-2026-p156", "status": "berlaku"},
                ],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    hasil = panggil_retrieve(client, "http://api.test/", "pesangon")
    assert hasil == HasilRetrieve(ditolak=False, hasil=(("uu-27-2026-p156", "berlaku"),))


@pytest.mark.parametrize(
    ("status", "body", "pesan"),
    [
        (500, {"error": "rusak"}, "HTTP 500"),
        (200, {"ditolak": "tidak", "hasil": []}, "boolean"),
        (200, {"ditolak": False, "hasil": {}}, "daftar"),
        (200, {"ditolak": False, "hasil": [{"pasal_id": "x"}]}, "status tidak sah"),
        (200, {"ditolak": False, "hasil": [{"status": "berlaku"}]}, "pasal_id"),
    ],
)
def test_panggil_retrieve_menolak_respons_tidak_sah(
    status: int, body: dict[str, object], pesan: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(RuntimeError, match=pesan):
        panggil_retrieve(client, "http://api.test", "x")


def test_panggil_retrieve_gagal_koneksi() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("ditolak", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(RuntimeError, match="menghubungi"):
        panggil_retrieve(client, "http://api.test", "x")


def test_evaluasi_dan_metrik_empat_angka() -> None:
    b1 = _butir("q1")
    b2 = _butir(
        "q2",
        pasal=("uu-13-2003-p1", "uu-13-2003-p2"),
        status=("dicabut", "dicabut"),
        kategori="dicabut",
    )
    b3 = _butir("q3")
    luar1 = _butir("x1", kategori="di_luar_cakupan", pasal=(), status=())
    luar2 = _butir("x2", kategori="di_luar_cakupan", pasal=(), status=())

    r1 = evaluasi_butir(
        b1,
        HasilRetrieve(
            ditolak=False,
            hasil=(("uu-27-2026-p1", "berlaku"), ("uu-27-2026-p2", "berlaku")),
        ),
    )
    # q2: hanya satu dari dua acuan di top5, status benar; peringkat 2 -> MRR .5
    r2 = evaluasi_butir(
        b2,
        HasilRetrieve(
            ditolak=False,
            hasil=(
                ("uu-27-2026-p9", "berlaku"),
                ("uu-13-2003-p1", "dicabut"),
            ),
        ),
    )
    # q3: acuan muncul peringkat 1 tetapi status salah.
    r3 = evaluasi_butir(
        b3,
        HasilRetrieve(ditolak=False, hasil=(("uu-27-2026-p1", "dicabut"),)),
    )
    r4 = evaluasi_butir(luar1, HasilRetrieve(ditolak=True, hasil=()))
    r5 = evaluasi_butir(luar2, HasilRetrieve(ditolak=False, hasil=(("uu-27-2026-p1", "berlaku"),)))

    assert r1["recall_at_5"] == 1.0
    assert r1["mrr"] == 1.0
    assert r1["status_akurasi"] == 1.0
    assert r2["recall_at_5"] == 0.5
    assert r2["mrr"] == 0.5
    assert r2["status_akurasi"] == 1.0
    assert r3["recall_at_5"] == 1.0
    assert r3["status_akurasi"] == 0.0
    assert r4["recall_at_5"] is None
    assert r4["ditolak"] is True

    metrik = hitung_metrik([r1, r2, r3, r4, r5])
    assert metrik["recall_at_5"] == pytest.approx(0.8333, abs=1e-4)
    assert metrik["mrr"] == pytest.approx(0.8333, abs=1e-4)
    assert metrik["akurasi_penolakan"] == 0.5
    assert metrik["akurasi_status_retrieval"] == pytest.approx(0.6667, abs=1e-4)
    assert metrik["jumlah"] == {"total": 5, "dalam_cakupan": 3, "luar_cakupan": 2}


def test_jalankan_cepat_dan_simpan_hasil(tmp_path: Path) -> None:
    butir = [
        _butir("q1"),
        _butir("x1", kategori="di_luar_cakupan", pasal=(), status=()),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "ditolak": True,
                "hasil": [],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    hasil = jalankan_cepat(client, butir, "http://api.test")
    assert hasil["metrik"]["akurasi_penolakan"] == 1.0
    assert hasil["metrik"]["recall_at_5"] == 0.0

    waktu = datetime(2026, 12, 23, 10, 11, 12, tzinfo=UTC)
    path = simpan_hasil(hasil, tmp_path / "results", waktu=waktu)
    assert path.name == "eval-cepat-20261223T101112Z.json"
    isi = json.loads(path.read_text(encoding="utf-8"))
    assert isi["waktu"] == "2026-12-23T10:11:12+00:00"
    assert isi["mode"] == "cepat"
    assert isi["metrik"]["jumlah"]["total"] == 2


def test_main_mode_penuh_keluar_kode_dua(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--mode", "penuh"]) == 2
    assert "belum diimplementasikan" in capsys.readouterr().err
