"use client";
import { useCallback, useEffect, useRef, useState } from "react";

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Ev = { kind: string; [k: string]: any };

/**
 * Opens an SSE stream and replays its events one at a time.
 * The server sends events in bursts (a whole D1 replay takes ~0.1 s), so the
 * handler returns how long to dwell on each event before the next is shown.
 */
export function useStream() {
  const [running, setRunning] = useState(false);
  const stop = useRef<() => void>(() => {});

  useEffect(() => () => stop.current(), []);

  const start = useCallback((url: string, handle: (e: Ev) => number | void, onEnd?: () => void) => {
    stop.current();
    const q: Ev[] = [];
    let busy = false;
    let cancelled = false;
    let gotDone = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const es = new EventSource(url);
    setRunning(true);

    const pump = () => {
      if (cancelled) return;
      const e = q.shift();
      if (!e) {
        busy = false;
        return;
      }
      busy = true;
      if (e.kind === "done") {
        busy = false;
        setRunning(false);
        onEnd?.();
        return;
      }
      let d: number | void = 0;
      try {
        d = handle(e);
      } catch (err) {
        console.error(err);
      }
      timer = setTimeout(pump, d || 0);
    };
    const push = (e: Ev) => {
      q.push(e);
      if (!busy) pump();
    };
    es.onmessage = (m) => {
      let e: Ev;
      try {
        e = JSON.parse(m.data);
      } catch {
        return;
      }
      if (e.kind === "done") {
        gotDone = true;
        es.close();
      }
      push(e);
    };
    es.onerror = () => {
      es.close();
      if (!gotDone) {
        gotDone = true;
        push({ kind: "error", text: "Lost the connection to the dashboard server. Is scripts/dashboard.py still running?" });
        push({ kind: "done" });
      }
    };
    stop.current = () => {
      cancelled = true;
      es.close();
      if (timer) clearTimeout(timer);
      setRunning(false);
    };
  }, []);

  return { running, start, stop: () => stop.current() };
}

export const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
