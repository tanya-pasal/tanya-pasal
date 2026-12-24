package query

import (
	"bytes"
	"context"
	"errors"
	"log/slog"
	"strings"
	"testing"

	"github.com/uca-spider/tanya-pasal/backend/internal/llm"
	"github.com/uca-spider/tanya-pasal/backend/internal/model"
)

type retrievalPalsu struct {
	hasil      model.HasilRetrieval
	err        error
	query      string
	finalK     int
	terpanggil bool
}

func (r *retrievalPalsu) Ambil(
	_ context.Context, query string, finalK int,
) (model.HasilRetrieval, error) {
	r.terpanggil = true
	r.query = query
	r.finalK = finalK
	return r.hasil, r.err
}

type pasalPalsu struct {
	konteks    []model.PasalLengkap
	err        error
	idsDiminta []string
	terpanggil bool
}

func (p *pasalPalsu) AmbilKonteks(
	_ context.Context, ids []string,
) ([]model.PasalLengkap, error) {
	p.terpanggil = true
	p.idsDiminta = append([]string(nil), ids...)
	if p.err != nil {
		return nil, p.err
	}
	return p.konteks, nil
}

type generatorPalsu struct {
	req        llm.Permintaan
	potongan   []string
	err        error
	terpanggil bool
}

func (g *generatorPalsu) Alirkan(
	_ context.Context, permintaan llm.Permintaan, terima func(string) error,
) error {
	g.terpanggil = true
	g.req = permintaan
	for _, bagian := range g.potongan {
		if err := terima(bagian); err != nil {
			return err
		}
	}
	return g.err
}

type pencatatPalsu struct {
	catatan []model.CatatanChat
	err     error
}

func (p *pencatatPalsu) CatatChat(
	_ context.Context, catatan model.CatatanChat,
) error {
	p.catatan = append(p.catatan, catatan)
	return p.err
}

func konteksPasal(id, status, teks string) model.PasalLengkap {
	return model.PasalLengkap{
		ID:          id,
		PeraturanID: "uu-27-2026",
		NomorPasal:  "1",
		Teks:        teks,
		Status:      status,
		Peraturan: model.Peraturan{
			ID:    "uu-27-2026",
			Jenis: "UU",
			Nomor: 27,
			Tahun: 2026,
			Judul: "Pelindungan Ketenagakerjaan",
		},
	}
}

func buatLayananUji(
	t *testing.T,
	retrieval Pencari,
	pasal PenyimpanPasal,
	generator llm.Generator,
	pencatat PencatatChat,
	logger *slog.Logger,
) *Layanan {
	t.Helper()
	if logger == nil {
		logger = slog.New(slog.NewTextHandler(&bytes.Buffer{}, nil))
	}
	layanan, err := NewLayanan(retrieval, pasal, generator, pencatat, logger)
	if err != nil {
		t.Fatalf("NewLayanan() error = %v", err)
	}
	return layanan
}

func TestNewLayananMemvalidasiDependensi(t *testing.T) {
	retrieval := &retrievalPalsu{}
	pasal := &pasalPalsu{}
	pencatat := &pencatatPalsu{}
	generator := &generatorPalsu{}

	if _, err := NewLayanan(nil, pasal, generator, pencatat, nil); err == nil {
		t.Error("retrieval nil harus ditolak")
	}
	if _, err := NewLayanan(retrieval, nil, generator, pencatat, nil); err == nil {
		t.Error("pasal nil harus ditolak")
	}
	if _, err := NewLayanan(retrieval, pasal, generator, nil, nil); err == nil {
		t.Error("pencatat nil harus ditolak")
	}
	if _, err := NewLayanan(retrieval, pasal, nil, pencatat, nil); err != nil {
		t.Errorf("generator nil harus diizinkan: %v", err)
	}
}

