import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NOVA AI — Personal AI Assistant",
  description: "Production personal AI assistant for web and Windows desktop.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="font-sans antialiased bg-nova-bg text-nova-text selection:bg-indigo-500/30">
        {children}
      </body>
    </html>
  );
}
