import type { PasalResponse, Peraturan } from "./types";

export type NadaStatus = "berlaku" | "bersyarat" | "dicabut" | "netral";

export interface InfoStatus {
  label: string;
  nada: NadaStatus;
  penjelasan: string;
}

// Tiga nilai status pasal (AGENTS.md aturan 6). Nilai di luar kosakata
// ditampilkan apa adanya, bukan ditebak.
export function infoStatusPasal(status: string): InfoStatus {
  switch (status) {
    case "berlaku":
      return {
        label: "Berlaku",
        nada: "berlaku",
        penjelasan: "Pasal ini berlaku dan menjadi bagian dari aturan yang berlaku saat ini.",
      };
    case "berlaku_bersyarat":
      return {
        label: "Berlaku bersyarat",
        nada: "bersyarat",
        penjelasan:
          "Pasal ini masih berlaku sepanjang tidak bertentangan dengan UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan. Sistem tidak memutuskan sendiri apakah pasal ini bertentangan.",
      };
    case "dicabut":
      return {
        label: "Dicabut",
        nada: "dicabut",
        penjelasan:
          "Pasal ini sudah dicabut dan tidak berlaku lagi. Penggantinya adalah UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan secara umum; tidak ada pasal pengganti spesifik yang ditunjuk sistem.",
      };
    default:
      return {
        label: status || "Tidak diketahui",
        nada: "netral",
        penjelasan: "",
      };
  }
}

// Empat nilai status peraturan (kosakata BPK). Berbeda dari status pasal.
export function labelStatusPeraturan(status: string): string {
  switch (status) {
    case "berlaku":
      return "Berlaku";
    case "berlaku_bersyarat":
      return "Berlaku bersyarat";
    case "dicabut":
      return "Dicabut";
    case "dicabut_sebagian":
      return "Dicabut sebagian";
    default:
      return status || "Tidak diketahui";
  }
}

export function labelPeraturanSingkat(
  peraturan: Pick<Peraturan, "jenis" | "nomor" | "tahun">,
): string {
  return `${peraturan.jenis} ${peraturan.nomor}/${peraturan.tahun}`;
}

export function labelPasal(
  pasal: Pick<PasalResponse, "nomor_pasal" | "nomor_ayat" | "huruf">,
): string {
  let label = `Pasal ${pasal.nomor_pasal}`;
  if (pasal.nomor_ayat !== null && pasal.nomor_ayat > 0) {
    label += ` ayat (${pasal.nomor_ayat})`;
  }
  if (pasal.huruf) {
    label += ` huruf ${pasal.huruf}`;
  }
  return label;
}

export interface IdPasalTerurai {
  peraturan: string;
  pasal: string;
}

// Label sementara dari pola pasal_id (aturan 5 AGENTS.md) sebelum detail
// `GET /api/pasal/{id}` selesai dimuat. Metadata resmi tetap dari API.
export function uraiIdPasal(id: string): IdPasalTerurai {
  const cocok =
    /^([a-z]+)-(\d+)-(\d{4})(?:-(?:bt|lmp))?-p(\d+)([a-z]?)(?:-[a-z]+\d+p\d+[a-z]?)?(?:-a(\d+))?(?:-h([a-z]))?$/.exec(
      id,
    );
  if (!cocok) {
    return { peraturan: "", pasal: "Pasal" };
  }
  const jenis = cocok[1] ?? "";
  const nomor = cocok[2] ?? "";
  const tahun = cocok[3] ?? "";
  const nomorPasal = cocok[4] ?? "";
  const suffix = cocok[5] ?? "";
  const ayat = cocok[7];
  const huruf = cocok[8];
  let pasal = `Pasal ${nomorPasal}${suffix ? suffix.toUpperCase() : ""}`;
  if (ayat) {
    pasal += ` ayat (${ayat})`;
  }
  if (huruf) {
    pasal += ` huruf ${huruf}`;
  }
  return {
    peraturan: `${jenis.toUpperCase()} ${nomor}/${tahun}`,
    pasal,
  };
}

const NAMA_BULAN = [
  "Januari",
  "Februari",
  "Maret",
  "April",
  "Mei",
  "Juni",
  "Juli",
  "Agustus",
  "September",
  "Oktober",
  "November",
  "Desember",
];

export function tanggalIndonesia(iso: string | null): string | null {
  if (!iso) {
    return null;
  }
  const cocok = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!cocok) {
    return iso;
  }
  const tahun = cocok[1] ?? "";
  const bulanKe = Number(cocok[2]);
  const tanggal = Number(cocok[3]);
  const bulan = NAMA_BULAN[bulanKe - 1];
  if (!bulan) {
    return iso;
  }
  return `${tanggal} ${bulan} ${tahun}`;
}

export function hostTautan(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
