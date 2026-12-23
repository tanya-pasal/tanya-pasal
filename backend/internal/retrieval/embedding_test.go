package retrieval

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestEmbeddingClientBatchDanUrutan(t *testing.T) {
	var panggilan atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			t.Errorf("method = %s, mau POST", r.Method)
		}
		if r.URL.Path != "/embed" {
			t.Errorf("path = %s, mau /embed", r.URL.Path)
		}
		if ct := r.Header.Get("Content-Type"); !strings.HasPrefix(ct, "application/json") {
			t.Errorf("Content-Type = %q", ct)
		}
		panggilan.Add(1)
		var req struct {
			Texts []string `json:"texts"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			t.Errorf("decode body: %v", err)
		}
		vectors := make([][]float64, len(req.Texts))
		for i, teks := range req.Texts {
			vectors[i] = []float64{float64(len(teks)), 1}
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"embeddings": vectors})
	}))
	defer server.Close()

	klien, err := NewEmbeddingClient(server.URL+"/embed", 2, 5*time.Second)
	if err != nil {
		t.Fatalf("NewEmbeddingClient error = %v", err)
	}
	texts := make([]string, 33)
	for i := range texts {
		texts[i] = strings.Repeat("a", i+1)
	}
	hasil, err := klien.Embed(context.Background(), texts)
	if err != nil {
		t.Fatalf("Embed error = %v", err)
	}
	if panggilan.Load() != 2 {
		t.Errorf("jumlah panggilan = %d, mau 2", panggilan.Load())
	}
	if len(hasil) != 33 || hasil[0][0] != 1 || hasil[32][0] != 33 {
		t.Errorf("hasil tidak sesuai urutan: len=%d", len(hasil))
	}
}

func TestEmbeddingClientDaftarKosongTanpaHTTP(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		t.Error("tidak boleh memanggil HTTP untuk daftar kosong")
	}))
	defer server.Close()
	klien, err := NewEmbeddingClient(server.URL, 2, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	hasil, err := klien.Embed(context.Background(), nil)
	if err != nil || len(hasil) != 0 {
		t.Fatalf("hasil = %v, err = %v", hasil, err)
	}
}

func TestEmbeddingClientResponsTidakSah(t *testing.T) {
	tests := []struct {
		nama   string
		status int
		body   string
		pesan  string
	}{
		{"dimensi salah", 200, `{"embeddings":[[1,2]]}`, "berdimensi 2"},
		{"jumlah salah", 200, `{"embeddings":[]}`, "jumlah embedding"},
		{"tanpa field", 200, `{"data":[[1,2,3]]}`, "jumlah embedding"},
		{"nilai bukan angka", 200, `{"embeddings":[[1,"x",3]]}`, "bukan JSON"},
		{"bukan json", 200, `bukan json`, "bukan JSON"},
		{"http error", 500, `{"error":"meledak"}`, "HTTP 500"},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.WriteHeader(tt.status)
				_, _ = w.Write([]byte(tt.body))
			}))
			defer server.Close()
			klien, err := NewEmbeddingClient(server.URL, 3, time.Second)
			if err != nil {
				t.Fatal(err)
			}
			_, err = klien.Embed(context.Background(), []string{"satu"})
			if err == nil || !strings.Contains(err.Error(), tt.pesan) {
				t.Fatalf("error = %v, mau mengandung %q", err, tt.pesan)
			}
		})
	}
}

func TestEmbeddingClientGagalKoneksi(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	url := server.URL
	server.Close()
	klien, err := NewEmbeddingClient(url, 2, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_, err = klien.Embed(context.Background(), []string{"satu"})
	if err == nil || !strings.Contains(err.Error(), "menghubungi") {
		t.Fatalf("error = %v, mau error koneksi", err)
	}
}

func TestNewEmbeddingClientValidasi(t *testing.T) {
	tests := []struct {
		url     string
		dim     int
		timeout time.Duration
	}{
		{"", 2, time.Second},
		{"http://x", 0, time.Second},
		{"http://x", 2, 0},
	}
	for _, tt := range tests {
		if _, err := NewEmbeddingClient(tt.url, tt.dim, tt.timeout); err == nil {
			t.Errorf("NewEmbeddingClient(%q,%d,%s) harus error", tt.url, tt.dim, tt.timeout)
		}
	}
}

type fakeEmbedder struct {
	hasil [][]float64
	err   error
	teks  []string
}

func (f *fakeEmbedder) Embed(_ context.Context, texts []string) ([][]float64, error) {
	f.teks = append([]string(nil), texts...)
	return f.hasil, f.err
}

var _ Embedder = (*fakeEmbedder)(nil)

func TestEmbeddingClientErrorKonteks(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	defer server.Close()
	klien, err := NewEmbeddingClient(server.URL, 2, time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_, err = klien.Embed(ctx, []string{"satu"})
	if !errors.Is(err, context.Canceled) {
		t.Fatalf("error = %v, mau membungkus context.Canceled", err)
	}
}
