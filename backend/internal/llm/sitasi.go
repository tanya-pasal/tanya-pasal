package llm

import "strings"

const (
	awalanSitasi  = "[[pasal:"
	penutupSitasi = "]]"
)

// FormatSitasi membentuk penanda sitasi kanonik untuk satu pasal_id.
func FormatSitasi(pasalID string) string {
	return awalanSitasi + pasalID + penutupSitasi
}

// SaringanSitasi mem-parse penanda [[pasal:<id>]] dari aliran teks LLM.
//
// Hanya pasal_id yang ada di himpunan diizinkan yang diteruskan ke keluaran.
// Penanda dengan id di luar konteks dibuang dan dilaporkan lewat laporTidakSah.
// Saringan menahan potongan penanda yang belum lengkap supaya penanda yang
// terbelah antar-chunk tetap dikenali.
type SaringanSitasi struct {
	diizinkan     map[string]struct{}
	laporTidakSah func(pasalID string)
	buf           string
	sitasi        []string
	terlihat      map[string]struct{}
}

// NewSaringanSitasi membuat saringan untuk himpunan pasal_id konteks.
func NewSaringanSitasi(diizinkan []string, laporTidakSah func(pasalID string)) *SaringanSitasi {
	himpunan := make(map[string]struct{}, len(diizinkan))
	for _, id := range diizinkan {
		himpunan[id] = struct{}{}
	}
	return &SaringanSitasi{
		diizinkan:     himpunan,
		laporTidakSah: laporTidakSah,
		sitasi:        []string{},
		terlihat:      make(map[string]struct{}),
	}
}

// Tulis memproses satu potongan teks dan mengembalikan bagian yang aman
// dikirim ke klien.
func (s *SaringanSitasi) Tulis(potongan string) string {
	if potongan == "" {
		return ""
	}
	s.buf += potongan

	var keluaran strings.Builder
	for {
		idx := strings.Index(s.buf, "[[")
		if idx < 0 {
			if strings.HasSuffix(s.buf, "[") {
				keluaran.WriteString(s.buf[:len(s.buf)-1])
				s.buf = "["
			} else {
				keluaran.WriteString(s.buf)
				s.buf = ""
			}
			break
		}
		if idx > 0 {
			keluaran.WriteString(s.buf[:idx])
			s.buf = s.buf[idx:]
		}

		if strings.HasPrefix(s.buf, awalanSitasi) {
			akhir := strings.Index(s.buf[len(awalanSitasi):], penutupSitasi)
			if akhir < 0 {
				break
			}
			id := s.buf[len(awalanSitasi) : len(awalanSitasi)+akhir]
			s.buf = s.buf[len(awalanSitasi)+akhir+len(penutupSitasi):]
			s.proses(id, &keluaran)
			continue
		}

		// Bisa jadi penanda sitasi yang belum lengkap, misalnya "[[pa".
		if len(s.buf) < len(awalanSitasi) && strings.HasPrefix(awalanSitasi, s.buf) {
			break
		}

		// Bukan penanda sitasi; pertahankan "[" sebagai teks biasa lalu lanjut.
		keluaran.WriteByte('[')
		s.buf = s.buf[1:]
	}
	return keluaran.String()
}

// Selesai mengosongkan sisa buffer di akhir aliran. Penanda yang terpotong
// tanpa penutup dibuang sebagai sitasi tidak sah.
func (s *SaringanSitasi) Selesai() string {
	if s.buf == "" {
		return ""
	}
	sisa := s.buf
	s.buf = ""
	if strings.HasPrefix(sisa, awalanSitasi) {
		id := sisa[len(awalanSitasi):]
		if s.laporTidakSah != nil {
			s.laporTidakSah(id)
		}
		return ""
	}
	return sisa
}

// Sitasi mengembalikan pasal_id sah yang muncul, unik, sesuai urutan kemunculan.
func (s *SaringanSitasi) Sitasi() []string {
	hasil := make([]string, len(s.sitasi))
	copy(hasil, s.sitasi)
	return hasil
}

func (s *SaringanSitasi) proses(id string, keluaran *strings.Builder) {
	if _, ok := s.diizinkan[id]; !ok {
		if s.laporTidakSah != nil {
			s.laporTidakSah(id)
		}
		return
	}
	keluaran.WriteString(awalanSitasi)
	keluaran.WriteString(id)
	keluaran.WriteString(penutupSitasi)
	if _, sudah := s.terlihat[id]; !sudah {
		s.terlihat[id] = struct{}{}
		s.sitasi = append(s.sitasi, id)
	}
}
