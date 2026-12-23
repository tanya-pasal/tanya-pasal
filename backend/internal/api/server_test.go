package api

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
	"github.com/uca-spider/tanya-pasal/backend/internal/retrieval"
)

type layananPalsu struct {
	hasil      model.HasilRetrieval
	err        error
	query      string
	finalK     int
	terpanggil bool
}

func (l *layananPalsu) Ambil(_ context.Context, query string, finalK int) (model.HasilRetrieval, error) {
	l.terpanggil = true
	l.query = query
	l.finalK = finalK
	return l.hasil, l.err
}

func loggerBisu() *slog.Logger {
	return slog.New(slog.NewTextHandler(io.Discard, nil))
}

func skorPtr(v float64) *float64 { return &v }

func TestRetrieveMengembalikanHasilBerperingkat(t *testing.T) {
	layanan := &layananPalsu{hasil: model.HasilRetrieval{
		Query: "pesangon",
		Hasil: []model.HasilPeringkat{
			{
				Peringkat:  1,
				PasalID:    "uu-27-2026-p156-a2",
				Status:     "berlaku",
				SkorRRF:    0.0325,
				SkorBM25:   skorPtr(0.2),
				SkorVektor: skorPtr(0.81),
			},
			{
				Peringkat:  2,
				PasalID:    "uu-27-2026-p157",
				Status:     "berlaku",
				SkorRRF:    0.016,
				SkorBM25:   nil,
				SkorVektor: skorPtr(0.6),
			},
		},
	}}
	handler := NewHandler(Deps{Retrieval: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/retrieve",
		strings.NewReader(`{"query":"  pesangon  ","final_k":3}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", rec.Code, rec.Body.String())
	}
	if ct := rec.Header().Get("Content-Type"); !strings.HasPrefix(ct, "application/json") {
		t.Errorf("Content-Type = %q", ct)
	}
	if layanan.query != "pesangon" || layanan.finalK != 3 {
		t.Errorf("argumen layanan = %q/%d", layanan.query, layanan.finalK)
	}

	var body map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("decode respons: %v", err)
	}
	if body["query"] != "pesangon" || body["ditolak"] != false {
		t.Errorf("body = %#v", body)
	}
	hasil, ok := body["hasil"].([]any)
	if !ok || len(hasil) != 2 {
		t.Fatalf("hasil = %#v", body["hasil"])
	}
	item0 := hasil[0].(map[string]any)
	if item0["pasal_id"] != "uu-27-2026-p156-a2" || item0["status"] != "berlaku" {
		t.Errorf("item0 = %#v", item0)
	}
	if item0["skor_bm25"] != 0.2 || item0["skor_vektor"] != 0.81 {
		t.Errorf("skor item0 = %#v", item0)
	}
	item1 := hasil[1].(map[string]any)
	if item1["skor_bm25"] != nil {
		t.Errorf("skor_bm25 item1 = %#v, mau null", item1["skor_bm25"])
	}
}

func TestRetrieveDitolakMengembalikanArrayKosong(t *testing.T) {
	layanan := &layananPalsu{hasil: model.HasilRetrieval{
		Query:       "resep kue",
		Ditolak:     true,
		AlasanTolak: "tidak ada kandidat di atas ambang relevansi",
		Hasil:       []model.HasilPeringkat{},
	}}
	handler := NewHandler(Deps{Retrieval: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/retrieve",
		strings.NewReader(`{"query":"resep kue"}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", rec.Code, rec.Body.String())
	}
	var body struct {
		Ditolak     bool             `json:"ditolak"`
		AlasanTolak string           `json:"alasan_tolak"`
		Hasil       []map[string]any `json:"hasil"`
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatal(err)
	}
	if !body.Ditolak || body.AlasanTolak == "" || body.Hasil == nil || len(body.Hasil) != 0 {
		t.Errorf("body = %+v", body)
	}
	if !strings.Contains(rec.Body.String(), `"hasil":[]`) {
		t.Errorf("respons harus memuat hasil:[]: %s", rec.Body.String())
	}
}

func TestRetrieveMenolakPermintaanTidakSah(t *testing.T) {
	tests := []struct {
		nama   string
		method string
		body   string
		status int
	}{
		{"json rusak", http.MethodPost, `{`, http.StatusBadRequest},
		{"field asing", http.MethodPost, `{"query":"x","asing":1}`, http.StatusBadRequest},
		{"dua objek", http.MethodPost, `{"query":"x"}{"query":"y"}`, http.StatusBadRequest},
		{"query kosong", http.MethodPost, `{"query":"   "}`, http.StatusBadRequest},
		{"query hilang", http.MethodPost, `{}`, http.StatusBadRequest},
		{"final_k negatif", http.MethodPost, `{"query":"x","final_k":-1}`, http.StatusBadRequest},
		{"final_k terlalu besar", http.MethodPost, `{"query":"x","final_k":101}`, http.StatusBadRequest},
		{"method salah", http.MethodGet, ``, http.StatusMethodNotAllowed},
		{"body raksasa", http.MethodPost, `{"query":"` + strings.Repeat("a", maxBodyBytes+10) + `"}`, http.StatusBadRequest},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			layanan := &layananPalsu{}
			handler := NewHandler(Deps{Retrieval: layanan, Logger: loggerBisu()})
			req := httptest.NewRequest(tt.method, "/api/retrieve", strings.NewReader(tt.body))
			rec := httptest.NewRecorder()
			handler.ServeHTTP(rec, req)
			if rec.Code != tt.status {
				t.Fatalf("status = %d, mau %d, body = %s", rec.Code, tt.status, rec.Body.String())
			}
			if tt.status == http.StatusBadRequest && !strings.Contains(rec.Body.String(), `"error"`) {
				t.Errorf("body error tidak memuat error: %s", rec.Body.String())
			}
			if layanan.terpanggil {
				t.Error("layanan tidak boleh dipanggil untuk permintaan tidak sah")
			}
		})
	}
}

func TestRetrieveErrorInternalTidakMembocorkanDetail(t *testing.T) {
	layanan := &layananPalsu{err: errors.New("rahasia koneksi postgres")}
	handler := NewHandler(Deps{Retrieval: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/retrieve",
		strings.NewReader(`{"query":"pesangon"}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d", rec.Code)
	}
	if strings.Contains(rec.Body.String(), "rahasia") {
		t.Errorf("detail error bocor: %s", rec.Body.String())
	}
}

func TestRetrieveErrQueryKosongDariLayanan(t *testing.T) {
	layanan := &layananPalsu{err: retrieval.ErrQueryKosong}
	handler := NewHandler(Deps{Retrieval: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/retrieve",
		strings.NewReader(`{"query":"x"}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusBadRequest {
		t.Fatalf("status = %d, mau 400", rec.Code)
	}
}

func TestRetrieveTanpaLayanan(t *testing.T) {
	handler := NewHandler(Deps{Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/retrieve",
		strings.NewReader(`{"query":"x"}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d, mau 500", rec.Code)
	}
}
