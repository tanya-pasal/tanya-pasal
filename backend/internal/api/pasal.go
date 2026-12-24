package api

import (
	"errors"
	"net/http"
	"strings"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
	"github.com/uca-spider/tanya-pasal/backend/internal/store"
)

type peraturanResponse struct {
	ID                 string  `json:"id"`
	Jenis              string  `json:"jenis"`
	Nomor              int     `json:"nomor"`
	Tahun              int     `json:"tahun"`
	Judul              string  `json:"judul"`
	Status             string  `json:"status"`
	TanggalDiundangkan *string `json:"tanggal_diundangkan"`
	SumberLN           *string `json:"sumber_ln"`
	URLSumber          *string `json:"url_sumber"`
}

type pasalResponse struct {
	ID          string            `json:"id"`
	PeraturanID string            `json:"peraturan_id"`
	IndukID     *string           `json:"induk_id"`
	Bab         *string           `json:"bab"`
	Bagian      *string           `json:"bagian"`
	NomorPasal  string            `json:"nomor_pasal"`
	NomorAyat   *int              `json:"nomor_ayat"`
	Huruf       *string           `json:"huruf"`
	Teks        string            `json:"teks"`
	Status      string            `json:"status"`
	Dirujuk     []string          `json:"dirujuk"`
	Peraturan   peraturanResponse `json:"peraturan"`
}

func (h *handler) pasal(w http.ResponseWriter, r *http.Request) {
	if h.layananPasal == nil {
		h.logger.Error("handler pasal dipanggil tanpa layanan pasal")
		tulisJSON(w, http.StatusInternalServerError, errorResponse{Error: "layanan pasal tidak tersedia"})
		return
	}
	id := strings.TrimSpace(r.PathValue("id"))
	pasal, err := h.layananPasal.AmbilPasal(r.Context(), id)
	if err != nil {
		if errors.Is(err, store.ErrPasalTidakDitemukan) {
			tulisJSON(w, http.StatusNotFound, errorResponse{Error: "pasal tidak ditemukan"})
			return
		}
		h.logger.Error("ambil pasal gagal", "pasal_id", id, "error", err)
		tulisJSON(w, http.StatusInternalServerError, errorResponse{Error: "gagal mengambil pasal"})
		return
	}
	tulisJSON(w, http.StatusOK, susunPasalResponse(pasal))
}

func susunPasalResponse(pasal model.PasalLengkap) pasalResponse {
	dirujuk := make([]string, len(pasal.Dirujuk))
	copy(dirujuk, pasal.Dirujuk)
	return pasalResponse{
		ID:          pasal.ID,
		PeraturanID: pasal.PeraturanID,
		IndukID:     stringOpsional(pasal.IndukID),
		Bab:         stringOpsional(pasal.Bab),
		Bagian:      stringOpsional(pasal.Bagian),
		NomorPasal:  pasal.NomorPasal,
		NomorAyat:   intOpsional(pasal.NomorAyat),
		Huruf:       stringOpsional(pasal.Huruf),
		Teks:        pasal.Teks,
		Status:      pasal.Status,
		Dirujuk:     dirujuk,
		Peraturan: peraturanResponse{
			ID:                 pasal.Peraturan.ID,
			Jenis:              pasal.Peraturan.Jenis,
			Nomor:              pasal.Peraturan.Nomor,
			Tahun:              pasal.Peraturan.Tahun,
			Judul:              pasal.Peraturan.Judul,
			Status:             pasal.Peraturan.Status,
			TanggalDiundangkan: stringOpsional(pasal.Peraturan.TanggalDiundangkan),
			SumberLN:           stringOpsional(pasal.Peraturan.SumberLN),
			URLSumber:          stringOpsional(pasal.Peraturan.URLSumber),
		},
	}
}

func stringOpsional(nilai string) *string {
	if nilai == "" {
		return nil
	}
	return &nilai
}

func intOpsional(nilai int) *int {
	if nilai <= 0 {
		return nil
	}
	return &nilai
}
