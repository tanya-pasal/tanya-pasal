"use client";

import { useEffect } from "react";
import {
  infoStatusPasal,
  labelPasal,
  labelPeraturanSingkat,
  uraiIdPasal,
  type NadaStatus,
} from "@/lib/format";
import { IkonCentang, IkonSegitiga, IkonSilang } from "./Ikon";
import { usePasalCache } from "./PasalProvider";

interface Props {
  id: string;
  onPilih: (id: string) => void;
}

export function ikonStatus(nada: NadaStatus) {
  if (nada === "berlaku") {
    return <IkonCentang />;
  }
  if (nada === "bersyarat") {
    return <IkonSegitiga />;
  }
  if (nada === "dicabut") {
    return <IkonSilang />;
  }
  return null;
}

export function ChipSitasi({ id, onPilih }: Props) {
  const { entri, minta } = usePasalCache();

  useEffect(() => {
    minta(id);
  }, [id, minta]);

  const e = entri[id];

  if (e?.keadaan === "ada") {
    const pasal = e.data;
    const info = infoStatusPasal(pasal.status);
    const peraturan = labelPeraturanSingkat(pasal.peraturan);
    const label = labelPasal(pasal);
    return (
      <button
        type="button"
        className={`chip-sitasi chip-${info.nada}`}
        onClick={() => onPilih(id)}
        title={`${peraturan} — ${label}. Status: ${info.label}. Klik untuk membaca teks pasal.`}
        aria-label={`${peraturan}, ${label}, status ${info.label}. Buka teks pasal.`}
      >
        {ikonStatus(info.nada)}
        <span className="chip-peraturan">{peraturan}</span>
        <span className="chip-pasal">{label}</span>
        <span className="chip-status">{info.label}</span>
      </button>
    );
  }

  const cadangan = uraiIdPasal(id);
  const gagal = e?.keadaan === "gagal";

  return (
    <button
      type="button"
      className={`chip-sitasi ${gagal ? "chip-gagal" : "chip-memuat"}`}
      onClick={() => onPilih(id)}
      title={`${cadangan.peraturan} — ${cadangan.pasal}. ${
        gagal
          ? "Status belum berhasil dimuat; klik untuk membuka panel."
          : "Memuat status pasal…"
      }`}
      aria-label={`${cadangan.peraturan} ${cadangan.pasal}, ${
        gagal ? "status gagal dimuat" : "memuat status"
      }. Buka teks pasal.`}
    >
      {gagal ? <IkonSilang /> : <span className="chip-titik" aria-hidden="true" />}
      {cadangan.peraturan ? (
        <span className="chip-peraturan">{cadangan.peraturan}</span>
      ) : null}
      <span className="chip-pasal">{cadangan.pasal}</span>
      <span className="chip-status">
        {gagal ? "Status gagal dimuat" : "Memuat…"}
      </span>
    </button>
  );
}
