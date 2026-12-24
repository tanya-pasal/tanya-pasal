import type { NextConfig } from "next";

// Browser memanggil /api/* di origin yang sama; Next meneruskan ke backend Go.
// Dengan begitu smoke test lokal tidak butuh CORS dan kontrak API backend tetap.
const backendUrl = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
