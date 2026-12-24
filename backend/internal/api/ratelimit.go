package api

import (
	"math"
	"net"
	"net/http"
	"strings"
	"sync"
	"time"
)

const (
	batasUmurEmber = 15 * time.Minute
	ambangBersih   = 1024
)

type ember struct {
	token    float64
	terakhir time.Time
}

type rateLimiter struct {
	mu           sync.Mutex
	lajuPerDetik float64
	burst        float64
	ember        map[string]*ember
}

func newRateLimiter(perMenit, burst int) *rateLimiter {
	if perMenit <= 0 {
		perMenit = 10
	}
	if burst <= 0 {
		burst = 3
	}
	return &rateLimiter{
		lajuPerDetik: float64(perMenit) / 60,
		burst:        float64(burst),
		ember:        make(map[string]*ember),
	}
}

// izinkan memakai token bucket per IP. Waktu diterima sebagai argumen supaya
// pengujian tidak bergantung jam dinding.
func (l *rateLimiter) izinkan(ip string, sekarang time.Time) bool {
	l.mu.Lock()
	defer l.mu.Unlock()

	if len(l.ember) > ambangBersih {
		for kunci, nilai := range l.ember {
			if sekarang.Sub(nilai.terakhir) > batasUmurEmber {
				delete(l.ember, kunci)
			}
		}
	}
	nilai, ada := l.ember[ip]
	if !ada {
		nilai = &ember{token: l.burst, terakhir: sekarang}
		l.ember[ip] = nilai
	} else if detik := sekarang.Sub(nilai.terakhir).Seconds(); detik > 0 {
		nilai.token = math.Min(l.burst, nilai.token+detik*l.lajuPerDetik)
		nilai.terakhir = sekarang
	}
	if nilai.token < 1 {
		return false
	}
	nilai.token--
	return true
}

func (l *rateLimiter) bungkus(next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if !l.izinkan(ipKlien(r), time.Now()) {
			w.Header().Set("Retry-After", "60")
			tulisJSON(
				w,
				http.StatusTooManyRequests,
				errorResponse{Error: "terlalu banyak permintaan; coba lagi nanti"},
			)
			return
		}
		next(w, r)
	}
}

func ipKlien(r *http.Request) string {
	if ip := strings.TrimSpace(r.Header.Get("CF-Connecting-IP")); ip != "" {
		return ip
	}
	if xff := r.Header.Get("X-Forwarded-For"); xff != "" {
		pertama, _, _ := strings.Cut(xff, ",")
		if ip := strings.TrimSpace(pertama); ip != "" {
			return ip
		}
	}
	host, _, err := net.SplitHostPort(strings.TrimSpace(r.RemoteAddr))
	if err == nil && host != "" {
		return host
	}
	if r.RemoteAddr == "" {
		return "tidak-diketahui"
	}
	return r.RemoteAddr
}
