import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "sst-protegerips | Panel Clínico SG-SST",
  description:
    "Suite modular de medicina laboral y SG-SST de PROTEGER IPS: diagnósticos de condiciones de salud, profesiogramas y auditoría por NIT.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="es" className="dark">
      <body className="min-h-screen bg-canvas text-slate-200 antialiased">
        {children}
      </body>
    </html>
  );
}
