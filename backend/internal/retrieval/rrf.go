package retrieval

import (
	"sort"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

type kandidatRRF struct {
	pasalID    string
	status     string
	skor       float64
	skorBM25   *float64
	skorVektor *float64
	rankBM25   int
	rankVektor int
}

// GabungkanRRF menggabungkan dua daftar berperingkat dengan Reciprocal Rank
// Fusion: skor = jumlah 1/(k + peringkat) untuk setiap jalur yang memuat
// pasal tersebut. Hasil diurutkan deterministik: skor menurun, peringkat
// terbaik menaik, lalu pasal_id menaik sebagai pemecah seri terakhir.
func GabungkanRRF(
	k int,
	bm25 []model.HasilBM25,
	vektor []model.HasilVektor,
) []model.HasilPeringkat {
	if k <= 0 {
		k = 60
	}
	kandidat := make(map[string]*kandidatRRF)
	ambil := func(id string) *kandidatRRF {
		if existing, ok := kandidat[id]; ok {
			return existing
		}
		baru := &kandidatRRF{pasalID: id}
		kandidat[id] = baru
		return baru
	}

	for i, item := range bm25 {
		rank := i + 1
		entry := ambil(item.PasalID)
		entry.skor += 1.0 / float64(k+rank)
		skor := item.Skor
		entry.skorBM25 = &skor
		entry.rankBM25 = rank
		if entry.status == "" {
			entry.status = item.Status
		}
	}
	for i, item := range vektor {
		rank := i + 1
		entry := ambil(item.PasalID)
		entry.skor += 1.0 / float64(k+rank)
		skor := item.Skor
		entry.skorVektor = &skor
		entry.rankVektor = rank
		if entry.status == "" {
			entry.status = item.Status
		}
	}

	daftar := make([]*kandidatRRF, 0, len(kandidat))
	for _, entry := range kandidat {
		daftar = append(daftar, entry)
	}
	sort.Slice(daftar, func(i, j int) bool {
		a, b := daftar[i], daftar[j]
		if a.skor != b.skor {
			return a.skor > b.skor
		}
		if rankA, rankB := peringkatTerbaik(a), peringkatTerbaik(b); rankA != rankB {
			return rankA < rankB
		}
		if a.rankBM25 != b.rankBM25 {
			return a.rankBM25 < b.rankBM25
		}
		if a.rankVektor != b.rankVektor {
			return a.rankVektor < b.rankVektor
		}
		return a.pasalID < b.pasalID
	})

	hasil := make([]model.HasilPeringkat, 0, len(daftar))
	for i, entry := range daftar {
		hasil = append(hasil, model.HasilPeringkat{
			Peringkat:  i + 1,
			PasalID:    entry.pasalID,
			Status:     entry.status,
			SkorRRF:    entry.skor,
			SkorBM25:   entry.skorBM25,
			SkorVektor: entry.skorVektor,
		})
	}
	return hasil
}

func peringkatTerbaik(entry *kandidatRRF) int {
	const belumAda = int(^uint(0) >> 1)
	terbaik := belumAda
	if entry.rankBM25 != 0 && entry.rankBM25 < terbaik {
		terbaik = entry.rankBM25
	}
	if entry.rankVektor != 0 && entry.rankVektor < terbaik {
		terbaik = entry.rankVektor
	}
	return terbaik
}
