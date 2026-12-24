"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { ApiError, kirimChat } from "@/lib/api";
import { MarkdownRingkas } from "./MarkdownRingkas";
import { PanelPasal } from "./PanelPasal";
import { PasalProvider } from "./PasalProvider";
import { IkonHentikan, IkonKirim, IkonPanah, IkonPlus } from "./Ikon";

const CONTOH = [
  {
    kategori: "Pekerja",
    teks: "Berapa pesangon kalau saya di-PHK setelah kerja 5 tahun?",
  },
  {
    kategori: "HR / UMKM",
    teks: "Berapa lama maksimal kontrak PKWT?",
  },
  {
    kategori: "Mahasiswa hukum",
    teks: "Pasal mana yang mengatur cuti melahirkan?",
  },
  {
    kategori: "Status aturan",
    teks: "Apakah aturan pesangon di UU 13 Tahun 2003 masih berlaku?",
  },
] as const;

type StatusAsisten = "mengalir" | "selesai" | "dihentikan" | "galat";

interface PesanPengguna {
  id: string;
  peran: "pengguna";
  teks: string;
}

interface PesanAsisten {
  id: string;
  peran: "asisten";
  teks: string;
  pertanyaan: string;
  status: StatusAsisten;
  ditolak?: boolean;
  galat?: string;
}

type Pesan = PesanPengguna | PesanAsisten;

export function ChatApp() {
  return (
    <PasalProvider>
      <RuangChat />
    </PasalProvider>
  );
}

