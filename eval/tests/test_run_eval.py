"""Test harness evaluasi: pemuatan test set, klien HTTP, dan metrik."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

import eval.run_eval as modul_eval
from eval.run_eval import (
    ButirTes,
    HasilChat,
    HasilRetrieve,
    KonteksPasal,
    PenilaianJawaban,
    PenilaiGemini,
    bangun_prompt_penilaian,
    evaluasi_butir,
    hitung_metrik,
    hitung_metrik_jawaban,
    jalankan_cepat,
    jalankan_penuh,
    main,
    muat_env,
    muat_testset,
    panggil_chat,
    panggil_pasal,
    panggil_retrieve,
    pos_penilaian,
    simpan_hasil,
    urai_kutipan,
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
        panggil_retrieve(client, "http://api.test", "x", tidur=lambda _: None)


def test_panggil_retrieve_gagal_koneksi() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("ditolak", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(RuntimeError, match="menghubungi"):
        panggil_retrieve(client, "http://api.test", "x", tidur=lambda _: None)


def test_panggil_retrieve_mengulang_galat_sementara() -> None:
    panggilan = 0
    tidur: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal panggilan
        panggilan += 1
        if panggilan == 1:
            return httpx.Response(503, json={"error": "sibuk"})
        if panggilan == 2:
            return httpx.Response(429, headers={"Retry-After": "7"}, json={"error": "x"})
        return httpx.Response(200, json={"ditolak": True, "hasil": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    hasil = panggil_retrieve(client, "http://api.test", "x", tidur=tidur.append)
    assert hasil == HasilRetrieve(ditolak=True, hasil=())
    assert panggilan == 3
    assert tidur == [2.0, 7.0]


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


def test_muat_env_memuat_kutipan_dan_tidak_menimpa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TP_UJI_A", raising=False)
    monkeypatch.setenv("TP_UJI_B", "asli")
    path = tmp_path / ".env"
    path.write_text(
        "# komentar\nTP_UJI_A='nilai satu'\nexport TP_UJI_B=\"baru\"\nBUKAN_BARIS_ENV\n",
        encoding="utf-8",
    )
    muat_env(path)
    assert os.environ["TP_UJI_A"] == "nilai satu"
    assert os.environ["TP_UJI_B"] == "asli"
    monkeypatch.delenv("TP_UJI_A", raising=False)


def test_urai_kutipan_berurutan_dan_mempertahankan_duplikat() -> None:
    teks = (
        "A [[pasal:uu-27-2026-p1]] B [[pasal:pp-35-2021-p8]] C [[pasal:uu-27-2026-p1]] [[catatan]]"
    )
    assert urai_kutipan(teks) == (
        "uu-27-2026-p1",
        "pp-35-2021-p8",
        "uu-27-2026-p1",
    )


def test_panggil_chat_mengurai_sse_dan_komentar() -> None:
    sse = (
        'event: token\ndata: {"teks":"Hak "}\n\n'
        ": komentar heartbeat\n\n"
        'event: token\ndata: {"teks":"cuti [[pasal:uu-27-2026-p118-a5]]."}\n\n'
        'event: selesai\ndata: {"pasal_ids":["uu-27-2026-p118-a5"],"ditolak":false}\n\n'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://api.test/api/chat"
        assert json.loads(request.content) == {"query": "Apa hak cuti?"}
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=sse.encode("utf-8"),
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    hasil = panggil_chat(client, "http://api.test/", "Apa hak cuti?", tidur=lambda _: None)
    assert hasil == HasilChat(
        teks="Hak cuti [[pasal:uu-27-2026-p118-a5]].",
        pasal_ids=("uu-27-2026-p118-a5",),
        ditolak=False,
    )


def test_panggil_chat_retry_429_dan_event_error() -> None:
    panggilan = 0
    tidur: list[float] = []
    sse_galat = 'event: error\ndata: {"error":"gagal menghasilkan jawaban"}\n\n'
    sse_ok = (
        'event: token\ndata: {"teks":"Jawaban."}\n\n'
        'event: selesai\ndata: {"pasal_ids":[],"ditolak":true}\n\n'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal panggilan
        panggilan += 1
        if panggilan == 1:
            return httpx.Response(429, headers={"Retry-After": "3"}, json={"error": "x"})
        if panggilan == 2:
            return httpx.Response(200, content=sse_galat.encode("utf-8"))
        return httpx.Response(200, content=sse_ok.encode("utf-8"))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    hasil = panggil_chat(client, "http://api.test", "x", tidur=tidur.append, maks_coba=3)
    assert hasil == HasilChat(teks="Jawaban.", pasal_ids=(), ditolak=True)
    assert panggilan == 3
    assert tidur == [3.0, 8.0]


def test_panggil_chat_menolak_http_400_tanpa_retry() -> None:
    panggilan = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal panggilan
        panggilan += 1
        return httpx.Response(400, json={"error": "query tidak boleh kosong"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(RuntimeError, match="HTTP 400"):
        panggil_chat(client, "http://api.test", "x", tidur=lambda _: None)
    assert panggilan == 1


def test_panggil_pasal_validasi_dan_metadata() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://api.test/api/pasal/uu-27-2026-p82"
        return httpx.Response(
            200,
            json={
                "id": "uu-27-2026-p82",
                "status": "berlaku",
                "nomor_pasal": "82",
                "teks": "Isi pasal.",
                "peraturan": {
                    "jenis": "UU",
                    "nomor": 27,
                    "tahun": 2026,
                    "judul": "Pelindungan Ketenagakerjaan",
                },
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    konteks = panggil_pasal(client, "http://api.test", "uu-27-2026-p82")
    assert konteks == KonteksPasal(
        id="uu-27-2026-p82",
        status="berlaku",
        nomor_pasal="82",
        peraturan="UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan",
        teks="Isi pasal.",
    )


def _konteks_uji(pasal_id: str = "p1", status: str = "berlaku") -> KonteksPasal:
    return KonteksPasal(
        id=pasal_id,
        status=status,
        nomor_pasal="1",
        peraturan="UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan",
        teks="Teks pasal uji.",
    )


def test_pos_penilaian_menghitung_empat_metrik() -> None:
    konteks = {"p1": _konteks_uji("p1"), "p2": _konteks_uji("p2", "dicabut")}
    obj = {
        "relevansi_skor": 0.5,
        "klaim": [
            {"teks": "klaim benar", "didukung_konteks": True},
            {"teks": "klaim salah", "didukung_konteks": False},
        ],
        "sitasi": [
            {"pasal_id": "p1", "klaim": "klaim benar", "didukung": True},
            {"pasal_id": "p2", "klaim": "klaim salah", "didukung": False},
        ],
        "status": [
            {"pasal_id": "p1", "status_benar": True, "alasan": "sesuai"},
            {"pasal_id": "p2", "status_benar": False, "alasan": "tidak disebut"},
        ],
    }
    penilaian = pos_penilaian(obj, kutipan=("p1", "p2"), konteks=konteks)
    assert penilaian.metrik() == {
        "faithfulness": 0.5,
        "answer_relevancy": 0.5,
        "akurasi_sitasi": 0.5,
        "akurasi_pernyataan_status": 0.5,
    }
    assert penilaian.ke_dict()["status"][1]["status_benar"] is False


def test_pos_penilaian_menolak_urutan_sitasi_dan_skor_tidak_sah() -> None:
    konteks = {"p1": _konteks_uji("p1")}
    dasar = {
        "relevansi_skor": 1.0,
        "klaim": [],
        "sitasi": [{"pasal_id": "p1", "klaim": "k", "didukung": True}],
        "status": [{"pasal_id": "p1", "status_benar": True, "alasan": "ok"}],
    }
    with pytest.raises(ValueError, match="tidak sama"):
        pos_penilaian(dasar, kutipan=("p1", "p1"), konteks=konteks)
    salah = {**dasar, "relevansi_skor": 2.0}
    with pytest.raises(ValueError, match="relevansi_skor"):
        pos_penilaian(salah, kutipan=("p1",), konteks=konteks)


def test_penilai_gemini_retry_validasi_dan_payload() -> None:
    konteks = [_konteks_uji("p1")]
    butir = _butir("q1", pasal=("p1",), status=("berlaku",))
    jawaban = "Jawaban [[pasal:p1]]."
    badan_permintaan: list[dict[str, object]] = []
    tidur: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "rahasia"
        badan_permintaan.append(json.loads(request.content))
        if len(badan_permintaan) == 1:
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "bukan json"}]}}]},
            )
        penilaian = {
            "relevansi_skor": 1,
            "klaim": [{"teks": "isi", "didukung_konteks": True}],
            "sitasi": [{"pasal_id": "p1", "klaim": "isi", "didukung": True}],
            "status": [{"pasal_id": "p1", "status_benar": True, "alasan": "berlaku"}],
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(penilaian)}]}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    penilai = PenilaiGemini(
        "rahasia",
        "gemini-uji",
        client,
        maks_coba=2,
        jeda_awal=0.5,
        tidur=tidur.append,
    )
    penilaian = penilai.nilai_butir(butir, jawaban, konteks, ("p1",))
    assert penilaian.metrik() == {
        "faithfulness": 1.0,
        "answer_relevancy": 1.0,
        "akurasi_sitasi": 1.0,
        "akurasi_pernyataan_status": 1.0,
    }
    assert tidur == [0.5]
    assert len(badan_permintaan) == 2
    pertama = badan_permintaan[0]
    assert pertama["generationConfig"] == {
        "temperature": 0,
        "responseMimeType": "application/json",
    }
    teks_pengguna = pertama["contents"][0]["parts"][0]["text"]  # type: ignore[index]
    assert "PERTANYAAN:" in teks_pengguna
    assert "DAFTAR SITASI BERURUTAN:" in teks_pengguna


def test_bangun_prompt_penilaian_memuat_daftar_sitasi_dan_status() -> None:
    butir = _butir("q1", pasal=("p1",), status=("berlaku",))
    konteks = [_konteks_uji("p1"), _konteks_uji("p2", "dicabut")]
    sistem, pengguna = bangun_prompt_penilaian(
        butir, "Jawaban [[pasal:p1]] [[pasal:p2]]", konteks, ("p1", "p2", "p1")
    )
    assert "status_benar" in sistem
    assert "1. p1" in pengguna
    assert "1. p1 - status di konteks: berlaku" in pengguna
    assert "2. p2 - status di konteks: dicabut" in pengguna
    assert "pasal_id: p2" in pengguna


def test_hitung_metrik_jawaban_hanya_butir_dinilai() -> None:
    rincian = [
        {
            "faithfulness": 1.0,
            "answer_relevancy": 0.5,
            "akurasi_sitasi": 1.0,
            "akurasi_pernyataan_status": 0.0,
        },
        {
            "faithfulness": 0.0,
            "answer_relevancy": 1.0,
            "akurasi_sitasi": 0.0,
            "akurasi_pernyataan_status": 1.0,
        },
        {
            "faithfulness": None,
            "answer_relevancy": None,
            "akurasi_sitasi": None,
            "akurasi_pernyataan_status": None,
        },
    ]
    metrik = hitung_metrik_jawaban(rincian)
    assert metrik == {
        "faithfulness": 0.5,
        "answer_relevancy": 0.75,
        "akurasi_sitasi": 0.5,
        "akurasi_pernyataan_status": 0.5,
        "jumlah_dinilai_jawaban": 2,
    }


class _PenilaiTetap:
    def __init__(self) -> None:
        self.dipanggil: list[tuple[str, str, tuple[str, ...]]] = []

    def nilai_butir(
        self,
        butir: ButirTes,
        jawaban: str,
        konteks: list[KonteksPasal],
        kutipan: tuple[str, ...],
    ) -> PenilaianJawaban:
        assert konteks[0].id == "uu-27-2026-p1"
        self.dipanggil.append((butir.id, jawaban, tuple(kutipan)))
        return PenilaianJawaban(
            relevansi=1.0,
            klaim=(("klaim", True),),
            sitasi=(("uu-27-2026-p1", "klaim", True),),
            status=(("uu-27-2026-p1", True, "berlaku"),),
        )


def test_jalankan_penuh_menggabungkan_metrik_dan_menilai_dalam_cakupan() -> None:
    in_scope = ButirTes(
        id="q1",
        pertanyaan="Pertanyaan dalam?",
        pasal_acuan=("uu-27-2026-p1",),
        jawaban_acuan="Jawaban acuan.",
        status_acuan=("berlaku",),
        kategori="biasa",
    )
    out_scope = ButirTes(
        id="x1",
        pertanyaan="Pertanyaan luar?",
        pasal_acuan=(),
        jawaban_acuan="Di luar cakupan.",
        status_acuan=(),
        kategori="di_luar_cakupan",
    )
    sse_dalam = (
        'event: token\ndata: {"teks":"Jawaban [[pasal:uu-27-2026-p1]]."}\n\n'
        'event: selesai\ndata: {"pasal_ids":["uu-27-2026-p1"],"ditolak":false}\n\n'
    )
    sse_luar = (
        'event: token\ndata: {"teks":"Maaf, aturan tidak ditemukan."}\n\n'
        'event: selesai\ndata: {"pasal_ids":[],"ditolak":true}\n\n'
    )
    panggilan_pasal = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal panggilan_pasal
        jalur = request.url.path
        if jalur == "/api/retrieve":
            query = json.loads(request.content)["query"]
            if "luar" in query:
                return httpx.Response(200, json={"ditolak": True, "hasil": []})
            return httpx.Response(
                200,
                json={
                    "ditolak": False,
                    "hasil": [{"pasal_id": "uu-27-2026-p1", "status": "berlaku"}],
                },
            )
        if jalur == "/api/chat":
            query = json.loads(request.content)["query"]
            sse = sse_luar if "luar" in query else sse_dalam
            return httpx.Response(200, content=sse.encode("utf-8"))
        if jalur == "/api/pasal/uu-27-2026-p1":
            panggilan_pasal += 1
            return httpx.Response(
                200,
                json={
                    "id": "uu-27-2026-p1",
                    "status": "berlaku",
                    "nomor_pasal": "1",
                    "teks": "Teks pasal.",
                    "peraturan": {
                        "jenis": "UU",
                        "nomor": 27,
                        "tahun": 2026,
                        "judul": "Pelindungan Ketenagakerjaan",
                    },
                },
            )
        return httpx.Response(404, json={"error": "tidak ada"})

    penilai = _PenilaiTetap()
    client = httpx.Client(transport=httpx.MockTransport(handler))
    hasil = jalankan_penuh(
        client, [in_scope, out_scope], "http://api.test", penilai, tidur=lambda _: None
    )
    assert hasil["mode"] == "penuh"
    metrik = hasil["metrik"]
    assert metrik["recall_at_5"] == 1.0
    assert metrik["mrr"] == 1.0
    assert metrik["akurasi_penolakan"] == 1.0
    assert metrik["akurasi_status_retrieval"] == 1.0
    assert metrik["faithfulness"] == 1.0
    assert metrik["answer_relevancy"] == 1.0
    assert metrik["akurasi_sitasi"] == 1.0
    assert metrik["akurasi_pernyataan_status"] == 1.0
    assert metrik["jumlah_dinilai_jawaban"] == 1
    assert penilai.dipanggil == [("q1", "Jawaban [[pasal:uu-27-2026-p1]].", ("uu-27-2026-p1",))]
    assert panggilan_pasal == 1
    rincian_q1, rincian_x1 = hasil["per_pertanyaan"]
    assert rincian_q1["ditolak_chat"] is False
    assert rincian_q1["penilaian"]["status"][0]["status_benar"] is True
    assert rincian_x1["ditolak_chat"] is True
    assert rincian_x1["faithfulness"] is None
    assert rincian_x1["jawaban"] == "Maaf, aturan tidak ditemukan."


def test_jalankan_penuh_memberi_nol_bila_dalam_cakupan_ditolak_chat() -> None:
    butir = _butir("q1")
    sse = (
        'event: token\ndata: {"teks":"Maaf, aturan tidak ditemukan."}\n\n'
        'event: selesai\ndata: {"pasal_ids":[],"ditolak":true}\n\n'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/retrieve":
            return httpx.Response(
                200,
                json={
                    "ditolak": False,
                    "hasil": [{"pasal_id": "uu-27-2026-p1", "status": "berlaku"}],
                },
            )
        return httpx.Response(200, content=sse.encode("utf-8"))

    class _PenilaiTidakBolehDipanggil:
        def nilai_butir(
            self,
            butir: ButirTes,
            jawaban: str,
            konteks: list[KonteksPasal],
            kutipan: tuple[str, ...],
        ) -> PenilaianJawaban:
            raise AssertionError("penilai tidak boleh dipanggil saat chat menolak")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    hasil = jalankan_penuh(
        client,
        [butir],
        "http://api.test",
        _PenilaiTidakBolehDipanggil(),
        tidur=lambda _: None,
    )
    rincian = hasil["per_pertanyaan"][0]
    assert rincian["ditolak_chat"] is True
    assert rincian["faithfulness"] == 0.0
    assert rincian["answer_relevancy"] == 0.0
    assert rincian["akurasi_sitasi"] == 0.0
    assert rincian["akurasi_pernyataan_status"] == 0.0


def test_main_mode_penuh_tanpa_api_key_gagal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(modul_eval, "muat_env", lambda _path: None)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert main(["--mode", "penuh"]) == 1
    assert "LLM_API_KEY" in capsys.readouterr().err
