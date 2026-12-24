import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tanya Pasal — Asisten peraturan ketenagakerjaan Indonesia",
  description:
    "Tanya-jawab aturan ketenagakerjaan Indonesia berbasis RAG. Setiap jawaban merujuk ke pasal sumbernya, lengkap dengan status berlaku, berlaku bersyarat, atau dicabut.",
};

export const viewport: Viewport = {
  themeColor: "#f5f0e6",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="id">
      <body>{children}</body>
    </html>
  );
}
