const AWALAN_SITASI = "[[";

// Selama streaming, penanda sitasi, bold, atau miring yang belum lengkap
// disembunyikan supaya teks mentahnya tidak sempat berkedip di layar.
export function bersihkanTeksMengalir(teks: string): string {
  let hasil = teks;
  const buka = hasil.lastIndexOf(AWALAN_SITASI);
  if (buka !== -1 && !hasil.includes("]]", buka)) {
    hasil = hasil.slice(0, buka);
  }

  const jumlahBold = (hasil.match(/\*\*/g) ?? []).length;
  if (jumlahBold % 2 === 1) {
    const terakhir = hasil.lastIndexOf("**");
    if (terakhir !== -1) {
      hasil = hasil.slice(0, terakhir) + hasil.slice(terakhir + 2);
    }
  }

  // Bintang tunggal yang belum ditutup disembunyikan; penanda butir "* " di
  // awal baris tidak dihitung sebagai miring.
  const tunggal: number[] = [];
  for (let i = 0; i < hasil.length; i += 1) {
    if (hasil[i] !== "*") {
      continue;
    }
    if (hasil[i + 1] === "*") {
      i += 1;
      continue;
    }
    const awalBaris = i === 0 || hasil[i - 1] === "\n";
    const sesudah = hasil[i + 1];
    const penandaButir =
      awalBaris && (sesudah === " " || sesudah === "\n" || sesudah === undefined);
    if (!penandaButir) {
      tunggal.push(i);
    }
  }
  if (tunggal.length % 2 === 1) {
    const posisi = tunggal[tunggal.length - 1] ?? -1;
    if (posisi >= 0) {
      hasil = hasil.slice(0, posisi) + hasil.slice(posisi + 1);
    }
  }
  return hasil;
}

export function kumpulkanIdSitasi(teks: string): string[] {
  const dilihat = new Set<string>();
  for (const cocok of teks.matchAll(/\[\[pasal:([a-z0-9-]+)\]\]/g)) {
    const id = cocok[1];
    if (id) {
      dilihat.add(id);
    }
  }
  return [...dilihat];
}
