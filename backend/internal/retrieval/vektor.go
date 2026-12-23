package retrieval

import (
	"context"
	"fmt"

	"github.com/qdrant/go-client/qdrant"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

// QdrantQueryer adalah bagian client Qdrant yang dipakai pencarian vektor.
type QdrantQueryer interface {
	Query(ctx context.Context, request *qdrant.QueryPoints) ([]*qdrant.ScoredPoint, error)
}

// PencariVektorQdrant mengubah query menjadi embedding lalu mencarinya di Qdrant.
type PencariVektorQdrant struct {
	client     QdrantQueryer
	embedder   Embedder
	collection string
}

// NewPencariVektorQdrant membuat pencari vektor untuk koleksi tertentu.
func NewPencariVektorQdrant(
	client QdrantQueryer, embedder Embedder, collection string,
) *PencariVektorQdrant {
	return &PencariVektorQdrant{
		client:     client,
		embedder:   embedder,
		collection: collection,
	}
}

// Cari meng-embed query dan mengambil topK titik terdekat dari Qdrant.
func (p *PencariVektorQdrant) Cari(
	ctx context.Context, query string, topK int,
) ([]model.HasilVektor, error) {
	vektor, err := p.embedder.Embed(ctx, []string{query})
	if err != nil {
		return nil, fmt.Errorf("retrieval vektor embed: %w", err)
	}
	if len(vektor) != 1 {
		return nil, fmt.Errorf("retrieval vektor: jumlah embedding %d, seharusnya 1", len(vektor))
	}
	queryVector := make([]float32, len(vektor[0]))
	for i, nilai := range vektor[0] {
		queryVector[i] = float32(nilai)
	}

	limit := uint64(topK)
	points, err := p.client.Query(ctx, &qdrant.QueryPoints{
		CollectionName: p.collection,
		Query:          qdrant.NewQuery(queryVector...),
		Limit:          &limit,
		WithPayload:    qdrant.NewWithPayload(true),
	})
	if err != nil {
		return nil, fmt.Errorf("retrieval vektor qdrant: %w", err)
	}

	hasil := make([]model.HasilVektor, 0, len(points))
	for i, point := range points {
		payload := point.GetPayload()
		pasalID := payloadString(payload, "pasal_id")
		if pasalID == "" {
			return nil, fmt.Errorf("retrieval vektor: payload pasal_id kosong pada point ke-%d", i)
		}
		hasil = append(hasil, model.HasilVektor{
			PasalID: pasalID,
			Status:  payloadString(payload, "status"),
			Skor:    float64(point.GetScore()),
		})
	}
	return hasil, nil
}

func payloadString(payload map[string]*qdrant.Value, key string) string {
	value, ok := payload[key]
	if !ok || value == nil {
		return ""
	}
	if _, ok := value.GetKind().(*qdrant.Value_StringValue); !ok {
		return ""
	}
	return value.GetStringValue()
}
