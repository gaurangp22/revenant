"use client";
import { useEffect, useState } from "react";
import { useStatus } from "@/lib/status";

export const SECTIONS = [
  ["how", "How it works"],
  ["anatomy", "Anatomy of D1"],
  ["live-d1", "Live: D1"],
  ["live-d3", "Live: D3"],
  ["hunt", "Fault hunt"],
  ["stress", "Stress test"],
  ["results", "Results"],
  ["bugs", "The bugs"],
] as const;

export default function Nav() {
  const st = useStatus();
  const [active, setActive] = useState("");
  useEffect(() => {
    const els = SECTIONS.map(([id]) => document.getElementById(id)).filter(Boolean) as HTMLElement[];
    const obs = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => e.isIntersecting && setActive(e.target.id));
      },
      { rootMargin: "-45% 0px -50% 0px" }
    );
    els.forEach((e) => obs.observe(e));
    return () => obs.disconnect();
  }, []);

  const chip = (label: string, port: string, v: string | null) => (
    <span className="chip" title={v ? `Qdrant ${v} answering on localhost:${port}` : `No Qdrant on localhost:${port}`}>
      <span className={"dot " + (v ? "on" : "off")} />
      <span className="lbl">{label}</span>
      <span style={{ color: v ? "var(--text)" : "var(--muted)" }}>{v ?? (st.loaded ? "offline" : "...")}</span>
      <span style={{ color: "var(--muted)" }}>:{port}</span>
    </span>
  );

  return (
    <nav className="nav">
      <div className="nav-inner">
        <a className="brand" href="#top">
          <span className="emblem">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/galgotias_emblem.jpg" alt="Galgotias University emblem" />
          </span>
          <span style={{ display: "flex", flexDirection: "column", lineHeight: 1.15 }}>
            <span className="brand-name">VecContract</span>
            <span className="brand-sub">Galgotias University</span>
          </span>
        </a>
        <div className="nav-links">
          {SECTIONS.map(([id, label]) => (
            <a key={id} href={"#" + id} className={active === id ? "active" : ""}>
              {label}
            </a>
          ))}
        </div>
        <div className="nav-status">
          {chip("latest", "6333", st.new.version)}
          {chip("affected", "6335", st.old.version)}
        </div>
      </div>
    </nav>
  );
}
