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

// Peraturan adalah metadata peraturan induk sebuah pasal.
type Peraturan struct {
	ID                 string
	Jenis              string
	Nomor              int
	Tahun              int
	Judul              string
	Status             string
	TanggalDiundangkan string
	SumberLN           string
	URLSumber          string
}

// PasalLengkap adalah satu pasal beserta metadata peraturan induknya.
// Nilai kosong pada field opsional berarti kolomnya NULL di database.
type PasalLengkap struct {
	ID          string
	PeraturanID string
	IndukID     string
	Bab         string
	Bagian      string
	NomorPasal  string
	NomorAyat   int
	Huruf       string
	Teks        string
	Status      string
	Dirujuk     []string
	Peraturan   Peraturan
}

// CatatanChat adalah satu baris log pertanyaan pengguna.
type CatatanChat struct {
	Pertanyaan string
	ChunkIDs   []string
	Jawaban    string
	LatensiMS  int
}

// HasilChat adalah keluaran satu permintaan chat setelah pemrosesan selesai.
type HasilChat struct {
	Teks     string
	PasalIDs []string
	Ditolak  bool
}
