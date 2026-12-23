package retrieval

import (
	"context"
	"errors"
	"strings"
	"testing"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

type bm25Palsu struct {
	hasil []model.HasilBM25
	err   error
	query string
	topK  int
}

func (b *bm25Palsu) Cari(_ context.Context, query string, topK int) ([]model.HasilBM25, error) {
	b.query = query
	b.topK = topK
	return b.hasil, b.err
}

type vektorPalsu struct {
	hasil []model.HasilVektor
	err   error
	query string
	topK  int
}

func (v *vektorPalsu) Cari(_ context.Context, query string, topK int) ([]model.HasilVektor, error) {
	v.query = query
	v.topK = topK
	return v.hasil, v.err
}

func layananUji(bm25 *bm25Palsu, vektor *vektorPalsu) *Layanan {
	l, err := NewLayanan(bm25, vektor, KonfigurasiRetrieval{
		TopK:         20,
		FinalK:       5,
		RRFK:         60,
		MinScoreBM25: 0.05,
		MinScoreVek:  0.5,
	})
	if err != nil {
		panic(err)
	}
	return l
}

func TestLayananMenggabungkanDanMemotongFinalK(t *testing.T) {
	bm25 := &bm25Palsu{hasil: []model.HasilBM25{
		{PasalID: "p1", Status: "berlaku", Skor: 0.3},
		{PasalID: "p2", Status: "berlaku", Skor: 0.02}, // di bawah ambang
		{PasalID: "p3", Status: "dicabut", Skor: 0.1},
	}}
	vektor := &vektorPalsu{hasil: []model.HasilVektor{
		{PasalID: "p3", Status: "dicabut", Skor: 0.8},
		{PasalID: "p4", Status: "berlaku_bersyarat", Skor: 0.49}, // di bawah ambang
		{PasalID: "p5", Status: "berlaku", Skor: 0.7},
	}}
	layanan := layananUji(bm25, vektor)
	hasil, err := layanan.Ambil(context.Background(), "pesangon", 2)
	if err != nil {
		t.Fatalf("Ambil error = %v", err)
	}
	if bm25.query != "pesangon" || bm25.topK != 20 || vektor.query != "pesangon" || vektor.topK != 20 {
		t.Errorf("argumen jalur salah: bm25=%+v vektor=%+v", bm25, vektor)
	}
	if hasil.Ditolak || len(hasil.Hasil) != 2 {
		t.Fatalf("hasil = %+v, mau 2 item dan tidak ditolak", hasil)
	}
	if hasil.Hasil[0].PasalID != "p3" {
		t.Errorf("peringkat 1 = %q, mau p3", hasil.Hasil[0].PasalID)
	}
	for _, item := range hasil.Hasil {
		if item.PasalID == "p2" || item.PasalID == "p4" {
			t.Errorf("kandidat di bawah ambang lolos: %+v", item)
		}
	}
}

func TestLayananMenolakBilaSemuaDiBawahAmbang(t *testing.T) {
	bm25 := &bm25Palsu{hasil: []model.HasilBM25{{PasalID: "p1", Skor: 0.049}}}
	vektor := &vektorPalsu{hasil: []model.HasilVektor{{PasalID: "p2", Skor: 0.499}}}
	layanan := layananUji(bm25, vektor)
	hasil, err := layanan.Ambil(context.Background(), "di luar cakupan", 0)
	if err != nil {
		t.Fatalf("Ambil error = %v", err)
	}
	if !hasil.Ditolak || len(hasil.Hasil) != 0 || hasil.AlasanTolak == "" {
		t.Fatalf("hasil = %+v, mau ditolak", hasil)
	}
	if hasil.Hasil == nil {
		t.Error("Hasil harus slice kosong non-nil agar JSON menjadi []")
	}
}

func TestLayananMenerimaBilaSatuJalurLolos(t *testing.T) {
	bm25 := &bm25Palsu{hasil: nil}
	vektor := &vektorPalsu{hasil: []model.HasilVektor{{PasalID: "p1", Status: "berlaku", Skor: 0.7}}}
	hasil, err := layananUji(bm25, vektor).Ambil(context.Background(), "cuti", 0)
	if err != nil {
		t.Fatalf("Ambil error = %v", err)
	}
	if hasil.Ditolak || len(hasil.Hasil) != 1 || hasil.Hasil[0].PasalID != "p1" {
		t.Fatalf("hasil = %+v", hasil)
	}
}

func TestLayananErrorJalurDanQueryKosong(t *testing.T) {
	t.Run("bm25 gagal", func(t *testing.T) {
		bm25 := &bm25Palsu{err: errors.New("postgres mati")}
		_, err := layananUji(bm25, &vektorPalsu{}).Ambil(context.Background(), "x", 0)
		if err == nil || !strings.Contains(err.Error(), "postgres mati") {
			t.Fatalf("error = %v", err)
		}
	})
	t.Run("vektor gagal", func(t *testing.T) {
		vektor := &vektorPalsu{err: errors.New("qdrant mati")}
		_, err := layananUji(&bm25Palsu{}, vektor).Ambil(context.Background(), "x", 0)
		if err == nil || !strings.Contains(err.Error(), "qdrant mati") {
			t.Fatalf("error = %v", err)
		}
	})
	t.Run("query kosong", func(t *testing.T) {
		bm25 := &bm25Palsu{}
		vektor := &vektorPalsu{}
		_, err := layananUji(bm25, vektor).Ambil(context.Background(), "   ", 0)
		if !errors.Is(err, ErrQueryKosong) {
			t.Fatalf("error = %v, mau ErrQueryKosong", err)
		}
		if bm25.query != "" || vektor.query != "" {
			t.Error("pencari tidak boleh dipanggil untuk query kosong")
		}
	})
}

func TestNewLayananValidasi(t *testing.T) {
	if _, err := NewLayanan(nil, &vektorPalsu{}, KonfigurasiRetrieval{TopK: 1, FinalK: 1, RRFK: 1}); err == nil {
		t.Error("bm25 nil harus error")
	}
	if _, err := NewLayanan(&bm25Palsu{}, nil, KonfigurasiRetrieval{TopK: 1, FinalK: 1, RRFK: 1}); err == nil {
		t.Error("vektor nil harus error")
	}
	if _, err := NewLayanan(&bm25Palsu{}, &vektorPalsu{}, KonfigurasiRetrieval{}); err == nil {
		t.Error("konfigurasi nol harus error")
	}
}
