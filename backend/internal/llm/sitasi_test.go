package llm

import (
	"slices"
	"strings"
	"testing"
)

func jalankanSaringan(allowed []string, potongan ...string) (string, []string, []string) {
	tidakSah := []string{}
	saringan := NewSaringanSitasi(allowed, func(id string) {
		tidakSah = append(tidakSah, id)
	})
	var keluaran strings.Builder
	for _, bagian := range potongan {
		keluaran.WriteString(saringan.Tulis(bagian))
	}
	keluaran.WriteString(saringan.Selesai())
	return keluaran.String(), saringan.Sitasi(), tidakSah
}

func TestSaringanSitasi(t *testing.T) {
	tests := []struct {
		nama       string
		potongan   []string
		inginTeks  string
		inginSah   []string
		inginBuasa []string
	}{
		{
			nama:      "teks biasa",
			potongan:  []string{"Halo dunia"},
			inginTeks: "Halo dunia",
		},
		{
			nama:      "satu sitasi sah",
			potongan:  []string{"Pekerja berhak cuti [[pasal:p1]]."},
			inginTeks: "Pekerja berhak cuti [[pasal:p1]].",
			inginSah:  []string{"p1"},
		},
		{
			nama:       "id di luar konteks dibuang",
			potongan:   []string{"A [[pasal:uu-27-2026-p9]] B"},
			inginTeks:  "A  B",
			inginBuasa: []string{"uu-27-2026-p9"},
		},
		{
			nama:       "campuran sah dan tidak sah",
			potongan:   []string{"A [[pasal:p1]] B [[pasal:p9]] C [[pasal:p1]]"},
			inginTeks:  "A [[pasal:p1]] B  C [[pasal:p1]]",
			inginSah:   []string{"p1"},
			inginBuasa: []string{"p9"},
		},
		{
			nama:      "bukan penanda dipertahankan",
			potongan:  []string{"[[catatan]] dan [biasa]"},
			inginTeks: "[[catatan]] dan [biasa]",
		},
		{
			nama:       "penanda tanpa penutup dibuang",
			potongan:   []string{"Hak [[pasal:p1"},
			inginTeks:  "Hak ",
			inginBuasa: []string{"p1"},
		},
		{
			nama:      "kurung siku tunggal terbelah",
			potongan:  []string{"a[", "b"},
			inginTeks: "a[b",
		},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			teks, sah, tidakSah := jalankanSaringan([]string{"p1"}, tt.potongan...)
			if teks != tt.inginTeks {
				t.Errorf("teks = %q, mau %q", teks, tt.inginTeks)
			}
			if !slices.Equal(sah, tt.inginSah) {
				t.Errorf("sitasi = %v, mau %v", sah, tt.inginSah)
			}
			if !slices.Equal(tidakSah, tt.inginBuasa) {
				t.Errorf("tidak sah = %v, mau %v", tidakSah, tt.inginBuasa)
			}
		})
	}
}

func TestSaringanSitasiTetapUtuhSaatDipotongDiSetiapPosisi(t *testing.T) {
	masukan := "Lihat [[pasal:p1]] dan [[pasal:p9]] ya."
	ingin := "Lihat [[pasal:p1]] dan  ya."
	for posisi := 0; posisi <= len(masukan); posisi++ {
		teks, sah, tidakSah := jalankanSaringan(
			[]string{"p1"}, masukan[:posisi], masukan[posisi:],
		)
		if teks != ingin {
			t.Errorf("potongan di %d: teks = %q, mau %q", posisi, teks, ingin)
		}
		if !slices.Equal(sah, []string{"p1"}) {
			t.Errorf("potongan di %d: sitasi = %v", posisi, sah)
		}
		if !slices.Equal(tidakSah, []string{"p9"}) {
			t.Errorf("potongan di %d: tidak sah = %v", posisi, tidakSah)
		}
	}
}

func TestSaringanSitasiSatuKarakterPerPotongan(t *testing.T) {
	masukan := "A [[pasal:p1]] B [[pasal:p9]]"
	potongan := make([]string, 0, len(masukan))
	for _, huruf := range masukan {
		potongan = append(potongan, string(huruf))
	}
	teks, sah, tidakSah := jalankanSaringan([]string{"p1"}, potongan...)
	if teks != "A [[pasal:p1]] B " {
		t.Errorf("teks = %q", teks)
	}
	if !slices.Equal(sah, []string{"p1"}) {
		t.Errorf("sitasi = %v", sah)
	}
	if !slices.Equal(tidakSah, []string{"p9"}) {
		t.Errorf("tidak sah = %v", tidakSah)
	}
}

func TestSaringanSitasiTanpaCallbackTetapMembuangIdAsing(t *testing.T) {
	saringan := NewSaringanSitasi([]string{"p1"}, nil)
	teks := saringan.Tulis("x[[pasal:asing]]y")
	if teks != "xy" {
		t.Errorf("teks = %q, mau xy", teks)
	}
	if len(saringan.Sitasi()) != 0 {
		t.Errorf("sitasi = %v, mau kosong", saringan.Sitasi())
	}
}

func TestFormatSitasi(t *testing.T) {
	if got := FormatSitasi("uu-27-2026-p156-a2"); got != "[[pasal:uu-27-2026-p156-a2]]" {
		t.Errorf("FormatSitasi = %q", got)
	}
}
