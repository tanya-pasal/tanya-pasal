package retrieval

import (
	"context"
	"fmt"

	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

// QueryBM25 mencari kandidat dengan full-text search PostgreSQL.
//
// Plainto_tsquery menggabungkan semua kata dengan AND, sehingga pertanyaan
// bahasa alami hampir selalu tidak cocok karena memuat kata seperti "berapa"
// atau "saya". Operator AND karena itu diganti OR sebelum ts_rank dihitung.
// Peringkat tetap memakai ts_rank pada kolom tsv yang sudah di-stem bahasa
// Indonesia; skor mentah inilah yang dibandingkan dengan ambang BM25.
const QueryBM25 = `
WITH q AS (
    SELECT replace(plainto_tsquery('indonesian', $1)::text, ' & ', ' | ')::tsquery AS tsq
)
SELECT p.id, p.status, ts_rank(p.tsv, q.tsq) AS skor
FROM pasal p CROSS JOIN q
WHERE q.tsq <> ''::tsquery
  AND p.tsv @@ q.tsq
ORDER BY skor DESC, p.id ASC
LIMIT $2
`

// BarisQuery adalah bagian pgx.Rows yang dipakai pencarian BM25.
type BarisQuery interface {
	Next() bool
	Scan(dest ...any) error
	Err() error
	Close()
}

// Queryer menjalankan query yang mengembalikan baris.
type Queryer interface {
	Query(ctx context.Context, sql string, args ...any) (BarisQuery, error)
}

type pgxQueryer struct {
	pool *pgxpool.Pool
}

func (q pgxQueryer) Query(ctx context.Context, sql string, args ...any) (BarisQuery, error) {
	rows, err := q.pool.Query(ctx, sql, args...)
	if err != nil {
		return nil, err
	}
	return rows, nil
}

// PencariBM25Postgres menjalankan QueryBM25 pada PostgreSQL.
type PencariBM25Postgres struct {
	queryer Queryer
}

// NewPencariBM25Postgres membungkus pool PostgreSQL sebagai pencari BM25.
func NewPencariBM25Postgres(pool *pgxpool.Pool) *PencariBM25Postgres {
	return &PencariBM25Postgres{queryer: pgxQueryer{pool: pool}}
}

// Cari mengembalikan kandidat yang cocok, terurut skor menurun.
func (p *PencariBM25Postgres) Cari(
	ctx context.Context, query string, topK int,
) ([]model.HasilBM25, error) {
	rows, err := p.queryer.Query(ctx, QueryBM25, query, topK)
	if err != nil {
		return nil, fmt.Errorf("retrieval bm25: %w", err)
	}
	defer rows.Close()

	hasil := make([]model.HasilBM25, 0, topK)
	for rows.Next() {
		var item model.HasilBM25
		if err := rows.Scan(&item.PasalID, &item.Status, &item.Skor); err != nil {
			return nil, fmt.Errorf("retrieval bm25 scan: %w", err)
		}
		hasil = append(hasil, item)
	}
	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("retrieval bm25 rows: %w", err)
	}
	return hasil, nil
}
