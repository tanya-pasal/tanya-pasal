// Package model berisi tipe domain yang dipakai lintas paket backend.
package model

// HasilBM25 adalah satu kandidat dari jalur full-text search PostgreSQL.
type HasilBM25 struct {
	PasalID string
	Status  string
	Skor    float64
}

// HasilVektor adalah satu kandidat dari jalur pencarian vektor Qdrant.
type HasilVektor struct {
	PasalID string
	Status  string
	Skor    float64
}

// HasilPeringkat adalah satu baris hasil akhir retrieval setelah RRF.
// Skor jalur yang tidak menghasilkan kandidat dibiarkan nil.
type HasilPeringkat struct {
	Peringkat  int
	PasalID    string
	Status     string
	SkorRRF    float64
	SkorBM25   *float64
	SkorVektor *float64
}

// HasilRetrieval adalah keluaran lengkap satu permintaan retrieval.
type HasilRetrieval struct {
	Query       string
	Ditolak     bool
	AlasanTolak string
	Hasil       []HasilPeringkat
}
