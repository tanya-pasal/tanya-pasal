"""Harness evaluasi tanya-pasal.

Mode ``cepat`` mengukur 4 metrik retrieval deterministik lewat
``POST /api/retrieve`` tanpa memanggil LLM. Mode ``penuh`` menjalankan metrik
``cepat`` ditambah 4 metrik berbasis jawaban lewat ``POST /api/chat``: jawaban
dinilai oleh LLM judge (``LLM_MODEL_JUDGE``) terhadap konteks retrieval.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx

ROOT = Path(__file__).resolve().parent.parent
TESTSET_DIR = ROOT / "eval" / "testset"
RESULTS_DIR = ROOT / "eval" / "results"
KATEGORI_SAH = frozenset({"biasa", "rujukan_silang", "dicabut", "di_luar_cakupan"})
STATUS_SAH = frozenset({"berlaku", "berlaku_bersyarat", "dicabut"})
KATEGORI_LUAR = "di_luar_cakupan"
RECALL_K = 5
POLA_SITASI = re.compile(r"\[\[pasal:([a-z0-9-]+)\]\]")
URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
KUNCI_METRIK_JAWABAN = (
    "faithfulness",
    "answer_relevancy",
    "akurasi_sitasi",
    "akurasi_pernyataan_status",
)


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


@dataclass(frozen=True)
class HasilChat:
    """Keluaran POST /api/chat yang dikumpulkan dari aliran SSE."""

    teks: str
    pasal_ids: tuple[str, ...]
    ditolak: bool


@dataclass(frozen=True)
class KonteksPasal:
    """Teks pasal asli dari GET /api/pasal/{id} untuk penilaian jawaban."""

    id: str
    status: str
    nomor_pasal: str
    peraturan: str
    teks: str


@dataclass(frozen=True)
class PenilaianJawaban:
    """Hasil penilaian LLM judge untuk satu jawaban."""

    relevansi: float
    klaim: tuple[tuple[str, bool], ...]
    sitasi: tuple[tuple[str, str, bool], ...]
    status: tuple[tuple[str, bool, str], ...]

    def metrik(self) -> dict[str, float]:
        def rasio(nilai: Sequence[bool]) -> float:
            if not nilai:
                return 0.0
            return round(sum(1 for x in nilai if x) / len(nilai), 4)

        return {
            "faithfulness": rasio([didukung for _, didukung in self.klaim]),
            "answer_relevancy": round(self.relevansi, 4),
            "akurasi_sitasi": rasio([didukung for _, _, didukung in self.sitasi]),
            "akurasi_pernyataan_status": rasio([benar for _, benar, _ in self.status]),
        }

    def ke_dict(self) -> dict[str, Any]:
        return {
            "relevansi": self.relevansi,
            "klaim": [
                {"teks": teks, "didukung_konteks": didukung} for teks, didukung in self.klaim
            ],
            "sitasi": [
                {"pasal_id": pasal_id, "klaim": klaim, "didukung": didukung}
                for pasal_id, klaim, didukung in self.sitasi
            ],
            "status": [
                {"pasal_id": pasal_id, "status_benar": benar, "alasan": alasan}
                for pasal_id, benar, alasan in self.status
            ],
        }


class PenilaiJawaban(Protocol):
    """Kontrak penilai jawaban agar harness mudah diuji tanpa jaringan."""

    def nilai_butir(
        self,
        butir: ButirTes,
        jawaban: str,
        konteks: Sequence[KonteksPasal],
        kutipan: Sequence[str],
    ) -> PenilaianJawaban: ...


class _GalatSementara(RuntimeError):
    """Galat yang layak dicoba ulang, misalnya HTTP 429 atau koneksi putus."""

    def __init__(self, pesan: str, *, tunggu: float | None = None) -> None:
        super().__init__(pesan)
        self.tunggu = tunggu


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


def panggil_retrieve(
    client: httpx.Client,
    api_url: str,
    pertanyaan: str,
    *,
    tidur: Callable[[float], None] = time.sleep,
    maks_coba: int = 4,
) -> HasilRetrieve:
    """Panggil ``POST /api/retrieve`` dan validasi bentuk responsnya."""
    url = f"{api_url.rstrip('/')}/api/retrieve"
    respons = _minta_dengan_coba(
        client,
        "POST",
        url,
        json_body={"query": pertanyaan},
        tidur=tidur,
        maks_coba=maks_coba,
    )
    try:
        data = respons.json()
    except ValueError as exc:
        raise RuntimeError(f"{url} mengembalikan JSON tidak sah") from exc
    return _urai_respons(data, url)


def muat_env(path: Path) -> None:
    """Muat pasangan KEY=VALUE dari .env tanpa menimpa env yang sudah ada."""
    if not path.exists():
        return
    for baris in path.read_text(encoding="utf-8").splitlines():
        isi = baris.strip()
        if not isi or isi.startswith("#") or "=" not in isi:
            continue
        if isi.startswith("export "):
            isi = isi[len("export ") :].strip()
        kunci, nilai = isi.split("=", 1)
        kunci = kunci.strip()
        if not kunci or not (kunci[0].isalpha() or kunci[0] == "_"):
            continue
        if not all(c.isalnum() or c == "_" for c in kunci):
            continue
        nilai = nilai.strip()
        if len(nilai) >= 2 and nilai[0] == nilai[-1] and nilai[0] in ("'", '"'):
            nilai = nilai[1:-1]
        os.environ.setdefault(kunci, nilai)


def _baca_retry_after(respons: httpx.Response) -> float | None:
    mentah = respons.headers.get("Retry-After")
    if mentah is None:
        return None
    try:
        nilai = float(mentah.strip())
    except ValueError:
        return None
    return nilai if nilai >= 0 else None


def _minta_dengan_coba(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    json_body: Mapping[str, Any] | None = None,
    tidur: Callable[[float], None] = time.sleep,
    maks_coba: int = 4,
) -> httpx.Response:
    """Kirim satu permintaan HTTP, ulangi galat sementara (429/5xx/jaringan)."""
    for percobaan in range(maks_coba):
        galat: Exception
        try:
            kwargs: dict[str, Any] = {}
            if json_body is not None:
                kwargs["json"] = json_body
            respons = client.request(method, url, **kwargs)
            if respons.status_code == 200:
                return respons
            potongan = respons.text[:300].replace("\n", " ")
            if respons.status_code == 429:
                raise _GalatSementara(
                    f"{url} mengembalikan HTTP 429: {potongan}",
                    tunggu=_baca_retry_after(respons),
                )
            if respons.status_code >= 500:
                raise _GalatSementara(f"{url} mengembalikan HTTP {respons.status_code}: {potongan}")
            raise RuntimeError(f"{url} mengembalikan HTTP {respons.status_code}: {potongan}")
        except httpx.HTTPError as exc:
            galat = _GalatSementara(f"gagal menghubungi {url}: {exc}")
        except _GalatSementara as exc:
            galat = exc
        if percobaan + 1 >= maks_coba:
            raise RuntimeError(f"{galat} (setelah {maks_coba} percobaan)") from galat
        tunggu: float | None = getattr(galat, "tunggu", None)
        jeda = tunggu if tunggu is not None else 2.0 * (2**percobaan)
        tidur(min(jeda, 60.0))
    raise AssertionError("tidak tercapai")


def _proses_stream_chat(respons: httpx.Response, url: str) -> HasilChat:
    event: str | None = None
    data: list[str] = []
    potongan: list[str] = []
    selesai: tuple[tuple[str, ...], bool] | None = None

    def proses(nama: str | None, baris_data: list[str]) -> None:
        nonlocal selesai
        if nama is None:
            return
        isi = "\n".join(baris_data)
        if nama == "token":
            try:
                obj = json.loads(isi)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"{url}: data event token tidak sah") from exc
            if not isinstance(obj, dict) or not isinstance(obj.get("teks"), str):
                raise RuntimeError(f"{url}: event token wajib memuat teks string")
            potongan.append(obj["teks"])
            return
        if nama == "error":
            pesan = "galat tidak dikenal"
            try:
                obj = json.loads(isi)
            except json.JSONDecodeError:
                obj = None
            if isinstance(obj, dict) and isinstance(obj.get("error"), str):
                pesan = obj["error"]
            raise _GalatSementara(f"{url}: event error: {pesan}")
        if nama == "selesai":
            if selesai is not None:
                raise RuntimeError(f"{url}: event selesai muncul lebih dari sekali")
            try:
                obj = json.loads(isi)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"{url}: data event selesai tidak sah") from exc
            if not isinstance(obj, dict):
                raise RuntimeError(f"{url}: data event selesai harus objek")
            mentah_ids = obj.get("pasal_ids")
            ditolak = obj.get("ditolak")
            if not isinstance(mentah_ids, list) or not all(
                isinstance(x, str) and x for x in mentah_ids
            ):
                raise RuntimeError(f"{url}: pasal_ids wajib daftar string")
            if not isinstance(ditolak, bool):
                raise RuntimeError(f"{url}: ditolak wajib boolean")
            selesai = (tuple(mentah_ids), ditolak)

    for baris in respons.iter_lines():
        if baris == "":
            proses(event, data)
            event = None
            data = []
            continue
        if baris.startswith(":"):
            continue
        if baris.startswith("event:"):
            event = baris[len("event:") :].strip()
            continue
        if baris.startswith("data:"):
            data.append(baris[len("data:") :].lstrip())
    if event is not None or data:
        proses(event, data)
    if selesai is None:
        raise _GalatSementara(f"{url}: stream berakhir tanpa event selesai")
    pasal_ids, ditolak = selesai
    return HasilChat(teks="".join(potongan), pasal_ids=pasal_ids, ditolak=ditolak)


def panggil_chat(
    client: httpx.Client,
    api_url: str,
    pertanyaan: str,
    *,
    tidur: Callable[[float], None] = time.sleep,
    maks_coba: int = 4,
) -> HasilChat:
    """Panggil ``POST /api/chat`` streaming SSE lalu kembalikan jawaban akhir."""
    url = f"{api_url.rstrip('/')}/api/chat"
    for percobaan in range(maks_coba):
        galat: Exception
        try:
            with client.stream("POST", url, json={"query": pertanyaan}) as respons:
                if respons.status_code != 200:
                    badan = respons.read().decode("utf-8", errors="replace")
                    potongan = badan[:300].replace("\n", " ")
                    if respons.status_code == 429:
                        raise _GalatSementara(
                            f"{url} mengembalikan HTTP 429: {potongan}",
                            tunggu=_baca_retry_after(respons),
                        )
                    if respons.status_code >= 500:
                        raise _GalatSementara(
                            f"{url} mengembalikan HTTP {respons.status_code}: {potongan}"
                        )
                    raise RuntimeError(
                        f"{url} mengembalikan HTTP {respons.status_code}: {potongan}"
                    )
                return _proses_stream_chat(respons, url)
        except httpx.HTTPError as exc:
            galat = _GalatSementara(f"gagal menghubungi {url}: {exc}")
        except _GalatSementara as exc:
            galat = exc
        if percobaan + 1 >= maks_coba:
            raise RuntimeError(f"{galat} (setelah {maks_coba} percobaan)") from galat
        tunggu: float | None = getattr(galat, "tunggu", None)
        jeda = tunggu if tunggu is not None else 4.0 * (2**percobaan)
        tidur(min(jeda, 60.0))
    raise AssertionError("tidak tercapai")


def panggil_pasal(
    client: httpx.Client,
    api_url: str,
    pasal_id: str,
    *,
    tidur: Callable[[float], None] = time.sleep,
    maks_coba: int = 4,
) -> KonteksPasal:
    """Ambil teks dan metadata satu pasal lewat ``GET /api/pasal/{id}``."""
    url = f"{api_url.rstrip('/')}/api/pasal/{pasal_id}"
    respons = _minta_dengan_coba(client, "GET", url, tidur=tidur, maks_coba=maks_coba)
    try:
        data = respons.json()
    except ValueError as exc:
        raise RuntimeError(f"{url} mengembalikan JSON tidak sah") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{url}: respons harus objek JSON")
    if data.get("id") != pasal_id:
        raise RuntimeError(f"{url}: id pasal tidak cocok")
    status = data.get("status")
    if not isinstance(status, str) or status not in STATUS_SAH:
        raise RuntimeError(f"{url}: status pasal tidak sah: {status!r}")
    teks = data.get("teks")
    if not isinstance(teks, str):
        raise RuntimeError(f"{url}: teks pasal wajib string")
    nomor = data.get("nomor_pasal")
    if not isinstance(nomor, str) or not nomor.strip():
        raise RuntimeError(f"{url}: nomor_pasal tidak sah")
    peraturan = data.get("peraturan")
    if not isinstance(peraturan, dict):
        raise RuntimeError(f"{url}: peraturan wajib objek")
    jenis = peraturan.get("jenis")
    nomor_peraturan = peraturan.get("nomor")
    tahun = peraturan.get("tahun")
    judul = peraturan.get("judul")
    if (
        not isinstance(jenis, str)
        or not isinstance(nomor_peraturan, int)
        or isinstance(nomor_peraturan, bool)
        or not isinstance(tahun, int)
        or isinstance(tahun, bool)
        or not isinstance(judul, str)
    ):
        raise RuntimeError(f"{url}: metadata peraturan tidak sah")
    return KonteksPasal(
        id=pasal_id,
        status=status,
        nomor_pasal=nomor.strip(),
        peraturan=f"{jenis} No. {nomor_peraturan} Tahun {tahun} tentang {judul}",
        teks=teks,
    )


def urai_kutipan(teks: str) -> tuple[str, ...]:
    """Ambil semua pasal_id dari penanda [[pasal:<id>]] sesuai urutan muncul."""
    return tuple(cocok.group(1) for cocok in POLA_SITASI.finditer(teks))


def _unik_urut(nilai: Sequence[str]) -> tuple[str, ...]:
    terlihat: set[str] = set()
    hasil: list[str] = []
    for item in nilai:
        if item not in terlihat:
            terlihat.add(item)
            hasil.append(item)
    return tuple(hasil)


PROMPT_SISTEM_PENILAI = (
    "Anda adalah penilai otomatis untuk asisten tanya-jawab peraturan ketenagakerjaan "
    "Indonesia.\n"
    "Tugas Anda menilai SATU jawaban terhadap pertanyaan dan konteks pasal yang diberikan.\n"
    "\n"
    "Balas HANYA dengan satu objek JSON valid tanpa teks lain, dengan bentuk persis:\n"
    "{\n"
    '  "relevansi_skor": 0 | 0.5 | 1,\n'
    '  "klaim": [{"teks": "...", "didukung_konteks": true | false}],\n'
    '  "sitasi": [{"pasal_id": "...", "klaim": "...", "didukung": true | false}],\n'
    '  "status": [{"pasal_id": "...", "status_benar": true | false, "alasan": "..."}]\n'
    "}\n"
    "\n"
    "Aturan penilaian:\n"
    "1. klaim: pecah jawaban menjadi klaim faktual substantif tentang isi aturan. Abaikan "
    'kalimat pembuka/penutup, disclaimer "bukan nasihat hukum", dan ajakan '
    "berkonsultasi. Jangan masukkan pernyataan status pasal semata (berlaku, "
    "berlaku_bersyarat, dicabut) maupun pernyataan umum bahwa aturan yang dicabut "
    "telah digantikan oleh UU No. 27 Tahun 2026 ke dalam klaim; keduanya dinilai di "
    "butir 4. Untuk tiap klaim, didukung_konteks bernilai true hanya bila klaim "
    "didukung isi salah satu pasal di KONTEKS; klaim yang tidak didukung atau "
    "bertentangan dengan KONTEKS bernilai false. Klaim bahwa suatu informasi tidak "
    "ditemukan dalam korpus hanya bernilai true bila KONTEKS memang tidak memuat "
    "informasi itu; bila KONTEKS memuatnya, klaim tersebut bernilai false. Bila "
    "jawaban hanya berisi penolakan tanpa klaim faktual, klaim boleh berupa daftar "
    "kosong.\n"
    "2. relevansi_skor: nilai sejauh mana jawaban menjawab pertanyaan secara langsung "
    "dan memadai. JAWABAN_ACUAN hanya pembanding cakupan isi, bukan sumber sitasi dan "
    "tidak perlu sama redaksinya. Gunakan 1 bila jawaban menjawab langsung dan "
    "memadai sejalan dengan acuan; 0.5 bila menjawab sebagian atau kurang lengkap; "
    "0 bila tidak menjawab pertanyaan atau melenceng jauh.\n"
    "3. sitasi: jawab SETIAP penanda sitasi dalam DAFTAR SITASI BERURUTAN dengan satu "
    "entri berurutan dan pasal_id yang sama persis. Isi klaim dengan klaim/kalimat "
    "yang didukung penanda tersebut. didukung bernilai true hanya bila teks pasal "
    "dengan pasal_id itu di KONTEKS benar-benar mendukung klaim tersebut.\n"
    "4. status: jawab SETIAP pasal dalam DAFTAR PASAL UNTUK STATUS dengan satu entri "
    "berurutan dan pasal_id yang sama persis. status_benar bernilai true bila jawaban "
    "menyatakan status pasal itu dengan benar sesuai status di KONTEKS:\n"
    '   - status "berlaku": jawaban menyampaikan pasal sebagai aturan yang berlaku '
    "(label eksplisit tidak wajib) dan tidak menyebutnya dicabut atau bersyarat;\n"
    '   - status "berlaku_bersyarat": jawaban menyatakan pasal masih berlaku dengan '
    "syarat tidak bertentangan dengan UU No. 27 Tahun 2026 tentang Pelindungan "
    "Ketenagakerjaan, tanpa memutuskan sendiri apakah pasal itu bertentangan;\n"
    '   - status "dicabut": jawaban menyatakan pasal sudah dicabut dan tidak berlaku '
    "lagi serta tidak menyajikannya sebagai aturan yang berlaku. Bila seluruh konteks "
    "berstatus dicabut, jawaban juga harus menyatakan aturannya telah digantikan oleh "
    "UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan secara umum, tanpa "
    "menyebut nomor pasal pengganti.\n"
    "   Bila jawaban tidak menyatakan status pasal itu atau menyatakannya salah, "
    "status_benar bernilai false. Isi alasan dengan penjelasan singkat berbahasa "
    "Indonesia.\n"
    "5. Jangan memakai pengetahuan hukum di luar KONTEKS untuk menilai dukungan klaim "
    "dan sitasi.\n"
)


def bangun_prompt_penilaian(
    butir: ButirTes,
    jawaban: str,
    konteks: Sequence[KonteksPasal],
    kutipan: Sequence[str],
) -> tuple[str, str]:
    """Susun system prompt dan prompt pengguna untuk LLM judge satu butir."""
    bagian: list[str] = [
        f"PERTANYAAN:\n{butir.pertanyaan}",
        "JAWABAN_ACUAN (pembanding isi, bukan sumber sitasi):\n" + butir.jawaban_acuan,
        "JAWABAN YANG DINILAI:\n" + jawaban,
    ]
    if kutipan:
        daftar_sitasi = "\n".join(f"{i}. {pasal_id}" for i, pasal_id in enumerate(kutipan, start=1))
    else:
        daftar_sitasi = "(tidak ada penanda sitasi)"
    bagian.append("DAFTAR SITASI BERURUTAN:\n" + daftar_sitasi)

    peta = {k.id: k for k in konteks}
    unik = _unik_urut(kutipan)
    if unik:
        daftar_status = "\n".join(
            f"{i}. {pasal_id} - status di konteks: {peta[pasal_id].status}"
            for i, pasal_id in enumerate(unik, start=1)
        )
    else:
        daftar_status = "(tidak ada pasal dikutip)"
    bagian.append("DAFTAR PASAL UNTUK STATUS:\n" + daftar_status)

    blok_konteks: list[str] = ["KONTEKS:"]
    for i, k in enumerate(konteks, start=1):
        blok_konteks.append(
            f"[{i}] pasal_id: {k.id}\n"
            f"status: {k.status}\n"
            f"peraturan: {k.peraturan}\n"
            f"nomor_pasal: {k.nomor_pasal}\n"
            f"teks:\n{k.teks}"
        )
    bagian.append("\n\n".join(blok_konteks))
    return PROMPT_SISTEM_PENILAI, "\n\n".join(bagian)


def _wajib_bool(obj: Mapping[str, Any], kunci: str, konteks: str) -> bool:
    nilai = obj.get(kunci)
    if not isinstance(nilai, bool):
        raise ValueError(f"{konteks}: field {kunci!r} wajib boolean")
    return nilai


def pos_penilaian(
    obj: Any,
    *,
    kutipan: Sequence[str],
    konteks: Mapping[str, KonteksPasal],
) -> PenilaianJawaban:
    """Validasi JSON penilaian LLM judge dan ubah ke struktur nilainya."""
    if not isinstance(obj, dict):
        raise ValueError("penilaian: harus objek JSON")
    relevansi = obj.get("relevansi_skor")
    if (
        isinstance(relevansi, bool)
        or not isinstance(relevansi, (int, float))
        or not 0.0 <= float(relevansi) <= 1.0
    ):
        raise ValueError("penilaian: relevansi_skor harus angka 0..1")
    arg_kutipan = list(kutipan)
    status_diharapkan = list(_unik_urut(kutipan))

    klaim_mentah = obj.get("klaim")
    if not isinstance(klaim_mentah, list):
        raise ValueError("penilaian: klaim harus daftar")
    klaim: list[tuple[str, bool]] = []
    for i, item in enumerate(klaim_mentah):
        if not isinstance(item, dict):
            raise ValueError(f"penilaian: klaim[{i}] harus objek")
        klaim.append(
            (
                _wajib_str(item, "teks", f"penilaian.klaim[{i}]"),
                _wajib_bool(item, "didukung_konteks", f"penilaian.klaim[{i}]"),
            )
        )

    sitasi_mentah = obj.get("sitasi")
    if not isinstance(sitasi_mentah, list):
        raise ValueError("penilaian: sitasi harus daftar")
    sitasi: list[tuple[str, str, bool]] = []
    for i, item in enumerate(sitasi_mentah):
        if not isinstance(item, dict):
            raise ValueError(f"penilaian: sitasi[{i}] harus objek")
        if i >= len(arg_kutipan):
            raise ValueError("penilaian: sitasi melebihi jumlah penanda dalam jawaban")
        pasal_id = _wajib_str(item, "pasal_id", f"penilaian.sitasi[{i}]")
        if pasal_id != arg_kutipan[i]:
            raise ValueError(
                f"penilaian: sitasi[{i}].pasal_id={pasal_id!r}, mau {arg_kutipan[i]!r}"
            )
        if pasal_id not in konteks:
            raise ValueError(f"penilaian: sitasi {pasal_id!r} tidak ada di konteks")
        sitasi.append(
            (
                pasal_id,
                _wajib_str(item, "klaim", f"penilaian.sitasi[{i}]"),
                _wajib_bool(item, "didukung", f"penilaian.sitasi[{i}]"),
            )
        )
    if len(sitasi) != len(arg_kutipan):
        raise ValueError("penilaian: jumlah sitasi tidak sama dengan penanda jawaban")

    status_mentah = obj.get("status")
    if not isinstance(status_mentah, list):
        raise ValueError("penilaian: status harus daftar")
    status: list[tuple[str, bool, str]] = []
    for i, item in enumerate(status_mentah):
        if not isinstance(item, dict):
            raise ValueError(f"penilaian: status[{i}] harus objek")
        if i >= len(status_diharapkan):
            raise ValueError("penilaian: status melebihi jumlah pasal dikutip")
        pasal_id = _wajib_str(item, "pasal_id", f"penilaian.status[{i}]")
        if pasal_id != status_diharapkan[i]:
            raise ValueError(
                f"penilaian: status[{i}].pasal_id={pasal_id!r}, mau {status_diharapkan[i]!r}"
            )
        alasan = item.get("alasan")
        if not isinstance(alasan, str):
            raise ValueError(f"penilaian.status[{i}]: field 'alasan' wajib string")
        status.append(
            (
                pasal_id,
                _wajib_bool(item, "status_benar", f"penilaian.status[{i}]"),
                alasan.strip(),
            )
        )
    if len(status) != len(status_diharapkan):
        raise ValueError("penilaian: jumlah status tidak sama dengan pasal dikutip")
    return PenilaianJawaban(
        relevansi=float(relevansi),
        klaim=tuple(klaim),
        sitasi=tuple(sitasi),
        status=tuple(status),
    )


def _urai_json_penilai(teks: str) -> Any:
    try:
        return json.loads(teks)
    except json.JSONDecodeError:
        potongan = teks.strip()
        if potongan.startswith("```"):
            baris = potongan.splitlines()
            if len(baris) >= 3 and baris[-1].strip() == "```":
                return json.loads("\n".join(baris[1:-1]).strip())
        raise


class PenilaiGemini:
    """Penilai jawaban berbasis LLM judge (Gemini API) untuk eval-penuh."""

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.Client,
        *,
        maks_coba: int = 6,
        jeda_awal: float = 3.0,
        tidur: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key:
            raise ValueError("LLM_API_KEY wajib diisi")
        if not model:
            raise ValueError("LLM_MODEL_JUDGE wajib diisi")
        self.api_key = api_key
        self.model = model
        self.client = client
        self.maks_coba = max(1, maks_coba)
        self.jeda_awal = jeda_awal
        self.tidur = tidur
        self.url = URL_GEMINI.format(model=model)

    def nilai_butir(
        self,
        butir: ButirTes,
        jawaban: str,
        konteks: Sequence[KonteksPasal],
        kutipan: Sequence[str],
    ) -> PenilaianJawaban:
        sistem, pengguna = bangun_prompt_penilaian(butir, jawaban, konteks, kutipan)
        badan = {
            "systemInstruction": {"parts": [{"text": sistem}]},
            "contents": [{"role": "user", "parts": [{"text": pengguna}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        }
        peta = {k.id: k for k in konteks}
        terakhir: Exception | None = None
        for percobaan in range(self.maks_coba):
            try:
                obj = self._panggil(badan, butir.id)
                return pos_penilaian(obj, kutipan=kutipan, konteks=peta)
            except (_GalatSementara, ValueError) as exc:
                terakhir = exc
            if percobaan + 1 < self.maks_coba:
                tunggu = getattr(terakhir, "tunggu", None)
                jeda = (
                    float(tunggu)
                    if isinstance(tunggu, (int, float))
                    else self.jeda_awal * (2**percobaan)
                )
                self.tidur(min(jeda, 60.0))
        raise RuntimeError(
            f"penilai {butir.id}: gagal setelah {self.maks_coba} percobaan: {terakhir}"
        ) from terakhir

    def _panggil(self, badan: Mapping[str, Any], butir_id: str) -> Any:
        try:
            respons = self.client.post(
                self.url,
                headers={
                    "x-goog-api-key": self.api_key,
                    "content-type": "application/json",
                },
                json=badan,
            )
        except httpx.HTTPError as exc:
            raise _GalatSementara(f"gagal menghubungi Gemini untuk {butir_id}: {exc}") from exc
        if respons.status_code == 429 or respons.status_code >= 500:
            raise _GalatSementara(
                f"Gemini HTTP {respons.status_code} untuk {butir_id}: {respons.text[:200]}",
                tunggu=_baca_retry_after(respons),
            )
        if respons.status_code != 200:
            raise RuntimeError(
                f"Gemini HTTP {respons.status_code} untuk {butir_id}: {respons.text[:300]}"
            )
        try:
            data = respons.json()
        except ValueError as exc:
            raise ValueError(f"respons Gemini bukan JSON sah untuk {butir_id}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"respons Gemini harus objek JSON untuk {butir_id}")
        kandidat = data.get("candidates")
        if not isinstance(kandidat, list) or not kandidat:
            umpan = data.get("promptFeedback")
            raise ValueError(f"Gemini tidak mengembalikan kandidat untuk {butir_id}: {umpan}")
        pertama = kandidat[0]
        if not isinstance(pertama, dict):
            raise ValueError(f"kandidat Gemini tidak sah untuk {butir_id}")
        konten = pertama.get("content")
        if not isinstance(konten, dict):
            raise ValueError(f"kandidat Gemini tanpa content untuk {butir_id}")
        parts = konten.get("parts")
        if not isinstance(parts, list) or not parts:
            raise ValueError(f"kandidat Gemini tanpa parts untuk {butir_id}")
        teks_bagian: list[str] = []
        for part in parts:
            if not isinstance(part, dict) or part.get("thought") is True:
                continue
            teks = part.get("text")
            if isinstance(teks, str):
                teks_bagian.append(teks)
        teks = "".join(teks_bagian).strip()
        if not teks:
            raise ValueError(f"Gemini tidak mengembalikan teks JSON untuk {butir_id}")
        try:
            return _urai_json_penilai(teks)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"teks penilaian Gemini bukan JSON sah untuk {butir_id}: {exc}"
            ) from exc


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


def hitung_metrik_jawaban(rincian: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Agregasi empat metrik jawaban; hanya butir dalam cakupan yang dinilai."""
    dinilai = [r for r in rincian if r.get("faithfulness") is not None]
    hasil: dict[str, Any] = {}
    for kunci in KUNCI_METRIK_JAWABAN:
        nilai = [float(r[kunci]) for r in dinilai if isinstance(r.get(kunci), (int, float))]
        hasil[kunci] = round(sum(nilai) / len(nilai), 4) if nilai else 0.0
    hasil["jumlah_dinilai_jawaban"] = len(dinilai)
    return hasil


