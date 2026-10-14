import type { Metadata, Viewport } from "next";
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-400-italic.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-sans/latin-700.css";
import "@fontsource/ibm-plex-serif/latin-400-italic.css";
import "@fontsource-variable/jetbrains-mono/wght.css";
import "./globals.css";
import "./components.css";

export const metadata: Metadata = {
  title: "VecContract · When Deleted Vectors Come Back",
  description: "Contract-aware stateful testing of vector databases. Galgotias University, School of CSE.",
  icons: { icon: "/galgotias_emblem.jpg" },
};

export const viewport: Viewport = { themeColor: "#0a0e17", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
