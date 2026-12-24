package api

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
	"github.com/uca-spider/tanya-pasal/backend/internal/store"
)

type layananPasalPalsu struct {
	pasal      model.PasalLengkap
	err        error
	id         string
	terpanggil bool
}

func (l *layananPasalPalsu) AmbilPasal(_ context.Context, id string) (model.PasalLengkap, error) {
	l.terpanggil = true
	l.id = id
	return l.pasal, l.err
}

func TestPasalMengembalikanTeksDanMetadata(t *testing.T) {
	layanan := &layananPasalPalsu{pasal: pasalUji()}
	handler := NewHandler(Deps{Pasal: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodGet, "/api/pasal/uu-27-2026-p156", nil)
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", rec.Code, rec.Body.String())
	}
	if layanan.id != "uu-27-2026-p156" {
		t.Errorf("id = %q", layanan.id)
	}
	var body map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("decode respons: %v", err)
	}
	if body["id"] != "uu-27-2026-p156" || body["status"] != "berlaku" {
		t.Errorf("body = %#v", body)
	}
	if body["teks"] != "Teks pasal." {
		t.Errorf("teks = %#v", body["teks"])
	}
	peraturan, ok := body["peraturan"].(map[string]any)
	if !ok {
		t.Fatalf("peraturan = %#v", body["peraturan"])
	}
	if peraturan["id"] != "uu-27-2026" || peraturan["judul"] != "Pelindungan Ketenagakerjaan" {
		t.Errorf("peraturan = %#v", peraturan)
	}
	if peraturan["tanggal_diundangkan"] != "2026-10-28" {
		t.Errorf("tanggal_diundangkan = %#v", peraturan["tanggal_diundangkan"])
	}
	if body["nomor_ayat"] != float64(2) || body["huruf"] != "a" {
		t.Errorf("nomor_ayat/huruf = %#v/%#v", body["nomor_ayat"], body["huruf"])
	}
	dirujuk, ok := body["dirujuk"].([]any)
	if !ok || len(dirujuk) != 1 || dirujuk[0] != "uu-27-2026-p155" {
		t.Errorf("dirujuk = %#v", body["dirujuk"])
	}
}

func TestPasalMengembalikanNullUntukFieldOpsional(t *testing.T) {
	pasal := pasalUji()
	pasal.IndukID = ""
	pasal.Bab = ""
	pasal.Bagian = ""
	pasal.NomorAyat = 0
	pasal.Huruf = ""
	pasal.Peraturan.TanggalDiundangkan = ""
	pasal.Peraturan.SumberLN = ""
	pasal.Peraturan.URLSumber = ""
	layanan := &layananPasalPalsu{pasal: pasal}
	handler := NewHandler(Deps{Pasal: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodGet, "/api/pasal/uu-27-2026-p156", nil)
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	var body map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatal(err)
	}
	for _, kunci := range []string{"induk_id", "bab", "bagian", "nomor_ayat", "huruf"} {
		if body[kunci] != nil {
			t.Errorf("%s = %#v, mau null", kunci, body[kunci])
		}
	}
	peraturan := body["peraturan"].(map[string]any)
	for _, kunci := range []string{"tanggal_diundangkan", "sumber_ln", "url_sumber"} {
		if peraturan[kunci] != nil {
			t.Errorf("peraturan.%s = %#v, mau null", kunci, peraturan[kunci])
		}
	}
}

func TestPasalTidakDitemukan(t *testing.T) {
	layanan := &layananPasalPalsu{err: fmt.Errorf("dibungkus: %w", store.ErrPasalTidakDitemukan)}
	handler := NewHandler(Deps{Pasal: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodGet, "/api/pasal/tidak-ada", nil)
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusNotFound {
		t.Fatalf("status = %d, mau 404", rec.Code)
	}
	if !strings.Contains(rec.Body.String(), `"error"`) {
		t.Errorf("body = %s", rec.Body.String())
	}
}

func TestPasalErrorInternalTidakMembocorkanDetail(t *testing.T) {
	layanan := &layananPasalPalsu{err: errors.New("rahasia postgres")}
	handler := NewHandler(Deps{Pasal: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodGet, "/api/pasal/uu-27-2026-p1", nil)
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d, mau 500", rec.Code)
	}
	if strings.Contains(rec.Body.String(), "rahasia") {
		t.Errorf("detail bocor: %s", rec.Body.String())
	}
}

func TestPasalTanpaLayanan(t *testing.T) {
	handler := NewHandler(Deps{Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodGet, "/api/pasal/uu-27-2026-p1", nil)
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d, mau 500", rec.Code)
	}
}

func TestPasalMethodSalah(t *testing.T) {
	layanan := &layananPasalPalsu{}
	handler := NewHandler(Deps{Pasal: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/pasal/uu-27-2026-p1", strings.NewReader(`{}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusMethodNotAllowed {
		t.Fatalf("status = %d, mau 405", rec.Code)
	}
	if layanan.terpanggil {
		t.Error("layanan tidak boleh dipanggil untuk method salah")
	}
}

func pasalUji() model.PasalLengkap {
	return model.PasalLengkap{
		ID:          "uu-27-2026-p156",
		PeraturanID: "uu-27-2026",
		IndukID:     "uu-27-2026-p156",
		Bab:         "BAB XIII",
		Bagian:      "Bagian Ketiga",
		NomorPasal:  "156",
		NomorAyat:   2,
		Huruf:       "a",
		Teks:        "Teks pasal.",
		Status:      "berlaku",
		Dirujuk:     []string{"uu-27-2026-p155"},
		Peraturan: model.Peraturan{
			ID:                 "uu-27-2026",
			Jenis:              "UU",
			Nomor:              27,
			Tahun:              2026,
			Judul:              "Pelindungan Ketenagakerjaan",
			Status:             "berlaku",
			TanggalDiundangkan: "2026-10-28",
			SumberLN:           "LN 2026 No. 179",
			URLSumber:          "https://contoh.test/uu-27-2026",
		},
	}
}