func TestSiapkanMenolakPertanyaanKosong(t *testing.T) {
	retrieval := &retrievalPalsu{}
	layanan := buatLayananUji(
		t, retrieval, &pasalPalsu{}, &generatorPalsu{}, &pencatatPalsu{}, nil,
	)
	_, err := layanan.Siapkan(context.Background(), "   ")
	if !errors.Is(err, ErrPertanyaanKosong) {
		t.Fatalf("error = %v, mau ErrPertanyaanKosong", err)
	}
	if retrieval.terpanggil {
		t.Error("retrieval tidak boleh dipanggil untuk pertanyaan kosong")
	}
}

func TestSiapkanTanpaGeneratorMengembalikanErrLLM(t *testing.T) {
	layanan := buatLayananUji(
		t, &retrievalPalsu{}, &pasalPalsu{}, nil, &pencatatPalsu{}, nil,
	)
	_, err := layanan.Siapkan(context.Background(), "apa hak pekerja")
	if !errors.Is(err, ErrLLMBelumDikonfigurasi) {
		t.Fatalf("error = %v, mau ErrLLMBelumDikonfigurasi", err)
	}
}

func TestSiapkanErrorRetrievalDanStoreDibungkus(t *testing.T) {
	retrieval := &retrievalPalsu{err: errors.New("koneksi putus")}
	layanan := buatLayananUji(
		t, retrieval, &pasalPalsu{}, &generatorPalsu{}, &pencatatPalsu{}, nil,
	)
	_, err := layanan.Siapkan(context.Background(), "apa hak pekerja")
	if err == nil || !strings.Contains(err.Error(), "query retrieval") {
		t.Fatalf("error = %v, mau dibungkus query retrieval", err)
	}

	retrieval = &retrievalPalsu{hasil: model.HasilRetrieval{
		Query: "apa",
		Hasil: []model.HasilPeringkat{{PasalID: "p1", Status: "berlaku"}},
	}}
	pasal := &pasalPalsu{err: errors.New("postgres mati")}
	layanan = buatLayananUji(
		t, retrieval, pasal, &generatorPalsu{}, &pencatatPalsu{}, nil,
	)
	_, err = layanan.Siapkan(context.Background(), "apa")
	if err == nil || !strings.Contains(err.Error(), "query ambil konteks") {
		t.Fatalf("error = %v, mau dibungkus query ambil konteks", err)
	}
}

func TestSiapkanMeneruskanPenolakanRetrieval(t *testing.T) {
	tests := []struct {
		nama  string
		hasil model.HasilRetrieval
	}{
		{"ditolak", model.HasilRetrieval{
			Query:       "resep kue",
			Ditolak:     true,
			AlasanTolak: "tidak ada kandidat di atas ambang relevansi",
			Hasil:       []model.HasilPeringkat{},
		}},
		{"hasil kosong", model.HasilRetrieval{Query: "resep kue"}},
	}
	for _, tt := range tests {
		t.Run(tt.nama, func(t *testing.T) {
			retrieval := &retrievalPalsu{hasil: tt.hasil}
			pasal := &pasalPalsu{}
			generator := &generatorPalsu{}
			pencatat := &pencatatPalsu{}
			layanan := buatLayananUji(t, retrieval, pasal, generator, pencatat, nil)

			sesi, err := layanan.Siapkan(context.Background(), "  resep kue  ")
			if err != nil {
				t.Fatalf("Siapkan() error = %v", err)
			}
			if retrieval.query != "resep kue" || retrieval.finalK != 0 {
				t.Errorf("argumen retrieval = %q/%d", retrieval.query, retrieval.finalK)
			}
			if pasal.terpanggil {
				t.Error("pasal tidak boleh diambil saat retrieval menolak")
			}

			var dikirim []string
			hasil, err := sesi.Alirkan(context.Background(), func(teks string) error {
				dikirim = append(dikirim, teks)
				return nil
			})
			if err != nil {
				t.Fatalf("Alirkan() error = %v", err)
			}
			if !hasil.Ditolak || hasil.Teks != PesanTidakDitemukan {
				t.Errorf("hasil = %+v", hasil)
			}
			if len(hasil.PasalIDs) != 0 {
				t.Errorf("PasalIDs = %v, mau kosong", hasil.PasalIDs)
			}
			if strings.Join(dikirim, "") != PesanTidakDitemukan {
				t.Errorf("dikirim = %q", strings.Join(dikirim, ""))
			}
			if generator.terpanggil {
				t.Error("generator tidak boleh dipanggil saat retrieval menolak")
			}
			if len(pencatat.catatan) != 1 {
				t.Fatalf("catatan chat = %d, mau 1", len(pencatat.catatan))
			}
			catatan := pencatat.catatan[0]
			if catatan.Pertanyaan != "resep kue" || catatan.Jawaban != PesanTidakDitemukan {
				t.Errorf("catatan = %+v", catatan)
			}
			if len(catatan.ChunkIDs) != 0 {
				t.Errorf("ChunkIDs = %v, mau kosong", catatan.ChunkIDs)
			}
		})
	}
}

