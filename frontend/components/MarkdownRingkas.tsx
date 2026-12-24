"use client";

import { Fragment, type ReactNode } from "react";
import { bersihkanTeksMengalir } from "@/lib/sitasi";
import { ChipSitasi } from "./ChipSitasi";

interface Props {
  teks: string;
  mengalir: boolean;
  onPilihPasal: (id: string) => void;
}

type Blok =
  | { jenis: "paragraf"; baris: string[] }
  | { jenis: "daftar"; urut: boolean; butir: string[] }
  | { jenis: "judul"; teks: string };

interface Gaya {
  tebal: boolean;
  miring: boolean;
}

// Renderer markdown ringan tanpa dependency: paragraf, daftar, judul, bold,
// miring, dan sitasi [[pasal:<id>]] sebagai chip. Cukup untuk keluaran LLM.
function susunBlok(teks: string): Blok[] {
  const blok: Blok[] = [];
  let paragraf: string[] = [];
  let daftar: { urut: boolean; butir: string[] } | null = null;

  const tutupParagraf = () => {
    if (paragraf.length > 0) {
      blok.push({ jenis: "paragraf", baris: paragraf });
      paragraf = [];
    }
  };
  const tutupDaftar = () => {
    if (daftar && daftar.butir.length > 0) {
      blok.push({ jenis: "daftar", urut: daftar.urut, butir: daftar.butir });
    }
    daftar = null;
  };

  for (const baris of teks.split("\n")) {
    const bersih = baris.trim();
    if (!bersih) {
      tutupParagraf();
      tutupDaftar();
      continue;
    }
    const judul = /^#{1,6}\s+(.*)$/.exec(bersih);
    if (judul) {
      tutupParagraf();
      tutupDaftar();
      blok.push({ jenis: "judul", teks: judul[1] ?? "" });
      continue;
    }
    const butirBullet = /^[*-]\s+(.*)$/.exec(bersih);
    if (butirBullet) {
      tutupParagraf();
      if (!daftar || daftar.urut) {
        tutupDaftar();
        daftar = { urut: false, butir: [] };
      }
      daftar.butir.push(butirBullet[1] ?? "");
      continue;
    }
    const butirNomor = /^\d+[.)]\s+(.*)$/.exec(bersih);
    if (butirNomor) {
      tutupParagraf();
      if (!daftar || !daftar.urut) {
        tutupDaftar();
        daftar = { urut: true, butir: [] };
      }
      daftar.butir.push(butirNomor[1] ?? "");
      continue;
    }
    tutupDaftar();
    paragraf.push(bersih);
  }
  tutupParagraf();
  tutupDaftar();
  return blok;
}

function bungkus(simpul: ReactNode, gaya: Gaya, kunci: string): ReactNode {
  let hasil = simpul;
  if (gaya.miring) {
    hasil = <em key={`${kunci}-m`}>{hasil}</em>;
  }
  if (gaya.tebal) {
    hasil = <strong key={`${kunci}-t`}>{hasil}</strong>;
  }
  return hasil;
}

function bungkusTeks(teks: string, kunci: string, gaya: Gaya): ReactNode {
  return <Fragment key={kunci}>{bungkus(teks, gaya, kunci)}</Fragment>;
}

function renderPotongan(
  teks: string,
  kunci: string,
  onPilihPasal: (id: string) => void,
  gaya: Gaya,
): ReactNode[] {
  const hasil: ReactNode[] = [];
  let posisi = 0;
  let urutan = 0;
  for (const cocok of teks.matchAll(/\[\[pasal:([a-z0-9-]+)\]\]/g)) {
    const awal = cocok.index ?? 0;
    if (awal > posisi) {
      hasil.push(
        bungkusTeks(teks.slice(posisi, awal), `${kunci}-${urutan++}`, gaya),
      );
    }
    const id = cocok[1];
    if (id) {
      const chip = (
        <ChipSitasi key={`${kunci}-c${urutan++}`} id={id} onPilih={onPilihPasal} />
      );
      hasil.push(bungkus(chip, gaya, `${kunci}-cw${urutan++}`));
    }
    posisi = awal + cocok[0].length;
  }
  if (posisi < teks.length) {
    hasil.push(bungkusTeks(teks.slice(posisi), `${kunci}-${urutan++}`, gaya));
  }
  return hasil;
}

