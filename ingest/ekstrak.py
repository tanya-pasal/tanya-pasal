"""Ekstraksi teks PDF dengan ``pdftotext -layout -enc UTF-8``.

Mode ``-layout`` wajib: mode default mengacak urutan karakter sampai teksnya
tidak terbaca. ``-enc UTF-8`` mencegah encoding locale Windows mengubah teks.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def ekstrak_pdf(path: Path, executable: str = "pdftotext") -> str:
    """Jalankan ``pdftotext`` dan kembalikan teks UTF-8 mentah."""
    if not path.exists():
        raise FileNotFoundError(f"PDF tidak ditemukan: {path}")
    exe = shutil.which(executable) or executable
    try:
        proses = subprocess.run(
            [exe, "-layout", "-enc", "UTF-8", str(path), "-"],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "pdftotext tidak ditemukan. Pasang poppler-utils dan pastikan `pdftotext` ada di PATH."
        ) from exc
    if proses.returncode != 0:
        galat = proses.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"pdftotext gagal untuk {path} (exit {proses.returncode}): {galat}")
    return proses.stdout.decode("utf-8")