func TestAlirkanMenyaringSitasiDanMencatatChat(t *testing.T) {
	retrieval := &retrievalPalsu{hasil: model.HasilRetrieval{
		Query: "apa hak saya",
		Hasil: []model.HasilPeringkat{
			{PasalID: "p1", Status: "berlaku"},
			{PasalID: "p2", Status: "dicabut"},
		},
	}}
	pasal := &pasalPalsu{konteks: []model.PasalLengkap{
		konteksPasal("p1", "berlaku", "Pasal satu berlaku."),
		konteksPasal("p2", "dicabut", "Pasal dua dicabut."),
	}}
	generator := &generatorPalsu{potongan: []string{
		"Hak [[pasal:p1]] dan ",
		"[[pasal:",
		"p9]] selesai [[pasal:p2]]",
	}}
	pencatat := &pencatatPalsu{}
	var logBuf bytes.Buffer
	logger := slog.New(slog.NewTextHandler(&logBuf, nil))
	layanan := buatLayananUji(t, retrieval, pasal, generator, pencatat, logger)

	sesi, err := layanan.Siapkan(context.Background(), "  apa hak saya  ")
	if err != nil {
		t.Fatalf("Siapkan() error = %v", err)
	}
	if retrieval.query != "apa hak saya" {
		t.Errorf("query = %q", retrieval.query)
	}
	if got, want := pasal.idsDiminta, []string{"p1", "p2"}; !samaString(got, want) {
		t.Errorf("ids konteks = %v, mau %v", got, want)
	}

	var dikirim []string
	hasil, err := sesi.Alirkan(context.Background(), func(teks string) error {
		dikirim = append(dikirim, teks)
		return nil
	})
	if err != nil {
		t.Fatalf("Alirkan() error = %v", err)
	}
	inginTeks := "Hak [[pasal:p1]] dan  selesai [[pasal:p2]]"
	if hasil.Teks != inginTeks {
		t.Errorf("Teks = %q, mau %q", hasil.Teks, inginTeks)
	}
	if strings.Join(dikirim, "") != inginTeks {
		t.Errorf("dikirim = %q, mau %q", strings.Join(dikirim, ""), inginTeks)
	}
	if got, want := hasil.PasalIDs, []string{"p1", "p2"}; !samaString(got, want) {
		t.Errorf("PasalIDs = %v, mau %v", got, want)
	}
	if hasil.Ditolak {
		t.Error("hasil tidak boleh ditolak")
	}
	if !generator.terpanggil {
		t.Error("generator harus dipanggil")
	}
	if generator.req.Sistem == "" || !strings.Contains(generator.req.Pengguna, "Pasal satu berlaku.") {
		t.Errorf("prompt tidak lengkap: %+v", generator.req)
	}
	if !strings.Contains(logBuf.String(), "sitasi di luar konteks dibuang") ||
		!strings.Contains(logBuf.String(), "p9") {
		t.Errorf("log tidak mencatat sitasi tidak sah: %s", logBuf.String())
	}
	if len(pencatat.catatan) != 1 {
		t.Fatalf("catatan chat = %d, mau 1", len(pencatat.catatan))
	}
	catatan := pencatat.catatan[0]
	if catatan.Pertanyaan != "apa hak saya" || catatan.Jawaban != inginTeks {
		t.Errorf("catatan = %+v", catatan)
	}
	if got, want := catatan.ChunkIDs, []string{"p1", "p2"}; !samaString(got, want) {
		t.Errorf("ChunkIDs = %v, mau %v", got, want)
	}
	if catatan.LatensiMS < 0 {
		t.Errorf("LatensiMS = %d", catatan.LatensiMS)
	}
}

