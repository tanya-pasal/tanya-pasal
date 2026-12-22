"""Unduh PDF korpus dari data/manifest.csv ke data/raw/.

Dijalankan lewat `make fetch-data`. Hanya memakai pustaka standar supaya tidak
perlu environment Python proyek — target ini harus bisa jalan di mesin yang
baru saja clone repo.

File disimpan sebagai `data/raw/<id>.pdf` mengikuti kolom `id` di manifest,
karena `pasal_id` dan relasi peraturan memakai id yang sama. File yang sudah
ada dilewati, jadi perintah ini aman dijalankan berulang.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "data" / "manifest.csv"
RAW_DIR = ROOT / "data" / "raw"

# Beberapa situs JDIH menolak klien tanpa User-Agent. Nilai di sini sengaja
# generik: tidak memuat identitas siapa pun.
USER_AGENT = "tanya-pasal-fetch-data/1.0"
TIMEOUT_DETIK = 120


def baca_manifest(path: Path) -> list[dict[str, str]]:
    """Baca manifest dan kembalikan baris yang punya id serta url_pdf."""
    if not path.exists():
        raise SystemExit(
            f"GAGAL: {path} tidak ada. Manifest korpus adalah sumber kebenaran "
            "daftar dokumen; isi dulu sebelum menjalankan target ini."
        )
    with path.open(encoding="utf-8", newline="") as f:
        baris = list(csv.DictReader(f))
    kurang = [b for b in baris if not b.get("id") or not b.get("url_pdf")]
    if kurang:
        raise SystemExit(
            f"GAGAL: {len(kurang)} baris di manifest tidak punya id atau url_pdf."
        )
    return baris


def unduh(url: str, tujuan: Path) -> int:
    """Unduh url ke tujuan lewat file sementara. Kembalikan jumlah byte."""
    sementara = tujuan.with_suffix(tujuan.suffix + ".part")
    permintaan = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(permintaan, timeout=TIMEOUT_DETIK) as respons:
            isi = respons.read()
    except urllib.error.URLError as exc:
        sementara.unlink(missing_ok=True)
        raise SystemExit(f"GAGAL mengunduh {url}: {exc}") from exc
    if not isi.startswith(b"%PDF"):
        sementara.unlink(missing_ok=True)
        raise SystemExit(
            f"GAGAL: {url} tidak mengembalikan PDF "
            f"(4 byte pertama: {isi[:4]!r}). Kemungkinan halaman error atau redirect."
        )
    sementara.write_bytes(isi)
    sementara.replace(tujuan)
    return len(isi)


def main() -> int:
    pengurai = argparse.ArgumentParser(description=__doc__)
    pengurai.add_argument(
        "--force",
        action="store_true",
        help="unduh ulang meskipun file sudah ada",
    )
    pengurai.add_argument(
        "--only",
        metavar="ID",
        help="unduh satu id saja, misalnya uu-27-2026",
    )
    pengurai.add_argument(
        "--manifest",
        type=Path,
        default=MANIFEST,
        help=f"lokasi manifest (default: {MANIFEST})",
    )
    argumen = pengurai.parse_args()

    baris = baca_manifest(argumen.manifest)
    if argumen.only:
        baris = [b for b in baris if b["id"] == argumen.only]
        if not baris:
            raise SystemExit(f"GAGAL: id {argumen.only} tidak ada di manifest.")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    terunduh = 0
    for b in baris:
        tujuan = RAW_DIR / f"{b['id']}.pdf"
        if tujuan.exists() and not argumen.force:
            print(f"lewati  {tujuan.name} (sudah ada, {tujuan.stat().st_size:,} byte)")
            continue
        print(f"unduh   {tujuan.name} <- {b['url_pdf']}")
        ukuran = unduh(b["url_pdf"], tujuan)
        sha = hashlib.sha256(tujuan.read_bytes()).hexdigest()
        print(f"selesai {tujuan.name} {ukuran:,} byte sha256={sha}")
        terunduh += 1

    print(f"\n{terunduh} file diunduh, {len(baris) - terunduh} dilewati.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