def jalankan_penuh(
    client: httpx.Client,
    butir: Sequence[ButirTes],
    api_url: str,
    penilai: PenilaiJawaban,
    *,
    tidur: Callable[[float], None] = time.sleep,
    progres: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Jalankan seluruh test set mode penuh: retrieval, /api/chat, dan judge."""
    rincian: list[dict[str, Any]] = []
    total = len(butir)
    for posisi, item in enumerate(butir, start=1):
        respons = panggil_retrieve(client, api_url, item.pertanyaan)
        dasar = evaluasi_butir(item, respons)
        chat = panggil_chat(client, api_url, item.pertanyaan, tidur=tidur)
        entri: dict[str, Any] = {
            **dasar,
            "jawaban": chat.teks,
            "pasal_dikutip": list(chat.pasal_ids),
            "ditolak_chat": chat.ditolak,
            "faithfulness": None,
            "answer_relevancy": None,
            "akurasi_sitasi": None,
            "akurasi_pernyataan_status": None,
            "penilaian": None,
        }
        if item.kategori != KATEGORI_LUAR:
            kutipan = urai_kutipan(chat.teks)
            if tuple(dict.fromkeys(kutipan)) != chat.pasal_ids:
                raise RuntimeError(
                    f"{item.id}: pasal_ids dari /api/chat tidak cocok dengan sitasi jawaban"
                )
            if chat.ditolak:
                for kunci in KUNCI_METRIK_JAWABAN:
                    entri[kunci] = 0.0
            else:
                if not respons.hasil:
                    raise RuntimeError(f"{item.id}: retrieval kosong tetapi /api/chat menjawab")
                konteks = [
                    panggil_pasal(client, api_url, pasal_id) for pasal_id, _ in respons.hasil
                ]
                peta = {k.id: k for k in konteks}
                for pasal_id in kutipan:
                    if pasal_id not in peta:
                        raise RuntimeError(
                            f"{item.id}: sitasi {pasal_id} tidak ada di konteks retrieval"
                        )
                penilaian = penilai.nilai_butir(item, chat.teks, konteks, kutipan)
                entri.update(penilaian.metrik())
                entri["penilaian"] = penilaian.ke_dict()
        rincian.append(entri)
        if progres is not None:
            progres(posisi, total, item.id)
    metrik = hitung_metrik(rincian)
    metrik.update(hitung_metrik_jawaban(rincian))
    return {
        "mode": "penuh",
        "api_url": api_url,
        "metrik": metrik,
        "per_pertanyaan": rincian,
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
    if "faithfulness" in metrik:
        print(f"Faithfulness             : {metrik['faithfulness']:.4f}")
        print(f"Answer relevancy         : {metrik['answer_relevancy']:.4f}")
        print(f"Akurasi sitasi           : {metrik['akurasi_sitasi']:.4f}")
        print(f"Akurasi pernyataan status: {metrik['akurasi_pernyataan_status']:.4f}")
        print(f"Jumlah dinilai jawaban   : {metrik['jumlah_dinilai_jawaban']}")
    print(f"Hasil disimpan ke        : {path}")


def _cetak_progres(posisi: int, total: int, butir_id: str) -> None:
    print(f"[{posisi}/{total}] {butir_id}", file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    muat_env(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("cepat", "penuh"), required=True)
    parser.add_argument("--testset", type=Path, default=TESTSET_DIR)
    parser.add_argument("--output", type=Path, default=RESULTS_DIR)
    parser.add_argument(
        "--api-url",
        default=os.environ.get("API_URL", "http://localhost:8000"),
    )
    args = parser.parse_args(argv)

    try:
        butir = muat_testset(args.testset)
        api_url = args.api_url.rstrip("/")
        if args.mode == "cepat":
            with httpx.Client(timeout=30.0) as client:
                hasil = jalankan_cepat(client, butir, api_url)
        else:
            api_key = os.environ.get("LLM_API_KEY", "").strip()
            model_judge = os.environ.get("LLM_MODEL_JUDGE", "").strip()
            if not api_key:
                raise RuntimeError("LLM_API_KEY wajib diisi untuk --mode penuh")
            if not model_judge:
                raise RuntimeError("LLM_MODEL_JUDGE wajib diisi untuk --mode penuh")
            with (
                httpx.Client(timeout=httpx.Timeout(180.0, connect=10.0)) as klien_chat,
                httpx.Client(timeout=60.0) as klien_judge,
            ):
                penilai = PenilaiGemini(api_key, model_judge, klien_judge)
                hasil = jalankan_penuh(klien_chat, butir, api_url, penilai, progres=_cetak_progres)
        path = simpan_hasil(hasil, args.output, waktu=datetime.now(UTC))
    except Exception as exc:  # noqa: BLE001 - CLI harus gagal dengan pesan jelas
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1

    _cetak_ringkasan(hasil["metrik"], path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
