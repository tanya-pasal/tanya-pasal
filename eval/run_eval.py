"""Harness evaluasi tanya-pasal.

Mode ``cepat`` mengukur 4 metrik deterministik lewat ``POST /api/retrieve``
tanpa memanggil LLM. Mode ``penuh`` belum diimplementasikan dan sengaja
keluar dengan kode 2 supaya target Make tidak hijau palsu.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
TESTSET_DIR = ROOT / "eval" / "testset"
RESULTS_DIR = ROOT / "eval" / "results"
KATEGORI_SAH = frozenset({"biasa", "rujukan_silang", "dicabut", "di_luar_cakupan"})
STATUS_SAH = frozenset({"berlaku", "berlaku_bersyarat", "dicabut"})
KATEGORI_LUAR = "di_luar_cakupan"
RECALL_K = 5


@dataclass(frozen=True)
class ButirTes:
    """Satu pertanyaan test set beserta acuan penilaiannya."""

    id: str
    pertanyaan: str
    pasal_acuan: tuple[str, ...]
    jawaban_acuan: str
    status_acuan: tuple[str, ...]
    kategori: str


@dataclass(frozen=True)
class HasilRetrieve:
    """Bentuk respons /api/retrieve yang sudah divalidasi."""

    ditolak: bool
    hasil: tuple[tuple[str, str], ...]


def _wajib_str(obj: dict[str, Any], kunci: str, konteks: str) -> str:
    nilai = obj.get(kunci)
    if not isinstance(nilai, str) or not nilai.strip():
        raise ValueError(f"{konteks}: field {kunci!r} wajib string tidak kosong")
    return nilai.strip()


def _daftar_str(obj: dict[str, Any], kunci: str, konteks: str) -> tuple[str, ...]:
    nilai = obj.get(kunci)
    if not isinstance(nilai, list) or not all(isinstance(x, str) and x.strip() for x in nilai):
        raise ValueError(f"{konteks}: field {kunci!r} wajib daftar string")
    return tuple(x.strip() for x in nilai)


def _butir_dari_objek(obj: Any, konteks: str) -> ButirTes:
    if not isinstance(obj, dict):
        raise ValueError(f"{konteks}: baris harus berupa objek JSON")

    kategori = _wajib_str(obj, "kategori", konteks)
    if kategori not in KATEGORI_SAH:
        raise ValueError(f"{konteks}: kategori tidak sah: {kategori!r}")

    pasal_acuan = _daftar_str(obj, "pasal_acuan", konteks)
    status_acuan = _daftar_str(obj, "status_acuan", konteks)
    if len(status_acuan) != len(pasal_acuan):
        raise ValueError(f"{konteks}: status_acuan harus sepanjang pasal_acuan")
    for status in status_acuan:
        if status not in STATUS_SAH:
            raise ValueError(f"{konteks}: status tidak sah: {status!r}")
    if kategori == KATEGORI_LUAR:
        if pasal_acuan:
            raise ValueError(f"{konteks}: pertanyaan di luar cakupan tidak boleh punya pasal_acuan")
    elif not pasal_acuan:
        raise ValueError(f"{konteks}: pertanyaan dalam cakupan wajib punya pasal_acuan")

    return ButirTes(
        id=_wajib_str(obj, "id", konteks),
        pertanyaan=_wajib_str(obj, "pertanyaan", konteks),
        pasal_acuan=pasal_acuan,
        jawaban_acuan=_wajib_str(obj, "jawaban_acuan", konteks),
        status_acuan=status_acuan,
        kategori=kategori,
    )


def muat_testset(directory: Path) -> list[ButirTes]:
    """Baca semua ``*.jsonl`` di direktori test set dengan urutan nama file."""
    if not directory.is_dir():
        raise ValueError(f"direktori test set tidak ditemukan: {directory}")
    berkas = sorted(directory.glob("*.jsonl"))
    if not berkas:
        raise ValueError(f"tidak ada berkas *.jsonl di {directory}")

    hasil: list[ButirTes] = []
    terlihat: set[str] = set()
    for path in berkas:
        with path.open(encoding="utf-8") as f:
            for nomor, baris in enumerate(f, start=1):
                isi = baris.strip()
                if not isi:
                    continue
                konteks = f"{path.name}:{nomor}"
                try:
                    obj = json.loads(isi)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{konteks}: JSON tidak sah: {exc}") from exc
                butir = _butir_dari_objek(obj, konteks)
                if butir.id in terlihat:
                    raise ValueError(f"{konteks}: id ganda: {butir.id!r}")
                terlihat.add(butir.id)
                hasil.append(butir)
    if not hasil:
        raise ValueError(f"test set di {directory} kosong")
    return hasil


def _urai_respons(obj: Any, konteks: str) -> HasilRetrieve:
    if not isinstance(obj, dict):
        raise RuntimeError(f"{konteks}: respons /api/retrieve harus objek JSON")
    ditolak = obj.get("ditolak")
    if not isinstance(ditolak, bool):
        raise RuntimeError(f"{konteks}: field 'ditolak' harus boolean")
    mentah = obj.get("hasil")
    if not isinstance(mentah, list):
        raise RuntimeError(f"{konteks}: field 'hasil' harus daftar")

    hasil: list[tuple[str, str]] = []
    for i, item in enumerate(mentah):
        if not isinstance(item, dict):
            raise RuntimeError(f"{konteks}: hasil[{i}] harus objek")
        pasal_id = item.get("pasal_id")
        status = item.get("status")
        if not isinstance(pasal_id, str) or not pasal_id:
            raise RuntimeError(f"{konteks}: hasil[{i}].pasal_id tidak sah")
        if not isinstance(status, str) or status not in STATUS_SAH:
            raise RuntimeError(f"{konteks}: hasil[{i}].status tidak sah: {status!r}")
        hasil.append((pasal_id, status))
    return HasilRetrieve(ditolak=ditolak, hasil=tuple(hasil))


def panggil_retrieve(client: httpx.Client, api_url: str, pertanyaan: str) -> HasilRetrieve:
    """Panggil ``POST /api/retrieve`` dan validasi bentuk responsnya."""
    url = f"{api_url.rstrip('/')}/api/retrieve"
    try:
        respons = client.post(url, json={"query": pertanyaan})
    except httpx.HTTPError as exc:
        raise RuntimeError(f"gagal menghubungi {url}: {exc}") from exc
    if respons.status_code != 200:
        potongan = respons.text[:300].replace("\n", " ")
        raise RuntimeError(f"{url} mengembalikan HTTP {respons.status_code}: {potongan}")
    try:
        data = respons.json()
    except ValueError as exc:
        raise RuntimeError(f"{url} mengembalikan JSON tidak sah") from exc
    return _urai_respons(data, url)


def evaluasi_butir(butir: ButirTes, respons: HasilRetrieve) -> dict[str, Any]:
    """Hitung kontribusi satu butir ke empat metrik ``eval-cepat``."""
    ids = [pasal_id for pasal_id, _ in respons.hasil]
    top5 = ids[:RECALL_K]
    acuan = set(butir.pasal_acuan)

    if butir.kategori == KATEGORI_LUAR:
        return {
            "id": butir.id,
            "kategori": butir.kategori,
            "ditolak": respons.ditolak,
            "hasil": ids,
            "recall_at_5": None,
            "mrr": None,
            "status_akurasi": None,
        }

    recall = len(set(top5) & acuan) / len(acuan)
    mrr = 0.0
    for peringkat, pasal_id in enumerate(ids, start=1):
        if pasal_id in acuan:
            mrr = 1.0 / peringkat
            break

    # Status dinilai untuk pasal acuan yang benar-benar muncul di top 5.
    status_harapan = dict(zip(butir.pasal_acuan, butir.status_acuan, strict=True))
    relevan = [
        status for pasal_id, status in respons.hasil[:RECALL_K] if pasal_id in status_harapan
    ]
    if relevan:
        status_akurasi = sum(
            1
            for (pasal_id, status) in respons.hasil[:RECALL_K]
            if pasal_id in status_harapan and status == status_harapan[pasal_id]
        ) / len(relevan)
    else:
        status_akurasi = 0.0

    return {
        "id": butir.id,
        "kategori": butir.kategori,
        "ditolak": respons.ditolak,
        "hasil": ids,
        "recall_at_5": recall,
        "mrr": mrr,
        "status_akurasi": status_akurasi,
    }


def hitung_metrik(rincian: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Agregasi rincian per butir menjadi empat metrik eval-cepat."""
    dalam = [r for r in rincian if r["recall_at_5"] is not None]
    luar = [r for r in rincian if r["recall_at_5"] is None]

    def rerata(nilai: list[float]) -> float:
        return round(sum(nilai) / len(nilai), 4) if nilai else 0.0

    return {
        "recall_at_5": rerata([r["recall_at_5"] for r in dalam]),
        "mrr": rerata([r["mrr"] for r in dalam]),
        "akurasi_penolakan": rerata([1.0 if r["ditolak"] else 0.0 for r in luar]),
        "akurasi_status_retrieval": rerata([r["status_akurasi"] for r in dalam]),
        "jumlah": {
            "total": len(rincian),
            "dalam_cakupan": len(dalam),
            "luar_cakupan": len(luar),
        },
    }


