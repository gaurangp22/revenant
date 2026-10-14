"use client";
import { useEffect, useRef } from "react";

type P = { x: number; y: number; vx: number; vy: number; z: number; red: number };

/** Drifting vector point cloud with an HNSW-like k-nearest-neighbour graph. */
export default function HeroCanvas() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current!;
    const ctx = cv.getContext("2d")!;
    let w = 0,
      h = 0,
      dpr = 1,
      raf = 0,
      visible = true;
    const pts: P[] = [];
    let rnd = 7;
    const rand = () => ((rnd = (rnd * 16807) % 2147483647) / 2147483647);
    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = cv.clientWidth;
      h = cv.clientHeight;
      cv.width = w * dpr;
      cv.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const n = Math.round(Math.min(140, (w * h) / 11000));
      while (pts.length < n)
        pts.push({ x: rand() * w, y: rand() * h, vx: (rand() - 0.5) * 0.16, vy: (rand() - 0.5) * 0.16, z: 0.35 + rand() * 0.65, red: 0 });
      pts.length = n;
    };
    resize();
    window.addEventListener("resize", resize);
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(cv);

    // a "query" walks greedily through the graph every few seconds
    let query: { path: number[]; t0: number } | null = null;
    let nextQuery = 1500;
    let nextRed = 6000;
    const t0 = performance.now();

    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      if (!visible) return;
      const t = now - t0;
      ctx.clearRect(0, 0, w, h);
      for (const p of pts) {
        p.x += p.vx * p.z;
        p.y += p.vy * p.z;
        if (p.x < -20) p.x = w + 20;
        if (p.x > w + 20) p.x = -20;
        if (p.y < -20) p.y = h + 20;
        if (p.y > h + 20) p.y = -20;
        p.red = Math.max(0, p.red - 0.004);
      }
      // k-NN edges (k = 3)
      const R = 150;
      const nbrs: number[][] = pts.map(() => []);
      for (let i = 0; i < pts.length; i++) {
        const d: [number, number][] = [];
        for (let j = 0; j < pts.length; j++) {
          if (i === j) continue;
          const dx = pts[i].x - pts[j].x,
            dy = pts[i].y - pts[j].y;
          const dd = dx * dx + dy * dy;
          if (dd < R * R) d.push([dd, j]);
        }
        d.sort((a, b) => a[0] - b[0]);
        nbrs[i] = d.slice(0, 3).map((x) => x[1]);
      }
      ctx.lineWidth = 1;
      for (let i = 0; i < pts.length; i++) {
        for (const j of nbrs[i]) {
          if (j < i && nbrs[j].includes(i)) continue;
          const a = pts[i],
            b = pts[j];
          const dist = Math.hypot(a.x - b.x, a.y - b.y);
          const al = (1 - dist / R) * 0.22 * Math.min(a.z, b.z);
          ctx.strokeStyle = `rgba(110,160,230,${al})`;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(b.x, b.y);
          ctx.stroke();
        }
      }
      // query path
      if (t > nextQuery && !query && pts.length > 5) {
        let cur = Math.floor(rand() * pts.length);
        const target = { x: w * (0.15 + rand() * 0.7), y: h * (0.2 + rand() * 0.6) };
        const path = [cur];
        for (let s = 0; s < 9; s++) {
          let best = cur,
            bd = Math.hypot(pts[cur].x - target.x, pts[cur].y - target.y);
          for (const j of nbrs[cur]) {
            const d = Math.hypot(pts[j].x - target.x, pts[j].y - target.y);
            if (d < bd) {
              bd = d;
              best = j;
            }
          }
          if (best === cur) break;
          path.push(best);
          cur = best;
        }
        query = { path, t0: t };
      }
      if (query && query.path.some((i) => i >= pts.length)) query = null;
      if (query) {
        const age = t - query.t0;
        const stepMs = 260;
        const shown = Math.min(query.path.length - 1, Math.floor(age / stepMs));
        const fade = age > query.path.length * stepMs + 1200 ? Math.max(0, 1 - (age - query.path.length * stepMs - 1200) / 800) : 1;
        ctx.lineWidth = 1.6;
        ctx.strokeStyle = `rgba(57,135,229,${0.75 * fade})`;
        ctx.beginPath();
        for (let s = 0; s <= shown; s++) {
          const p = pts[query.path[s]];
          if (s === 0) ctx.moveTo(p.x, p.y);
          else ctx.lineTo(p.x, p.y);
        }
        ctx.stroke();
        const last = pts[query.path[shown]];
        const ring = ((age % 1400) / 1400) * 26;
        ctx.strokeStyle = `rgba(57,135,229,${(1 - ring / 26) * 0.7 * fade})`;
        ctx.beginPath();
        ctx.arc(last.x, last.y, 4 + ring, 0, Math.PI * 2);
        ctx.stroke();
        if (fade <= 0) {
          query = null;
          nextQuery = t + 2200 + rand() * 2000;
        }
      }
      if (t > nextRed) {
        pts[Math.floor(rand() * pts.length)].red = 1;
        nextRed = t + 7000 + rand() * 5000;
      }
      for (const p of pts) {
        const r = 1.2 + p.z * 1.6;
        if (p.red > 0) {
          ctx.fillStyle = `rgba(230,103,103,${0.25 * p.red})`;
          ctx.beginPath();
          ctx.arc(p.x, p.y, r + 7 * p.red, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.fillStyle = p.red > 0.05 ? `rgba(230,103,103,${0.5 + 0.5 * p.red})` : `rgba(160,195,240,${0.35 + 0.45 * p.z})`;
        ctx.beginPath();
        ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
        ctx.fill();
      }
    };
    raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      io.disconnect();
    };
  }, []);
  return <canvas ref={ref} style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} aria-hidden />;
}
