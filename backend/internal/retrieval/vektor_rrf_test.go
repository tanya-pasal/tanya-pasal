package retrieval

import (
	"context"
	"errors"
	"math"
	"strings"
	"testing"

	"github.com/qdrant/go-client/qdrant"

	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

type qdrantPalsu struct {
	points  []*qdrant.ScoredPoint
	err     error
	request *qdrant.QueryPoints
}

func (q *qdrantPalsu) Query(_ context.Context, request *qdrant.QueryPoints) ([]*qdrant.ScoredPoint, error) {
	q.request = request
	return q.points, q.err
}

func pointUji(id string, skor float32, payload map[string]*qdrant.Value) *qdrant.ScoredPoint {
	return &qdrant.ScoredPoint{
		Id:      &qdrant.PointId{PointIdOptions: &qdrant.PointId_Uuid{Uuid: id}},
		Score:   skor,
		Payload: payload,
	}
}

func TestPencariVektorQdrantMengirimQueryDanMembacaPayload(t *testing.T) {
	client := &qdrantPalsu{points: []*qdrant.ScoredPoint{
		pointUji("uuid-1", 0.82, map[string]*qdrant.Value{
			"pasal_id": qdrant.NewValueString("uu-27-2026-p156-a2"),
			"status":   qdrant.NewValueString("berlaku"),
			"tahun":    qdrant.NewValueInt(2026),
		}),
		pointUji("uuid-2", 0.70, map[string]*qdrant.Value{
			"pasal_id": qdrant.NewValueString("uu-27-2026-p157"),
			"status":   qdrant.NewValueString("berlaku"),
		}),
	}}
	embedder := &fakeEmbedder{hasil: [][]float64{{0.5, -0.25}}}
	pencari := NewPencariVektorQdrant(client, embedder, "pasal")

	hasil, err := pencari.Cari(context.Background(), "pesangon", 7)
	if err != nil {
		t.Fatalf("Cari error = %v", err)
	}
	if len(embedder.teks) != 1 || embedder.teks[0] != "pesangon" {
		t.Errorf("teks yang di-embed = %#v", embedder.teks)
	}
	if len(hasil) != 2 || hasil[0].PasalID != "uu-27-2026-p156-a2" || hasil[0].Status != "berlaku" {
		t.Fatalf("hasil = %+v", hasil)
	}
	if math.Abs(hasil[0].Skor-0.82) > 1e-6 {
		t.Errorf("skor = %v, mau 0.82", hasil[0].Skor)
	}
	if client.request == nil {
		t.Fatal("request qdrant tidak dikirim")
	}
	if client.request.CollectionName != "pasal" {
		t.Errorf("collection = %q", client.request.CollectionName)
	}
	if client.request.GetLimit() != 7 {
		t.Errorf("limit = %d, mau 7", client.request.GetLimit())
	}
	if client.request.GetWithPayload() == nil {
		t.Error("WithPayload harus aktif")
	}
	vektor := client.request.GetQuery().GetNearest().GetDense().GetData()
	if len(vektor) != 2 || vektor[0] != 0.5 || vektor[1] != -0.25 {
		t.Errorf("vektor query = %v", vektor)
	}
}

func TestPencariVektorQdrantMenolakPayloadDanError(t *testing.T) {
	tests := []struct {
		nama     string
		embedder *fakeEmbedder
		qdrant   *qdrantPalsu
		pesan    string
	}{
		{
			nama:     "embed gagal",
			embedder: &fakeEmbedder{err: errors.New("server mati")},
			qdrant:   &qdrantPalsu{},
			pesan:    "embed",
		},
		{
			nama:     "jumlah embedding bukan satu",
			embedder: &fakeEmbedder{hasil: [][]float64{{0.1}, {0.2}}},
			qdrant:   &qdrantPalsu{},
			pesan:    "seharusnya 1",
		},
		{
			nama:     "qdrant gagal",
			embedder: &fakeEmbedder{hasil: [][]float64{{0.1}}},
			qdrant:   &qdrantPalsu{err: errors.New("timeout")},
			pesan:    "qdrant",
		},
		{
			nama:     "payload tanpa pasal_id",
			embedder: &fakeEmbedder{hasil: [][]float64{{0.1}}},
			qdrant: &qdrantPalsu{points: []*qdrant.ScoredPoint{
				pointUji("uuid-1", 0.9, map[string]*qdrant.Value{
					"status": qdrant.NewValueString("berlaku"),
				}),
			}},
			pesan: "pasal_id kosong",
		},
		{
			nama:     "pasal_id bukan string",
			embedder: &fakeEmbedder{hasil: [][]float64{{0.1}}},
			qdrant: &qdrantPalsu{points: []*qdrant.ScoredPoint{
				pointUji("uuid-1", 0.9, map[string]*qdrant.Value{
					"pasal_id": qdrant.NewValueInt(12),
				}),
			}},
			pesan: "pasal_id kosong",
		},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			pencari := NewPencariVektorQdrant(tt.qdrant, tt.embedder, "pasal")
			_, err := pencari.Cari(context.Background(), "x", 5)
			if err == nil || !strings.Contains(err.Error(), tt.pesan) {
				t.Fatalf("error = %v, mau mengandung %q", err, tt.pesan)
			}
		})
	}
}

