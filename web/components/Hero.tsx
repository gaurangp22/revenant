"use client";
import { motion } from "framer-motion";
import HeroCanvas from "./HeroCanvas";
import { CountUp } from "./ui";

const STATS: { v: number; pre?: string; post?: string; label: string; note: string; tone?: string }[] = [
  { v: 3, label: "real bugs found in Qdrant", note: "silent wrong answers", tone: "var(--red)" },
  { v: 1, label: "still in the latest release", note: "D3 in Qdrant 1.19.2", tone: "var(--red)" },
  { v: 22, label: "releases examined", note: "1.10.1 to 1.19.2" },
  { v: 14, post: "/14", label: "planted faults detected", note: "42 of 42 runs", tone: "var(--green)" },
  { v: 0, label: "false alarms", note: "exact contracts only", tone: "var(--green)" },
];

const ease = [0.2, 0.7, 0.2, 1] as const;

export default function Hero() {
  return (
    <header id="top" className="hero">
      <div className="hero-bg">
        <HeroCanvas />
        <div className="hero-fade" />
      </div>
      <div className="wrap hero-inner">
        <div className="hero-grid">
          <div>
            <motion.div className="eyebrow" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease }}>
              <span className="num">B.Tech capstone</span>School of CSE · 2026-27
            </motion.div>
            <motion.h1 className="hero-title" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, delay: 0.08, ease }}>
              When Deleted Vectors <span className="hl">Come Back</span>
            </motion.h1>
            <motion.p className="hero-sub" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, delay: 0.18, ease }}>
              Contract-aware stateful testing of vector databases
            </motion.p>
            <motion.p className="hero-text" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, delay: 0.26, ease }}>
              <b>VecContract</b> drives the real Qdrant server and a brute-force truth model with the same random but valid
              operations, forces background reorganisation while it does so, and flags every answer that breaks a documented
              contract. Every failure is shrunk to a reproducer of a few lines.
            </motion.p>
            <motion.div className="hero-people" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8, delay: 0.4 }}>
              <div>
                <div className="k">Students</div>
                <div className="v">Gaurang Pant, Shreya Singh</div>
              </div>
              <div>
                <div className="k">Guide</div>
                <div className="v">Dr. Deepak</div>
              </div>
              <div>
                <div className="k">Institution</div>
                <div className="v">Galgotias University</div>
              </div>
            </motion.div>
            <motion.div className="row" style={{ marginTop: 30, gap: 14 }} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8, delay: 0.5 }}>
              <a className="btn" href="#anatomy">
                Watch a deleted point come back
              </a>
              <a className="btn ghost" href="#how">
                How it works
              </a>
            </motion.div>
          </div>
          <motion.div initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.9, delay: 0.3, ease }} className="hero-side">
            <div className="logo-card">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/galgotias_logo.jpg" alt="Galgotias University" />
            </div>
            <div className="panel corner hero-repro">
              <div className="panel-title">
                <span>D1 · minimal reproducer · Qdrant 1.19.0</span>
                <span className="badge red">6 steps</span>
              </div>
              <ol className="repro">
                <li><span>insert 163 points</span><em>optimiser starts</em></li>
                <li><span>count</span><em>163 = 163</em></li>
                <li><span>delete point 163</span><em>truth: 162</em></li>
                <li><span>set HNSW m = 4</span><em>cancels optimiser</em></li>
                <li><span>insert point 58</span><em /></li>
                <li className="bad"><span>scroll</span><em>returns 163</em></li>
              </ol>
              <div className="repro-foot">
                <span>Qdrant reports <b style={{ color: "var(--red)" }}>163</b> points</span>
                <span>truth <b style={{ color: "var(--text)" }}>162</b></span>
              </div>
            </div>
          </motion.div>
        </div>
        <div className="stats">
          {STATS.map((s, i) => (
            <motion.div
              key={s.label}
              className="stat"
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.7, delay: 0.55 + i * 0.08, ease }}
            >
              <div className="stat-v" style={{ color: s.tone ?? "var(--text)" }}>
                <CountUp value={s.v} duration={s.v > 10 ? 1.8 : 1.1} />
                {s.post && <span className="stat-post">{s.post}</span>}
              </div>
              <div className="stat-l">{s.label}</div>
              <div className="stat-n">{s.note}</div>
            </motion.div>
          ))}
        </div>
      </div>
    </header>
  );
}
