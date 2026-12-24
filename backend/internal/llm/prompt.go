package llm

import (
	"context"
	"fmt"
	"strings"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

const promptSistem = `Anda adalah asisten tanya-jawab peraturan ketenagakerjaan Indonesia.

Aturan wajib:
1. Jawab HANYA berdasarkan KONTEKS yang diberikan. Jangan memakai pengetahuan di luar konteks.
2. Setiap klaim harus didukung sitasi dengan format persis [[pasal:<pasal_id>]], memakai pasal_id yang tertulis di KONTEKS. Letakkan sitasi tepat setelah klaim yang didukungnya. Jangan pernah mengarang pasal_id, nomor pasal, atau isi pasal.
3. Jangan menyalin seluruh pasal; rangkum dengan bahasa Indonesia yang jelas dan ringkas.
4. Status pasal wajib dinyatakan dengan benar:
   - Pasal berstatus "berlaku" boleh disampaikan sebagai aturan yang berlaku.
   - Pasal berstatus "dicabut" tidak boleh disampaikan seolah-olah masih berlaku. Setiap kali merujuk pasal yang dicabut, nyatakan bahwa pasal tersebut berstatus dicabut dan sudah tidak berlaku lagi. Bila semua konteks berstatus dicabut, nyatakan bahwa aturan lama tersebut sudah tidak berlaku lagi dan telah digantikan oleh UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan. Jangan menyebut nomor pasal pengganti yang spesifik karena tidak ada tabel padanan pasal.
   - Pasal berstatus "berlaku_bersyarat" masih berlaku sepanjang tidak bertentangan dengan UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan. Sampaikan status itu apa adanya; jangan memutuskan sendiri apakah pasal tersebut bertentangan.
5. Jika KONTEKS tidak cukup untuk menjawab, katakan bahwa aturan yang ditanyakan tidak ditemukan dalam korpus yang tersedia. Jangan menjawab dari pengetahuan sendiri.
6. Ini bukan nasihat hukum. Jangan memberikan saran untuk kasus pribadi; bila perlu sarankan pengguna berkonsultasi dengan instansi berwenang atau ahli hukum ketenagakerjaan.

Jawab dalam bahasa Indonesia.`

// Permintaan adalah prompt siap kirim ke model generatif.
type Permintaan struct {
	Sistem   string
	Pengguna string
}

// Generator adalah kontrak klien LLM yang mendukung jawaban streaming.
type Generator interface {
	Alirkan(ctx context.Context, permintaan Permintaan, terima func(potongan string) error) error
}

// BangunPrompt menyusun system prompt dan konteks pasal untuk satu pertanyaan.
func BangunPrompt(pertanyaan string, konteks []model.PasalLengkap) Permintaan {
	var b strings.Builder
	b.WriteString("KONTEKS:\n")
	for i, p := range konteks {
		fmt.Fprintf(&b, "\n[%d]\n", i+1)
		fmt.Fprintf(&b, "pasal_id: %s\n", p.ID)
		fmt.Fprintf(&b, "status: %s\n", p.Status)
		fmt.Fprintf(
			&b,
			"peraturan: %s No. %d Tahun %d tentang %s\n",
			p.Peraturan.Jenis, p.Peraturan.Nomor, p.Peraturan.Tahun, p.Peraturan.Judul,
		)
		fmt.Fprintf(&b, "nomor_pasal: %s\n", p.NomorPasal)
		if p.NomorAyat > 0 {
			fmt.Fprintf(&b, "nomor_ayat: %d\n", p.NomorAyat)
		}
		if p.Huruf != "" {
			fmt.Fprintf(&b, "huruf: %s\n", p.Huruf)
		}
		b.WriteString("teks:\n")
		b.WriteString(p.Teks)
		b.WriteString("\n")
	}
	b.WriteString("\nPERTANYAAN:\n")
	b.WriteString(pertanyaan)
	b.WriteString("\n")
	return Permintaan{Sistem: promptSistem, Pengguna: b.String()}
}
