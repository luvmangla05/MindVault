import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MindVault — Your personal knowledge OS",
  description: "A private home for your documents, notes, and ideas.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
