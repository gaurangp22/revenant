"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type Server = { url: string; version: string | null };
export type Status = { new: Server; old: Server; reachable: boolean; loaded: boolean };

const initial: Status = {
  new: { url: "http://localhost:6333", version: null },
  old: { url: "http://localhost:6335", version: null },
  reachable: false,
  loaded: false,
};
const Ctx = createContext<Status>(initial);

export function StatusProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<Status>(initial);
  useEffect(() => {
    let alive = true;
    let t: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const r = await fetch("/api/status", { cache: "no-store" });
        const j = await r.json();
        if (alive) setS({ new: j.new, old: j.old, reachable: true, loaded: true });
      } catch {
        if (alive) setS((p) => ({ ...p, new: { ...p.new, version: null }, old: { ...p.old, version: null }, reachable: false, loaded: true }));
      }
      if (alive) t = setTimeout(poll, 5000);
    };
    poll();
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, []);
  return <Ctx.Provider value={s}>{children}</Ctx.Provider>;
}

export const useStatus = () => useContext(Ctx);
