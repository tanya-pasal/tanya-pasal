package retrieval

import (
	"context"
	"errors"
	"strings"
	"testing"
)

type barisPalsu struct {
	data   [][3]any
	i      int
	err    error
	scan   error
	tutup  bool
	scanKe int
}

func (b *barisPalsu) Next() bool {
	if b.i >= len(b.data) {
		return false
	}
	b.i++
	return true
}

func (b *barisPalsu) Scan(dest ...any) error {
	if b.scan != nil {
		return b.scan
	}
	baris := b.data[b.i-1]
	*dest[0].(*string) = baris[0].(string)
	*dest[1].(*string) = baris[1].(string)
	*dest[2].(*float64) = baris[2].(float64)
	b.scanKe++
	return nil
}

func (b *barisPalsu) Err() error { return b.err }

func (b *barisPalsu) Close() { b.tutup = true }

type queryerPalsu struct {
	baris      *barisPalsu
	err        error
	sql        string
	args       []any
	terpanggil bool
}

func (q *queryerPalsu) Query(_ context.Context, sql string, args ...any) (BarisQuery, error) {
	q.terpanggil = true
	q.sql = sql
	q.args = append([]any(nil), args...)
	if q.err != nil {
		return nil, q.err
	}
	return q.baris, nil
}

func TestPencariBM25PostgresMengembalikanBaris(t *testing.T) {
	baris := &barisPalsu{data: [][3]any{
		{"uu-27-2026-p156", "berlaku", 0.12},
		{"uu-27-2026-p157", "berlaku", 0.08},
	}}
	queryer := &queryerPalsu{baris: baris}
	pencari := &PencariBM25Postgres{queryer: queryer}

	hasil, err := pencari.Cari(context.Background(), "pesangon", 5)
	if err != nil {
		t.Fatalf("Cari error = %v", err)
	}
	if len(hasil) != 2 || hasil[0].PasalID != "uu-27-2026-p156" || hasil[0].Skor != 0.12 {
		t.Errorf("hasil = %+v", hasil)
	}
	if hasil[1].Status != "berlaku" {
		t.Errorf("status = %q", hasil[1].Status)
	}
	if !baris.tutup {
		t.Error("rows harus ditutup")
	}
	if !queryer.terpanggil || queryer.sql != QueryBM25 {
		t.Error("query BM25 tidak dipakai")
	}
	if len(queryer.args) != 2 || queryer.args[0] != "pesangon" || queryer.args[1] != 5 {
		t.Errorf("args = %#v", queryer.args)
	}
	if !strings.Contains(QueryBM25, "ts_rank") || !strings.Contains(QueryBM25, "' | '") {
		t.Error("QueryBM25 harus memakai ts_rank dan OR")
	}
}

func TestPencariBM25PostgresMenanganiError(t *testing.T) {
	tests := []struct {
		nama  string
		query *queryerPalsu
		pesan string
	}{
		{
			nama:  "query gagal",
			query: &queryerPalsu{err: errors.New("koneksi putus")},
			pesan: "retrieval bm25",
		},
		{
			nama: "scan gagal",
			query: &queryerPalsu{
				baris: &barisPalsu{data: [][3]any{{"id", "berlaku", 0.1}}, scan: errors.New("tipe salah")},
			},
			pesan: "scan",
		},
		{
			nama: "rows error",
			query: &queryerPalsu{
				baris: &barisPalsu{err: errors.New("putus di tengah")},
			},
			pesan: "rows",
		},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			pencari := &PencariBM25Postgres{queryer: tt.query}
			_, err := pencari.Cari(context.Background(), "x", 5)
			if err == nil || !strings.Contains(err.Error(), tt.pesan) {
				t.Fatalf("error = %v, mau mengandung %q", err, tt.pesan)
			}
		})
	}
}
