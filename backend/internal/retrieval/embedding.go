package retrieval

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"time"
)

const (
	embeddingBatchSize   = 32
	maxEmbeddingBodySize = 64 << 20
)

// Embedder adalah kontrak minimal server embedding yang dipakai retrieval.
type Embedder interface {
	Embed(ctx context.Context, texts []string) ([][]float64, error)
}

// EmbeddingClient memanggil server embedding bge-m3 lewat HTTP.
// Kontrak endpoint sama dengan yang dipakai pipeline ingest Python:
//
//	POST {"texts": [...]} -> {"embeddings": [[...], ...]}
type EmbeddingClient struct {
	url    string
	dim    int
	client *http.Client
}

// NewEmbeddingClient membuat klien embedding dengan timeout dari konfigurasi.
func NewEmbeddingClient(url string, dim int, timeout time.Duration) (*EmbeddingClient, error) {
	if url == "" {
		return nil, errors.New("URL embedding tidak boleh kosong")
	}
	if dim <= 0 {
		return nil, fmt.Errorf("dimensi embedding harus positif: %d", dim)
	}
	if timeout <= 0 {
		return nil, fmt.Errorf("timeout embedding harus positif: %s", timeout)
	}
	return &EmbeddingClient{
		url:    url,
		dim:    dim,
		client: &http.Client{Timeout: timeout},
	}, nil
}

type permintaanEmbedding struct {
	Texts []string `json:"texts"`
}

type responsEmbedding struct {
	Embeddings [][]float64 `json:"embeddings"`
}

// Embed mengembalikan satu vektor untuk setiap teks sesuai urutan masukan.
func (c *EmbeddingClient) Embed(ctx context.Context, texts []string) ([][]float64, error) {
	hasil := make([][]float64, 0, len(texts))
	for mulai := 0; mulai < len(texts); mulai += embeddingBatchSize {
		akhir := min(mulai+embeddingBatchSize, len(texts))
		batch, err := c.embedBatch(ctx, texts[mulai:akhir])
		if err != nil {
			return nil, err
		}
		hasil = append(hasil, batch...)
	}
	return hasil, nil
}

func (c *EmbeddingClient) embedBatch(ctx context.Context, texts []string) ([][]float64, error) {
	body, err := json.Marshal(permintaanEmbedding{Texts: texts})
	if err != nil {
		return nil, fmt.Errorf("marshal permintaan embedding: %w", err)
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.url, bytes.NewReader(body))
	if err != nil {
		return nil, fmt.Errorf("buat permintaan embedding: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := c.client.Do(req)
	if err != nil {
		return nil, fmt.Errorf("gagal menghubungi server embedding %s: %w", c.url, err)
	}
	defer func() { _ = resp.Body.Close() }()

	respBody, err := io.ReadAll(io.LimitReader(resp.Body, maxEmbeddingBodySize))
	if err != nil {
		return nil, fmt.Errorf("baca respons server embedding: %w", err)
	}
	if resp.StatusCode >= http.StatusBadRequest {
		potongan := string(respBody)
		if len(potongan) > 300 {
			potongan = potongan[:300]
		}
		return nil, fmt.Errorf("server embedding mengembalikan HTTP %d: %s", resp.StatusCode, potongan)
	}

	var data responsEmbedding
	if err := json.Unmarshal(respBody, &data); err != nil {
		return nil, fmt.Errorf("respons server embedding bukan JSON yang sah: %w", err)
	}
	if len(data.Embeddings) != len(texts) {
		return nil, fmt.Errorf(
			"jumlah embedding %d tidak sama dengan jumlah teks %d",
			len(data.Embeddings), len(texts),
		)
	}
	for i, vektor := range data.Embeddings {
		if len(vektor) != c.dim {
			return nil, fmt.Errorf("embedding ke-%d berdimensi %d, seharusnya %d", i, len(vektor), c.dim)
		}
	}
	return data.Embeddings, nil
}