func TestGabungkanRRF(t *testing.T) {
	bm25 := []model.HasilBM25{
		{PasalID: "a", Status: "berlaku", Skor: 0.9},
		{PasalID: "b", Status: "dicabut", Skor: 0.4},
	}
	vektor := []model.HasilVektor{
		{PasalID: "b", Status: "dicabut", Skor: 0.8},
		{PasalID: "c", Status: "berlaku_bersyarat", Skor: 0.7},
	}
	hasil := GabungkanRRF(60, bm25, vektor)
	if len(hasil) != 3 {
		t.Fatalf("len hasil = %d", len(hasil))
	}
	// b muncul di kedua jalur: 1/62 + 1/61 mengalahkan a (1/61) dan c (1/62).
	if hasil[0].PasalID != "b" {
		t.Fatalf("peringkat 1 = %q, mau b", hasil[0].PasalID)
	}
	if math.Abs(hasil[0].SkorRRF-(1.0/62+1.0/61)) > 1e-12 {
		t.Errorf("skor RRF b = %v", hasil[0].SkorRRF)
	}
	if hasil[0].SkorBM25 == nil || *hasil[0].SkorBM25 != 0.4 {
		t.Errorf("skor BM25 b = %v", hasil[0].SkorBM25)
	}
	if hasil[0].SkorVektor == nil || *hasil[0].SkorVektor != 0.8 {
		t.Errorf("skor vektor b = %v", hasil[0].SkorVektor)
	}
	if hasil[1].PasalID != "a" || hasil[1].Peringkat != 2 {
		t.Errorf("peringkat 2 = %+v", hasil[1])
	}
	if hasil[1].SkorVektor != nil {
		t.Error("a tidak punya skor vektor, harus nil")
	}
	if hasil[2].PasalID != "c" || hasil[2].SkorBM25 != nil {
		t.Errorf("peringkat 3 = %+v", hasil[2])
	}
	// Status diambil dari jalur yang punya data; b konsisten dari dua jalur.
	if hasil[2].Status != "berlaku_bersyarat" {
		t.Errorf("status c = %q", hasil[2].Status)
	}
}

func TestGabungkanRRFDeterministikSaatSeri(t *testing.T) {
	// Dua id sama-sama hanya muncul di BM25? Tidak mungkin seri karena rank
	// berbeda. Seri terjadi saat rrf sama tetapi rank terbaik berbeda.
	bm25 := []model.HasilBM25{
		{PasalID: "id-b", Skor: 1},
		{PasalID: "id-a", Skor: 0.5},
	}
	vektor := []model.HasilVektor{
		{PasalID: "id-a", Skor: 0.9},
		{PasalID: "id-b", Skor: 0.8},
	}
	// id-b: 1/61 + 1/62; id-a: 1/62 + 1/61 -> seri persis.
	a := GabungkanRRF(60, bm25, vektor)
	b := GabungkanRRF(60, bm25, vektor)
	if len(a) != 2 || len(b) != 2 {
		t.Fatalf("panjang salah: %d/%d", len(a), len(b))
	}
	if a[0].PasalID != b[0].PasalID || a[1].PasalID != b[1].PasalID {
		t.Fatalf("urutan tidak deterministik: %v vs %v", a, b)
	}
	if a[0].PasalID != "id-b" {
		// rankBM25 id-b=1 lebih baik daripada rankBM25 id-a=2.
		t.Errorf("pemenang seri = %q, mau id-b", a[0].PasalID)
	}
	if GabungkanRRF(0, bm25, vektor)[0].SkorRRF != a[0].SkorRRF {
		t.Error("k <= 0 harus memakai default k=60")
	}
}

func TestGabungkanRRFKosong(t *testing.T) {
	if hasil := GabungkanRRF(60, nil, nil); len(hasil) != 0 {
		t.Fatalf("hasil = %+v, mau kosong", hasil)
	}
}
