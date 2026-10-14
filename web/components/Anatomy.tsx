"use client";
import { AnimatePresence, motion, useInView } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { PauseIcon, PlayIcon, Section, StepIcon } from "./ui";

type Step = { title: string; text: string; api: string; bg?: boolean; dur: number };

const STEPS: Step[] = [
  {
    title: "Insert 163 points",
    text: "A normal batch insert. The points land in segment S1 and both systems agree: 163 points.",
    api: 'client.upsert("c", points=batch_of_163, wait=True)',
    dur: 4200,
  },
  {
    title: "The optimiser starts, and wraps S1 in a proxy",
    text: "S1 is now large enough to be indexed. In the background the optimiser copies it into a new segment S2 and builds an HNSW index. While it works, S1 is wrapped in a ProxySegment so writes can continue. Writes are not applied to S1; deletions are recorded in the proxy's deleted mask.",
    api: 'GET /collections/c   ->  "status": "yellow"   (optimisation running)',
    bg: true,
    dur: 6500,
  },
  {
    title: "A read: everything still agrees",
    text: "A filtered count during the optimisation. Qdrant and the truth model give the same answer, so oracle O4 is satisfied.",
    api: 'client.count("c", count_filter=flt, exact=True)',
    dur: 4200,
  },
  {
    title: "Delete point 163",
    text: "The delete is acknowledged. Because S1 is wrapped, it is stored as a bit in the proxy's deleted mask. S1 still physically holds the old copy of 163; the mask hides it, and the optimiser is supposed to apply the mask when it finishes.",
    api: 'client.delete("c", points_selector=[163], wait=True)',
    dur: 6500,
  },
  {
    title: "An index-setting change cancels the optimisation",
    text: "update_collection changes HNSW m to 4. The half-built S2 no longer matches the configuration, so the running optimisation is cancelled.",
    api: 'client.update_collection("c", hnsw_config=HnswConfigDiff(m=4))',
    dur: 5500,
  },
  {
    title: "The proxy is unwrapped and the mask is thrown away",
    text: "On cancellation Qdrant unwraps the proxy and puts S1 back. The recorded deletions are never applied to S1, so the old copy of point 163 is live again. No error, no warning.",
    api: "optimiser cancelled  ->  proxy unwrapped, deleted mask dropped",
    bg: true,
    dur: 6500,
  },
  {
    title: "Insert point 58",
    text: "An ordinary write that overwrites an existing point. The truth model still has 162 points.",
    api: 'client.upsert("c", points=[PointStruct(id=58, vector=v, payload=p)], wait=True)',
    dur: 4000,
  },
  {
    title: "Scroll returns the deleted point",
    text: "Qdrant returns point 163 and counts 163 points; the truth is 162. Oracle O1 (phantom point) fires. The point stays back after the server goes idle, after a restart and after upgrading to the fixed release.",
    api: 'client.scroll("c", limit=256)   # contains id 163',
    dur: 8000,
  },
  {
    title: "The fix in Qdrant 1.19.1",
    text: "PR #10364 applies the proxy's recorded deletions to the wrapped segment before unwrapping it. VecContract finds no resurrection on 1.19.1 or 1.19.2.",
    api: "Qdrant 1.19.1 (PR #10364): recorded deletions are applied before the proxy is unwrapped",
    dur: 6500,
  },
];

// geometry
const S1 = { x: 72, y: 150, w: 300, h: 232 };
const S2 = { x: 478, y: 206, w: 304, h: 150 };
const grid1 = (i: number) => ({ x: 96 + (i % 15) * 18, y: 218 + Math.floor(i / 15) * 14.2 });
const grid2 = (i: number) => ({ x: 496 + (i % 15) * 18, y: 222 + Math.floor(i / 15) * 11.6 });
const I163 = 13; // top-right of the grid
const I58 = 138;
const N = 163;
const PROGRESS = [0, 0.32, 0.5, 0.72, 0.72, 0.72, 0.72, 0.72, 0];

