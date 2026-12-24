package llm

import (
	"context"
	"errors"
	"fmt"
	"time"

	"google.golang.org/genai"
)

// Gemini adalah Generator yang memakai SDK resmi Google Gen AI (Gemini API).
type Gemini struct {
	client  *genai.Client
	model   string
	timeout time.Duration
}

// NewGemini membuat klien Gemini AI Studio dengan API key dari konfigurasi.
func NewGemini(
	ctx context.Context, apiKey, model string, timeout time.Duration,
) (*Gemini, error) {
	if apiKey == "" {
		return nil, errors.New("llm gemini: API key tidak boleh kosong")
	}
	if model == "" {
		return nil, errors.New("llm gemini: nama model tidak boleh kosong")
	}
	if timeout <= 0 {
		return nil, errors.New("llm gemini: timeout harus lebih dari nol")
	}
	client, err := genai.NewClient(ctx, &genai.ClientConfig{
		APIKey:  apiKey,
		Backend: genai.BackendGeminiAPI,
	})
	if err != nil {
		return nil, fmt.Errorf("llm gemini: buat client: %w", err)
	}
	return &Gemini{client: client, model: model, timeout: timeout}, nil
}

// Alirkan meminta jawaban streaming ke Gemini dan meneruskan tiap potongan teks.
func (g *Gemini) Alirkan(
	ctx context.Context, permintaan Permintaan, terima func(potongan string) error,
) error {
	if terima == nil {
		return errors.New("llm gemini: callback penerima wajib diisi")
	}
	ctx, cancel := context.WithTimeout(ctx, g.timeout)
	defer cancel()

	suhu := float32(0.1)
	konfigurasi := &genai.GenerateContentConfig{
		SystemInstruction: genai.NewContentFromText(permintaan.Sistem, genai.RoleUser),
		Temperature:       &suhu,
	}
	adaTeks := false
	for resp, err := range g.client.Models.GenerateContentStream(
		ctx, g.model, genai.Text(permintaan.Pengguna), konfigurasi,
	) {
		if err != nil {
			return fmt.Errorf("llm gemini: alirkan konten: %w", err)
		}
		if resp == nil {
			continue
		}
		teks := resp.Text()
		if teks == "" {
			continue
		}
		adaTeks = true
		if err := terima(teks); err != nil {
			return fmt.Errorf("llm gemini: teruskan potongan: %w", err)
		}
	}
	if !adaTeks {
		return errors.New("llm gemini: tidak ada teks yang dihasilkan")
	}
	return nil
}
