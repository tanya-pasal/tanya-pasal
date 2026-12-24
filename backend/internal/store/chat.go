package store

import (
	"context"
	"fmt"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

// CatatChat menyimpan satu baris pertanyaan dan jawaban ke chat_log.
func (s *Store) CatatChat(ctx context.Context, catatan model.CatatanChat) error {
	if catatan.ChunkIDs == nil {
		catatan.ChunkIDs = []string{}
	}
	const query = `
INSERT INTO chat_log (pertanyaan, chunk_ids, jawaban, latensi_ms)
VALUES ($1, $2, $3, $4)`
	if _, err := s.pool.Exec(
		ctx, query, catatan.Pertanyaan, catatan.ChunkIDs, catatan.Jawaban, catatan.LatensiMS,
	); err != nil {
		return fmt.Errorf("store catat chat: %w", err)
	}
	return nil
}
