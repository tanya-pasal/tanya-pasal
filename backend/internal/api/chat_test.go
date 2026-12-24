package api

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
	"github.com/uca-spider/tanya-pasal/backend/internal/query"
)

type layananChatPalsu struct {
	sesi       query.Sesi
	err        error
	pertanyaan string
	terpanggil bool
}

func (l *layananChatPalsu) Siapkan(_ context.Context, pertanyaan string) (query.Sesi, error) {
	l.terpanggil = true
	l.pertanyaan = pertanyaan
	if l.err != nil {
		return nil, l.err
	}
	return l.sesi, nil
}

type sesiPalsu struct {
	hasil      model.HasilChat
	potongan   []string
	err        error
	errKirim   error
	terpanggil bool
}

func (s *sesiPalsu) Alirkan(_ context.Context, kirim func(teks string) error) (model.HasilChat, error) {
	s.terpanggil = true
	for _, p := range s.potongan {
		if err := kirim(p); err != nil {
			return model.HasilChat{}, err
		}
	}
	if s.err != nil {
		return s.hasil, s.err
	}
	return s.hasil, s.errKirim
}

type eventSSE struct {
	event string
	data  string
}

func parseSSE(body string) []eventSSE {
	var hasil []eventSSE
	for _, blok := range strings.Split(strings.TrimSpace(body), "\n\n") {
		if blok == "" {
			continue
		}
		var ev eventSSE
		for _, baris := range strings.Split(blok, "\n") {
			switch {
			case strings.HasPrefix(baris, "event: "):
				ev.event = strings.TrimPrefix(baris, "event: ")
			case strings.HasPrefix(baris, "data: "):
				ev.data = strings.TrimPrefix(baris, "data: ")
			}
		}
		hasil = append(hasil, ev)
	}
	return hasil
}

func TestChatMengalirkanTokenDanSelesai(t *testing.T) {
	sesi := &sesiPalsu{
		potongan: []string{"Pekerja ", "berhak cuti."},
		hasil: model.HasilChat{
			Teks:     "Pekerja berhak cuti.",
			PasalIDs: []string{"uu-27-2026-p1"},
		},
	}
	layanan := &layananChatPalsu{sesi: sesi}
	handler := NewHandler(Deps{Chat: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"  cuti  "}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", rec.Code, rec.Body.String())
	}
	if layanan.pertanyaan != "cuti" {
		t.Errorf("pertanyaan = %q", layanan.pertanyaan)
	}
	if ct := rec.Header().Get("Content-Type"); !strings.HasPrefix(ct, "text/event-stream") {
		t.Errorf("Content-Type = %q", ct)
	}
	events := parseSSE(rec.Body.String())
	if len(events) != 3 {
		t.Fatalf("jumlah event = %d, body = %q", len(events), rec.Body.String())
	}
	if events[0].event != "token" || events[0].data != `{"teks":"Pekerja "}` {
		t.Errorf("event 0 = %+v", events[0])
	}
	if events[1].event != "token" || events[1].data != `{"teks":"berhak cuti."}` {
		t.Errorf("event 1 = %+v", events[1])
	}
	if events[2].event != "selesai" ||
		events[2].data != `{"pasal_ids":["uu-27-2026-p1"],"ditolak":false}` {
		t.Errorf("event 2 = %+v", events[2])
	}
}

func TestChatDitolakMengirimPasalIDsKosong(t *testing.T) {
	sesi := &sesiPalsu{
		potongan: []string{query.PesanTidakDitemukan},
		hasil: model.HasilChat{
			Teks:     query.PesanTidakDitemukan,
			PasalIDs: nil,
			Ditolak:  true,
		},
	}
	layanan := &layananChatPalsu{sesi: sesi}
	handler := NewHandler(Deps{Chat: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"resep kue"}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d", rec.Code)
	}
	events := parseSSE(rec.Body.String())
	if len(events) != 2 {
		t.Fatalf("jumlah event = %d, body = %q", len(events), rec.Body.String())
	}
	if events[1].event != "selesai" || events[1].data != `{"pasal_ids":[],"ditolak":true}` {
		t.Errorf("event selesai = %+v", events[1])
	}
}

