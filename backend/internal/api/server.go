// Package api berisi handler HTTP backend tanya-pasal.
package api

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"log/slog"
	"net/http"
	"strings"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
	"github.com/uca-spider/tanya-pasal/backend/internal/query"
	"github.com/uca-spider/tanya-pasal/backend/internal/retrieval"
)

const (
	maxBodyBytes = 1 << 20
	maxFinalK    = 100
)

// LayananRetrieval adalah kontrak retrieval yang dipakai handler HTTP.
type LayananRetrieval interface {
	Ambil(ctx context.Context, query string, finalK int) (model.HasilRetrieval, error)
}

// LayananPasal adalah kontrak pengambilan teks pasal untuk panel sitasi.
type LayananPasal interface {
	AmbilPasal(ctx context.Context, id string) (model.PasalLengkap, error)
}

// Deps adalah dependensi handler HTTP.
type Deps struct {
	Retrieval             LayananRetrieval
	Pasal                 LayananPasal
	Chat                  query.LayananChat
	RateLimitChatPerMenit int
	RateLimitChatBurst    int
	Logger                *slog.Logger
}

type handler struct {
	retrieval    LayananRetrieval
	layananPasal LayananPasal
	layananChat  query.LayananChat
	limiter      *rateLimiter
	logger       *slog.Logger
}

type retrieveRequest struct {
	Query  string `json:"query"`
	FinalK int    `json:"final_k,omitempty"`
}

type retrieveResponse struct {
	Query       string         `json:"query"`
	Ditolak     bool           `json:"ditolak"`
	AlasanTolak string         `json:"alasan_tolak,omitempty"`
	Hasil       []retrieveItem `json:"hasil"`
}

type retrieveItem struct {
	Peringkat  int      `json:"peringkat"`
	PasalID    string   `json:"pasal_id"`
	Status     string   `json:"status"`
	SkorRRF    float64  `json:"skor_rrf"`
	SkorBM25   *float64 `json:"skor_bm25"`
	SkorVektor *float64 `json:"skor_vektor"`
}

type errorResponse struct {
	Error string `json:"error"`
}

// NewHandler membuat router HTTP untuk ketiga endpoint API.
func NewHandler(deps Deps) http.Handler {
	logger := deps.Logger
	if logger == nil {
		logger = slog.Default()
	}
	perMenit := deps.RateLimitChatPerMenit
	if perMenit <= 0 {
		perMenit = 10
	}
	burst := deps.RateLimitChatBurst
	if burst <= 0 {
		burst = 3
	}
	h := &handler{
		retrieval:    deps.Retrieval,
		layananPasal: deps.Pasal,
		layananChat:  deps.Chat,
		limiter:      newRateLimiter(perMenit, burst),
		logger:       logger,
	}
	mux := http.NewServeMux()
	mux.HandleFunc("POST /api/retrieve", h.retrieve)
	mux.HandleFunc("GET /api/pasal/{id}", h.pasal)
	mux.HandleFunc("POST /api/chat", h.limiter.bungkus(h.chat))
	return mux
}

func (h *handler) retrieve(w http.ResponseWriter, r *http.Request) {
	if h.retrieval == nil {
		h.logger.Error("handler retrieve dipanggil tanpa layanan retrieval")
		tulisJSON(w, http.StatusInternalServerError, errorResponse{Error: "layanan retrieval tidak tersedia"})
		return
	}
	r.Body = http.MaxBytesReader(w, r.Body, maxBodyBytes)
	dec := json.NewDecoder(r.Body)
	dec.DisallowUnknownFields()
	var req retrieveRequest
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
	if req.FinalK < 0 || req.FinalK > maxFinalK {
		tulisJSON(
			w,
			http.StatusBadRequest,
			errorResponse{Error: "final_k harus di antara 0 dan 100"},
		)
		return
	}

	hasil, err := h.retrieval.Ambil(r.Context(), req.Query, req.FinalK)
	if err != nil {
		if errors.Is(err, retrieval.ErrQueryKosong) {
			tulisJSON(w, http.StatusBadRequest, errorResponse{Error: "query tidak boleh kosong"})
			return
		}
		h.logger.Error("retrieval gagal", "error", err)
		tulisJSON(w, http.StatusInternalServerError, errorResponse{Error: "gagal melakukan retrieval"})
		return
	}

	resp := retrieveResponse{
		Query:       hasil.Query,
		Ditolak:     hasil.Ditolak,
		AlasanTolak: hasil.AlasanTolak,
		Hasil:       make([]retrieveItem, 0, len(hasil.Hasil)),
	}
	for _, item := range hasil.Hasil {
		resp.Hasil = append(resp.Hasil, retrieveItem{
			Peringkat:  item.Peringkat,
			PasalID:    item.PasalID,
			Status:     item.Status,
			SkorRRF:    item.SkorRRF,
			SkorBM25:   item.SkorBM25,
			SkorVektor: item.SkorVektor,
		})
	}
	tulisJSON(w, http.StatusOK, resp)
}

func tulisJSON(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(payload)
}
