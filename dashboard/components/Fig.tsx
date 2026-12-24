import type { ReactNode } from "react";

export function Fig({ n, title, children, caption }: { n: string; title: string; children: ReactNode; caption?: ReactNode }) {
  return (
    <figure className="fig">
      {children}
      <figcaption>
        <b>Figure {n}.</b> <b style={{ fontWeight: 500 }}>{title}</b> {caption}
      </figcaption>
    </figure>
  );
}

export function Stat({ v, unit, l, s }: { v: ReactNode; unit?: string; l: ReactNode; s?: ReactNode }) {
  return (
    <div className="stat">
      <div className="v">
        {v}
        {unit && <small>{unit}</small>}
      </div>
      <div className="l">{l}</div>
      {s && <div className="s">{s}</div>}
    </div>
  );
}

export function H2({ sec, children, id }: { sec: string; children: ReactNode; id?: string }) {
  return (
    <h2 id={id}>
      <span className="sec">{sec}</span>
      {children}
    </h2>
  );
}
