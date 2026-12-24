package llm

import (
	"context"
	"strings"
	"testing"
	"time"
)

func TestNewGeminiMenolakKonfigurasiTidakLengkap(t *testing.T) {
	tests := []struct {
		nama    string
		apiKey  string
		model   string
		timeout time.Duration
		pesan   string
	}{
		{"api key kosong", "", "gemini-uji", time.Second, "API key"},
		{"model kosong", "rahasia", "", time.Second, "model"},
		{"timeout nol", "rahasia", "gemini-uji", 0, "timeout"},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			_, err := NewGemini(context.Background(), tt.apiKey, tt.model, tt.timeout)
			if err == nil || !strings.Contains(err.Error(), tt.pesan) {
				t.Fatalf("error = %v, mau mengandung %q", err, tt.pesan)
			}
		})
	}
}
