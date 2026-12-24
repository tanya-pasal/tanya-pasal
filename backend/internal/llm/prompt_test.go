package llm

import (
	"strings"
	"testing"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

func TestBangunPromptMemuatKonteksDanAturanStatus(t *testing.T) {
	konteks := []model.PasalLengkap{
		{
			ID:         "uu-27-2026-p1",
			Status:     "berlaku",
			NomorPasal: "1",
			Teks:       "Teks pasal pertama.",
			Peraturan: model.Peraturan{
				Jenis: "UU",
				Nomor: 27,
				Tahun: 2026,
				Judul: "Pelindungan Ketenagakerjaan",
			},
		},
		{
			ID:         "uu-13-2003-p11",
			Status:     "dicabut",
			NomorPasal: "11",
			NomorAyat:  2,
			Teks:       "Teks pasal lama.",
			Peraturan: model.Peraturan{
				Jenis: "UU",
				Nomor: 13,
				Tahun: 2003,
				Judul: "Ketenagakerjaan",
			},
		},
		{
			ID:         "pp-35-2021-p13",
			Status:     "berlaku_bersyarat",
			NomorPasal: "13",
			Teks:       "Teks PP.",
			Peraturan: model.Peraturan{
				Jenis: "PP",
				Nomor: 35,
				Tahun: 2021,
				Judul: "PKWT",
			},
		},
	}

	permintaan := BangunPrompt("Apa hak pekerja?", konteks)
	for _, frasa := range []string{
		"[[pasal:<pasal_id>]]",
		"dicabut",
		"UU No. 27 Tahun 2026",
		"tidak bertentangan",
		"bukan nasihat hukum",
		"HANYA berdasarkan KONTEKS",
	} {
		if !strings.Contains(permintaan.Sistem, frasa) {
			t.Errorf("system prompt tidak memuat %q", frasa)
		}
	}
	for _, frasa := range []string{
		"pasal_id: uu-27-2026-p1",
		"status: berlaku",
		"pasal_id: uu-13-2003-p11",
		"status: dicabut",
		"nomor_ayat: 2",
		"pasal_id: pp-35-2021-p13",
		"status: berlaku_bersyarat",
		"UU No. 27 Tahun 2026 tentang Pelindungan Ketenagakerjaan",
		"Teks pasal pertama.",
		"PERTANYAAN:",
		"Apa hak pekerja?",
	} {
		if !strings.Contains(permintaan.Pengguna, frasa) {
			t.Errorf("prompt pengguna tidak memuat %q", frasa)
		}
	}
}