function renderMiring(
  teks: string,
  kunci: string,
  onPilihPasal: (id: string) => void,
  tebal: boolean,
): ReactNode[] {
  const hasil: ReactNode[] = [];
  const gayaDasar: Gaya = { tebal, miring: false };
  let posisi = 0;
  let urutan = 0;
  for (const cocok of teks.matchAll(/\*([^*\n]+)\*/g)) {
    const awal = cocok.index ?? 0;
    if (awal > posisi) {
      hasil.push(
        ...renderPotongan(
          teks.slice(posisi, awal),
          `${kunci}-${urutan++}`,
          onPilihPasal,
          gayaDasar,
        ),
      );
    }
    hasil.push(
      ...renderPotongan(
        cocok[1] ?? "",
        `${kunci}-${urutan++}`,
        onPilihPasal,
        { tebal, miring: true },
      ),
    );
    posisi = awal + cocok[0].length;
  }
  if (posisi < teks.length) {
    hasil.push(
      ...renderPotongan(
        teks.slice(posisi),
        `${kunci}-${urutan++}`,
        onPilihPasal,
        gayaDasar,
      ),
    );
  }
  return hasil;
}

function renderInline(
  teks: string,
  kunci: string,
  onPilihPasal: (id: string) => void,
): ReactNode[] {
  const hasil: ReactNode[] = [];
  let posisi = 0;
  let urutan = 0;
  for (const cocok of teks.matchAll(/\*\*([^*]+)\*\*/g)) {
    const awal = cocok.index ?? 0;
    if (awal > posisi) {
      hasil.push(
        ...renderMiring(
          teks.slice(posisi, awal),
          `${kunci}-${urutan++}`,
          onPilihPasal,
          false,
        ),
      );
    }
    hasil.push(
      ...renderMiring(cocok[1] ?? "", `${kunci}-${urutan++}`, onPilihPasal, true),
    );
    posisi = awal + cocok[0].length;
  }
  if (posisi < teks.length) {
    hasil.push(
      ...renderMiring(
        teks.slice(posisi),
        `${kunci}-${urutan++}`,
        onPilihPasal,
        false,
      ),
    );
  }
  return hasil;
}

export function MarkdownRingkas({ teks, mengalir, onPilihPasal }: Props) {
  const tampil = mengalir ? bersihkanTeksMengalir(teks) : teks;
  const blok = susunBlok(tampil);

  return (
    <>
      {blok.map((b, i) => {
        const kunci = `b${i}`;
        if (b.jenis === "judul") {
          return (
            <h4 key={kunci} className="jawaban-judul">
              {renderInline(b.teks, kunci, onPilihPasal)}
            </h4>
          );
        }
        if (b.jenis === "daftar") {
          const isi = b.butir.map((butir, j) => (
            <li key={`${kunci}-${j}`}>
              {renderInline(butir, `${kunci}-${j}`, onPilihPasal)}
            </li>
          ));
          return b.urut ? (
            <ol key={kunci} className="jawaban-daftar jawaban-daftar-nomor">
              {isi}
            </ol>
          ) : (
            <ul key={kunci} className="jawaban-daftar">
              {isi}
            </ul>
          );
        }
        return (
          <p key={kunci} className="jawaban-paragraf">
            {b.baris.map((baris, j) => (
              <Fragment key={`${kunci}-${j}`}>
                {j > 0 ? " " : null}
                {renderInline(baris, `${kunci}-${j}`, onPilihPasal)}
              </Fragment>
            ))}
          </p>
        );
      })}
    </>
  );
}
