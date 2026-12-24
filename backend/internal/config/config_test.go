package config

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

var envTerkait = []string{
	"PORT",
	"DATABASE_URL",
	"QDRANT_URL",
	"QDRANT_GRPC_ADDR",
	"QDRANT_API_KEY",
	"QDRANT_COLLECTION",
	"EMBEDDING_URL",
	"EMBEDDING_DIM",
	"EMBEDDING_TIMEOUT",
	"RETRIEVAL_TOP_K",
	"RETRIEVAL_FINAL_K",
	"RRF_K",
	"RETRIEVAL_MIN_SCORE_VECTOR",
	"RETRIEVAL_MIN_SCORE_BM25",
	"LLM_API_KEY",
	"LLM_MODEL_GENERATE",
	"LLM_MODEL_JUDGE",
	"LLM_TIMEOUT",
	"RATE_LIMIT_CHAT_PER_MINUTE",
	"RATE_LIMIT_CHAT_BURST",
}

func kosongkanEnv(t *testing.T) {
	t.Helper()
	for _, key := range envTerkait {
		t.Setenv(key, "")
	}
}

func TestLoadDefaults(t *testing.T) {
	kosongkanEnv(t)
	cfg, err := Load()
	if err != nil {
		t.Fatalf("Load() error = %v", err)
	}
	if cfg.Port != "8000" {
		t.Errorf("Port = %q, mau 8000", cfg.Port)
	}
	if cfg.QdrantHost != "localhost" || cfg.QdrantPort != 6334 || cfg.QdrantUseTLS {
		t.Errorf("Qdrant = %s:%d tls=%v, mau localhost:6334 tls=false", cfg.QdrantHost, cfg.QdrantPort, cfg.QdrantUseTLS)
	}
	if cfg.QdrantCollection != "pasal" {
		t.Errorf("QdrantCollection = %q", cfg.QdrantCollection)
	}
	if cfg.EmbeddingDim != 1024 {
		t.Errorf("EmbeddingDim = %d", cfg.EmbeddingDim)
	}
	if cfg.EmbeddingTimeout != 90*time.Second {
		t.Errorf("EmbeddingTimeout = %s", cfg.EmbeddingTimeout)
	}
	if cfg.RetrievalTopK != 20 || cfg.RetrievalFinalK != 5 || cfg.RRFK != 60 {
		t.Errorf("retrieval = %d/%d/%d", cfg.RetrievalTopK, cfg.RetrievalFinalK, cfg.RRFK)
	}
	if cfg.MinScoreVector != 0.50 || cfg.MinScoreBM25 != 0.05 {
		t.Errorf("ambang = %v/%v", cfg.MinScoreVector, cfg.MinScoreBM25)
	}
	if cfg.LLMAPIKey != "" || cfg.LLMModelGenerate != "" || cfg.LLMModelJudge != "" {
		t.Errorf("LLM default = %q/%q/%q, mau kosong", cfg.LLMAPIKey, cfg.LLMModelGenerate, cfg.LLMModelJudge)
	}
	if cfg.LLMTimeout != 30*time.Second {
		t.Errorf("LLMTimeout = %s, mau 30s", cfg.LLMTimeout)
	}
	if cfg.RateLimitChat != 10 || cfg.RateLimitBurst != 3 {
		t.Errorf("rate limit = %d/%d, mau 10/3", cfg.RateLimitChat, cfg.RateLimitBurst)
	}
}