export default function Anatomy() {
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [loop, setLoop] = useState(0);
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { margin: "-25% 0px -25% 0px" });
  const prevShown = useRef(0);

  useEffect(() => {
    if (!playing || !inView) return;
    const t = setTimeout(() => {
      if (step === STEPS.length - 1) {
        setLoop((l) => l + 1);
        setStep(0);
      } else setStep(step + 1);
    }, STEPS[step].dur);
    return () => clearTimeout(t);
  }, [step, playing, inView]);

  const go = (s: number) => {
    if (s < 0) s = 0;
    if (s > STEPS.length - 1) s = STEPS.length - 1;
    if (s === 0 && step !== 0) setLoop((l) => l + 1);
    setStep(s);
  };

  const proxy = step >= 1 && step <= 4;
  const optRunning = step >= 1 && step <= 3;
  const optCancelled = step === 4;
  const s2Gone = step >= 5 && step <= 7;
  const maskSet = step >= 3 && step <= 4;
  const maskDropped = step >= 5 && step <= 7;
  const fixed = step === 8;
  const p163: "live" | "hidden" | "back" | "deleted" = step <= 2 ? "live" : step <= 4 ? "hidden" : step <= 7 ? "back" : "deleted";
  const truth = step >= 3 ? 162 : 163;
  const qdrant = step >= 3 && step <= 4 ? 162 : step >= 5 && step <= 7 ? 163 : step === 8 ? 162 : 163;
  const mismatch = qdrant !== truth;
  const status = optRunning ? "yellow" : "green";
  const prog = PROGRESS[step];
  const shown = step === 0 || step === 8 ? 0 : Math.round(prog * N);
  const from = prevShown.current;
  useEffect(() => {
    prevShown.current = shown;
  }, [shown]);

  // request packet target per step
  const target: Record<number, { x: number; y: number; label: string; read?: boolean }> = {
    0: { x: 222, y: 260, label: "upsert 163" },
    2: { x: 222, y: 250, label: "count", read: true },
    3: { x: 260, y: 405, label: "delete 163" },
    4: { x: 630, y: 175, label: "update_collection" },
    6: { x: grid1(I58).x, y: grid1(I58).y, label: "upsert 58" },
    7: { x: 222, y: 250, label: "scroll", read: true },
  };
  const pk = target[step];
  const s = STEPS[step];
  const persist = ["after idle", "after restart", "after upgrade to 1.19.2"];

  return (
    <Section
      id="anatomy"
      num="02"
      eyebrow="Anatomy of bug D1"
      red
      title={
        <>
          How a deleted point comes back to life
        </>
      }
      lede="D1 affected every Qdrant release from 1.10.1 to 1.19.0. It needs three things at once: a background optimisation, a delete while it runs, and a settings change that cancels it. Random API testing never lines these up; VecContract's stateful generator and stress profile do."
    >
      <div ref={ref} className="panel corner anatomy">
        <div className="anat-controls">
          <div className="row" style={{ gap: 8 }}>
            <button className="btn icon" onClick={() => setPlaying(!playing)} aria-label={playing ? "Pause" : "Play"}>
              {playing ? <PauseIcon /> : <PlayIcon />}
              <span style={{ fontSize: 15 }}>{playing ? "Pause" : "Play"}</span>
            </button>
            <button className="btn ghost icon" onClick={() => { setPlaying(false); go(step - 1); }} aria-label="Previous step">
              <StepIcon back />
            </button>
            <button className="btn ghost icon" onClick={() => { setPlaying(false); go(step + 1); }} aria-label="Next step">
              <StepIcon />
              <span style={{ fontSize: 15 }}>Step</span>
            </button>
            <button className="btn ghost icon" onClick={() => go(0)} aria-label="Restart">
              <span style={{ fontSize: 15 }}>Restart</span>
            </button>
          </div>
          <div className="steps">
            {STEPS.map((st, i) => (
              <button
                key={i}
                className={"step-pill" + (i === step ? " on" : i < step ? " past" : "") + (i === 7 ? " bug" : "") + (i === 8 ? " fix" : "")}
                onClick={() => { setPlaying(false); go(i); }}
                title={st.title}
              >
                {i + 1}
                {i === step && playing && inView && (
                  <motion.span key={step + "-" + loop} className="step-prog" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: st.dur / 1000, ease: "linear" }} />
                )}
              </button>
            ))}
          </div>
        </div>

        <svg viewBox="0 0 1200 492" className="anat-svg">
          <defs>
            <filter id="glow-r" x="-200%" y="-200%" width="500%" height="500%">
              <feGaussianBlur stdDeviation="5" result="b" />
              <feMerge>
                <feMergeNode in="b" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
            <marker id="arrA" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
              <path d="M0 0L10 5L0 10z" fill="rgba(148,176,222,0.6)" />
            </marker>
          </defs>

          {/* client lane */}
          <text x="30" y="26" fill="#8494ad" style={{ font: "500 12px var(--mono)", letterSpacing: "0.12em" }}>
            CLIENT
          </text>
          <line x1="92" x2="830" y1="22" y2="22" stroke="rgba(148,176,222,0.18)" strokeDasharray="2 5" />
          <text x="1170" y="26" textAnchor="end" fill="#8494ad" style={{ font: "500 12px var(--mono)", letterSpacing: "0.12em" }}>
            WHAT EACH SIDE BELIEVES
          </text>
          <line x1="860" x2="960" y1="22" y2="22" stroke="rgba(148,176,222,0.18)" strokeDasharray="2 5" />

          {/* collection frame */}
          <rect x="30" y="66" width="800" height="414" rx="16" fill="rgba(10,15,26,0.55)" stroke="rgba(148,176,222,0.22)" />
          <text x="52" y="94" fill="#b4c0d4" style={{ font: "500 13px var(--mono)", letterSpacing: "0.08em" }}>
            QDRANT 1.19.0 · COLLECTION c
          </text>
          <g transform="translate(640,80)">
            <rect width="170" height="24" rx="12" fill="rgba(10,14,23,0.8)" stroke="rgba(148,176,222,0.22)" />
            <circle cx="16" cy="12" r="5" fill={status === "yellow" ? "#d95926" : "#3fb37f"} style={{ transition: "fill .4s" }} />
            <text x="28" y="16.5" fill="#b4c0d4" style={{ font: "400 12.5px var(--mono)" }}>
              status: {status}
            </text>
          </g>

          {/* proxy frame */}
          <motion.g initial={false} animate={{ opacity: proxy ? 1 : 0, scale: proxy ? 1 : step >= 5 && step <= 7 ? 1.06 : 0.97 }} transition={{ duration: 0.8 }} style={{ transformOrigin: "222px 280px" }}>
            <rect x="54" y="112" width="336" height="336" rx="14" fill="rgba(217,89,38,0.05)" stroke="#d95926" strokeWidth="1.5" strokeDasharray="7 5" className="flow-dash-slow" />
            <text x="72" y="136" fill="#f0a77f" style={{ font: "500 12.5px var(--mono)" }}>
              ProxySegment(S1)
            </text>
          </motion.g>

          {/* segment S1 */}
          <rect x={S1.x} y={S1.y} width={S1.w} height={S1.h} rx="10" fill="rgba(13,20,34,0.95)" stroke="rgba(57,135,229,0.55)" strokeWidth="1.2" />
          <text x={S1.x + 16} y={S1.y + 26} fill="#e8edf6" style={{ font: "600 15px var(--sans)" }}>
            Segment S1
          </text>
          <text x={S1.x + 16} y={S1.y + 46} fill="#8494ad" style={{ font: "400 12px var(--mono)" }}>
            original points, no index
          </text>
          <g key={"dots-" + loop}>
            {Array.from({ length: N }, (_, i) => {
              const p = grid1(i);
              if (i === I163) return null;
              const is58 = i === I58 && step === 6;
              return (
                <motion.circle
                  key={i}
                  cx={p.x}
                  cy={p.y}
                  r={is58 ? 5.5 : 4}
                  initial={{ opacity: 0, scale: 0 }}
                  animate={{ opacity: 1, scale: 1, fill: is58 ? "#8fc1ff" : "#3987e5" }}
                  transition={{ delay: step === 0 ? 0.25 + i * 0.006 : 0, duration: 0.35 }}
                  style={{ transformOrigin: `${p.x}px ${p.y}px` }}
                />
              );
            })}
          </g>
          {/* point 163 */}
          {(() => {
            const p = grid1(I163);
            const col = p163 === "back" ? "#e66767" : p163 === "live" ? "#3987e5" : "none";
            return (
              <g>
                <line x1={p.x} y1={p.y - 7} x2={p.x} y2={S1.y + 46} stroke={p163 === "back" ? "#e66767" : "rgba(148,176,222,0.45)"} strokeWidth="1" />
                <g transform={`translate(${p.x - 8},${S1.y + 36})`}>
                  <rect x="-24" y="-11" width="48" height="20" rx="5" fill={p163 === "back" ? "#e66767" : "rgba(20,30,48,1)"} stroke={p163 === "back" ? "#e66767" : "rgba(148,176,222,0.4)"} style={{ transition: "all .4s" }} />
                  <text textAnchor="middle" y="4" fill={p163 === "back" ? "#0a0e17" : "#e8edf6"} style={{ font: "600 12px var(--mono)" }}>
                    id 163
                  </text>
                </g>
                {p163 === "back" && (
                  <motion.circle cx={p.x} cy={p.y} r="6" fill="none" stroke="#e66767" strokeWidth="2" initial={{ r: 5, opacity: 0.9 }} animate={{ r: 16, opacity: 0 }} transition={{ duration: 1.4, repeat: Infinity }} />
                )}
                <motion.circle
                  cx={p.x}
                  cy={p.y}
                  initial={false}
                  animate={{ r: p163 === "back" ? 6 : 4.5, fill: col, stroke: p163 === "live" ? "#3987e5" : p163 === "back" ? "#e66767" : fixed ? "#3fb37f" : "#8494ad" }}
                  strokeWidth="1.5"
                  strokeDasharray={p163 === "hidden" || p163 === "deleted" ? "2 2" : "0"}
                  filter={p163 === "back" ? "url(#glow-r)" : undefined}
                  transition={{ duration: 0.5 }}
                />
              </g>
            );
          })()}

          {/* deleted mask */}
          <motion.g
            initial={false}
            animate={
              fixed
                ? { opacity: [0, 1, 1, 0], y: [0, 0, -120, -150] }
                : { opacity: proxy ? 1 : 0, y: maskDropped ? 40 : 0 }
            }
            transition={fixed ? { duration: 2.6, times: [0, 0.2, 0.75, 1] } : { duration: maskDropped ? 1.1 : 0.7, ease: "easeIn" }}
          >
            <rect x="72" y="392" width="300" height="44" rx="8" fill="rgba(10,14,23,0.9)" stroke="rgba(217,89,38,0.5)" />
            <text x="86" y="419" fill="#f0a77f" style={{ font: "500 12.5px var(--mono)" }}>
              deleted mask
            </text>
            {Array.from({ length: 10 }, (_, i) => (
              <rect key={i} x={196 + i * 16} y="400" width="12" height="14" rx="2" fill={(maskSet || fixed) && i === 6 ? "#e66767" : "rgba(148,176,222,0.12)"} style={{ transition: "fill .35s" }} />
            ))}
            <text x={202 + 6 * 16} y="430" textAnchor="middle" fill={maskSet || fixed ? "#ffb0b0" : "transparent"} style={{ font: "600 10.5px var(--mono)", transition: "fill .35s" }}>
              163
            </text>
          </motion.g>
          <AnimatePresence>
            {maskDropped && step === 5 && (
              <motion.text key="dropped" x="222" y="470" textAnchor="middle" fill="#ffb0b0" style={{ font: "500 12.5px var(--mono)" }} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ delay: 0.6 }}>
                mask dropped: delete of 163 lost
              </motion.text>
            )}
            {fixed && (
              <motion.text key="applied" x="222" y="470" textAnchor="middle" fill="#8fe0bb" style={{ font: "500 12.5px var(--mono)" }} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
                mask applied to S1 before unwrapping
              </motion.text>
            )}
          </AnimatePresence>

          {/* copy arrow */}
          <path d="M392 280 L 456 280" stroke={optRunning ? "#d95926" : "rgba(148,176,222,0.25)"} strokeWidth="1.5" strokeDasharray="5 4" className={optRunning ? "flow-dash" : ""} markerEnd="url(#arrA)" />
          <text x="424" y="270" textAnchor="middle" fill="#8494ad" style={{ font: "400 11.5px var(--mono)" }}>
            copy
          </text>

          {/* optimiser */}
          <motion.g initial={false} animate={{ opacity: s2Gone ? 0.28 : 1 }} transition={{ duration: 0.9 }}>
            <rect x="460" y="150" width="340" height="232" rx="10" fill="rgba(13,20,34,0.95)" stroke={optCancelled ? "#e66767" : optRunning ? "rgba(217,89,38,0.7)" : "rgba(148,176,222,0.25)"} strokeWidth="1.2" style={{ transition: "stroke .4s" }} />
            <text x="478" y="176" fill="#e8edf6" style={{ font: "600 15px var(--sans)" }}>
              Optimiser
            </text>
            <text x="478" y="196" fill="#8494ad" style={{ font: "400 12px var(--mono)" }}>
              {step === 0 || fixed ? "idle" : optCancelled || s2Gone ? "indexing: cancelled" : "indexing S1 into S2 (HNSW m=16)"}
            </text>
            {optRunning && (
              <g transform="translate(776,172)">
                <g className="spin">
                  <circle r="10" fill="none" stroke="#d95926" strokeWidth="2" strokeDasharray="5 4" />
                </g>
              </g>
            )}
            <rect x={S2.x} y={S2.y} width={S2.w} height={S2.h} rx="8" fill="rgba(8,12,20,0.6)" stroke="rgba(148,176,222,0.18)" strokeDasharray="3 3" />
            <text x={S2.x + S2.w - 10} y={S2.y + S2.h - 10} textAnchor="end" fill="#5f6e86" style={{ font: "400 11.5px var(--mono)" }}>
              new segment S2
            </text>
            {Array.from({ length: N }, (_, i) => {
              const p = grid2(i);
              const vis = i < shown;
              return (
                <circle
                  key={i}
                  cx={p.x}
                  cy={p.y}
                  r="3.4"
                  fill={optCancelled || s2Gone ? "#8494ad" : "#d95926"}
                  style={{ opacity: vis ? 0.85 : 0, transition: `opacity .25s ${vis ? Math.max(0, i - from) * 0.012 : 0}s, fill .4s` }}
                />
              );
            })}
            <rect x={S2.x} y="366" width={S2.w} height="6" rx="3" fill="rgba(148,176,222,0.12)" />
            <motion.rect x={S2.x} y="366" height="6" rx="3" initial={false} animate={{ width: S2.w * prog, fill: optCancelled || s2Gone ? "#e66767" : "#d95926" }} transition={{ duration: 1.6, ease: "easeOut" }} />
          </motion.g>
          <AnimatePresence>
            {(optCancelled || (s2Gone && !fixed)) && (
              <motion.g key="stamp" initial={{ opacity: 0, scale: 1.6 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} transition={{ type: "spring", stiffness: 260, damping: 18 }} style={{ transformOrigin: "630px 280px" }}>
                <g transform="rotate(-8 630 280)">
                  <rect x="530" y="258" width="200" height="44" rx="6" fill="rgba(58,21,24,0.92)" stroke="#e66767" strokeWidth="2" />
                  <text x="630" y="287" textAnchor="middle" fill="#ffb0b0" style={{ font: "700 18px var(--mono)", letterSpacing: "0.18em" }}>
                    CANCELLED
                  </text>
                </g>
              </motion.g>
            )}
          </AnimatePresence>

          {/* request packet */}
          <AnimatePresence>
            {pk && (
              <motion.g
                key={"pk" + step + loop}
                initial={{ x: pk.x - 60, y: 10, opacity: 0 }}
                animate={{ x: pk.x - 60, y: 10, opacity: pk.read ? [0, 1, 1, 1] : [0, 1, 1, 0] }}
                exit={{ opacity: 0 }}
                transition={{ duration: 2.2, times: [0, 0.1, 0.8, 1] }}
              >
                {(
                  <motion.g initial={{ y: 0 }} animate={{ y: pk.read ? 0 : pk.y - 30 }} transition={{ duration: 1.1, ease: [0.3, 0.6, 0.3, 1] }}>
                    <rect x="0" y="0" width={pk.label.length * 7.8 + 20} height="22" rx="6" fill="#0f2440" stroke="#3987e5" />
                    <text x={(pk.label.length * 7.8 + 20) / 2} y="15.5" textAnchor="middle" fill="#cfe2fb" style={{ font: "500 12.5px var(--mono)" }}>
                      {pk.label}
                    </text>
                  </motion.g>
                )}
              </motion.g>
            )}
          </AnimatePresence>
          <AnimatePresence>
            {pk?.read && (
              <motion.g key={"rd" + step + loop} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
                <motion.rect x={S1.x + 2} width={S1.w - 4} height="3" rx="1.5" fill="#8fc1ff" initial={{ y: 210 }} animate={{ y: [210, 366, 210] }} transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }} opacity={0.7} />
              </motion.g>
            )}
          </AnimatePresence>

          {/* right column: truth and qdrant */}
          <g transform="translate(860,66)">
            <rect width="310" height="128" rx="14" fill="rgba(13,20,34,0.9)" stroke="rgba(63,179,127,0.45)" />
            <text x="20" y="32" fill="#e8edf6" style={{ font: "600 16px var(--sans)" }}>
              Truth model
            </text>
            <text x="20" y="54" fill="#8494ad" style={{ font: "400 12.5px var(--mono)" }}>
              live points
            </text>
            <text x="20" y="104" fill="#8494ad" style={{ font: "400 12.5px var(--mono)" }}>
              deleted: {step >= 3 ? "{163}" : "{ }"}
            </text>
            <AnimatePresence mode="popLayout">
              <motion.text key={truth} x="290" y="104" textAnchor="end" fill="#e8edf6" style={{ font: "600 54px var(--sans)" }} initial={{ opacity: 0, y: -14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 14 }} transition={{ duration: 0.4 }}>
                {truth}
              </motion.text>
            </AnimatePresence>
          </g>
          <g transform="translate(860,208)">
            <motion.rect width="310" height="128" rx="14" fill="rgba(13,20,34,0.9)" initial={false} animate={{ stroke: mismatch ? "#e66767" : "rgba(57,135,229,0.5)" }} strokeWidth={mismatch ? 2 : 1} />
            <text x="20" y="32" fill="#e8edf6" style={{ font: "600 16px var(--sans)" }}>
              Qdrant reports
            </text>
            <text x="20" y="54" fill="#8494ad" style={{ font: "400 12.5px var(--mono)" }}>
              count(exact=True)
            </text>
            <text x="20" y="104" fill={mismatch ? "#ffb0b0" : "#8494ad"} style={{ font: "400 12.5px var(--mono)" }}>
              {mismatch ? `off by ${qdrant - truth}` : "matches truth"}
            </text>
            <AnimatePresence mode="popLayout">
              <motion.text key={qdrant + "-" + mismatch} x="290" y="104" textAnchor="end" fill={mismatch ? "#e66767" : "#e8edf6"} style={{ font: "600 54px var(--sans)" }} initial={{ opacity: 0, y: -14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 14 }} transition={{ duration: 0.4 }}>
                {qdrant}
              </motion.text>
            </AnimatePresence>
          </g>
          <g transform="translate(860,350)">
            <rect width="310" height="130" rx="14" fill={step === 7 ? "rgba(58,21,24,0.75)" : fixed ? "rgba(16,48,36,0.6)" : "rgba(13,20,34,0.9)"} stroke={step === 7 ? "#e66767" : fixed ? "#3fb37f" : "rgba(148,176,222,0.25)"} style={{ transition: "all .4s" }} />
            <text x="20" y="30" fill="#8494ad" style={{ font: "500 12px var(--mono)", letterSpacing: "0.12em" }}>
              JUDGE
            </text>
            <AnimatePresence mode="wait">
              <motion.g key={step === 7 ? "bug" : fixed ? "fix" : step === 2 ? "ok" : step >= 5 ? "warn" : "idle"} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.35 }}>
                {step === 7 ? (
                  <>
                    <text x="20" y="58" fill="#ffb0b0" style={{ font: "700 17px var(--sans)" }}>
                      O1 phantom point violated
                    </text>
                    {persist.map((p, i) => (
                      <motion.g key={p} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.9 + i * 0.9 }}>
                        <text x="20" y={82 + i * 18} fill="#d9a3a3" style={{ font: "400 12.5px var(--mono)" }}>
                          {p}
                        </text>
                        <text x="290" y={82 + i * 18} textAnchor="end" fill="#e66767" style={{ font: "600 12.5px var(--mono)" }}>
                          163 vs 162
                        </text>
                      </motion.g>
                    ))}
                  </>
                ) : fixed ? (
                  <>
                    <text x="20" y="62" fill="#8fe0bb" style={{ font: "700 17px var(--sans)" }}>
                      All contracts hold
                    </text>
                    <text x="20" y="88" fill="#a8cbb9" style={{ font: "400 12.5px var(--mono)" }}>
                      Qdrant 1.19.1 and 1.19.2:
                    </text>
                    <text x="20" y="106" fill="#a8cbb9" style={{ font: "400 12.5px var(--mono)" }}>
                      no resurrection found
                    </text>
                  </>
                ) : step === 2 ? (
                  <text x="20" y="64" fill="#8fe0bb" style={{ font: "600 15px var(--sans)" }}>
                    O4 count: Qdrant = truth
                  </text>
                ) : step >= 5 ? (
                  <>
                    <text x="20" y="64" fill="#ffb0b0" style={{ font: "600 15px var(--sans)" }}>
                      State has diverged silently
                    </text>
                    <text x="20" y="88" fill="#8494ad" style={{ font: "400 12.5px var(--mono)" }}>
                      waiting for a read to expose it
                    </text>
                  </>
                ) : (
                  <text x="20" y="64" fill="#8494ad" style={{ font: "400 14px var(--sans)" }}>
                    {step === 0 ? "writes acknowledged" : "watching every answer"}
                  </text>
                )}
              </motion.g>
            </AnimatePresence>
          </g>
        </svg>

        <div className="anat-caption">
          <AnimatePresence mode="wait">
            <motion.div key={step} className="cap-grid" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.35 }}>
              <div>
                <div className="cap-step">
                  Step {step + 1} of {STEPS.length}
                  {s.bg ? <span className="badge grey">background</span> : step === 8 ? <span className="badge green">fix</span> : <span className="badge blue">API call</span>}
                  {step === 7 && <span className="badge red">bug</span>}
                </div>
                <h3 className="cap-title">{s.title}</h3>
                <p className="cap-text">{s.text}</p>
              </div>
              <div>
                <div className="cap-api-label">{s.bg ? "What happens inside Qdrant" : step === 8 ? "The fix" : "Request"}</div>
                <div className={"code cap-api" + (step === 7 ? " bad" : "")}>{s.api}</div>
              </div>
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </Section>
  );
}