function RuangChat() {
  const [pesan, setPesan] = useState<Pesan[]>([]);
  const [masukan, setMasukan] = useState("");
  const [mengalir, setMengalir] = useState(false);
  const [pasalAktif, setPasalAktif] = useState<string | null>(null);

  const idRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const daftarRef = useRef<HTMLDivElement>(null);
  const areaRef = useRef<HTMLTextAreaElement>(null);
  const ikutiBawahRef = useRef(true);

  const idBaru = useCallback((awalan: string) => {
    idRef.current += 1;
    return `${awalan}-${idRef.current}`;
  }, []);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!pasalAktif) {
      return;
    }
    const tangani = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") {
        setPasalAktif(null);
      }
    };
    window.addEventListener("keydown", tangani);
    return () => window.removeEventListener("keydown", tangani);
  }, [pasalAktif]);

  // Selalu ikut ke bawah saat token baru datang, kecuali pengguna sedang
  // menggulir ke atas untuk membaca jawaban sebelumnya. Tidak menggulir saat
  // layar awal karena di situlah hero dan contoh pertanyaan berada.
  useEffect(() => {
    const el = daftarRef.current;
    if (el && pesan.length > 0 && ikutiBawahRef.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [pesan]);

  const bukaPasal = useCallback((id: string) => {
    setPasalAktif(id);
  }, []);

  const aturTinggiArea = useCallback(() => {
    const el = areaRef.current;
    if (!el) {
      return;
    }
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, []);

  const kirim = useCallback(
    async (pertanyaan: string, gantiId?: string) => {
      const bersih = pertanyaan.trim();
      if (!bersih || mengalir) {
        return;
      }
      const idAsisten = gantiId ?? idBaru("asisten");
      if (gantiId) {
        setPesan((sebelumnya) =>
          sebelumnya.map((p) =>
            p.id === idAsisten && p.peran === "asisten"
              ? { ...p, teks: "", status: "mengalir", galat: undefined, ditolak: undefined }
              : p,
          ),
        );
      } else {
        const idPengguna = idBaru("pengguna");
        setPesan((sebelumnya) => [
          ...sebelumnya,
          { id: idPengguna, peran: "pengguna", teks: bersih },
          {
            id: idAsisten,
            peran: "asisten",
            teks: "",
            pertanyaan: bersih,
            status: "mengalir",
          },
        ]);
        setMasukan("");
        if (areaRef.current) {
          areaRef.current.style.height = "auto";
        }
      }
      ikutiBawahRef.current = true;
      setMengalir(true);
      const ctrl = new AbortController();
      abortRef.current = ctrl;

      try {
        const hasil = await kirimChat(bersih, {
          signal: ctrl.signal,
          onToken: (potongan) => {
            setPesan((sebelumnya) =>
              sebelumnya.map((p) =>
                p.id === idAsisten && p.peran === "asisten"
                  ? { ...p, teks: p.teks + potongan }
                  : p,
              ),
            );
          },
        });
        setPesan((sebelumnya) =>
          sebelumnya.map((p) =>
            p.id === idAsisten && p.peran === "asisten"
              ? { ...p, status: "selesai", ditolak: hasil.ditolak }
              : p,
          ),
        );
      } catch (err: unknown) {
        if (ctrl.signal.aborted) {
          setPesan((sebelumnya) =>
            sebelumnya.map((p) =>
              p.id === idAsisten && p.peran === "asisten"
                ? { ...p, status: "dihentikan" }
                : p,
            ),
          );
        } else {
          let pesanGalat = "Gagal menghubungi server. Coba lagi sebentar.";
          if (err instanceof ApiError && err.message) {
            pesanGalat = err.message;
          }
          setPesan((sebelumnya) =>
            sebelumnya.map((p) =>
              p.id === idAsisten && p.peran === "asisten"
                ? { ...p, status: "galat", galat: pesanGalat }
                : p,
            ),
          );
        }
      } finally {
        if (abortRef.current === ctrl) {
          abortRef.current = null;
          setMengalir(false);
        }
      }
    },
    [idBaru, mengalir],
  );

  const hentikan = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const percakapanBaru = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    setMengalir(false);
    setPesan([]);
    setPasalAktif(null);
    setMasukan("");
    ikutiBawahRef.current = true;
    if (areaRef.current) {
      areaRef.current.style.height = "auto";
    }
    areaRef.current?.focus();
  }, []);

  const kirimForm = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (mengalir) {
      return;
    }
    void kirim(masukan);
  };

  const tekanArea = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!mengalir) {
        void kirim(masukan);
      }
    }
  };

  const mulaiDariContoh = (teks: string) => {
    if (!mengalir) {
      void kirim(teks);
    }
  };

  const adaPercakapan = pesan.length > 0;

  return (
    <div className="aplikasi">
      <header className="kepala-situs">
        <div className="merek">
          <span className="merek-tanda" aria-hidden="true">
            §
          </span>
          <div className="merek-teks">
            <h1>Tanya Pasal</h1>
            <p>Asisten peraturan ketenagakerjaan Indonesia</p>
          </div>
        </div>
        <div className="kepala-aksi">
          <span className="lencana-korpus">Korpus v1 · 4 peraturan</span>
          {adaPercakapan ? (
            <button
              type="button"
              className="tombol-percakapan-baru"
              onClick={percakapanBaru}
            >
              <IkonPlus width={14} height={14} />
              Percakapan baru
            </button>
          ) : null}
        </div>
      </header>

      <div className="ruang-kerja">
        <main className="ruang-chat">
          <div
            className="daftar-pesan"
            ref={daftarRef}
            onScroll={(e) => {
              const el = e.currentTarget;
              ikutiBawahRef.current =
                el.scrollHeight - el.scrollTop - el.clientHeight < 120;
            }}
          >
            {!adaPercakapan ? (
              <LayarAwal onPilihContoh={mulaiDariContoh} />
            ) : (
              <div className="percakapan" role="log" aria-label="Percakapan">
                {pesan.map((p) =>
                  p.peran === "pengguna" ? (
                    <article key={p.id} className="pesan-pengguna">
                      <div className="gelembung-pengguna">{p.teks}</div>
                    </article>
                  ) : (
                    <article
                      key={p.id}
                      className={`pesan-asisten${
                        p.status === "galat" ? " pesan-asisten-galat" : ""
                      }`}
                    >
                      <header className="asisten-kepala">
                        <span className="asisten-tanda" aria-hidden="true">
                          §
                        </span>
                        <span className="asisten-nama">Tanya Pasal</span>
                        {p.ditolak ? (
                          <span className="lencana-status lencana-ditolak">
                            Di luar korpus
                          </span>
                        ) : null}
                        {p.status === "dihentikan" ? (
                          <span className="lencana-status lencana-netral">
                            Dihentikan
                          </span>
                        ) : null}
                      </header>

                      {p.status === "galat" ? (
                        <div className="kotak-galat" role="alert">
                          <p>{p.galat ?? "Terjadi kesalahan."}</p>
                          <button
                            type="button"
                            className="tombol-kecil"
                            onClick={() => void kirim(p.pertanyaan, p.id)}
                            disabled={mengalir}
                          >
                            Coba lagi
                          </button>
                        </div>
                      ) : (
                        <div
                          className={`jawaban-isi${
                            p.status === "mengalir" && p.teks
                              ? " jawaban-mengalir"
                              : ""
                          }`}
                        >
                          {p.teks ? (
                            <MarkdownRingkas
                              teks={p.teks}
                              mengalir={p.status === "mengalir"}
                              onPilihPasal={bukaPasal}
                            />
                          ) : p.status === "mengalir" ? (
                            <p className="sedang-menyusun" role="status">
                              <span className="titik" aria-hidden="true" />
                              <span className="titik" aria-hidden="true" />
                              <span className="titik" aria-hidden="true" />
                              Mencari pasal dan menyusun jawaban…
                            </p>
                          ) : null}
                        </div>
                      )}

                      {p.status === "dihentikan" && p.teks ? (
                        <p className="catatan-pesan">
                          Jawaban dihentikan sebelum selesai.
                        </p>
                      ) : null}
                      {p.status === "selesai" && p.ditolak ? (
                        <p className="catatan-pesan">
                          Tidak ada pasal di korpus yang melewati ambang relevansi,
                          jadi sistem menolak menjawab.
                        </p>
                      ) : null}
                    </article>
                  ),
                )}
              </div>
            )}
          </div>

          <form className="komposer" onSubmit={kirimForm}>
            <div className="komposer-kotak">
              <label htmlFor="pertanyaan" className="sr-only">
                Pertanyaan tentang peraturan ketenagakerjaan
              </label>
              <textarea
                id="pertanyaan"
                ref={areaRef}
                className="komposer-area"
                rows={1}
                maxLength={1000}
                placeholder="Tanyakan aturan ketenagakerjaan…"
                value={masukan}
                onChange={(e) => {
                  setMasukan(e.target.value);
                  aturTinggiArea();
                }}
                onKeyDown={tekanArea}
                autoComplete="off"
              />
              {mengalir ? (
                <button
                  type="button"
                  className="tombol-kirim tombol-hentikan"
                  onClick={hentikan}
                  aria-label="Hentikan jawaban"
                  title="Hentikan jawaban"
                >
                  <IkonHentikan width={16} height={16} />
                </button>
              ) : (
                <button
                  type="submit"
                  className="tombol-kirim"
                  disabled={masukan.trim().length === 0}
                  aria-label="Kirim pertanyaan"
                  title="Kirim pertanyaan"
                >
                  <IkonKirim width={18} height={18} />
                </button>
              )}
            </div>
            <p className="komposer-petunjuk">
              <kbd>Enter</kbd> kirim · <kbd>Shift</kbd>+<kbd>Enter</kbd> baris baru
            </p>
          </form>
        </main>

        {pasalAktif ? (
          <>
            <button
              type="button"
              className="latar-panel"
              aria-label="Tutup panel teks pasal"
              onClick={() => setPasalAktif(null)}
            />
            <PanelPasal
              pasalId={pasalAktif}
              onTutup={() => setPasalAktif(null)}
              onPilihPasal={(id) => setPasalAktif(id)}
            />
          </>
        ) : null}
      </div>

      <footer className="bilah-disclaimer">
        <strong>Bukan nasihat hukum.</strong> Jawaban disusun dari teks peraturan
        di korpus dan bisa keliru — verifikasi sebelum mengambil keputusan.
      </footer>
    </div>
  );
}

