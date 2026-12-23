"""Baca ``data/manifest.csv`` menjadi daftar :class:`Peraturan` tervalidasi."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from ingest.model import (
    JENIS_PERATURAN,
    STATUS_PERATURAN,
    Peraturan,
)

KOLOM_WAJIB = (
    "id",
    "jenis",
    "nomor",
    "tahun",
    "judul",
    "status",
    "tanggal_diundangkan",
    "sumber_ln",
    "url_halaman",
)


def baca_manifest(path: Path) -> list[Peraturan]:
    """Baca manifest dan kembalikan barisnya dalam urutan file.

    Semua nilai divalidasi terhadap kosakata skema di sini supaya kesalahan
    data ketahuan sebelum ingest menyentuh PostgreSQL atau Qdrant.
    """
    if not path.exists():
        raise ValueError(f"manifest tidak ditemukan: {path}")
    with path.open(encoding="utf-8", newline="") as f:
        pembaca = csv.DictReader(f)
        kolom = pembaca.fieldnames or []
        hilang = [k for k in KOLOM_WAJIB if k not in kolom]
        if hilang:
            raise ValueError(f"manifest {path} kekurangan kolom: {', '.join(hilang)}")

        hasil: list[Peraturan] = []
        terlihat: set[str] = set()
        for nomor_baris, baris in enumerate(pembaca, start=2):
            peraturan_id = (baris.get("id") or "").strip()
            konteks = f"{path}:{nomor_baris} ({peraturan_id or 'tanpa id'})"
            if not peraturan_id:
                raise ValueError(f"{konteks}: kolom id kosong")
            if peraturan_id in terlihat:
                raise ValueError(f"{konteks}: id ganda")
            terlihat.add(peraturan_id)

            jenis = (baris.get("jenis") or "").strip()
            if jenis not in JENIS_PERATURAN:
                raise ValueError(f"{konteks}: jenis tidak sah: {jenis!r}")
            status = (baris.get("status") or "").strip()
            if status not in STATUS_PERATURAN:
                raise ValueError(f"{konteks}: status tidak sah: {status!r}")

            try:
                nomor = int((baris.get("nomor") or "").strip())
                tahun = int((baris.get("tahun") or "").strip())
                tanggal = date.fromisoformat((baris.get("tanggal_diundangkan") or "").strip())
            except ValueError as exc:
                raise ValueError(f"{konteks}: nomor/tahun/tanggal tidak sah: {exc}") from exc
            if nomor <= 0:
                raise ValueError(f"{konteks}: nomor harus positif: {nomor}")
            if not 1945 <= tahun <= 2100:
                raise ValueError(f"{konteks}: tahun di luar 1945-2100: {tahun}")

            judul = (baris.get("judul") or "").strip()
            sumber_ln = (baris.get("sumber_ln") or "").strip()
            url_sumber = (baris.get("url_halaman") or "").strip()
            if not judul or not sumber_ln or not url_sumber:
                raise ValueError(f"{konteks}: judul, sumber_ln, atau url_halaman kosong")

            hasil.append(
                Peraturan(
                    id=peraturan_id,
                    jenis=jenis,
                    nomor=nomor,
                    tahun=tahun,
                    judul=judul,
                    status=status,
                    tanggal_diundangkan=tanggal,
                    sumber_ln=sumber_ln,
                    url_sumber=url_sumber,
                )
            )
    return hasil
