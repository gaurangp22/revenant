"use client";
import { animate, motion, useInView, useMotionValue, useTransform } from "framer-motion";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

export function Section({
  id,
  num,
  eyebrow,
  title,
  lede,
  children,
  red,
}: {
  id: string;
  num: string;
  eyebrow: string;
  title: ReactNode;
  lede?: ReactNode;
  children: ReactNode;
  red?: boolean;
}) {
  return (
    <section id={id} className="section">
      <div className="wrap">
        <motion.div
          className="section-head"
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-80px" }}
          transition={{ duration: 0.7, ease: [0.2, 0.7, 0.2, 1] }}
        >
          <div className={"eyebrow" + (red ? " red" : "")}>
            <span className="num">{num}</span>
            {eyebrow}
          </div>
          <h2>{title}</h2>
          {lede && <p className="lede">{lede}</p>}
        </motion.div>
        {children}
      </div>
    </section>
  );
}

export function Reveal({ children, delay = 0, y = 24, className, style }: { children: ReactNode; delay?: number; y?: number; className?: string; style?: React.CSSProperties }) {
  return (
    <motion.div
      className={className}
      style={style}
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.7, delay, ease: [0.2, 0.7, 0.2, 1] }}
    >
      {children}
    </motion.div>
  );
}

/** Number that counts up when scrolled into view (or whenever `value` changes). */
export function CountUp({ value, duration = 1.6, decimals = 0, suffix = "", start = true }: { value: number; duration?: number; decimals?: number; suffix?: string; start?: boolean }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, margin: "-40px" });
  const mv = useMotionValue(0);
  const text = useTransform(mv, (v) => v.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix);
  useEffect(() => {
    if (!inView || !start) return;
    const c = animate(mv, value, { duration, ease: [0.16, 0.8, 0.3, 1] });
    return () => c.stop();
  }, [inView, value, duration, mv, start]);
  return <motion.span ref={ref}>{text}</motion.span>;
}

/* ---------- tooltip ---------- */
export type TipState = { x: number; y: number; content: ReactNode } | null;

export function useTip() {
  const [tip, setTip] = useState<TipState>(null);
  const show = useCallback((e: React.MouseEvent, content: ReactNode) => setTip({ x: e.clientX, y: e.clientY, content }), []);
  const hide = useCallback(() => setTip(null), []);
  return { tip, show, hide };
}

export function Tip({ tip }: { tip: TipState }) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState({ left: 0, top: 0 });
  useEffect(() => {
    if (!tip || !ref.current) return;
    const r = ref.current.getBoundingClientRect();
    let left = tip.x + 16;
    let top = tip.y + 16;
    if (left + r.width > window.innerWidth - 8) left = tip.x - r.width - 16;
    if (top + r.height > window.innerHeight - 8) top = tip.y - r.height - 16;
    setPos({ left, top });
  }, [tip]);
  if (!tip) return null;
  return (
    <div ref={ref} className="tip" style={pos}>
      {tip.content}
    </div>
  );
}

export function Check({ ok, size = 18 }: { ok: boolean; size?: number }) {
  return ok ? (
    <svg width={size} height={size} viewBox="0 0 20 20" aria-label="correct">
      <circle cx="10" cy="10" r="9" fill="none" stroke="var(--green)" strokeWidth="1.6" />
      <path d="M5.8 10.4l2.8 2.8 5.6-6" fill="none" stroke="var(--green)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ) : (
    <svg width={size} height={size} viewBox="0 0 20 20" aria-label="wrong">
      <circle cx="10" cy="10" r="9" fill="none" stroke="var(--red)" strokeWidth="1.6" />
      <path d="M6.6 6.6l6.8 6.8M13.4 6.6l-6.8 6.8" stroke="var(--red)" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function PlayIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14">
      <path d="M3 1.8v10.4L12 7z" fill="currentColor" />
    </svg>
  );
}
export function PauseIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14">
      <rect x="2.5" y="2" width="3.2" height="10" rx="1" fill="currentColor" />
      <rect x="8.3" y="2" width="3.2" height="10" rx="1" fill="currentColor" />
    </svg>
  );
}
export function StepIcon({ back }: { back?: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" style={back ? { transform: "scaleX(-1)" } : undefined}>
      <path d="M2 2v10l7-5z" fill="currentColor" />
      <rect x="10" y="2" width="2.2" height="10" rx="0.8" fill="currentColor" />
    </svg>
  );
}
export function Spinner() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" className="spin">
      <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" strokeOpacity="0.25" strokeWidth="2" />
      <path d="M8 2a6 6 0 0 1 6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

/** Banner shown when a live demo cannot reach a server. */
export function Offline({ what, text }: { what: string; text?: string }) {
  return (
    <div className="offline">
      <svg width="22" height="22" viewBox="0 0 22 22" style={{ flex: "none" }}>
        <circle cx="11" cy="11" r="9.5" fill="none" stroke="var(--orange)" strokeWidth="1.5" />
        <path d="M11 6v6" stroke="var(--orange)" strokeWidth="2" strokeLinecap="round" />
        <circle cx="11" cy="15.5" r="1.3" fill="var(--orange)" />
      </svg>
      <div>
        <b>{what} is offline.</b> {text ?? "Start Docker Desktop and run run_dashboard.bat again; the recorded results below still work."}
      </div>
    </div>
  );
}
