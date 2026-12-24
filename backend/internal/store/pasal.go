package store

import (
	"context"
	"errors"
	"fmt"

	"github.com/jackc/pgx/v5"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

// Kolom query pasal. COALESCE dipakai untuk kolom opsional supaya pemindaian
// tidak perlu tipe nullable dan nilai kosong berarti NULL di database.
const kolomPasal = `
p.id, p.peraturan_id, COALESCE(p.induk_id, ''), COALESCE(p.bab, ''),
COALESCE(p.bagian, ''), p.nomor_pasal, COALESCE(p.nomor_ayat, 0),
COALESCE(p.huruf, ''), p.teks, p.status, p.dirujuk,
pr.id, pr.jenis, pr.nomor, pr.tahun, pr.judul, pr.status,
COALESCE(to_char(pr.tanggal_diundangkan, 'YYYY-MM-DD'), ''),
COALESCE(pr.sumber_ln, ''), COALESCE(pr.url_sumber, '')`

type pemindai interface {
	Scan(dest ...any) error
}

func pindaiPasal(row pemindai) (model.PasalLengkap, error) {
	var p model.PasalLengkap
	err := row.Scan(
		&p.ID, &p.PeraturanID, &p.IndukID, &p.Bab, &p.Bagian,
		&p.NomorPasal, &p.NomorAyat, &p.Huruf, &p.Teks, &p.Status, &p.Dirujuk,
		&p.Peraturan.ID, &p.Peraturan.Jenis, &p.Peraturan.Nomor, &p.Peraturan.Tahun,
		&p.Peraturan.Judul, &p.Peraturan.Status, &p.Peraturan.TanggalDiundangkan,
		&p.Peraturan.SumberLN, &p.Peraturan.URLSumber,
	)
	if err != nil {
		return model.PasalLengkap{}, err
	}
	if p.Dirujuk == nil {
		p.Dirujuk = []string{}
	}
	return p, nil
}

// AmbilPasal mengambil satu pasal lengkap dengan metadata peraturannya.
func (s *Store) AmbilPasal(ctx context.Context, id string) (model.PasalLengkap, error) {
	query := `SELECT ` + kolomPasal + `
FROM pasal p
JOIN peraturan pr ON pr.id = p.peraturan_id
WHERE p.id = $1`
	pasal, err := pindaiPasal(s.pool.QueryRow(ctx, query, id))
	if err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			return model.PasalLengkap{}, ErrPasalTidakDitemukan
		}
		return model.PasalLengkap{}, fmt.Errorf("store ambil pasal: %w", err)
	}
	return pasal, nil
}

// AmbilKonteks mengambil pasal-pasal untuk konteks chat, mempertahankan urutan
// id yang diberikan. Bila ada id yang tidak ditemukan, seluruh permintaan gagal
// supaya LLM tidak menerima konteks yang diam-diam tidak lengkap.
func (s *Store) AmbilKonteks(
	ctx context.Context, ids []string,
) ([]model.PasalLengkap, error) {
	if len(ids) == 0 {
		return []model.PasalLengkap{}, nil
	}
	query := `SELECT ` + kolomPasal + `
FROM pasal p
JOIN peraturan pr ON pr.id = p.peraturan_id
WHERE p.id = ANY($1::text[])`
	rows, err := s.pool.Query(ctx, query, ids)
	if err != nil {
		return nil, fmt.Errorf("store ambil konteks: %w", err)
	}
	defer rows.Close()

	perID := make(map[string]model.PasalLengkap, len(ids))
	for rows.Next() {
		pasal, scanErr := pindaiPasal(rows)
		if scanErr != nil {
			return nil, fmt.Errorf("store ambil konteks scan: %w", scanErr)
		}
		perID[pasal.ID] = pasal
	}
	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("store ambil konteks rows: %w", err)
	}

	hasil := make([]model.PasalLengkap, 0, len(ids))
	for _, id := range ids {
		pasal, ok := perID[id]
		if !ok {
			return nil, fmt.Errorf("%w: %s", ErrPasalTidakDitemukan, id)
		}
		hasil = append(hasil, pasal)
	}
	return hasil, nil
}
