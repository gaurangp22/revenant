import type { Metadata } from "next";
import { IBM_Plex_Sans, IBM_Plex_Serif, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { Toc } from "@/components/Toc";
import { PageNav } from "@/components/PageNav";
import { PROJECT, PAPER_SUBTITLE } from "@/lib/meta";
import { data } from "@/lib/data";

const sans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-sans" });
const serif = IBM_Plex_Serif({ subsets: ["latin"], weight: ["400", "500", "600"], style: ["normal", "italic"], variable: "--font-serif" });
const mono = JetBrains_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: `${PROJECT} · results`,
  description: PAPER_SUBTITLE,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable} ${mono.variable}`}>
      <body>
        <div className="shell">
          <aside className="side">
            <div className="brand">
              <div className="mark">
                {PROJECT.slice(0, 3)}
                <span>{PROJECT.slice(3)}</span>
              </div>
              <div className="tag">{PAPER_SUBTITLE}</div>
            </div>
            <Toc />
            <a className="pdf-link" href="/paper.pdf" target="_blank" rel="noreferrer">
              <span className="ic">PDF</span>
              <span>Read the paper</span>
            </a>
            <div className="side-foot">
              Every number on these pages is read from <code>results/</code> at build time.
              <br />
              Data synced {new Date(data.generated).toISOString().slice(0, 10)}.
            </div>
          </aside>
          <main className="main">
            {children}
            <PageNav />
          </main>
        </div>
      </body>
    </html>
  );
}
