import type { PasalResponse, SelesaiEvent } from "./types";

// Kosong berarti origin yang sama: /api/* diteruskan Next.js ke backend Go
// (lihat next.config.ts). Isi hanya bila frontend memanggil backend di origin lain.
const BASIS = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function bacaPesanGalat(res: Response, cadangan: string): Promise<string> {
  try {
    const data: unknown = await res.json();
    if (
      data !== null &&
      typeof data === "object" &&
      "error" in data &&
      typeof (data as { error: unknown }).error === "string"
    ) {
      return (data as { error: string }).error;
    }
  } catch {
    // Body bukan JSON; pakai pesan cadangan.
  }
  return cadangan;
}

export async function ambilPasal(
  id: string,
  signal?: AbortSignal,
): Promise<PasalResponse> {
  let res: Response;
  try {
    res = await fetch(`${BASIS}/api/pasal/${encodeURIComponent(id)}`, {
      signal,
      headers: { Accept: "application/json" },
    });
  } catch (err) {
    if (signal?.aborted) {
      throw err;
    }
    throw new ApiError("Tidak dapat terhubung ke server.", 0);
  }
  if (!res.ok) {
    throw new ApiError(
      await bacaPesanGalat(res, `Gagal memuat pasal (HTTP ${res.status}).`),
      res.status,
    );
  }
  return (await res.json()) as PasalResponse;
}

interface OpsiChat {
  signal?: AbortSignal;
  onToken: (teks: string) => void;
}

// Mengonsumsi SSE dari POST /api/chat. Event: token ({teks}), error ({error}),
// selesai ({pasal_ids, ditolak}).
export async function kirimChat(
  query: string,
  opsi: OpsiChat,
): Promise<SelesaiEvent> {
  let res: Response;
  try {
    res = await fetch(`${BASIS}/api/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({ query }),
      signal: opsi.signal,
    });
  } catch (err) {
    if (opsi.signal?.aborted) {
      throw err;
    }
    throw new ApiError("Tidak dapat terhubung ke server.", 0);
  }
  if (!res.ok) {
    let cadangan = `Permintaan gagal (HTTP ${res.status}).`;
    if (res.status === 429) {
      cadangan = "Terlalu banyak permintaan; coba lagi sebentar lagi.";
    }
    throw new ApiError(await bacaPesanGalat(res, cadangan), res.status);
  }
  if (!res.body) {
    throw new ApiError("Server tidak mengirim stream jawaban.", res.status);
  }

  const pembaca = res.body.getReader();
  const dekoder = new TextDecoder();
  const hasil: { selesai: SelesaiEvent | null } = { selesai: null };
  let buffer = "";

  const prosesBlok = (blok: string) => {
    let nama = "message";
    const barisData: string[] = [];
    for (const baris of blok.split("\n")) {
      if (baris.startsWith("event:")) {
        nama = baris.slice(6).trim();
      } else if (baris.startsWith("data:")) {
        barisData.push(baris.slice(5).trimStart());
      }
    }
    if (barisData.length === 0) {
      return;
    }
    let data: unknown;
    try {
      data = JSON.parse(barisData.join("\n"));
    } catch {
      return;
    }
    if (nama === "token") {
      const teks = (data as { teks?: unknown }).teks;
      if (typeof teks === "string" && teks.length > 0) {
        opsi.onToken(teks);
      }
      return;
    }
    if (nama === "error") {
      const pesan = (data as { error?: unknown }).error;
      throw new ApiError(
        typeof pesan === "string" && pesan ? pesan : "Gagal menghasilkan jawaban.",
        0,
      );
    }
    if (nama === "selesai") {
      const selesai = data as { pasal_ids?: unknown; ditolak?: unknown };
      hasil.selesai = {
        pasal_ids: Array.isArray(selesai.pasal_ids)
          ? selesai.pasal_ids.filter((x): x is string => typeof x === "string")
          : [],
        ditolak: selesai.ditolak === true,
      };
    }
  };

  try {
    for (;;) {
      const { value, done } = await pembaca.read();
      if (done) {
        break;
      }
      buffer += dekoder.decode(value, { stream: true });
      buffer = buffer.replace(/\r\n/g, "\n");
      let batas = buffer.indexOf("\n\n");
      while (batas !== -1) {
        const blok = buffer.slice(0, batas);
        buffer = buffer.slice(batas + 2);
        if (blok.trim().length > 0) {
          prosesBlok(blok);
        }
        batas = buffer.indexOf("\n\n");
      }
    }
    buffer += dekoder.decode();
    buffer = buffer.replace(/\r\n/g, "\n");
    if (buffer.trim().length > 0) {
      prosesBlok(buffer);
    }
  } finally {
    pembaca.releaseLock();
  }

  if (!hasil.selesai) {
    throw new ApiError("Koneksi terputus sebelum jawaban selesai.", 0);
  }
  return hasil.selesai;
}