func TestAlirkanSemuaDicabutMenambahkanCatatanStatus(t *testing.T) {
	retrieval := &retrievalPalsu{hasil: model.HasilRetrieval{
		Query: "aturan lama",
		Hasil: []model.HasilPeringkat{{PasalID: "uu-13-2003-p11", Status: "dicabut"}},
	}}
	pasal := &pasalPalsu{konteks: []model.PasalLengkap{
		konteksPasal("uu-13-2003-p11", "dicabut", "Teks lama."),
	}}
	generator := &generatorPalsu{potongan: []string{
		"Isi lama [[pasal:uu-13-2003-p11]].",
	}}
	pencatat := &pencatatPalsu{}
	layanan := buatLayananUji(t, retrieval, pasal, generator, pencatat, nil)
	sesi, err := layanan.Siapkan(context.Background(), "aturan lama")
	if err != nil {
		t.Fatalf("Siapkan() error = %v", err)
	}
	var dikirim strings.Builder
	hasil, err := sesi.Alirkan(context.Background(), func(teks string) error {
		dikirim.WriteString(teks)
		return nil
	})
	if err != nil {
		t.Fatalf("Alirkan() error = %v", err)
	}
	for _, frasa := range []string{
		"berstatus dicabut",
		"tidak berlaku lagi",
		"[[pasal:uu-13-2003-p11]]",
		"UU No. 27 Tahun 2026",
		"Isi lama",
	} {
		if !strings.Contains(hasil.Teks, frasa) {
			t.Errorf("Teks tidak memuat %q: %q", frasa, hasil.Teks)
		}
	}
	if !strings.HasPrefix(hasil.Teks, "Pasal-pasal yang ditemukan berstatus dicabut") {
		t.Errorf("catatan status harus di awal: %q", hasil.Teks)
	}
	if dikirim.String() != hasil.Teks {
		t.Errorf("dikirim berbeda dengan hasil: %q", dikirim.String())
	}
	if got, want := hasil.PasalIDs, []string{"uu-13-2003-p11"}; !samaString(got, want) {
		t.Errorf("PasalIDs = %v, mau %v", got, want)
	}
	if !strings.Contains(pencatat.catatan[0].Jawaban, "berstatus dicabut") {
		t.Errorf("catatan jawaban = %q", pencatat.catatan[0].Jawaban)
	}
}

func TestAlirkanGeneratorErrorMengembalikanErrorDanMencatatParsial(t *testing.T) {
	retrieval := &retrievalPalsu{hasil: model.HasilRetrieval{
		Query: "apa",
		Hasil: []model.HasilPeringkat{{PasalID: "p1", Status: "berlaku"}},
	}}
	pasal := &pasalPalsu{konteks: []model.PasalLengkap{
		konteksPasal("p1", "berlaku", "Pasal satu."),
	}}
	generator := &generatorPalsu{
		potongan: []string{"Sebagian "},
		err:      errors.New("kuota habis"),
	}
	pencatat := &pencatatPalsu{}
	layanan := buatLayananUji(t, retrieval, pasal, generator, pencatat, nil)
	sesi, err := layanan.Siapkan(context.Background(), "apa")
	if err != nil {
		t.Fatalf("Siapkan() error = %v", err)
	}
	hasil, err := sesi.Alirkan(context.Background(), func(string) error { return nil })
	if err == nil || !strings.Contains(err.Error(), "query generate") ||
		!strings.Contains(err.Error(), "kuota habis") {
		t.Fatalf("error = %v, mau dibungkus query generate", err)
	}
	if hasil.Teks != "Sebagian " {
		t.Errorf("Teks parsial = %q", hasil.Teks)
	}
	if len(pencatat.catatan) != 1 || pencatat.catatan[0].Jawaban != "Sebagian " {
		t.Errorf("catatan parsial = %+v", pencatat.catatan)
	}
}

