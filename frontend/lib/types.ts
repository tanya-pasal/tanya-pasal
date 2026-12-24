export interface Peraturan {
  id: string;
  jenis: string;
  nomor: number;
  tahun: number;
  judul: string;
  status: string;
  tanggal_diundangkan: string | null;
  sumber_ln: string | null;
  url_sumber: string | null;
}

export interface PasalResponse {
  id: string;
  peraturan_id: string;
  induk_id: string | null;
  bab: string | null;
  bagian: string | null;
  nomor_pasal: string;
  nomor_ayat: number | null;
  huruf: string | null;
  teks: string;
  status: string;
  dirujuk: string[];
  peraturan: Peraturan;
}

export interface SelesaiEvent {
  pasal_ids: string[];
  ditolak: boolean;
}