func TestChatMenolakPermintaanTidakSah(t *testing.T) {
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
		{"method salah", http.MethodGet, ``, http.StatusMethodNotAllowed},
		{"body raksasa", http.MethodPost, `{"query":"` + strings.Repeat("a", maxBodyBytes+10) + `"}`, http.StatusBadRequest},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			layanan := &layananChatPalsu{sesi: &sesiPalsu{}}
			handler := NewHandler(Deps{Chat: layanan, Logger: loggerBisu()})
			req := httptest.NewRequest(tt.method, "/api/chat", strings.NewReader(tt.body))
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

func TestChatSiapkanErrorSebelumStream(t *testing.T) {
	tests := []struct {
		nama       string
		err        error
		status     int
		bodyMemuat string
	}{
		{"pertanyaan kosong", query.ErrPertanyaanKosong, http.StatusBadRequest, "query tidak boleh kosong"},
		{"llm belum dikonfigurasi", query.ErrLLMBelumDikonfigurasi, http.StatusServiceUnavailable, "layanan LLM belum dikonfigurasi"},
		{"error internal", errors.New("rahasia koneksi"), http.StatusInternalServerError, "gagal memproses pertanyaan"},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			layanan := &layananChatPalsu{err: tt.err}
			handler := NewHandler(Deps{Chat: layanan, Logger: loggerBisu()})
			req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"cuti"}`))
			rec := httptest.NewRecorder()
			handler.ServeHTTP(rec, req)
			if rec.Code != tt.status {
				t.Fatalf("status = %d, mau %d, body = %s", rec.Code, tt.status, rec.Body.String())
			}
			if !strings.Contains(rec.Body.String(), tt.bodyMemuat) {
				t.Errorf("body = %s", rec.Body.String())
			}
			if strings.Contains(rec.Body.String(), "rahasia") {
				t.Errorf("detail error bocor: %s", rec.Body.String())
			}
		})
	}
}

func TestChatErrorSaatAlirkanMengirimEventError(t *testing.T) {
	sesi := &sesiPalsu{
		potongan: []string{"Sebagian "},
		hasil:    model.HasilChat{Teks: "Sebagian ", PasalIDs: []string{}},
		err:      fmt.Errorf("query generate: %w", errors.New("rahasia llm")),
	}
	layanan := &layananChatPalsu{sesi: sesi}
	handler := NewHandler(Deps{Chat: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"cuti"}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d", rec.Code)
	}
	events := parseSSE(rec.Body.String())
	if len(events) != 2 {
		t.Fatalf("jumlah event = %d, body = %q", len(events), rec.Body.String())
	}
	if events[0].event != "token" {
		t.Errorf("event 0 = %+v", events[0])
	}
	if events[1].event != "error" || events[1].data != `{"error":"gagal menghasilkan jawaban"}` {
		t.Errorf("event error = %+v", events[1])
	}
	if strings.Contains(rec.Body.String(), "rahasia") {
		t.Errorf("detail error bocor: %s", rec.Body.String())
	}
}

func TestChatErrorKirimTokenTidakMengirimSelesai(t *testing.T) {
	sesi := &sesiPalsu{
		potongan: []string{"Halo "},
		hasil:    model.HasilChat{Teks: "Halo ", PasalIDs: []string{"uu-27-2026-p1"}},
		err:      errors.New("klien putus"),
	}
	layanan := &layananChatPalsu{sesi: sesi}
	handler := NewHandler(Deps{Chat: layanan, Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"cuti"}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	events := parseSSE(rec.Body.String())
	for _, ev := range events {
		if ev.event == "selesai" {
			t.Errorf("tidak boleh mengirim event selesai setelah error: %+v", events)
		}
	}
}

func TestChatTanpaLayanan(t *testing.T) {
	handler := NewHandler(Deps{Logger: loggerBisu()})
	req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"cuti"}`))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d, mau 500", rec.Code)
	}
}

func TestChatRateLimitMengembalikan429(t *testing.T) {
	layanan := &layananChatPalsu{sesi: &sesiPalsu{hasil: model.HasilChat{PasalIDs: []string{}}}}
	handler := NewHandler(Deps{
		Chat:                  layanan,
		RateLimitChatPerMenit: 1,
		RateLimitChatBurst:    2,
		Logger:                loggerBisu(),
	})
	kirim := func() *httptest.ResponseRecorder {
		req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"cuti"}`))
		req.RemoteAddr = "203.0.113.5:12345"
		rec := httptest.NewRecorder()
		handler.ServeHTTP(rec, req)
		return rec
	}
	if rec := kirim(); rec.Code != http.StatusOK {
		t.Fatalf("permintaan 1 status = %d", rec.Code)
	}
	if rec := kirim(); rec.Code != http.StatusOK {
		t.Fatalf("permintaan 2 status = %d", rec.Code)
	}
	rec := kirim()
	if rec.Code != http.StatusTooManyRequests {
		t.Fatalf("permintaan 3 status = %d, mau 429", rec.Code)
	}
	if rec.Header().Get("Retry-After") == "" {
		t.Error("Retry-After harus diisi")
	}
	if !strings.Contains(rec.Body.String(), `"error"`) {
		t.Errorf("body = %s", rec.Body.String())
	}

	// IP lain tetap boleh.
	req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"cuti"}`))
	req.RemoteAddr = "203.0.113.6:12345"
	recLain := httptest.NewRecorder()
	handler.ServeHTTP(recLain, req)
	if recLain.Code != http.StatusOK {
		t.Errorf("IP lain status = %d, mau 200", recLain.Code)
	}
}

