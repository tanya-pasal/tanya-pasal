"use client";

import { useEffect, useRef, useState } from "react";
import { ambilPasal, ApiError } from "@/lib/api";
import {
  hostTautan,
  infoStatusPasal,
  labelPasal,
  labelPeraturanSingkat,
  labelStatusPeraturan,
  tanggalIndonesia,
  uraiIdPasal,
} from "@/lib/format";
import type { PasalResponse } from "@/lib/types";
import { IkonTautan, IkonTutup } from "./Ikon";
import { ikonStatus } from "./ChipSitasi";

interface Props {
  pasalId: string;
  onTutup: () => void;
  onPilihPasal: (id: string) => void;
}

type Keadaan =
  | { jenis: "memuat" }
  | { jenis: "ada"; data: PasalResponse }
  | { jenis: "galat"; pesan: string; status: number };

export function PanelPasal({ pasalId, onTutup, onPilihPasal }: Props) {
  const [keadaan, setKeadaan] = useState<Keadaan>({ jenis: "memuat" });
  const [cobaLagi, setCobaLagi] = useState(0);
  const tutupRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    setKeadaan({ jenis: "memuat" });
    const ctrl = new AbortController();
    ambilPasal(pasalId, ctrl.signal)
      .then((data) => {
        setKeadaan({ jenis: "ada", data });
      })
      .catch((err: unknown) => {
        if (ctrl.signal.aborted) {
          return;
        }
        const status = err instanceof ApiError ? err.status : 0;
        let pesan = "Gagal memuat pasal.";
        if (status === 404) {
          pesan = "Pasal ini tidak ditemukan di korpus v1.";
        } else if (err instanceof Error && err.message) {
          pesan = err.message;
        }
        setKeadaan({ jenis: "galat", pesan, status });
      });
    return () => ctrl.abort();
  }, [pasalId, cobaLagi]);

  useEffect(() => {
    tutupRef.current?.focus();
  }, []);

  return (
    <aside className="panel-pasal" role="dialog" aria-label="Panel teks pasal">
      <div className="panel-kepala">
        <span className="panel-eyebrow">Teks pasal</span>
        <button
          ref={tutupRef}
          type="button"
          className="tombol-ikon"
          onClick={onTutup}
          aria-label="Tutup panel teks pasal"
        >
          <IkonTutup width={18} height={18} />
        </button>
      </div>

      <div className="panel-isi">
        {keadaan.jenis === "memuat" ? (
          <div className="panel-memuat" role="status" aria-live="polite">
            <span className="panel-memuat-teks">Memuat teks pasal…</span>
            <span className="kerangka kerangka-pendek" aria-hidden="true" />
            <span className="kerangka kerangka-judul" aria-hidden="true" />
            <span className="kerangka" aria-hidden="true" />
            <span className="kerangka" aria-hidden="true" />
            <span className="kerangka kerangka-sedang" aria-hidden="true" />
          </div>
        ) : null}

        {keadaan.jenis === "galat" ? (
          <div className="panel-galat" role="alert">
            <p className="panel-galat-pesan">{keadaan.pesan}</p>
            <code className="panel-galat-id">{pasalId}</code>
            {keadaan.status === 404 ? (
              <p className="panel-galat-catatan">
                Korpus v1 hanya memuat UU 27/2026, PP 35/2021, UU 13/2003, dan
                Pasal 80–81 UU 6/2023. Pasal rujukan di luar itu tidak punya teks
                yang bisa ditampilkan.
              </p>
            ) : (
              <button
                type="button"
                className="tombol-kecil"
                onClick={() => setCobaLagi((n) => n + 1)}
              >
                Coba lagi
              </button>
            )}
          </div>
        ) : null}

        {keadaan.jenis === "ada" ? (
          <PanelIsi data={keadaan.data} onPilihPasal={onPilihPasal} />
        ) : null}
      </div>
    </aside>
  );
}

function PanelIsi({
  data,
  onPilihPasal,
}: {
  data: PasalResponse;
  onPilihPasal: (id: string) => void;
}) {
  const info = infoStatusPasal(data.status);
  const peraturan = data.peraturan;
  const tanggal = tanggalIndonesia(peraturan.tanggal_diundangkan);
  const letak = [data.bab, data.bagian].filter((x): x is string => Boolean(x));

  return (
    <>
      <section className={`banner-status banner-${info.nada}`}>
        <span className="banner-ikon">{ikonStatus(info.nada)}</span>
        <div>
          <p className="banner-label">{info.label}</p>
          {info.penjelasan ? (
            <p className="banner-penjelasan">{info.penjelasan}</p>
          ) : null}
        </div>
      </section>

      <article className="lembar-pasal">
        <p className="lembar-asal">
          <span className="tag-peraturan">{labelPeraturanSingkat(peraturan)}</span>
          <span>{peraturan.judul}</span>
        </p>
        <h2 className="lembar-judul">{labelPasal(data)}</h2>
        {letak.length > 0 ? (
          <p className="lembar-letak">{letak.join(" · ")}</p>
        ) : null}
        <div className="lembar-teks">{data.teks}</div>
        <p className="lembar-id">
          <span>pasal_id</span>
          <code>{data.id}</code>
        </p>
      </article>

      {data.dirujuk.length > 0 ? (
        <section className="panel-bagian">
          <h3 className="panel-subjudul">Merujuk ke</h3>
          <ul className="daftar-rujukan">
            {data.dirujuk.map((id) => {
              const urai = uraiIdPasal(id);
              return (
                <li key={id}>
                  <button
                    type="button"
                    className="tombol-rujukan"
                    onClick={() => onPilihPasal(id)}
                    title={`Buka ${id}`}
                  >
                    <span className="rujukan-label">
                      {urai.peraturan ? `${urai.peraturan} · ` : ""}
                      {urai.pasal}
                    </span>
                    <code>{id}</code>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      <section className="panel-bagian panel-meta">
        <h3 className="panel-subjudul">Sumber</h3>
        <dl>
          {tanggal ? (
            <>
              <dt>Diundangkan</dt>
              <dd>{tanggal}</dd>
            </>
          ) : null}
          {peraturan.sumber_ln ? (
            <>
              <dt>Sumber LN</dt>
              <dd>{peraturan.sumber_ln}</dd>
            </>
          ) : null}
          <dt>Status peraturan</dt>
          <dd>{labelStatusPeraturan(peraturan.status)}</dd>
          {peraturan.url_sumber ? (
            <>
              <dt>Tautan resmi</dt>
              <dd>
                <a
                  href={peraturan.url_sumber}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="tautan-sumber"
                >
                  {hostTautan(peraturan.url_sumber)}
                  <IkonTautan width={13} height={13} />
                </a>
              </dd>
            </>
          ) : null}
        </dl>
      </section>
    </>
  );
}