def jalankan_cepat(
    client: httpx.Client,
    butir: Sequence[ButirTes],
    api_url: str,
) -> dict[str, Any]:
    """Jalankan seluruh test set mode cepat dan kembalikan hasil lengkap."""
    rincian: list[dict[str, Any]] = []
    for item in butir:
        respons = panggil_retrieve(client, api_url, item.pertanyaan)
        rincian.append(evaluasi_butir(item, respons))
    return {
        "mode": "cepat",
        "api_url": api_url,
        "metrik": hitung_metrik(rincian),
        "per_pertanyaan": rincian,
    }


def simpan_hasil(hasil: Mapping[str, Any], output_dir: Path, *, waktu: datetime) -> Path:
    """Simpan hasil eval ke berkas bertanggal dan kembalikan path-nya."""
    output_dir.mkdir(parents=True, exist_ok=True)
    cap = waktu.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = output_dir / f"eval-{hasil.get('mode', 'cepat')}-{cap}.json"
    payload = {"waktu": waktu.astimezone(UTC).isoformat(), **hasil}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _cetak_ringkasan(metrik: Mapping[str, Any], path: Path) -> None:
    print(f"Recall@5                 : {metrik['recall_at_5']:.4f}")
    print(f"MRR                      : {metrik['mrr']:.4f}")
    print(f"Akurasi penolakan        : {metrik['akurasi_penolakan']:.4f}")
    print(f"Akurasi status retrieval : {metrik['akurasi_status_retrieval']:.4f}")
    jumlah = metrik["jumlah"]
    print(
        f"Jumlah pertanyaan        : {jumlah['total']} "
        f"({jumlah['dalam_cakupan']} dalam cakupan, {jumlah['luar_cakupan']} luar cakupan)"
    )
    print(f"Hasil disimpan ke        : {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("cepat", "penuh"), required=True)
    parser.add_argument("--testset", type=Path, default=TESTSET_DIR)
    parser.add_argument("--output", type=Path, default=RESULTS_DIR)
    parser.add_argument(
        "--api-url",
        default=os.environ.get("API_URL", "http://localhost:8000"),
    )
    args = parser.parse_args(argv)

    if args.mode == "penuh":
        print(
            "GAGAL: eval-penuh belum diimplementasikan; jalur /api/chat dan LLM "
            "belum ada. Gunakan --mode cepat.",
            file=sys.stderr,
        )
        return 2

    try:
        butir = muat_testset(args.testset)
        with httpx.Client(timeout=30.0) as client:
            hasil = jalankan_cepat(client, butir, args.api_url.rstrip("/"))
        path = simpan_hasil(hasil, args.output, waktu=datetime.now(UTC))
    except Exception as exc:  # noqa: BLE001 - CLI harus gagal dengan pesan jelas
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1

    _cetak_ringkasan(hasil["metrik"], path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