func TestChatRateLimitMemakaiHeaderProxy(t *testing.T) {
	layanan := &layananChatPalsu{sesi: &sesiPalsu{hasil: model.HasilChat{PasalIDs: []string{}}}}
	handler := NewHandler(Deps{
		Chat:                  layanan,
		RateLimitChatPerMenit: 1,
		RateLimitChatBurst:    1,
		Logger:                loggerBisu(),
	})
	newReq := func(ip string) *http.Request {
		req := httptest.NewRequest(http.MethodPost, "/api/chat", strings.NewReader(`{"query":"cuti"}`))
		req.Header.Set("CF-Connecting-IP", ip)
		return req
	}
	rec1 := httptest.NewRecorder()
	handler.ServeHTTP(rec1, newReq("198.51.100.1"))
	if rec1.Code != http.StatusOK {
		t.Fatalf("status = %d", rec1.Code)
	}
	rec2 := httptest.NewRecorder()
	handler.ServeHTTP(rec2, newReq("198.51.100.1"))
	if rec2.Code != http.StatusTooManyRequests {
		t.Fatalf("permintaan kedua dari IP sama status = %d, mau 429", rec2.Code)
	}
	rec3 := httptest.NewRecorder()
	handler.ServeHTTP(rec3, newReq("198.51.100.2"))
	if rec3.Code != http.StatusOK {
		t.Errorf("IP berbeda status = %d, mau 200", rec3.Code)
	}
}

func TestRateLimiterTokenBucket(t *testing.T) {
	limiter := newRateLimiter(60, 2) // 1 token/detik, burst 2
	t0 := time.Unix(1000, 0)
	if !limiter.izinkan("a", t0) {
		t.Fatal("permintaan pertama harus diizinkan")
	}
	if !limiter.izinkan("a", t0) {
		t.Fatal("permintaan kedua harus diizinkan")
	}
	if limiter.izinkan("a", t0) {
		t.Fatal("permintaan ketiga tanpa jeda harus ditolak")
	}
	if !limiter.izinkan("b", t0) {
		t.Fatal("IP lain harus punya ember sendiri")
	}
	if limiter.izinkan("a", t0.Add(500*time.Millisecond)) {
		t.Fatal("setengah token belum cukup")
	}
	if !limiter.izinkan("a", t0.Add(time.Second)) {
		t.Fatal("satu token setelah satu detik harus diizinkan")
	}
}

func TestRateLimiterMembatasiIsiBurst(t *testing.T) {
	limiter := newRateLimiter(60, 1)
	t0 := time.Unix(1000, 0)
	if !limiter.izinkan("a", t0) {
		t.Fatal("token awal harus diizinkan")
	}
	// Cukup lama untuk mengisi penuh, tapi tidak boleh melebihi burst 1.
	if !limiter.izinkan("a", t0.Add(10*time.Minute)) {
		t.Fatal("token yang diisi ulang harus diizinkan")
	}
	if limiter.izinkan("a", t0.Add(10*time.Minute)) {
		t.Fatal("isi ulang tidak boleh melebihi burst")
	}
}

func TestIPKlien(t *testing.T) {
	tests := []struct {
		nama       string
		remoteAddr string
		cf         string
		xff        string
		ingin      string
	}{
		{"CF diutamakan", "10.0.0.1:1234", "198.51.100.10", "203.0.113.9", "198.51.100.10"},
		{"XFF pertama", "10.0.0.1:1234", "", "203.0.113.9, 10.0.0.2", "203.0.113.9"},
		{"XFF kosong", "10.0.0.1:1234", "", " , 10.0.0.2", "10.0.0.1"},
		{"RemoteAddr host port", "10.0.0.1:1234", "", "", "10.0.0.1"},
		{"RemoteAddr tanpa port", "10.0.0.1", "", "", "10.0.0.1"},
		{"RemoteAddr kosong", "", "", "", "tidak-diketahui"},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			req := httptest.NewRequest(http.MethodPost, "/api/chat", nil)
			req.RemoteAddr = tt.remoteAddr
			if tt.cf != "" {
				req.Header.Set("CF-Connecting-IP", tt.cf)
			}
			if tt.xff != "" {
				req.Header.Set("X-Forwarded-For", tt.xff)
			}
			if got := ipKlien(req); got != tt.ingin {
				t.Errorf("ipKlien = %q, mau %q", got, tt.ingin)
			}
		})
	}
}

var _ = fmt.Sprintf
