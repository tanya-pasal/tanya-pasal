package retrieval

import (
	"context"
	"errors"
	"fmt"
	"strings"
	"sync"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

// ErrQueryKosong dikembalikan bila pertanyaan kosong.
var ErrQueryKosong = errors.New("query tidak boleh kosong")

// PencariBM25 adalah kontrak jalur full-text search.
type PencariBM25 interface {
	Cari(ctx context.Context, query string, topK int) ([]model.HasilBM25, error)
}

// PencariVektor adalah kontrak jalur pencarian vektor.
type PencariVektor interface {
	Cari(ctx context.Context, query string, topK int) ([]model.HasilVektor, error)
}

// KonfigurasiRetrieval mengatur topK per jalur, jumlah akhir, dan ambang.
type KonfigurasiRetrieval struct {
	TopK         int
	FinalK       int
	RRFK         int
	MinScoreBM25 float64
	MinScoreVek  float64
}

// Layanan menjalankan hybrid search dan memutuskan penolakan.
type Layanan struct {
	bm25   PencariBM25
	vektor PencariVektor
	cfg    KonfigurasiRetrieval
}

// NewLayanan membuat layanan retrieval dari kedua pencari.
func NewLayanan(
	bm25 PencariBM25, vektor PencariVektor, cfg KonfigurasiRetrieval,
) (*Layanan, error) {
	if bm25 == nil || vektor == nil {
		return nil, errors.New("pencari BM25 dan vektor wajib diisi")
	}
	if cfg.TopK <= 0 || cfg.FinalK <= 0 || cfg.RRFK <= 0 {
		return nil, errors.New("TopK, FinalK, dan RRFK harus positif")
	}
	return &Layanan{bm25: bm25, vektor: vektor, cfg: cfg}, nil
}

type hasilJalur[T any] struct {
	data []T
	err  error
}

// Ambil menjalankan kedua jalur secara paralel, menyaring kandidat di bawah
// ambang skor mentah masing-masing, lalu menggabungkannya dengan RRF.
// finalK <= 0 berarti memakai nilai dari konfigurasi.
func (l *Layanan) Ambil(ctx context.Context, query string, finalK int) (model.HasilRetrieval, error) {
	if strings.TrimSpace(query) == "" {
		return model.HasilRetrieval{}, ErrQueryKosong
	}
	if finalK <= 0 {
		finalK = l.cfg.FinalK
	}

	chBM25 := make(chan hasilJalur[model.HasilBM25], 1)
	chVektor := make(chan hasilJalur[model.HasilVektor], 1)
	var wg sync.WaitGroup
	wg.Add(2)
	go func() {
		defer wg.Done()
		data, err := l.bm25.Cari(ctx, query, l.cfg.TopK)
		chBM25 <- hasilJalur[model.HasilBM25]{data: data, err: err}
	}()
	go func() {
		defer wg.Done()
		data, err := l.vektor.Cari(ctx, query, l.cfg.TopK)
		chVektor <- hasilJalur[model.HasilVektor]{data: data, err: err}
	}()
	wg.Wait()

	resBM25 := <-chBM25
	if resBM25.err != nil {
		return model.HasilRetrieval{}, fmt.Errorf("retrieval jalur bm25: %w", resBM25.err)
	}
	resVektor := <-chVektor
	if resVektor.err != nil {
		return model.HasilRetrieval{}, fmt.Errorf("retrieval jalur vektor: %w", resVektor.err)
	}

	bm25Lolos := saring(
		resBM25.data,
		l.cfg.MinScoreBM25,
		func(item model.HasilBM25) float64 { return item.Skor },
	)
	vektorLolos := saring(
		resVektor.data,
		l.cfg.MinScoreVek,
		func(item model.HasilVektor) float64 { return item.Skor },
	)
	if len(bm25Lolos) == 0 && len(vektorLolos) == 0 {
		return model.HasilRetrieval{
			Query:       query,
			Ditolak:     true,
			AlasanTolak: "tidak ada kandidat di atas ambang relevansi",
			Hasil:       []model.HasilPeringkat{},
		}, nil
	}

	gabungan := GabungkanRRF(l.cfg.RRFK, bm25Lolos, vektorLolos)
	if len(gabungan) > finalK {
		gabungan = gabungan[:finalK]
	}
	return model.HasilRetrieval{
		Query:   query,
		Ditolak: false,
		Hasil:   gabungan,
	}, nil
}

func saring[T any](data []T, ambang float64, skor func(T) float64) []T {
	hasil := make([]T, 0, len(data))
	for _, item := range data {
		if skor(item) >= ambang {
			hasil = append(hasil, item)
		}
	}
	return hasil
}