function LayarAwal({ onPilihContoh }: { onPilihContoh: (teks: string) => void }) {
  return (
    <section className="layar-awal">
      <p className="eyebrow">Tanya-jawab berbasis RAG · Wajib menyertakan pasal</p>
      <h2 className="judul-hero">
        Tanyakan aturan ketenagakerjaan,
        <br />
        lalu baca sendiri pasalnya.
      </h2>
      <p className="deskripsi-hero">
        Setiap jawaban disusun dari teks resmi di korpus dan merujuk ke pasal
        sumbernya. Klik chip sitasi untuk membaca teks asli beserta statusnya:
        berlaku, berlaku bersyarat, atau sudah dicabut.
      </p>

      <div className="contoh-grid">
        {CONTOH.map((c) => (
          <button
            key={c.teks}
            type="button"
            className="kartu-contoh"
            onClick={() => onPilihContoh(c.teks)}
          >
            <span className="contoh-kategori">{c.kategori}</span>
            <span className="contoh-teks">{c.teks}</span>
            <IkonPanah className="contoh-panah" width={16} height={16} />
          </button>
        ))}
      </div>

      <div className="catatan-korpus">
        <span className="catatan-korpus-label">Isi korpus</span>
        <ul>
          <li>
            <span className="titik-status titik-berlaku" aria-hidden="true" />
            UU 27/2026 — berlaku
          </li>
          <li>
            <span className="titik-status titik-bersyarat" aria-hidden="true" />
            PP 35/2021 — berlaku bersyarat
          </li>
          <li>
            <span className="titik-status titik-dicabut" aria-hidden="true" />
            UU 13/2003 — dicabut
          </li>
          <li>
            <span className="titik-status titik-dicabut" aria-hidden="true" />
            UU 6/2023 Pasal 80–81 — dicabut sebagian
          </li>
        </ul>
      </div>
    </section>
  );
}