func TestAlirkanKirimErrorMenghentikanStreaming(t *testing.T) {
	retrieval := &retrievalPalsu{hasil: model.HasilRetrieval{
		Query: "apa",
		Hasil: []model.HasilPeringkat{{PasalID: "p1", Status: "berlaku"}},
	}}
	pasal := &pasalPalsu{konteks: []model.PasalLengkap{
		konteksPasal("p1", "berlaku", "Pasal satu."),
	}}
	generator := &generatorPalsu{potongan: []string{"satu ", "dua"}}
	pencatat := &pencatatPalsu{}
	layanan := buatLayananUji(t, retrieval, pasal, generator, pencatat, nil)
	sesi, err := layanan.Siapkan(context.Background(), "apa")
	if err != nil {
		t.Fatalf("Siapkan() error = %v", err)
	}
	panggilan := 0
	_, err = sesi.Alirkan(context.Background(), func(string) error {
		panggilan++
		return errors.New("klien putus")
	})
	if err == nil || !strings.Contains(err.Error(), "query kirim teks") {
		t.Fatalf("error = %v, mau query kirim teks", err)
	}
	if panggilan != 1 {
		t.Errorf("panggilan kirim = %d, mau 1", panggilan)
	}
}

func TestAlirkanMenolakCallbackNil(t *testing.T) {
	layanan := buatLayananUji(
		t, &retrievalPalsu{}, &pasalPalsu{}, &generatorPalsu{}, &pencatatPalsu{}, nil,
	)
	sesi, err := layanan.Siapkan(context.Background(), "apa")
	if err != nil {
		t.Fatalf("Siapkan() error = %v", err)
	}
	if _, err := sesi.Alirkan(context.Background(), nil); err == nil {
		t.Error("callback nil harus ditolak")
	}
}

func TestCatatGagalTidakMenggagalkanJawaban(t *testing.T) {
	retrieval := &retrievalPalsu{hasil: model.HasilRetrieval{
		Query: "apa",
		Hasil: []model.HasilPeringkat{{PasalID: "p1", Status: "berlaku"}},
	}}
	pasal := &pasalPalsu{konteks: []model.PasalLengkap{
		konteksPasal("p1", "berlaku", "Pasal satu."),
	}}
	generator := &generatorPalsu{potongan: []string{"jawaban"}}
	pencatat := &pencatatPalsu{err: errors.New("db log mati")}
	var logBuf bytes.Buffer
	logger := slog.New(slog.NewTextHandler(&logBuf, nil))
	layanan := buatLayananUji(t, retrieval, pasal, generator, pencatat, logger)
	sesi, err := layanan.Siapkan(context.Background(), "apa")
	if err != nil {
		t.Fatalf("Siapkan() error = %v", err)
	}
	hasil, err := sesi.Alirkan(context.Background(), func(string) error { return nil })
	if err != nil {
		t.Fatalf("Alirkan() error = %v", err)
	}
	if hasil.Teks != "jawaban" {
		t.Errorf("Teks = %q", hasil.Teks)
	}
	if !strings.Contains(logBuf.String(), "gagal mencatat chat") {
		t.Errorf("log peringatan tidak tercatat: %s", logBuf.String())
	}
}

func samaString(a, b []string) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}
