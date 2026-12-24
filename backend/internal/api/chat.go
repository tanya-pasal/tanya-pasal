package api

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"

	"github.com/uca-spider/tanya-pasal/backend/internal/query"
)

type chatRequest struct {
	Query string `json:"query"`
}

type tokenResponse struct {
	Teks string `json:"teks"`
}

type selesaiResponse struct {
	PasalIDs []string `json:"pasal_ids"`
	Ditolak  bool     `json:"ditolak"`
}

func (h *handler) chat(w http.ResponseWriter, r *http.Request) {
	if h.layananChat == nil {
		h.logger.Error("handler chat dipanggil tanpa layanan chat")
		tulisJSON(w, http.StatusInternalServerError, errorResponse{Error: "layanan chat tidak tersedia"})
		return
	}
	r.Body = http.MaxBytesReader(w, r.Body, maxBodyBytes)
	dec := json.NewDecoder(r.Body)
	dec.DisallowUnknownFields()
	var req chatRequest
	if err := dec.Decode(&req); err != nil {
		tulisJSON(w, http.StatusBadRequest, errorResponse{Error: "body JSON tidak sah"})
		return
	}
	if err := dec.Decode(&struct{}{}); !errors.Is(err, io.EOF) {
		tulisJSON(w, http.StatusBadRequest, errorResponse{Error: "body hanya boleh berisi satu objek JSON"})
		return
	}
	req.Query = strings.TrimSpace(req.Query)
	if req.Query == "" {
		tulisJSON(w, http.StatusBadRequest, errorResponse{Error: "query tidak boleh kosong"})
		return
	}

	sesi, err := h.layananChat.Siapkan(r.Context(), req.Query)
	if err != nil {
		switch {
		case errors.Is(err, query.ErrPertanyaanKosong):
			tulisJSON(w, http.StatusBadRequest, errorResponse{Error: "query tidak boleh kosong"})
		case errors.Is(err, query.ErrLLMBelumDikonfigurasi):
			tulisJSON(w, http.StatusServiceUnavailable, errorResponse{Error: "layanan LLM belum dikonfigurasi"})
		default:
			h.logger.Error("siapkan chat gagal", "error", err)
			tulisJSON(w, http.StatusInternalServerError, errorResponse{Error: "gagal memproses pertanyaan"})
		}
		return
	}
	flusher, ok := w.(http.Flusher)
	if !ok {
		tulisJSON(w, http.StatusInternalServerError, errorResponse{Error: "streaming tidak didukung"})
		return
	}

	w.Header().Set("Content-Type", "text/event-stream; charset=utf-8")
	w.Header().Set("Cache-Control", "no-cache")
	w.Header().Set("Connection", "keep-alive")
	w.Header().Set("X-Accel-Buffering", "no")
	w.WriteHeader(http.StatusOK)
	flusher.Flush()

	hasil, err := sesi.Alirkan(r.Context(), func(teks string) error {
		return tulisSSE(w, flusher, "token", tokenResponse{Teks: teks})
	})
	if err != nil {
		if r.Context().Err() != nil {
			h.logger.Info("klien memutus koneksi chat", "error", r.Context().Err())
			return
		}
		h.logger.Error("chat gagal", "error", err)
		_ = tulisSSE(w, flusher, "error", errorResponse{Error: "gagal menghasilkan jawaban"})
		return
	}
	ids := hasil.PasalIDs
	if ids == nil {
		ids = []string{}
	}
	if err := tulisSSE(w, flusher, "selesai", selesaiResponse{
		PasalIDs: ids,
		Ditolak:  hasil.Ditolak,
	}); err != nil {
		h.logger.Warn("gagal menulis event selesai", "error", err)
	}
}

func tulisSSE(w http.ResponseWriter, flusher http.Flusher, event string, payload any) error {
	data, err := json.Marshal(payload)
	if err != nil {
		return fmt.Errorf("sse marshal event %s: %w", event, err)
	}
	if _, err := fmt.Fprintf(w, "event: %s\ndata: %s\n\n", event, data); err != nil {
		return fmt.Errorf("sse tulis event %s: %w", event, err)
	}
	flusher.Flush()
	return nil
}