func TestLoadOverridesDanQdrantCloud(t *testing.T) {
	kosongkanEnv(t)
	t.Setenv("PORT", "9000")
	t.Setenv("QDRANT_URL", "https://cloud.example:6333")
	t.Setenv("QDRANT_API_KEY", "rahasia")
	t.Setenv("EMBEDDING_TIMEOUT", "1.5")
	t.Setenv("RETRIEVAL_TOP_K", "30")
	t.Setenv("RETRIEVAL_FINAL_K", "7")
	t.Setenv("RRF_K", "10")
	t.Setenv("RETRIEVAL_MIN_SCORE_VECTOR", "0.6")
	t.Setenv("RETRIEVAL_MIN_SCORE_BM25", "0.2")
	t.Setenv("LLM_API_KEY", "rahasia-llm")
	t.Setenv("LLM_MODEL_GENERATE", "gemini-uji")
	t.Setenv("LLM_MODEL_JUDGE", "gemini-uji-kecil")
	t.Setenv("LLM_TIMEOUT", "45s")
	t.Setenv("RATE_LIMIT_CHAT_PER_MINUTE", "20")
	t.Setenv("RATE_LIMIT_CHAT_BURST", "5")

	cfg, err := Load()
	if err != nil {
		t.Fatalf("Load() error = %v", err)
	}
	if cfg.Port != "9000" || cfg.EmbeddingTimeout != 1500*time.Millisecond {
		t.Errorf("port/timeout = %q/%s", cfg.Port, cfg.EmbeddingTimeout)
	}
	if cfg.QdrantHost != "cloud.example" || cfg.QdrantPort != 6334 || !cfg.QdrantUseTLS {
		t.Errorf("Qdrant = %s:%d tls=%v", cfg.QdrantHost, cfg.QdrantPort, cfg.QdrantUseTLS)
	}
	if cfg.QdrantAPIKey != "rahasia" || cfg.RRFK != 10 || cfg.RetrievalFinalK != 7 {
		t.Errorf("nilai override tidak terbaca: %+v", cfg)
	}
	if cfg.LLMAPIKey != "rahasia-llm" || cfg.LLMModelGenerate != "gemini-uji" ||
		cfg.LLMModelJudge != "gemini-uji-kecil" || cfg.LLMTimeout != 45*time.Second {
		t.Errorf("konfigurasi LLM tidak terbaca: %+v", cfg)
	}
	if cfg.RateLimitChat != 20 || cfg.RateLimitBurst != 5 {
		t.Errorf("rate limit = %d/%d, mau 20/5", cfg.RateLimitChat, cfg.RateLimitBurst)
	}
}

func TestParseQdrantGRPCAddr(t *testing.T) {
	tests := []struct {
		name       string
		qdrantURL  string
		grpcAddr   string
		wantHost   string
		wantPort   int
		wantUseTLS bool
		wantErr    string
	}{
		{
			name:      "port http digeser ke grpc",
			qdrantURL: "http://localhost:6333",
			wantHost:  "localhost",
			wantPort:  6334,
		},
		{
			name:      "port khusus dipertahankan",
			qdrantURL: "http://localhost:7000",
			wantHost:  "localhost",
			wantPort:  7000,
		},
		{
			name:       "grpc addr menimpa host dan port",
			qdrantURL:  "https://cloud.example:6333",
			grpcAddr:   "grpc.example:7001",
			wantHost:   "grpc.example",
			wantPort:   7001,
			wantUseTLS: true,
		},
		{
			name:       "grpc url dengan skema http mematikan tls",
			qdrantURL:  "https://cloud.example:6333",
			grpcAddr:   "http://grpc.example:7002",
			wantHost:   "grpc.example",
			wantPort:   7002,
			wantUseTLS: false,
		},
		{
			name:      "grpc addr tanpa port memakai 6334",
			qdrantURL: "http://localhost:6333",
			grpcAddr:  "grpc.example",
			wantHost:  "grpc.example",
			wantPort:  6334,
		},
		{
			name:      "qdrant url bukan http",
			qdrantURL: "ftp://localhost:6333",
			wantErr:   "http atau https",
		},
		{
			name:      "port grpc bukan angka",
			qdrantURL: "http://localhost:6333",
			grpcAddr:  "grpc.example:abc",
			wantErr:   "port QDRANT_GRPC_ADDR",
		},
		{
			name:      "port qdrant di luar rentang",
			qdrantURL: "http://localhost:99999",
			wantErr:   "rentang",
		},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			host, port, useTLS, err := parseQdrant(tt.qdrantURL, tt.grpcAddr)
			if tt.wantErr != "" {
				if err == nil || !strings.Contains(err.Error(), tt.wantErr) {
					t.Fatalf("error = %v, mau mengandung %q", err, tt.wantErr)
				}
				return
			}
			if err != nil {
				t.Fatalf("parseQdrant() error = %v", err)
			}
			if host != tt.wantHost || port != tt.wantPort || useTLS != tt.wantUseTLS {
				t.Errorf("hasil = %s:%d tls=%v, mau %s:%d tls=%v",
					host, port, useTLS, tt.wantHost, tt.wantPort, tt.wantUseTLS)
			}
		})
	}
}

