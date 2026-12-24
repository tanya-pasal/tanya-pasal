// Package store mengakses PostgreSQL untuk pasal dan log chat.
package store

import (
	"errors"
	"fmt"

	"github.com/jackc/pgx/v5/pgxpool"
)

// ErrPasalTidakDitemukan dikembalikan bila pasal_id tidak ada di database.
var ErrPasalTidakDitemukan = errors.New("pasal tidak ditemukan")

// Store membungkus pool PostgreSQL yang dipakai backend.
type Store struct {
	pool *pgxpool.Pool
}

// New membuat Store dari pool PostgreSQL.
func New(pool *pgxpool.Pool) (*Store, error) {
	if pool == nil {
		return nil, fmt.Errorf("store: pool postgres wajib diisi")
	}
	return &Store{pool: pool}, nil
}