func TestLoadMenolakEnvTidakSah(t *testing.T) {
	tests := []struct {
		key   string
		value string
		pesan string
	}{
		{"EMBEDDING_DIM", "0", "minimal 1"},
		{"EMBEDDING_DIM", "bukan", "bilangan bulat"},
		{"EMBEDDING_TIMEOUT", "0", "lebih dari nol"},
		{"EMBEDDING_TIMEOUT", "bukan", "durasi"},
		{"RETRIEVAL_TOP_K", "0", "minimal 1"},
		{"RETRIEVAL_FINAL_K", "0", "minimal 1"},
		{"RRF_K", "-1", "minimal 1"},
		{"RETRIEVAL_MIN_SCORE_VECTOR", "NaN", "berhingga"},
		{"RETRIEVAL_MIN_SCORE_BM25", "Inf", "berhingga"},
		{"QDRANT_URL", "bukan-url", "tidak sah"},
		{"LLM_TIMEOUT", "0", "lebih dari nol"},
		{"RATE_LIMIT_CHAT_PER_MINUTE", "0", "minimal 1"},
		{"RATE_LIMIT_CHAT_BURST", "0", "minimal 1"},
		{"LLM_API_KEY", "rahasia", "LLM_MODEL_GENERATE wajib diisi"},
		{"LLM_MODEL_GENERATE", "gemini-uji", "LLM_API_KEY wajib diisi"},
	}
	for _, tt := range tests {
		t.Run(tt.key+"="+tt.value, func(t *testing.T) {
			kosongkanEnv(t)
			t.Setenv(tt.key, tt.value)
			_, err := Load()
			if err == nil || !strings.Contains(err.Error(), tt.pesan) {
				t.Fatalf("error = %v, mau mengandung %q", err, tt.pesan)
			}
		})
	}
}

func TestLoadDotEnvTidakMenimpaDanMembacaKutip(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, ".env")
	isi := "# komentar\nexport TEST_A='dari_file'\nTEST_B=\"dua\"\n"
	if err := os.WriteFile(path, []byte(isi), 0o600); err != nil {
		t.Fatal(err)
	}

	t.Setenv("TEST_A", "dari_env")
	unsetEnv(t, "TEST_B")
	t.Cleanup(func() { _ = os.Unsetenv("TEST_B") })

	if err := LoadDotEnv(filepath.Join(dir, "tidak-ada.env"), path); err != nil {
		t.Fatalf("LoadDotEnv error = %v", err)
	}
	if got := os.Getenv("TEST_A"); got != "dari_env" {
		t.Errorf("TEST_A = %q, mau dari_env", got)
	}
	if got := os.Getenv("TEST_B"); got != "dua" {
		t.Errorf("TEST_B = %q, mau dua", got)
	}
}

func TestLoadDotEnvMenolakNamaTidakSah(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, ".env")
	if err := os.WriteFile(path, []byte("1BURUK=x\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := LoadDotEnv(path); err == nil || !strings.Contains(err.Error(), "nama variabel") {
		t.Fatalf("error = %v, mau error nama variabel", err)
	}
}

func unsetEnv(t *testing.T, key string) {
	t.Helper()
	old, ok := os.LookupEnv(key)
	if err := os.Unsetenv(key); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if ok {
			_ = os.Setenv(key, old)
		}
	})
}
